"""Chromium viewer benchmark. Synthetic JPEGs, no PC, camera or network.
Set BASELINE_HTML to an older room/index.html for a comparison run.
"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

driver = """
window.bench=async()=>{
 const s=S[0],source=document.createElement('canvas'),g=source.getContext('2d')
 source.width=1920;source.height=1080
 const images=[]
 for(let i=0;i<8;i++){
  g.fillStyle=i%2?'red':'blue';g.fillRect(0,0,1920,1080)
  for(let j=0;j<500;j++){
   g.fillStyle='hsl('+j+' 65% 50%)'
   g.fillRect(20+(j*173+i*7)%1800,20+j*53%980,55,60)
  }
  images.push(await new Promise(resolve=>source.toBlob(resolve,'image/jpeg',.85)))
 }
 const rgb=c=>Array.from(c.getContext('2d').getImageData(2,2,1,1).data)
 const proto=CanvasRenderingContext2D.prototype,draw=proto.drawImage,decode=window.createImageBitmap
 let draws=0,decodes=0
 proto.drawImage=function(...args){
  if(this.canvas===big||this.canvas===s.g.canvas)draws++
  return draw.apply(this,args)
 }
 window.createImageBitmap=(...args)=>{decodes++;return decode(...args)}
 anew(s)
 const get=(n,vid=s.vid)=>taken(s,new Response(images[n%8],{headers:{Frame:String(n)}}),vid)
 openOne(0)
 frame(s,await get(1))
 await new Promise(requestAnimationFrame)
 draws=0
 // Count distinct frame updates sampled by animation callbacks, not hardware scanout.
 let latest=0,sampled=0,updates=0,raf
 function sample(){
  if(latest!==sampled){updates++;sampled=latest}
  raf=requestAnimationFrame(sample)
 }
 sample()
 const start=performance.now(),frames=80
 for(let i=2;i<frames+2;i++){frame(s,await get(i));latest++}
 await new Promise(requestAnimationFrame)
 cancelAnimationFrame(raf)
 const last=rgb(big),elapsed=performance.now()-start,copies=draws
 if(last[0]<245||big.width!==1920)throw Error('wrong solo picture')
 draws=0
 for(let i=0;i<10;i++){sz=1+i/10;paint()}
 const repeats=draws
 decodes=0
 if(await get(79)||await get(83,'old'))throw Error('accepted stale picture')
 const wasted=decodes
 closeOne()
 if(rgb(s.g.canvas)[0]<245)throw Error('room did not restore newest picture')
 openOne(0)
 frame(s,await get(82))
 if(rgb(big)[2]<245)throw Error('did not repaint')
 openOne(1)
 if(rgb(s.g.canvas)[2]<245)throw Error('switch lost picture')
 openOne(0)
 // Hold an older decode until a newer frame wins, then require its bitmap to close.
 let ready,resume,old
 const started=new Promise(resolve=>ready=resolve),gate=new Promise(resolve=>resume=resolve)
 window.createImageBitmap=async blob=>{
  old=await decode(blob);ready();await gate;return old
 }
 const pending=get(83)
 await started
 window.createImageBitmap=decode
 frame(s,await get(84))
 resume()
 if(await pending||old.width!==0)throw Error('stale decode survived')
 source.width=640;source.height=360
 g.fillStyle='red';g.fillRect(0,0,640,360)
 frame(s,await decode(source))
 if(big.width!==640||big.height!==360||rgb(big)[0]<245)throw Error('resolution change failed')
 setShade(true)
 if(rgb(big)[3]||rgb(s.g.canvas)[3]||await get(85))throw Error('shade leaked')
 return {frames,ms:Math.round(elapsed),sampledFps:+(updates*1000/elapsed).toFixed(1),unsampled:frames-updates,copies,repeats,wasted}
}
"""
current = Path(__file__).resolve().parents[1] / "senders/room/index.html"
base = "http://127.0.0.1/"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    for name, path in [("baseline", os.getenv("BASELINE_HTML")), ("current", current)]:
        if not path:
            continue
        html = Path(path).read_text().replace("function watch(now){", driver + "\nfunction watch(now){")
        page = browser.new_page(viewport={"width": 852, "height": 393}, service_workers="block")
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=html)
                   if r.request.url == base else r.fulfill(status=404))
        page.goto(base)
        result = page.evaluate("bench()")
        print(name, result)
        assert not errors, errors
        if name == "current":
            assert result["copies"] == result["frames"]
            assert result["repeats"] == result["wasted"] == 0
        page.close()
    browser.close()
