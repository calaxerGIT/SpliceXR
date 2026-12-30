"""Run from senders. #hand-replay on the phone enables local recording.
python tools/check_replay.py hands.json --click 900 --drag 1800 2600
Mark intended click release times and drag motion intervals in ms from
the first frame. No marks means no clicks or drags expected.
"""
import argparse
import json
import math
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

DRIVER = """
window.replay=frames=>{
 const events=[]
 let t
 tell=(kind,p)=>events.push({kind,t,x:p.x,y:p.y})
 window.spliceControl='test';active=true
 openOne(0);S[cur].live=S[cur].g.canvas
 for(const f of frames){
  t=f.t;facing=f.facing;handed=f.handed
  Object.defineProperties($('cam'),{videoWidth:{value:f.width,configurable:true},videoHeight:{value:f.height,configurable:true}})
  const list=f.hands.map(h=>Object.assign(h.points,{world:h.world,side:{categoryName:h.side,score:h.score}}))
  recordHands?.(list,1000+t)
  readHands(list,1000+t)
 }
 return events
}
"""


def made_up(kind):
    frames = []
    for i in range(34):
        x = .5 - (min(7, max(0, i-22))*12/852 if kind == 'drag' else 0)
        m = [dict(x=x, y=.5, z=0) for _ in range(21)]
        m[0]['y'] += .16
        m[5]['x'] -= .04
        m[17]['x'] += .04
        m[20]['y'] += .15
        gap = .005 if 12 <= i < {'tap': 16, 'drag': 30, 'still': 12}[kind] else .04
        m[4]['x'] -= gap
        m[8]['x'] += gap
        frames.append(dict(t=i*33, width=852, height=393, facing='user', handed=2,
                           hands=[dict(points=m, side='Right', score=.99)]))
    return frames


def report(events, clicks, drags):
    actual = [e['t'] for e in events if e['kind'] in ('click', 'right')]
    delays = []
    for t in sorted(clicks):
        if actual and abs((a := min(actual, key=lambda x: abs(x-t)))-t) <= 250:
            actual.remove(a)
            delays.append(a-t)
    spans = []
    down = None
    for e in events:
        if e['kind'] == 'down':
            down = e['t']
        if e['kind'] == 'up' and down is not None:
            spans.append((down, e['t']))
            down = None
    dropped = sum(not any(a <= start+200 and b >= end-50 and a < end and b > start
                          for a, b in spans) for start, end in drags)
    moves = [(e['x'], e['y']) for e in events if e['kind'] == 'move']
    # Excess pointer travel over straight line displacement, meaningful on still clips.
    shake = sum(map(math.dist, moves, moves[1:])) - (math.dist(moves[0], moves[-1]) if moves else 0)
    return dict(missed_clicks=len(clicks)-len(delays), accidental_clicks=len(actual),
                dropped_drags=dropped, held=down is not None, shake_screen_units=round(shake, 5),
                click_delay_ms=delays)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('clip', nargs='?', type=Path)
parser.add_argument('--click', action='append', type=float, default=[])
parser.add_argument('--drag', action='append', nargs=2, type=float, default=[])
args = parser.parse_args()
html = Path('room/index.html').read_text().replace('function watch(now){', DRIVER+'function watch(now){')
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    for name in ([args.clip] if args.clip else ['tap', 'still', 'drag']):
        page = browser.new_page(viewport=dict(width=852, height=393))
        page.route('**/*', lambda r: r.fulfill(content_type='text/html', body=html)
                   if r.request.is_navigation_request() else r.fulfill(status=404))
        page.goto('http://127.0.0.1/#hand-replay')
        assert page.get_by_text('Record hands', exact=True).count() == 1
        frames = json.loads(name.read_text())['frames'] if args.clip else made_up(name)
        if not args.clip:
            page.get_by_text("Record hands", exact=True).click()
        events = page.evaluate('frames=>replay(frames)', frames)
        if not args.clip:
            page.get_by_text("Stop recording", exact=True).click()
            with page.expect_download() as download:
                page.get_by_text("Export hands", exact=True).click()
            assert json.loads(download.value.path().read_text()) == {"frames": frames}
        result = report(events, args.click if args.clip else ([528] if name == 'tap' else []),
                        args.drag if args.clip else ([(726, 990)] if name == 'drag' else []))
        print('recorded' if args.clip else 'made up '+name, result)
        if not args.clip:
            assert not any(result[k] for k in ('missed_clicks','accidental_clicks','dropped_drags','held')), events
        page.close()
    browser.close()
