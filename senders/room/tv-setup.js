/* Measuring the TV and aiming at it. The sums at the top know nothing of the page, so tests/tv_setup.cjs runs them in Node.
   Places on the TV: x and y from 0 to 1. Lengths in TV widths, and the picture is taken as 16:9. Places in a camera picture: pixels. */
const tvSetup=(()=>{'use strict'
const HIGH=9/16,DIAG=Math.hypot(1,HIGH),CARD=[85.6,53.98],DOT=.08,MARKS=[[.1,.1],[.9,.1],[.9,.9],[.1,.9]],AIMS=[[.05,.05],[.95,.05],[.95,.95],[.05,.95]]
const LIMIT={card:.05,two:.06,least:15,most:120,repeat:.07} // card: width against height. two: the 95% range of the two pictures. repeat: of the TV's width
const USUAL=[24,27,32,40,42,43,48,50,55,58,60,65,70,75,77,83,85,86,98,100,115]
const inches=mm=>mm*DIAG/25.4,wide=inch=>inch*25.4/DIAG // the TV's width in mm
const okInch=v=>typeof v==='number'&&v>=LIMIT.least&&v<=LIMIT.most
const nearest=v=>USUAL.reduce((a,b)=>Math.abs(b-v)<Math.abs(a-v)?b:a)

// ---- 1. what the owner or the TV says. Inches, or null
function readSize(text){
 const t=String(text).trim().toUpperCase().replace(/,/g,'.')
 const n=t.match(/^(\d{2,3}(?:\.\d+)?)\s*(CM|"|”|''|IN|INCH|INCHES)?$/),v=n?+n[1]/(n[2]==='CM'?2.54:1):+(t.replace(/[\s-]/g,'').match(/^(?:QN|UN|UE|QE|QA|UA|KQ|KU|GQ|GU|TQ|TU|HG|LH|LS|MNA|TH)(\d{2,3})(?=[A-Z])/)?.[1])
 return okInch(v)?Math.round(v*10)/10:null}
const sizes=list=>[...new Set((Array.isArray(list)?list:[]).map(v=>typeof v==='number'?okInch(v)?v:null:typeof v==='string'?readSize(v):null).filter(Boolean))]

// ---- flat geometry
function solve(a,b){ // a x = b by elimination, or null
 const n=b.length,m=a.map((r,i)=>[...r,b[i]])
 for(let i=0;i<n;i++){
  let p=i;for(let r=i+1;r<n;r++)if(Math.abs(m[r][i])>Math.abs(m[p][i]))p=r
  if(!(Math.abs(m[p][i])>1e-12))return null
  ;[m[i],m[p]]=[m[p],m[i]]
  for(let r=0;r<n;r++)if(r!==i){const k=m[r][i]/m[i][i];if(k)for(let c=i;c<=n;c++)m[r][c]-=k*m[i][c]}}
 return m.map((r,i)=>r[n]/r[i])}
const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
const convex=q=>{const s=q.map((p,i)=>Math.sign(cross(p,q[(i+1)%4],q[(i+2)%4])));return s[0]&&s.every(v=>v===s[0])?s[0]:0}
const real=q=>Array.isArray(q)&&q.length===4&&q.every(p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite))
function homography(from,to){ // the nine numbers that take four places to four others, or null
 if(!real(from)||!real(to)||!convex(from)||!convex(to))return null
 const mid=q=>[0,1].map(i=>q.reduce((n,p)=>n+p[i],0)/4),norm=q=>{const c=mid(q),k=1/Math.max(1e-9,q.reduce((n,p)=>n+Math.hypot(p[0]-c[0],p[1]-c[1]),0)/4);return[k,...c]}
 const[fk,fx,fy]=norm(from),[tk,tx,ty]=norm(to),a=[],b=[]
 from.forEach((p,i)=>{const x=(p[0]-fx)*fk,y=(p[1]-fy)*fk,u=(to[i][0]-tx)*tk,v=(to[i][1]-ty)*tk
  a.push([x,y,1,0,0,0,-u*x,-u*y],[0,0,0,x,y,1,-v*x,-v*y]);b.push(u,v)})
 const h=solve(a,b);if(!h)return null
 const g=mul(mul([1/tk,0,tx,0,1/tk,ty,0,0,1],[...h,1]),[fk,0,-fk*fx,0,fk,-fk*fy,0,0,1])
 return g.every(Number.isFinite)?g:null}
function mul(a,b){return[0,1,2].flatMap(r=>[0,1,2].map(c=>a[r*3]*b[c]+a[r*3+1]*b[c+3]+a[r*3+2]*b[c+6]))}
function apply(h,p){const w=h[6]*p[0]+h[7]*p[1]+h[8];return[(h[0]*p[0]+h[1]*p[1]+h[2])/w,(h[3]*p[0]+h[4]*p[1]+h[5])/w]}
const flat=q=>q.map(p=>[p[0],p[1]*HIGH])
// A round marker seen at an angle has its middle of area a little beside its real centre. Put that right.
function centres(found){
 let at=found;for(let n=0;n<4;n++){const h=homography(flat(MARKS),at);if(!h)return null
  at=found.map((p,i)=>{const[cx,cy]=flat([MARKS[i]])[0],edge=Array.from({length:40},(_,k)=>apply(h,[cx+DOT/2*Math.cos(k*Math.PI/20),cy+DOT/2*Math.sin(k*Math.PI/20)])),c=apply(h,[cx,cy])
   let area=0,x=0,y=0;edge.forEach((e,k)=>{const f=edge[(k+1)%40],z=(e[0]-c[0])*(f[1]-c[1])-(f[0]-c[0])*(e[1]-c[1]);area+=z;x+=z*(e[0]+f[0]-2*c[0])/3;y+=z*(e[1]+f[1]-2*c[1])/3})
   return area?[p[0]-x/area,p[1]-y/area]:p})}
 return at}

// ---- 2. the bank card. marks: the four centres (red, green, blue, yellow). card: its corners, going round
function cardSize(marks,card,noise=1){
 if(!real(marks)||!real(card))return{why:'Four markers and four corners are needed.'}
 const h=homography(marks,flat(MARKS));if(!h||convex(marks)<0)return{why:'The markers are not where they should be.'}
 if(!convex(card))return{why:'The card’s corners cross over each other.'}
 const q=card.map(p=>apply(h,p)),side=i=>Math.hypot(q[(i+1)%4][0]-q[i][0],q[(i+1)%4][1]-q[i][1])
 let a=(side(0)+side(2))/2,b=(side(1)+side(3))/2,turn=0;if(b>a){[a,b]=[b,a];turn=1}
 if(!(b>0))return{why:'The card is too small in the picture.'}
 const byLong=CARD[0]/a,byShort=CARD[1]/b,apart=Math.abs(byLong/byShort-1)
 // the best fit of the whole card, so every handle counts
 const c=[0,1].map(i=>q.reduce((n,p)=>n+p[i],0)/4),dir=Math.sign(cross(q[0],q[1],q[2])),[w,t]=turn?[CARD[1],CARD[0]]:CARD
 const shape=[[-w/2,-t/2],[w/2,-t/2],[w/2,t/2],[-w/2,t/2]];let re=0,im=0,ss=0
 q.forEach((p,i)=>{const x=p[0]-c[0],y=(p[1]-c[1])*dir,[u,v]=shape[i];re+=x*u+y*v;im+=y*u-x*v;ss+=u*u+v*v})
 const k=Math.hypot(re,im)/ss,mm=1/k,inch=inches(mm)
 const skew=Math.max(Math.abs(side(0)/side(2)-1),Math.abs(side(1)/side(3)-1))
 const px=Math.min(...card.map((p,i)=>Math.hypot(p[0]-card[(i+1)%4][0],p[1]-card[(i+1)%4][1]))),range=inch*Math.max(apart/2,1.6*noise/px)
 const out={inch,range,byLong:inches(byLong),byShort:inches(byShort),apart}
 if(apart>LIMIT.card)return{...out,why:'The card’s width and height give sizes that are '+Math.round(apart*100)+'% apart. Hold the card flat against the TV and place the corners again.'}
 if(skew>LIMIT.card*2)return{...out,why:'The card’s opposite sides do not match. Hold it flat against the TV and place the corners again.'}
 if(px<25)return{...out,why:'The card is too small in the picture. Go closer, with all four markers still in view.'}
 if(!okInch(inch))return{...out,why:'That gives '+Math.round(inch)+' inches, which cannot be right.'}
 return out}

// ---- the camera: where it was, and how wide it sees, both from the markers alone. The spread comes with every answer
const spin=([rx,ry,rz],p)=>{const r=[rx,ry,rz],a=Math.hypot(...r);if(a<1e-9)return[p[0]+r[1]*p[2]-r[2]*p[1],p[1]+r[2]*p[0]-r[0]*p[2],p[2]+r[0]*p[1]-r[1]*p[0]]
 const k=r.map(v=>v/a),c=Math.cos(a),s=Math.sin(a),d=(k[0]*p[0]+k[1]*p[1]+k[2]*p[2])*(1-c)
 return[p[0]*c+(k[1]*p[2]-k[2]*p[1])*s+k[0]*d,p[1]*c+(k[2]*p[0]-k[0]*p[2])*s+k[1]*d,p[2]*c+(k[0]*p[1]-k[1]*p[0])*s+k[2]*d]}
const PLACE=flat(MARKS).map(p=>[p[0]-.5,p[1]-HIGH/2,0])
const place=o=>{const p=spin([-o[0],-o[1],-o[2]],[o[3],o[4],o[5]]);return p.map(v=>-v)} // where the camera is, in TV widths from the TV's middle
function vector(m){ // a turning matrix (rows) as an axis times its angle
 const c=Math.max(-1,Math.min(1,(m[0]+m[4]+m[8]-1)/2)),a=Math.acos(c),v=[m[7]-m[5],m[2]-m[6],m[3]-m[1]],n=Math.hypot(...v);return n<1e-9?[1e-6,0,0]:v.map(x=>x/n*a)}
function guess(v,f){
 const h=homography(PLACE.map(p=>[p[0],p[1]]),v.at.map(p=>[(p[0]-v.w/2)/f,(p[1]-v.h/2)/f]));if(!h)return null
 const len=(a,b,c)=>Math.hypot(a,b,c),k=(h[8]<0?-1:1)*2/(len(h[0],h[3],h[6])+len(h[1],h[4],h[7]))
 const u=(a=>{const n=len(...a);return a.map(x=>x/n)})([h[0]*k,h[3]*k,h[6]*k]);let w=[h[1]*k,h[4]*k,h[7]*k];const d=u[0]*w[0]+u[1]*w[1]+u[2]*w[2];w=w.map((x,i)=>x-d*u[i]);const n=len(...w);w=w.map(x=>x/n)
 const z=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]]
 return[...vector([u[0],w[0],z[0],u[1],w[1],z[1],u[2],w[2],z[2]]),h[2]*k,h[5]*k,h[8]*k]}
// All views are from one camera at one zoom. Finds its width of view and each place together. The only outside
// knowledge is that a phone's lens sees very roughly 30 to 120 degrees, which keeps the search finite and cannot make a poor view look good.
function look(views,noise){
 if(!views.length||!views.every(v=>real(v.at)&&convex(v.at)>0&&v.w>0&&v.h>0))return null
 const long=Math.max(views[0].w,views[0].h),s=noise||Math.max(.6,long*.0007),mid=Math.log(.85),loose=.5
 const miss=x=>{const f=long*Math.exp(x[0]),out=[(x[0]-mid)/loose]
  views.forEach((v,i)=>{const o=x.slice(1+i*6,7+i*6);PLACE.forEach((p,j)=>{const q=spin(o,p),z=Math.max(1e-3,q[2]+o[5]);out.push((v.w/2+f*(q[0]+o[3])/z-v.at[j][0])/s,(v.h/2+f*(q[1]+o[4])/z-v.at[j][1])/s)})});return out}
 const cost=r=>r.reduce((n,v)=>n+v*v,0)
 function slope(x,r){return x.map((v,i)=>{const d=1e-6*Math.max(1,Math.abs(v)),y=[...x];y[i]+=d;const q=miss(y);return q.map((u,k)=>(u-r[k])/d)})}
 const square=j=>j.map(a=>j.map(b=>a.reduce((n,v,k)=>n+v*b[k],0)))
 function settle(x){
  let r=miss(x),c=cost(r),damp=1e-3
  for(let n=0;n<40;n++){const j=slope(x,r),a=square(j),b=j.map(g=>-g.reduce((t,v,k)=>t+v*r[k],0));let done=false
   for(let t=0;t<8;t++){const step=solve(a.map((q,i)=>q.map((v,k)=>i===k?v*(1+damp)+1e-12:v)),b);if(!step){damp*=10;continue}
    const y=x.map((v,i)=>v+step[i]),q=miss(y),e=cost(q)
    if(e<c){done=c-e<1e-7*c+1e-9;x=y;r=q;c=e;damp=Math.max(1e-9,damp/10);break}
    damp*=10;if(t===7)done=true}
   if(done)break}
  return{x,r,c}}
 const tries=[]
 for(const k of[.6,1,1.6]){const first=views.map(v=>guess(v,long*k));if(first.some(v=>!v))return null
  for(let bits=0;bits<1<<views.length;bits++)tries.push(settle([Math.log(k),...first.flatMap((o,i)=>bits>>i&1?[-o[0],-o[1],...o.slice(2)]:o)]))} // a flat thing far away looks nearly the same leaning the other way
 const good=tries.filter(t=>Number.isFinite(t.c)&&views.every((_,i)=>t.x[6+i*6]>.05)).sort((a,b)=>a.c-b.c);if(!good.length)return null
 const best=good[0],n=best.x.length,a=square(slope(best.x,best.r)),cov=[];for(let i=0;i<n;i++){const c=solve(a,Array.from({length:n},(_,k)=>+(i===k)));if(!c)return null;cov.push(c)}
 // a measure of the answer, with its spread (one sigma). Another answer that fits as well widens it
 const spread=of=>{const v=of(best.x),g=best.x.map((q,i)=>{const d=1e-5*Math.max(1,Math.abs(q)),y=[...best.x];y[i]+=d;return(of(y)-v)/d})
  let e=0;g.forEach((p,i)=>g.forEach((q,k)=>e+=p*q*cov[i][k]));e=Math.sqrt(Math.max(0,e))
  for(const t of good)if(t.c<best.c+4)e=Math.max(e,Math.abs(of(t.x)-v)/2)
  return[v,e]}
 return{spread,misfit:Math.sqrt(Math.max(0,best.c)/(views.length*8)),view:()=>{const[v,e]=spread(x=>x[0]);return{degrees:2*Math.atan(.5/Math.exp(v))*180/Math.PI,spread:e}}}}
const at=(x,i)=>place(x.slice(1+i*6,7+i*6)),off=p=>Math.atan2(Math.hypot(p[0],p[1]),Math.abs(p[2]))*180/Math.PI

// ---- 3. two pictures a known distance apart (mm). Accepted only when the 95% range is within LIMIT.two
function twoSize(a,b,apart,noise,tape=15){
 if(!(apart>=300&&apart<=10000))return{why:'The two spots must be between 0.3 and 10 metres apart.'}
 const l=look([a,b],noise);if(!l)return{why:'The markers could not be measured in both pictures.'}
 const[v,e]=l.spread(x=>{const p=at(x,0),q=at(x,1);return Math.log(Math.hypot(p[0]-q[0],p[1]-q[1],p[2]-q[2]))}),part=2*Math.hypot(e,tape/apart),inch=inches(apart/Math.exp(v)),out={inch,range:inch*part,part,...l.view()}
 if(l.misfit>3)return{...out,why:'The two pictures do not fit together. Do not zoom between them, and take both again.'}
 if(!(part<=LIMIT.two))return{...out,why:'This would be '+(part<1?'uncertain by '+Math.round(part*100)+'%':'a guess')+', and more than '+LIMIT.two*100+'% is not accepted. Stand further to the left for one picture and further to the right for the other, with the TV large in both.'}
 if(!okInch(inch))return{...out,why:'That gives '+Math.round(inch)+' inches, which cannot be right.'}
 return out}
// How far away the first view was taken, in metres, with its 95% range. Earlier views by the same camera help to know its width of view
function distance(view,inch,others=[],noise){
 const same=others.filter(o=>Math.max(o.w,o.h)===Math.max(view.w,view.h)).slice(-2),l=look([view,...same],noise);if(!l)return null
 const w=wide(inch)/1000,[v,e]=l.spread(x=>Math.log(Math.hypot(...at(x,0)))),[angle,lean]=l.spread(x=>off(at(x,0))),k=Math.exp(2*e)
 return{metres:Math.exp(v)*w,low:Math.exp(v)*w/k,high:Math.exp(v)*w*k,angle,lean:2*lean,sure:2*e<=.25,...l.view()}}
const textScale=(metres,inch)=>Math.round(Math.max(.8,Math.min(1.6,metres*1000/wide(inch)/2.05))*20)/20 // 1 is a 55 inch TV seen from 2.5 m

// ---- finding the markers in a picture {data,width,height}. [[x,y],...] in the order red, green, blue, yellow, or null
function findMarks(pic){
 const{data:d,width:W,height:H}=pic,step=Math.max(1,Math.round(Math.max(W,H)/720)),w=Math.floor(W/step),h=Math.floor(H/step),kind=new Uint8Array(w*h)
 const rgb=(x,y)=>{let r=0,g=0,b=0;for(let j=0;j<step;j++)for(let i=0;i<step;i++){const k=((y*step+j)*W+x*step+i)*4;r+=d[k];g+=d[k+1];b+=d[k+2]}const n=step*step;return[r/n,g/n,b/n]}
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){const[r,g,b]=rgb(x,y),hi=Math.max(r,g,b),lo=Math.min(r,g,b),c=hi-lo;if(hi<70||c<hi*.28)continue
  const hue=60*(hi===r?((g-b)/c+6)%6:hi===g?(b-r)/c+2:(r-g)/c+4);kind[y*w+x]=hue<26||hue>325?1:hue<82?4:hue<178?2:hue<285?3:1}
 const lists=[[],[],[],[]],seen=new Uint8Array(w*h),stack=[]
 for(let s=0;s<w*h;s++){const k=kind[s];if(!k||seen[s])continue
  seen[s]=1;stack.push(s);const cells=[];let x0=w,x1=0,y0=h,y1=0
  while(stack.length){const i=stack.pop(),x=i%w,y=i/w|0;cells.push(i);if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y
   for(const[a,b]of[[1,0],[-1,0],[0,1],[0,-1]]){const u=x+a,v=y+b,n=v*w+u;if(u>=0&&v>=0&&u<w&&v<h&&!seen[n]&&kind[n]===k){seen[n]=1;stack.push(n)}}}
  const bw=x1-x0+1,bh=y1-y0+1;if(cells.length<12||!x0||!y0||x1===w-1||y1===h-1||bw>w*.3||bh>h*.3||bw/bh>4||bh/bw>4)continue
  // a bright marker can burn out to white in its middle, so holes count as part of it
  const own=new Uint8Array(bw*bh);for(const i of cells)own[((i/w|0)-y0)*bw+i%w-x0]=1
  const edge=[];for(let x=0;x<bw;x++)edge.push(x,(bh-1)*bw+x);for(let y=0;y<bh;y++)edge.push(y*bw,y*bw+bw-1)
  while(edge.length){const i=edge.pop();if(own[i])continue;own[i]=2;const x=i%bw,y=i/bw|0;if(x)edge.push(i-1);if(x<bw-1)edge.push(i+1);if(y)edge.push(i-bw);if(y<bh-1)edge.push(i+bw)}
  let n=0,mx=0,my=0;own.forEach((v,i)=>{if(v!==2){n++;mx+=i%bw;my+=i/bw|0}});mx/=n;my/=n
  let xx=0,yy=0,xy=0;own.forEach((v,i)=>{if(v!==2){const x=i%bw-mx,y=(i/bw|0)-my;xx+=x*x;yy+=y*y;xy+=x*y}});const round=n/(4*Math.PI*Math.sqrt(Math.max(1e-6,(xx*yy-xy*xy)/n/n)))
  if(round<.86||cells.length<n*.25)continue // a filled ellipse gives 1, a rectangle .95
  lists[k-1].push({x:x0+mx,y:y0+my,n,mine:(x,y)=>{x=Math.floor(x/step)-x0;y=Math.floor(y/step)-y0;for(let j=-1;j<2;j++)for(let i=-1;i<2;i++){const u=x+i,v=y+j;if(u>=0&&v>=0&&u<bw&&v<bh&&own[v*bw+u]!==2)return true}return false}})}
 const best=lists.map(l=>l.sort((a,b)=>b.n-a.n).slice(0,8));let top=null,score=.45
 const dark=(x,y)=>{x=Math.round(x);y=Math.round(y);return x>=0&&y>=0&&x<w&&y<h?Math.max(...rgb(x,y)):255}
 for(const r of best[0])for(const g of best[1])for(const b of best[2])for(const y of best[3]){
  const four=[r,g,b,y],q=four.map(m=>[m.x,m.y]);if(convex(q)<=0)continue
  const hm=homography(flat(MARKS),q);if(!hm)continue
  let fit=1;four.forEach((m,i)=>{const[cx,cy]=flat([MARKS[i]])[0],p=(x,y)=>apply(hm,[cx+x*DOT/2,cy+y*DOT/2]),a=p(1,0),b=p(-1,0),c=p(0,1),e=p(0,-1),area=Math.PI/4*Math.abs((a[0]-b[0])*(c[1]-e[1])-(a[1]-b[1])*(c[0]-e[0]));fit*=Math.min(area/m.n,m.n/area)})
  if(fit<.12)continue
  const lum=[];for(let i=1;i<8;i++)for(let k=1;k<5;k++)lum.push(dark(...apply(hm,[.1+i*.1,HIGH*(.1+k*.16)])));lum.sort((a,b)=>a-b) // black between them, whatever a card covers
  const level=1-lum[lum.length>>1]/Math.max(90,...four.map(m=>dark(m.x,m.y))),s=Math.sqrt(Math.sqrt(fit))*Math.max(0,level)
  if(s>score){score=s;top=four}}
 if(!top)return null
 // again on the full picture, weighing each point by how lit it is. Only the marker itself: the wall beside the TV may be bright
 const out=top.map(m=>{const cx=(m.x+.5)*step,cy=(m.y+.5)*step,rr=Math.sqrt(m.n/Math.PI)*step*1.7,lit=(x,y)=>{const k=(y*W+x)*4;return Math.max(d[k],d[k+1],d[k+2])}
  const x0=Math.max(0,Math.floor(cx-rr)),x1=Math.min(W-1,Math.ceil(cx+rr)),y0=Math.max(0,Math.floor(cy-rr)),y1=Math.min(H-1,Math.ceil(cy+rr)),rim=[]
  for(let x=x0;x<=x1;x++)rim.push(lit(x,y0),lit(x,y1));rim.sort((a,b)=>a-b);const low=rim[rim.length>>3],high=lit(Math.min(W-1,Math.round(cx)),Math.min(H-1,Math.round(cy))),from=low+(high-low)*.25,to=low+(high-low)*.75
  let n=0,x=0,y=0;for(let j=y0;j<=y1;j++)for(let i=x0;i<=x1;i++){const v=!m.mine(i,j)?0:Math.max(0,Math.min(1,(lit(i,j)-from)/Math.max(1,to-from)));if(v){n+=v;x+=v*i;y+=v*j}}
  const p=n?[x/n+.5,y/n+.5]:[cx,cy];return Math.hypot(p[0]-cx,p[1]-cy)<rr*.4?p:[cx,cy]})
 return centres(out)}

