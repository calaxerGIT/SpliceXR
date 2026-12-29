"""How far away does the real hand model still find hands? Run from senders: python tools/bench_far_hands.py PHOTO (CHROMIUM=path)

PHOTO is MediaPipe's public test picture woman_hands.jpg, which is not part of this repository:
https://storage.googleapis.com/mediapipe-tasks/hand_landmarker/woman_hands.jpg

The person is cut out and drawn into a 1280 x 960 picture as large as a hand of 18.5 cm (wrist to middle fingertip) would be, for a
camera that sees 70 degrees across. "whole" gives the model the whole picture, "pieces" the pieces that camera.html looks at, and
"following" is camera.html's own code, picture after picture. Every picture has fresh noise. One photo of two open, still hands: it
says nothing about pinching, moving hands, other people or a real iPhone's picture."""
import os
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOM = Path(__file__).resolve().parents[1] / "room"
page = (ROOM / "camera.html").read_text(encoding="utf-8")
EYES = page[page.index("class Eyes{"):page.index("// ---- the hands")]
JS = "async()=>{" + EYES + r"""
 const lib=await import('/hands/vision.js'),files={wasmLoaderPath:'/hands/vision_wasm_internal.js',wasmBinaryPath:'/hands/vision_wasm_internal.wasm'},model=new Uint8Array(await(await fetch('/hands/hand_landmarker.bin')).arrayBuffer())
 const make=runningMode=>lib.HandLandmarker.createFromOptions(files,{baseOptions:{modelAssetBuffer:model.slice(),delegate:'CPU'},runningMode,numHands:2}),still=await make('IMAGE'),video=await make('VIDEO')
 const W=1280,H=960,F=W/2/Math.tan(35*Math.PI/180),photo=await createImageBitmap(await(await fetch('/photo.jpg')).blob()),PW=photo.width,PH=photo.height
 let seed=7;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647,gauss=()=>Math.sqrt(-2*Math.log(rnd()))*Math.cos(6.283185*rnd()),noise=new Float32Array(1300003).map(gauss)
 // cut the person out: everything dark that is joined to the edge of the photo goes
 const cut=new OffscreenCanvas(PW,PH),cg=cut.getContext('2d',{willReadFrequently:true});cg.drawImage(photo,0,0);const d=cg.getImageData(0,0,PW,PH),gone=new Uint8Array(PW*PH),stack=[]
 for(let x=0;x<PW;x++)stack.push(x);for(let y=700;y<PH;y+=5)stack.push(y*PW,y*PW+PW-1)
 while(stack.length){const i=stack.pop();if(gone[i]||Math.max(d.data[i*4],d.data[i*4+1],d.data[i*4+2])>58)continue;gone[i]=1;const x=i%PW,y=i/PW|0;if(x)stack.push(i-1);if(x<PW-1)stack.push(i+1);if(y)stack.push(i-PW);if(y<PH-1)stack.push(i+PW)}
 gone.forEach((v,i)=>{if(v)d.data[i*4+3]=0});cg.putImageData(d,0,0)
 const truth=still.detect(photo).landmarks.map(m=>m.map(p=>({x:p.x*PW,y:p.y*PH}))),len=m=>Math.hypot(m[0].x-m[12].x,m[0].y-m[12].y),big=Math.max(...truth.map(len))
 if(truth.length!==2)throw Error('both hands must be found in the photo itself')
 const cv=new OffscreenCanvas(W,H),g=cv.getContext('2d',{willReadFrequently:true}),piece=new OffscreenCanvas(384,384),ink=piece.getContext('2d')
 function clutter(){const c=g.createLinearGradient(0,0,W,H);c.addColorStop(0,'#8a7b66');c.addColorStop(1,'#5b6470');g.fillStyle=c;g.fillRect(0,0,W,H)
  for(let i=0;i<220;i++){g.fillStyle=`hsl(${rnd()<.5?20+rnd()*25:rnd()*360},${20+rnd()*45}%,${20+rnd()*60}%)`;const w=8+rnd()*70,h=20+rnd()*150;g.save();g.translate(rnd()*W,rnd()*H);g.rotate((rnd()-.5)*.5);if(rnd()<.7)g.fillRect(0,0,w,h);else{g.beginPath();g.ellipse(0,0,w/2,h/3,0,0,7);g.fill()}g.restore()}return cv.transferToImageBitmap()}
 function scene(k,x,y,wall,o){g.filter='none';if(wall)g.drawImage(wall,0,0);else{g.fillStyle='#6f7278';g.fillRect(0,0,W,H)}
  let s=cut,w=PW,h=PH;while(w*.5>PW*k){const n=new OffscreenCanvas(w/2,h/2),q=n.getContext('2d');q.imageSmoothingQuality='high';q.drawImage(s,0,0,w/2,h/2);s=n;w/=2;h/=2}
  g.imageSmoothingQuality='high';g.drawImage(s,x,y,PW*k,PH*k);if(o.dim){g.filter='blur(1.2px) brightness(.45)';g.drawImage(cv,0,0);g.filter='none'}
  const im=g.getImageData(0,0,W,H),a=im.data,off=rnd()*1e6|0,z=o.dim?11:5;for(let i=0;i<a.length;i+=4){const n=noise[(i/4+off)%noise.length]*z,m=noise[(i/4*3+off*2)%noise.length]*z*.5;a[i]+=n+m;a[i+1]+=n;a[i+2]+=n-m}g.putImageData(im,0,0)
  return truth.map(m=>m.map(p=>({x:x+p.x*k,y:y+p.y*k})))}
 let t=1;function look(c,lm){ink.fillStyle='#000';ink.fillRect(0,0,384,384);ink.imageSmoothingQuality='low';ink.drawImage(cv,(0-c.x)*384/c.s,(0-c.y)*384/c.s,W*384/c.s,H*384/c.s);const r=lm===video?lm.detectForVideo(piece,t+=45):lm.detect(piece);return r.landmarks.map(m=>m.map(p=>({x:c.x+p.x*c.s,y:c.y+p.y*c.s})))}
 const same=(m,q)=>m.reduce((n,p,i)=>n+Math.hypot(p.x-q[i].x,p.y-q[i].y),0)/21<len(q)*.25,tour=new Eyes(W,H).tour
 for(const[name,o]of[['plain wall',{}],['busy room',{busy:1}],['busy room, dim and blurred',{busy:1,dim:1}]])for(const metres of[1,1.5,2,3,4]){
  const k=F*.185/metres/big,N=6;let whole=0,parts=0,found=0,frames=0,first=0,wrong=0;const jitter=[]
  for(let n=0;n<N;n++){
   const wall=o.busy?clutter():null,x=60+rnd()*Math.max(1,W-120-PW*k),y=Math.max(H-PH*k-20,rnd()*.4*H-50*k),q=scene(k,x,y,wall,o)
   const all=look(tour[0],still);q.forEach(h=>whole+=all.some(m=>same(m,h)));const got=tour.slice(1).flatMap(c=>look(c,still));q.forEach(h=>parts+=got.some(m=>same(m,h)))
   const eyes=new Eyes(W,H),tips=[[],[]];let seen=0,looks=0
   while(looks<70&&seen<24){looks++;scene(k,x,y,wall,o);const c=eyes.next(looks*70,true),list=look(c,video);eyes.saw(list.map(m=>m.map(p=>({x:p.x/W,y:p.y/H}))),c,looks*70);const hit=list.filter(m=>q.some(h=>same(m,h)));wrong+=list.length-hit.length
    if(hit.length&&!seen)first+=looks;if(seen||hit.length){seen++;if(!c.peek){frames++;found+=!!hit.length}for(const m of hit){const i=+!same(m,q[0]);if(!c.peek)tips[i].push([(m[4].x+m[8].x)/2,(m[4].y+m[8].y)/2])}}}
   if(!seen)first+=70
   for(const a of tips)if(a.length>8)for(const j of[0,1]){const v=a.slice(3).map(p=>p[j]),m=v.reduce((s,q)=>s+q,0)/v.length;jitter.push(v.reduce((s,q)=>s+(q-m)**2,0)/v.length)}}
  const px=Math.sqrt(jitter.reduce((a,b)=>a+b,0)/Math.max(1,jitter.length))
  report({scene:name,metres,hand:Math.round(F*.185/metres),whole:whole/N/2,pieces:parts/N/2,following:frames>20?found/frames:0,looks:first/N,wrong:wrong/N,px,tv:px/(F*.7/metres)*90})}}"""


