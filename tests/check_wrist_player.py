"""Offline Chromium harness for wrist controls. No sender, camera or media needed."""
from pathlib import Path
from os import getenv
from playwright.sync_api import sync_playwright

room = Path(__file__).resolve().parents[1] / "senders" / "room"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=getenv("CHROMIUM"))
    page = browser.new_page(viewport={"width": 844, "height": 390})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_content('<button id="wristEnable"></button><input id="mine" value="80"><video id="cam"></video>')
    page.add_script_tag(content="""
    const $=id=>document.getElementById(id), seen=[], calls=[], hint=()=>{},
      euro=(was,value,time)=>({time,pos:value}), face=()=>{}, hidden=()=>false, twice=()=>false,
      far=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y), HAND={close:.3,open:.48,clear:.55,lost:250,glimpse:40},
      handCursor=p=>p,toPage=p=>({x:p.x*844,y:p.y*390})
    let active=true,locked=false,firm=false,shade=false,session=false,WATCH=false,
      wanted=true,handed=2,spliceSound=true
    window.fetch=async (url,opts)=>{
      calls.push([url,JSON.parse(opts.body).action])
      return {ok:true,json:async()=>({title:'Test track',artist:'Simulator',
        playing:true,position:61,duration:120,canSeek:true})}
    }
    function fist(x=.5){
      const m=Array.from({length:21},()=>({x,y:.5}))
      for(const b of [5,9,13,17]) [ .12,.16,.135,.1 ].forEach((d,i)=>m[b+i]={x:x+d,y:.5+(b-9)*.009})
      return m
    }
    function aim(closed){
      const b=document.querySelector('[data-act=toggle]').getBoundingClientRect()
      const x=(b.x+b.width/2)/844,y=(b.y+b.height/2)/390
      const m=Array.from({length:21},()=>({x,y}))
      m[5].x+=.1
      if(!closed){m[4].x-=.04;m[8].x+=.04}
      return m
    }
    """)
    html = (room / "index.html").read_text(encoding="utf-8")
    page.add_script_tag(content=html[html.index("function wristPose"):html.index("// Halo uses the room")])
    page.add_script_tag(path=str(room / "player.js"))
    assert not page.evaluate("watchFrame([fist()],0)")
    page.click("#wristEnable")
    for t in [10, 160, 310, 460]:
        assert page.evaluate("t=>watchFrame([fist()],t)", t)
    assert page.inner_text("#wristCard b") == "Test track"
    left = page.locator("#wristCard").bounding_box()["x"]
    assert page.evaluate("watchFrame([fist(.503)],480)")
    assert page.locator("#wristCard").bounding_box()["x"] == left
    assert page.evaluate("watchFrame([fist(.55)],500)")
    assert left < page.locator("#wristCard").bounding_box()["x"] < left + 42.2
    for t in [510, 560, 610, 660]:  # a pinch acts when it opens again, as on the PC's screens
        assert page.evaluate("t=>watchFrame([fist(),aim(t==560||t==610)],t)", t)
    assert page.evaluate("calls.filter(c=>c[0]==='/music')") == [["/music","state"],["/music","toggle"]]
    # A still-pinched control hand must never fall through to normal desktop input.
    for t in [700,900,1100,1500]:
        assert page.evaluate("t=>watchFrame([aim(true)],t)", t), t
    assert page.is_hidden("#wristCard")
    assert not page.evaluate("watchFrame([aim(false)],1600)")
    page.evaluate("locked=true")
    for t in range(1700,2400,100):
        assert not page.evaluate("t=>watchFrame([fist()],t)",t)
    assert page.is_hidden("#wristCard") and not errors, errors
    browser.close()
    print("Wrist controls passed")