// ---- aiming: where the hand was, as fractions of the camera's picture, while it pointed at each corner
function aim(points,ratio=4/3){
 if(!real(points))return{why:'Four corners are needed.'}
 const q=points.map(p=>[p[0]*ratio,p[1]]),turn=convex(q);if(!turn)return{why:'Those four places do not make a frame.'}
 const side=q.map((p,i)=>Math.hypot(p[0]-q[(i+1)%4][0],p[1]-q[(i+1)%4][1]))
 if(Math.min(...side)<.05)return{why:'The four places are too close together. Make larger movements, or come closer.'}
 const pair=(a,b)=>Math.max(a,b)/Math.min(a,b);if(pair(side[0],side[2])>2.2||pair(side[1],side[3])>2.2||pair(side[0]+side[2],side[1]+side[3])>5)return{why:'The four places make a very uneven frame.'}
 if(q[1][0]-q[0][0]>0||q[2][0]-q[3][0]>0||q[3][1]-q[0][1]<0||q[2][1]-q[1][1]<0)return{why:'The corners were not in the right order.'} // the front camera sees you as somebody else would: your right is its left
 const map=homography(points,AIMS);return map?{map}:{why:'Those four places do not make a frame.'}}
const missed=(map,point,want)=>{const p=apply(map,point);return Math.hypot(p[0]-want[0],(p[1]-want[1])*HIGH)}

