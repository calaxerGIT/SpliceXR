"""Shaky hands: how calm the hand pointer and the view are, and how late they get, against the filters used before.
The real page's own functions get simulated tremor (4 to 10 Hz), slow sway and tracker noise at 15 to 25 uneven pictures
a second. Run from senders with Playwright Chromium (CHROMIUM=path). It cannot stand in for a real hand."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

LAB = r"""
{const TAU=2*Math.PI,rms=a=>Math.sqrt(a.reduce((s,x)=>s+x*x,0)/a.length),mean=a=>a.reduce((s,x)=>s+x,0)/a.length
const seeds=n=>Array.from({length:n},(_,i)=>i*7919+3)
const dice=s=>()=>((s=Math.imul(s^s>>>15,1|s)+0x6D2B79F5|0,(s^s>>>14)>>>0)/4294967296)
// tremor and sway are in px or degrees. The tremor's strength comes and goes.
const shake=(r,amp,sway,noise)=>{const f=[4.5+r(),6+1.5*r(),8+2*r()],p=[1,2,3,4,5].map(()=>r()*TAU),g=.3+.4*r()
 return t=>{t/=1000;return amp*(1+.4*Math.sin(TAU*.6*t+p[4]))*(.6*Math.sin(TAU*f[0]*t+p[0])+.55*Math.sin(TAU*f[1]*t+p[1])+.4*Math.sin(TAU*f[2]*t+p[2]))
  +sway*Math.sin(TAU*g*t+p[3])+noise*(r()+r()+r()-1.5)*2}}
const ease=(D,T)=>t=>{const k=Math.max(0,Math.min(1,(t-1500)/T));return D*k*k*(3-2*k)}
// the filters as they were
const oldEuro=(prev,value,now)=>{const dt=prev&&(now-prev.time)/1000
 if(!dt||dt<0||dt>.25)return {time:now,raw:value,pos:value,speed:0}
 const alpha=hz=>1/(1+1/(TAU*hz*dt)),speed=prev.speed+alpha(3)*((value-prev.raw)/dt-prev.speed)
 return {time:now,raw:value,speed,pos:prev.pos+alpha(1.15+.022*Math.abs(speed))*(value-prev.pos)}}
const newEuro=euro
function score(run,runs,reach){ // reach: [distance, ms, close enough]
 const o={},all=seeds(40),at0=all.flatMap(s=>[run(s,()=>0,8000).filter(p=>p[0]>1000)])
 o.shake=rms(at0.flatMap(a=>a.slice(1).map((p,i)=>p[1]-a[i][1])));o.off=rms(at0.flat().map(p=>p[1]))
 for(const v of runs){const got=all.map(s=>run(s,t=>v*t/1000,3000).filter(p=>p[0]>1000).map(p=>v*p[0]/1000-p[1]))
  o['lag'+v]=mean(got.flat())/v*1000;o['wobble'+v]=mean(got.map(a=>rms(a.map(x=>x-mean(a)))))}
 for(const[D,T,ok]of reach){const goal=ease(D,T),half=[],done=[]
  for(const s of all){const a=run(s,goal,4500),i=a.findIndex(p=>p[0]>1500&&p[1]>=D/2),[p,q]=[a[i-1],a[i]]
   half.push(p[0]+(D/2-p[1])/(q[1]-p[1])*(q[0]-p[0])-1500-T/2)
   done.push(Math.max(1500,...a.filter(p=>Math.abs(p[1]-D)>ok).map(p=>p[0]))-1500-T)}
  o['late'+D]=mean(half);o['settle'+D]=mean(done)}
 const D=reach.at(-1)[0]/4,swing=t=>D*Math.sin(TAU*t/1000) // wanted, back and forth once a second. As ms of delay at its speed
 o.swing=mean(all.map(s=>rms(run(s,swing,4000).filter(p=>p[0]>1000).map(p=>p[1]-swing(p[0])))))/(D*TAU/Math.SQRT2)*1000
 return o}
window.pointerScore=(mode,old,amp)=>{handed=mode;const f=old?oldEuro:newEuro
 return score((seed,goal,ms)=>{const r=dice(seed),s=shake(r,amp,2,.6),a=[];let p,t=1000*r();const end=ms
  for(t=20;t<end;){t+=40+27*r();p=f(p,goal(t)+s(t),t);a.push([t,p.pos])}return a},[200,800],[[15,200,5],[40,250,5],[150,300,5],[400,350,5]])}
// The view: a phone held upright, turned by its own angles through the page's turned().
let clock=0;const real=performance.now.bind(performance);let fake=false;performance.now=()=>fake?clock:real()
const phone=(x,y)=>turned({alpha:((-x%360)+360)%360,beta:90+y,gamma:0})
const reset=()=>{moving=true;handed=1;wanted=true;drag=null;pinch=null;busy=false;aiming=0;yaw=pitch=0;base=null}
const inView=f=>{const was={moving,handed,wanted,yaw,pitch};fake=true;try{return f()}finally{fake=false;moving=false;base=null;({handed,wanted,yaw,pitch}=was);view()}}
const plainView=view
window.viewScore=(old,amp)=>inView(()=>{view=()=>{};try{return score((seed,goal,ms)=>{
  const r=dice(seed),s=shake(r,amp,.3,.02),a=[];let y=0,sum=0;reset();clock=1e6;phone(0,0)
  for(let t=0;t<ms;){const d=r()<.03?50:13+7*r();t+=d;clock=1e6+t;const x=goal(t)+s(t)
   if(old){y+=(x-y)*.4;a.push([t,y])}else{phone(x,0);sum+=(((yaw-sum)%360)+540)%360-180;a.push([t,sum])}}
  return a},[30,120],[[10,300,1],[60,500,2]])}finally{view=plainView}})
window.viewCases=()=>inView(()=>{const o={},go=(x,y,n=1,ms=16)=>{let most=0;for(let i=0;i<n;i++){const w=yaw;clock+=ms;phone(x,y);most=Math.max(most,Math.abs((((yaw-w)%360)+540)%360-180))}return most}
 clock=2e6;reset();go(170,0);yaw=170 // points at 170 with the view at 170
 base=null;go(170,0);let most=0;for(let x=170;x<=530;x+=2)most=Math.max(most,go(x,0));o.wrapStep=most;go(530,0,60);o.wrapEnd=Math.abs(yaw-170)
 reset();go(0,0,5);go(25,-12,125);o.settled=Math.max(Math.abs(yaw-25),Math.abs(pitch+12)) // two seconds
 clock+=5000;o.pauseStill=go(25,-12);clock+=5000;o.pauseStep=go(45,-12)/20;go(45,-12,125);o.pauseEnd=Math.abs(yaw-45)
 drag={};go(45,-12,3);yaw=-30;go(47,-12,3);drag=null;o.dragStep=go(47,-12);go(47,-12,60);o.dragEnd=Math.abs(yaw+30);go(57,-12,125);o.dragTurn=Math.abs(yaw+20)
 base=null;o.rebase=go(90,0);handed=2;go(120,0,20);o.twoHands=Math.abs(yaw+20);handed=1;o.back=go(120,0)
 // five minutes of shaking must leave no drift
 reset();const s=shake(dice(5),.3,.3,.02),start=clock;phone(0,0);const late=[];for(let i=0;i<18000;i++){clock+=16.6;phone(s(clock-start),0);if(i>14400)late.push(yaw)}
 o.drift=Math.abs(mean(late));return o})
// Whole hands through readHands: aim, close the fingers (which pulls their midpoint down), open again.
const say=tell
window.pinches=(mode,old,amp,nudge)=>{const out={off:[],kinds:{}},cam=(x,y)=>{const b=room.getBoundingClientRect(),k=Math.max(b.width/852,b.height/393);return{x:1-((x-b.left-b.width/2)/(852*k)+.5),y:(y-b.top-b.height/2)/(393*k)+.5}}
 const hand=(x,y,gap)=>{const c=cam(x,y),m=Array.from({length:21},()=>({x:c.x,y:c.y+.12,z:0}));m[0].y=c.y+.34
  m[5].x-=.04;m[17].x+=.04;m[9].x-=.01;m[13].x+=.02;for(const b of[9,13,17])for(let i=1;i<4;i++)m[b+i]={x:m[b].x+.01*i,y:m[b].y-.09*i,z:0};m[6]={x:c.x-.04,y:c.y+.06,z:0};m[7]={x:c.x-.03,y:c.y+.03,z:0}
  m[4]={x:c.x-.06*gap,y:c.y,z:0};m[8]={x:c.x+.06*gap,y:c.y,z:0};m.side={score:.9,categoryName:'Left'};return m}
 euro=old?oldEuro:newEuro;tell=kind=>out.kinds[kind]=(out.kinds[kind]||0)+1;handed=mode;active=true;settled=0
 let T=1e6;const b=big.getBoundingClientRect(),gx=b.x+b.width/2,gy=b.y+b.height/2
 for(const seed of seeds(60)){const r=dice(seed),sx=shake(r,amp,2,.6),sy=shake(r,amp,2,.6),goal=ease(150,300);seen=[];once=null;T+=5000;let had=false
  for(let t=600;t<2900;){t+=40+27*r();const shut=Math.max(0,Math.min(1,(t-2150)/130,(2620-t)/130)),x=gx-150+goal(t)
   readHands([hand(x+sx(t),gy+sy(t)+nudge*shut,1-shut)],T+t)
   const m=seen[0]?.mouse;if(m&&!had){had=true;const w=where({clientX:gx,clientY:gy});out.off.push(glass(m.at,w))}}}
 euro=newEuro;tell=say;seen=[];return {off:mean(out.off),n:out.off.length,kinds:out.kinds}}
window.setup=()=>{active=true;facing='user';Object.defineProperties($('cam'),{videoWidth:{value:852},videoHeight:{value:393}});reachSlider.value=0;updateReach();openOne(0);S[cur].live=S[cur].g.canvas}}
"""

html = Path("room/index.html").read_text(encoding="utf-8").replace(
    "<style>", "<script>window.spliceControl='s'</script><style>", 1).replace("function watch(now){", LAB + "\nfunction watch(now){", 1)


def table(name, old, new):
    print(name)
    for k in old:
        print(f"  {k:>10} {old[k]:8.2f} -> {new[k]:8.2f}")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page(viewport={"width": 844, "height": 390}, service_workers="block")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html) if r.request.url == "http://127.0.0.1/"
               else r.fulfill(status=404))
    page.goto("http://127.0.0.1/")
    page.wait_for_timeout(500)
    assert not errors and page.evaluate("!!window.setup"), errors

    # shake: change from one picture to the next at rest. off: distance from the spot, sway included. lag and late in ms.
    # The first number after the mode is the tremor in px.
    for mode, calm in ((1, .5), (2, .75)):
        for amp in (2.5, 5):
            old, new = (page.evaluate("([m,o,a])=>pointerScore(m,o,a)", [mode, o, amp]) for o in (True, False))
            table(f"pointer {mode}h, tremor {amp} px", old, new)
            assert new["shake"] <= calm * old["shake"] and new["off"] < old["off"]
            assert new["swing"] - old["swing"] < 40
            for v in (200, 800):  # px a second
                assert new[f"lag{v}"] - old[f"lag{v}"] < 40 and new[f"wobble{v}"] <= old[f"wobble{v}"], v
            for d in (150, 400):
                assert new[f"late{d}"] - old[f"late{d}"] < 40
            for d in (15, 40):  # a small move arrives too
                assert new[f"late{d}"] - old[f"late{d}"] < 60 and new[f"settle{d}"] < 150
    for amp in (.15, .4):
        old, new = (page.evaluate("([o,a])=>viewScore(o,a)", [o, amp]) for o in (True, False))
        table(f"view, tremor {amp} degrees", old, new)
        assert new["shake"] <= .5 * old["shake"] and new["off"] < old["off"]
        assert new["swing"] - old["swing"] < 40
        for k in ("lag30", "lag120", "late60"):
            assert new[k] - old[k] < 40, k
        assert new["late10"] - old["late10"] < 60 and new["settle10"] < 250
    cases = page.evaluate("viewCases()")
    print("view cases, degrees", {k: round(v, 3) for k, v in cases.items()})
    for k in ("settled", "wrapEnd", "pauseEnd", "dragEnd", "dragTurn", "pauseStill", "dragStep", "rebase", "twoHands", "back"):
        assert cases[k] < .1, k
    assert cases["wrapStep"] < 4 and cases["pauseStep"] <= .5 and cases["drift"] < .4

    page.evaluate("setup()")
    page.wait_for_timeout(600)
    for mode in (1, 2):
        for amp, nudge in ((2.5, 0), (2.5, 12), (5, 12), (10, 12)):
            old, new = (page.evaluate("a=>pinches(...a)", [mode, o, amp, nudge]) for o in (True, False))
            print(f"click {mode}h, tremor {amp} px, pinch pulls {nudge} px: missed by", round(old["off"], 2), "->", round(new["off"], 2), old["kinds"], new["kinds"])
            assert new["n"] == 60 and new["kinds"].get("click", 0) >= old["kinds"].get("click", 0)
            assert set(new["kinds"]) <= {"move", "click"}, "a shaky click must stay a click"
            assert new["off"] < old["off"] + .5
    assert not errors, errors
    browser.close()
print("steady: ok")