def serve(route):
    name = route.request.url.rsplit("/", 1)[1]
    if name == "photo.jpg":
        return route.fulfill(body=Path(sys.argv[1]).read_bytes(), content_type="image/jpeg")
    if "/hands/" in route.request.url:
        kind = {"js": "text/javascript", "wasm": "application/wasm"}.get(name.rsplit(".")[-1], "application/octet-stream")
        return route.fulfill(body=(ROOM / "hands" / name).read_bytes(), content_type=kind)
    route.fulfill(body="<!doctype html>", content_type="text/html")


def report(r):
    print(f"{r['scene']:27} {r['metres']:>3} m  hand {r['hand']:>3} px | whole {r['whole']:4.0%}  pieces {r['pieces']:4.0%} | following {r['following']:4.0%}, first after "
          f"{r['looks']:4.1f} looks, wrong hands {r['wrong']:.1f} | fingertips {r['px']:.2f} px, {r['tv']:.2f}% of the TV", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print("both hands of the photo, 6 places each. The share of the TV is for corners pointed at 70 cm apart")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM"))
        tab = browser.new_page()
        tab.set_default_timeout(0)
        tab.route("**/*", serve)
        tab.expose_function("report", report)
        tab.goto("http://127.0.0.1/")
        tab.evaluate(JS)
        browser.close()