// ---- has the phone moved? A note of where the edges in a small grey picture are and which way they face. No picture is kept
function edges(grey,w,h){
 const dir=new Int8Array(w*h);let n=0
 for(let y=1;y<h-1;y++)for(let x=1;x<w-1;x++){const i=y*w+x,gx=grey[i+1]-grey[i-1],gy=grey[i+w]-grey[i-w],m=Math.hypot(gx,gy),near=(grey[i+1]+grey[i-1]+grey[i+w]+grey[i-w])/4
  if(m>5+near*.07){dir[i]=1+((Math.round(Math.atan2(gy,gx)/Math.PI*4)+8)%8);n++}}
 return{w,h,dir,n}}
function alike(a,b,dx,dy){ // how much of a is still there after a shift, 0 to 1
 let n=0,ok=0;const{w,h}=a;for(let y=6;y<h-6;y++)for(let x=6;x<w-6;x++){const v=a.dir[y*w+x];if(!v)continue;n++;const u=b.dir[(y+dy)*w+x+dx];if(u){const d=Math.abs(u-v);if(d<2||d>6)ok++}}
 return n?ok/n:0}
function shifted(a,b){ // 'same', 'moved', or null when it cannot be told
 if(!a||!b||a.w!==b.w||a.h!==b.h||a.n<150||b.n<a.n*.35)return null
 const still=alike(a,b,0,0);let best=still,from=[0,0]
 for(let dy=-5;dy<=5;dy++)for(let dx=-5;dx<=5;dx++)if(dx||dy){const v=alike(a,b,dx,dy);if(v>best+.001){best=v;from=[dx,dy]}}
 if(best>still+.12&&best>.35)return'moved'
 return still<.35?'moved':'same'}
