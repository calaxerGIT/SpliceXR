// From senders run node tools/check_spheres.cjs. Exercise the page's own sphere geometry.
const assert=require('node:assert/strict')
const html=require('node:fs').readFileSync('room/index.html','utf8')
const from=html.indexOf('const ray='),code=html.slice(from,html.indexOf('const plain=',from))
const {outward,inward,ballSpots,ray}=Function(`const rad=Math.PI/180;${code};return{outward,inward,ballSpots,ray}`)()
const near=(a,b,e=1e-6)=>assert(Math.abs(a-b)<e,`${a} is not ${b}`)
const angle=(a,b)=>{const u=ray(a[0],a[1]),v=ray(b[0],b[1]);return Math.acos(Math.min(1,u[0]*v[0]+u[1]*v[1]+u[2]*v[2]))*180/Math.PI}
for(const c of[[0,0],[40,20],[-60,-25]])for(const v of[[0,0],[30,8],[-20,-12]]){
 const back=inward(c,outward(c,v));near(back[0],v[0]);near(back[1],v[1])}
near(outward([33,-14],[0,0])[0],33);near(outward([33,-14],[0,0])[1],-14)
const ball={screens:[{y:-17,p:9,k:1},{y:17,p:9,k:.8},{y:0,p:-10,k:1.4}]}
const gaps=at=>[[0,1],[0,2],[1,2]].map(([a,b])=>angle(at[a],at[b]))
const want=gaps(ball.screens.map(s=>[s.y,s.p]))
for(const c of[[0,0],[45,12],[-50,-15],[90,50],[-90,-50]]){ // the last two are past the edges
 const at=ballSpots(ball,c)
 gaps(at).forEach((g,i)=>near(g,want[i]))
 assert.deepEqual(at.map(v=>v[2]),[1,.8,1.4])
 for(const[y,p]of at)assert(Math.abs(y)<=75.1&&Math.abs(p)<=32.1,`out of reach: ${y}, ${p}`)}
console.log('spheres keep their arrangement')
