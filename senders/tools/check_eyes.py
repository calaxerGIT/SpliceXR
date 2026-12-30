"""From senders run python tools/check_eyes.py with Playwright Chromium installed."""

import os
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path("room")
calls = []
errors = []
# Insert a test driver inside the page's lexical scope. Never enable it in the served app.
driver = """
window.setupEye=()=>{stream={getTracks:()=>[]};facing='user';eyeButton.click()}
window.checkEye=async()=>{
 const ok=(v,msg)=>{if(!v)throw Error(msg)}
 window.spliceControl="test";const original=cur
 const cam=$('cam')
 let runs=0,tick=0
 Object.defineProperties(cam,{readyState:{value:4,configurable:true},videoWidth:{value:800,configurable:true},currentTime:{get:()=>tick,configurable:true}})
 stream={getTracks:()=>[]};wanted=true;finder={detectForVideo(){runs++;return {landmarks:[]}}}
 for(tick=1;tick<=600;tick++)watch(tick*1000/60)
 ok(!gaze&&runs>=100&&runs<120,'idle hand cadence '+runs)
 for(const key of ['readyState','videoWidth','currentTime'])delete cam[key]
 wanted=false;finder=null;lastFrame=-1;lastRun=0
 const camera={videoWidth:800,readyState:4,currentTime:0}
 stream={getTracks:()=>[]};facing='user'
 eyeButton.click()
 if(window.testModels){
  await loadEye(gaze)
  ok(gaze?.model,'load face')
  await load()
  ok(finder,'load hands')
  stopEye('done');finder.close();finder=null;stream=null;return
 }
 const g=gaze
 let detections=0
 g.model={close(){},detectForVideo(){detections++;return {}}}
 let now=1000
 function frame(){camera.currentTime++;eyeFrame(now+=120,camera,false)}
 for(const [pause,resume] of [
  [()=>locked=true,()=>locked=false],[()=>solo=true,()=>solo=false],
  [()=>session={},()=>session=null],[()=>facing='environment',()=>facing='user'],
  [()=>stream=null,()=>stream={getTracks:()=>[]}]]){
  pause();frame();ok(!eyeReady()&&!detections,'pause');resume()
 }
 ok(eyeReady(),'ready')
 for(const xy of targets){
  for(let i=0;i<10;i++)calibrateEye(g,xy,now+=110)
 }
 ok(g.report&&g.vertical,'calibration '+$('eyeStatus').textContent)
 const panels=eyePanels(),target=panels.find(p=>p.s!==S[cur])
 ok(target,'visible panel')
 const point=[target.x,target.y]
 outlineEye(g,point,now)
 outlineEye(g,point,now+299)
 ok(!g.outlined,'dwell')
 outlineEye(g,point,now+301)
 ok(g.outlined===target.s,'outline')
 const empty={x:-200,y:-200}
 press(empty,now+310);release(empty,now+330)
 ok(cur===original&&!solo&&!line.length,'empty pinch or gaze acted')
 frame();ok(!g.outlined,'lost face')
 g.rows=targets.map(()=>[0,0]);g.predict=fitEyes(g.rows.slice(0,9));checkEyes(g)
 ok(!gaze,'poor accuracy must disable')
 eyeButton.click();turnEye();ok(!gaze,'turn')
 eyeButton.click();gaze.model=g.model;wanted=true;finder={}
 for(let i=0;i<44;i++)eyeFrame(now+=50,camera,true)
 for(let i=0;i<25&&gaze;i++)eyeFrame(now+=100,camera,true)
 ok(!gaze,'slow hands')
 eyeButton.click();let closed=false;gaze.model={close(){closed=true}}
 setShade(true);ok(!gaze&&closed&&!eyeReady(),'shade');setShade(false);ok(!gaze,'restart')
 wanted=false;finder=null;stream=null
 ok(cur===original&&!solo&&!line.length,'selection changed')
}
"""


def route(r):
    path = r.request.url.split("localhost/")[-1]
    calls.append(path)
    if not path:
        return r.fulfill(content_type="text/html", body=page_source)
    if path.startswith("hands/") and (root / path).is_file():
        return r.fulfill(path=root / path)
    r.fulfill(status=404)


with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = b.new_page(viewport={"width": 852, "height": 393})
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.route("**/*", route)
    page_source = (
        (root / "index.html")
        .read_text()
        .replace("function watch(now){", driver + "\nfunction watch(now){")
    )
    page.goto("http://localhost/")
    page.wait_for_timeout(350)
    assert not any("face_landmarker" in path for path in calls)
    page.set_viewport_size({"width": 393, "height": 852})
    page.wait_for_timeout(250)
    page.evaluate("setupEye()")
    page.wait_for_timeout(350)
    assert "Paused" in page.locator("#eyeStatus").text_content()
    assert not any("face_landmarker" in path for path in calls)
    page.set_viewport_size({"width": 852, "height": 393})
    page.wait_for_timeout(350)
    assert page.locator("#eyeToggle").get_attribute("aria-pressed") == "false"
    page.reload()
    page.route("**/face_landmarker.task", lambda r: r.fulfill(status=404))
    page.evaluate("setupEye()")
    page.wait_for_function(
        "document.querySelector('#eyeStatus').textContent.includes('missing')"
    )
    page.unroute("**/face_landmarker.task")
    page.reload()
    page.wait_for_timeout(350)
    page.evaluate("checkEye()")
    assert not any(path in ("mouse", "mirror", "focus") for path in calls), calls
    assert not errors, errors
    print(
        "Dwell, calibration, rejection, pause, lost face, empty pinch, slowdown and isolation passed"
    )
    if (root / "hands/face_landmarker.task").exists():
        page.reload()
        page.evaluate("window.testModels=true;checkEye()")
        print("Both models loaded")
    b.close()