const down=(beta,gamma)=>{const b=beta*Math.PI/180,g=gamma*Math.PI/180;return[-Math.cos(b)*Math.sin(g),Math.sin(b),Math.cos(b)*Math.cos(g)]}
const tilted=(a,b)=>Math.acos(Math.max(-1,Math.min(1,a[0]*b[0]+a[1]*b[1]+a[2]*b[2])))*180/Math.PI
return{HIGH,CARD,DOT,MARKS,AIMS,LIMIT,inches,wide,nearest,readSize,sizes,homography,apply,convex,centres,cardSize,look,twoSize,distance,textScale,findMarks,aim,missed,edges,alike,shifted,down,tilted,spin,place}
})()
/* the page's side. need: what camera.html gives it, see openSetup() there */
tvSetup.begin=need=>{'use strict'
const T=tvSetup,{box}=need,COLOURS=['#ff5a4d','#3fe063','#5b8cff','#ffe14d'],NAMES=['top left','top right','bottom right','bottom left'];let live=true,views=[]
const el=(tag,o={},...kids)=>{const e=Object.assign(document.createElement(tag),o);e.append(...kids);return e},home=()=>{const v=box.querySelector('video');if(v)document.getElementById('view').prepend(v)},over=good=>{if(live){live=false;home();box.replaceChildren();views=[];need.over(good)}}
T.end=()=>{live=false;need.drop();home();box.replaceChildren()}
const check=()=>{if(!live)throw Error('over')},metres=v=>v.toFixed(1)+' m'
// One screen of the setup. Gives back what was tapped. Buttons: [words, answer]. The first is the main one
function screen(title,text,buttons,...more){return new Promise((f,no)=>{
 const row=el('div',{className:'row'},...buttons.map(([t,v],i)=>el('button',{type:'button',className:i?'':'go',textContent:t,onclick:()=>f(v)})),el('button',{type:'button',textContent:'Cancel',onclick:()=>{no(Error('over'));over()}}))
 box.replaceChildren(el('h2',{textContent:title}),...[].concat(text).filter(Boolean).map(t=>el('p',{textContent:t})),...more,row);box.scrollIntoView({block:'nearest'})})}
const tell=async o=>{const ok=await need.tell(o);check();return ok}
async function mustTell(o){while(!await tell(o)){await screen('The PC is not answering','Check that Splice XR is running, then try again.',[['Try again',1]]);check()}}
// A picture from the back camera. It stays in this canvas and is wiped as soon as the points are known
async function photo(title,text){
 await mustTell({show:'markers'})
 let v;try{v=await need.back()}catch{check();await screen('The back camera could not start','It may not be allowed, or another app may be using it.',[['Go back',1]]);check();return null}
 check();const done=screen(title,text,[['Take the picture','take'],['Go back','no']],v);v.play().catch(()=>{});let pick;try{pick=await done}finally{home()}
 check();if(pick==='no')return null
 const c=el('canvas',{width:v.videoWidth,height:v.videoHeight}),g=c.getContext('2d',{willReadFrequently:true});if(!c.width)return null
 g.drawImage(v,0,0);return c}
const wipe=c=>{c.width=c.height=0}
// Handles on the picture, or on a part of it, with a magnifier. A handle moves slower than the finger, and the finger need not cover it.
// Without colours it only asks where to look: a tap gives that one place
async function handles(pic,title,text,points,colours,part){
 const c=el('canvas',{className:'shot'}),p=points.map(q=>[...q]),[px,py,pw,ph]=part||[0,0,pic.width,pic.height];let held=-1,was=null,k=1,tapped
 const g=c.getContext('2d'),paint=()=>{const dpr=Math.min(3,devicePixelRatio||1),wide=Math.min(box.clientWidth-28,innerHeight*.62*pw/ph);k=wide/pw;c.style.width=wide+'px';c.width=wide*dpr;c.height=wide*ph/pw*dpr;g.scale(dpr*k,dpr*k);g.translate(-px,-py)
  g.drawImage(pic,0,0);g.lineWidth=1.5/k;g.strokeStyle='#fff';g.beginPath();p.forEach((q,i)=>i?g.lineTo(...q):g.moveTo(...q));g.closePath();g.stroke()
  p.forEach((q,i)=>{g.lineWidth=5/k;for(const col of['#000',colours[i]]){g.strokeStyle=col;g.beginPath();g.arc(...q,13/k,0,7);g.stroke();g.lineWidth=2.5/k}})
  if(held>=0){const r=58/k,z=4,[x,y]=p[held],ox=(x-px)*k<wide/2?px+pw-r*1.1:px+r*1.1,oy=py+r*1.1;g.save();g.beginPath();g.arc(ox,oy,r,0,7);g.clip();g.fillStyle='#000';g.fillRect(ox-r,oy-r,2*r,2*r);g.translate(ox,oy);g.scale(z,z);g.translate(-x,-y);g.drawImage(pic,0,0);g.restore()
   g.lineWidth=1/k;g.strokeStyle=colours[held];g.beginPath();g.arc(ox,oy,r,0,7);g.moveTo(ox-r,oy);g.lineTo(ox+r,oy);g.moveTo(ox,oy-r);g.lineTo(ox,oy+r);g.stroke()}}
 const at=e=>{const b=c.getBoundingClientRect();return[px+(e.clientX-b.x)/k,py+(e.clientY-b.y)/k]},tap=new Promise(f=>tapped=f)
 c.onpointerdown=e=>{const q=at(e);let best=60/k;held=-1;p.forEach((o,i)=>{const d=Math.hypot(o[0]-q[0],o[1]-q[1]);if(d<best){best=d;held=i}});was=q;if(held>=0){c.setPointerCapture(e.pointerId);paint()}}
 c.onpointermove=e=>{if(held<0)return;const q=at(e),slow=Math.hypot(q[0]-was[0],q[1]-was[1])*k<6?.4:1;p[held]=p[held].map((v,i)=>Math.max(0,Math.min(i?pic.height:pic.width,v+(q[i]-was[i])*slow)));was=q;paint()}
 c.onpointerup=c.onpointercancel=()=>{held=-1;paint()};if(!colours)c.onclick=e=>tapped(at(e))
 const done=screen(title,text,[...colours?[['Done','done']]:[],['New picture','no']],c);paint();addEventListener('resize',paint)
 try{const a=await Promise.race([done,tap]);return a==='done'?p:a==='no'?null:a}finally{removeEventListener('resize',paint)}}
async function markers(pic){
 const g=pic.getContext('2d',{willReadFrequently:true}),got=T.findMarks(g.getImageData(0,0,pic.width,pic.height));if(got)return got
 return handles(pic,'Where are the four markers?','They were not found. Drag each ring onto the middle of the marker with its colour. If the picture does not show all four, take a new one.',T.MARKS.map(m=>[m[0]*pic.width*.8+pic.width*.1,m[1]*pic.height*.6+pic.height*.2]),COLOURS)}
const seen=(pic,at)=>({w:pic.width,h:pic.height,at})
async function byCard(){for(;;){
 const pic=await photo('Bank card','Hold a bank card flat against the TV, between the markers. Take the picture so that all four coloured markers are in it and the TV fills most of it.');if(!pic)return null
 try{
  const m=await markers(pic);check();if(!m)continue
  if(T.convex(m)>0)views.push(seen(pic,m))
  const back=T.homography(m,T.MARKS),there=back&&await handles(pic,'Where is the card?','Tap the middle of the card in the picture.',[]);check();if(!there)continue
  const h=T.homography(T.MARKS,m),[u,v]=T.apply(back,there),near=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>T.apply(h,[u+x*.09,v+y*.12])),xs=near.map(n=>n[0]),ys=near.map(n=>n[1]),x=Math.max(0,Math.min(...xs)),y=Math.max(0,Math.min(...ys)),w=Math.min(pic.width,Math.max(...xs))-x,t=Math.min(pic.height,Math.max(...ys))-y
  if(!(w>40&&t>30))continue
  const q=await handles(pic,'The card’s corners','Drag the four rings onto the corners of the card. Its corners are rounded, so aim for where the straight edges would meet.',[[.2,.2],[.8,.2],[.8,.8],[.2,.8]].map(([a,b])=>[x+w*a,y+t*b]),['#fff','#fff','#fff','#fff'],[x,y,w,t]);check();if(!q)continue
  const r=T.cardSize(m,q,1);if(!r.why)return{inch:r.inch,range:r.range,from:'The card'}
  await screen('That did not work',r.why,[['Try again',1]]);check()
 }finally{wipe(pic)}}}
