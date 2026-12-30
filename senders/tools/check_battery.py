"""Simulated 60 Hz camera. Count model calls and measure first movement latency."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

driver = """
window.measure=mode=>{
 let tick=0,calls=[],moving=false
 const v=$('cam')
 Object.defineProperties(v,{videoWidth:{value:852},videoHeight:{value:393},
  readyState:{value:4},currentTime:{get:()=>tick/60}})
 stream={getTracks:()=>[]};wanted=true;facing='environment'
 finder={detectForVideo(){
  calls.push(tick)
  const m=Array.from({length:21},()=>({x:moving?.6:.5,y:.5,z:0}))
  m[0].y+=.16;m[5].x-=.04;m[17].x+=.04;m[20].y+=.15;m[4].x-=.04;m[8].x+=.04
  return {landmarks:mode==='empty'&&!moving?[]:[m]}
 }}
 const next=()=>watch(++tick*1000/60)
 while(tick<600)next()
 const count=calls.length
 // Start immediately after an inference to measure the longest sampling wait.
 while(calls.at(-1)!==tick&&tick<612)next()
 const start=tick
 moving=true
 while(tick<start+12)next()
 const times=calls.filter(t=>t>start)
 seen=[{pin:true}]
 const pinch=trackingGap(20000)
 seen=[{tab:{}}]
 const tab=trackingGap(20000)
 seen=[{mouse:{kind:'drag'}}]
 const drag=trackingGap(20000);seen=[];fitting={};const fit=trackingGap(20000);fitting=null
 return {count,fit,delay:(times[0]-start-3)*1000/60,next:times[1]-times[0],pinch,tab,drag}
}
"""
html = Path('room/index.html').read_text().replace('function watch(now){', driver+'function watch(now){')
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    for mode in ['still', 'empty']:
        page = browser.new_page()
        page.route('**/*', lambda r: r.fulfill(content_type='text/html', body=html)
                   if r.request.is_navigation_request() else r.fulfill(status=404))
        page.goto('http://127.0.0.1/')
        result = page.evaluate('mode=>measure(mode)', mode)
        print(mode, result, 'saved %', (200-result['count'])/2)
        assert 100 <= result['count'] <= 130 and 0 <= result['delay'] <= 50
        assert result['next'] == 3
        assert result['pinch'] == result['tab'] == result['drag'] == result['fit'] == 45
        page.close()
    browser.close()