async function byTwo(){for(;;){
 const two=[];for(const[side,text]of[['left','Stand well to the left of the TV, so that you see it from the side (about 45 degrees), 1.5 to 2.5 metres away. All four markers must be in the picture. Remember where the phone is: mark the floor below it.'],['right','Now go equally far to the right, and take the second picture. Do not zoom. Mark the floor here as well.']]){
  const pic=await photo('Picture from the '+side,text);if(!pic)return null
  try{const m=await markers(pic);check();if(!m){two.push(null);break}two.push(seen(pic,m))}finally{wipe(pic)}}
 if(two.includes(null))continue
 const input=el('input',{inputMode:'decimal',ariaLabel:'Distance in centimetres'});await screen('How far apart?','Measure between the two spots where the phone was, in centimetres. An error of 5% here is an error of 5% in the size.',[['Work it out',1]],input);check()
 const r=T.twoSize(...two,parseFloat(input.value.replace(',','.'))*10);if(!r.why){views=two;return{inch:r.inch,range:r.range,from:'The two pictures'}}
 const pick=await screen('That did not work',[r.why,r.range&&r.part<1?`It gave ${r.inch.toFixed(1)} inches, give or take ${r.range.toFixed(1)}.`:''],[['Try again',1],['Another way',0]]);check();if(!pick)return null}}
async function size(){
 box.replaceChildren(el('p',{textContent:'Asking the PC about the TV…'}));const told=T.sizes([...need.model?[need.model]:[],...await need.sizes()||[]]);check()
 let value=need.saved?.inch||told[0]||'',why='',text=told.length?`Windows reports ${told.map(v=>v+' inches').join(' or ')}. Some TVs report a wrong size, so check it.`:'The PC does not know the size of this TV.'
 for(;;){const input=el('input',{value,ariaLabel:'Size in inches or model number'})
  const pick=await screen('1. How large is the TV?',[text,'Type its size in inches (corner to corner), or a Samsung model number such as QN65… or UE50….',why],[['This is right','use'],['Measure with a bank card','card'],['Measure from two spots','two']],input);check();why=''
  if(pick==='use'){const v=T.readSize(input.value);if(v)return v;value=input.value;why='That is not a size between 15 and 120 inches, or a model number that is known.';continue}
  const r=pick==='card'?await byCard():await byTwo();check()
  if(r){const near=T.nearest(r.inch);value=Math.abs(near-r.inch)<=Math.max(r.range,.8)?near:Math.round(r.inch*10)/10;text=`${r.from} gave ${r.inch.toFixed(1)} inches, give or take ${r.range.toFixed(1)}. ${value===near?`The nearest usual size is ${near}.`:'That is not a usual size, so check it.'} Correct it if you know better.`}}}
async function seat(inch){
 let value=need.saved?.metres||'',text=['This sets how large the words on the TV are. Measure it with the camera from where you sit, or type it in metres.']
 for(;;){const input=el('input',{value,inputMode:'decimal',ariaLabel:'Distance in metres'})
  const pick=await screen('2. How far away do you sit?',text,[['Use this distance','use'],['Measure with the camera','look'],['Skip','skip']],input);check()
  if(pick==='skip')return 0
  if(pick==='use'){const v=parseFloat(input.value.replace(',','.'));if(v>=.5&&v<=12)return v;text=['Type a distance between 0.5 and 12 metres, or measure it.'];value=input.value;continue}
  const pic=await photo('From where you sit','Hold the phone where your head is. All four markers must be in the picture. Do not zoom.');if(!pic)continue
  try{const m=await markers(pic);check();if(!m)continue
   const v=seen(pic,m),r=T.distance(v,inch,views);views.push(v)
   if(!r){text=['The markers could not be measured. Try again.'];continue}
   value=r.metres.toFixed(1);text=[`About ${metres(r.metres)}, somewhere between ${metres(r.low)} and ${metres(r.high)}. You see the TV from ${Math.round(r.angle)} degrees beside straight on.`,
    r.sure?'':'That is not exact, because a picture from straight in front does not show how wide this camera sees. Correct it, or take one more picture from well to the side and then this one again.']
  }finally{wipe(pic)}}}
async function aiming(inch,metres){
 const scale=metres?T.textScale(metres,inch):need.saved?.scale||1;let why=''
 for(;;){
  await screen('Put the phone on its stand',[why,'Next to the TV, screen towards you, so that it sees you and the space in front of you. It must not move after this.','Then sit down. A target appears in each corner of the TV: point at it with your open hand, and pinch your thumb and first finger together.'],[['Start aiming',1]]);check()
  let v;try{v=await need.front()}catch{check();why='The front camera could not start.';continue}
  check();const w=v.videoWidth,h=v.videoHeight,hand=[];why='The PC is not answering.';let map=null
  const target=async(words,o)=>{if(!await tell({...o,inch,scale}))return null
   const quit=screen(words,'Point at the target on the TV with an open hand, then pinch. Keep your hand where the phone can see it, and your body still.',[['Start again','no']]);const p=await Promise.race([need.pinch(),quit]);need.drop();check();return p==='no'?null:p}
  for(let i=0;i<4;i++){const p=await target(`Corner ${i+1} of 4: ${NAMES[i]}`,{show:'corner',corner:i});if(!p){if(live)why='Let us start again.';break}hand.push(p)}
  if(hand.length<4)continue
  const a=T.aim(hand,w/h);if(a.why){why=a.why;continue}
  map=a.map;let p=await target('Once more: top left',{show:'corner',corner:0});if(!p){why='Let us start again.';continue}
  let off=T.missed(map,p,T.AIMS[0]);if(off>T.LIMIT.repeat){why=`The second time was ${Math.round(off*100)}% of the TV’s width away from the first. Sit still, hold your hand open for a moment, and try again.`;continue}
  p=await target('Last one: the middle',{show:'check'});if(!p){why='Let us start again.';continue}
  off=T.missed(map,p,[.5,.5]);if(off>T.LIMIT.repeat+.02){why=`The middle was ${Math.round(off*100)}% of the TV’s width off, so this would not point well. Try again.`;continue}
  return{inch,metres,scale,hand,w,h}}}
;(async()=>{try{
 if(need.only==='aim'&&need.saved)return over(await aiming(need.saved.inch,need.saved.metres))
 const inch=await size(),away=await seat(inch);over(await aiming(inch,away))
}catch(e){if(e.message!=='over'){console.warn(e);over()}}})()}
if(typeof module==='object')module.exports=tvSetup
