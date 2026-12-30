// What the operator can find out: how far something is, whether ground is in the way, and what a small drone sees. It reads the game
// and changes nothing in it, so nobody hits harder for looking.
import * as T from './three.module.min.js'
import {bearing,sees} from '../rules/ballistics.js'

const FLIGHT=10, EVERY=2.5                      // seconds in the air, and over each opponent
/** Where a ray first meets the ground, or null. */
export function meet(solid,from,way,far=130) {
  for (let s=.5;s<far;s+=.3) {
    if (!solid(from.x+way.x*s,from.y+way.y*s,from.z+way.z*s)) continue
    let a=s-.3, b=s
    for (let n=0;n<5;n++) { const m=(a+b)/2; if (solid(from.x+way.x*m,from.y+way.y*m,from.z+way.z*m)) b=m; else a=m }
    return new T.Vector3(from.x+way.x*b,from.y+way.y*b,from.z+way.z*b)
  }
  return null
}

export function recon() {
  const ray=new T.Raycaster(), spot=new T.Vector2(), eyes=new T.Vector3()
  let left=0, used='', asked=-1e9, report=[]
  const stand=u=>eyes.set(u.x,u.y+1.3,u.z)
  /** Range, bearing and line of sight from a unit to a place. */
  const measure=(state,u,at)=>{
    const from=stand(u), dx=at.x-from.x, dy=at.y-from.y, dz=at.z-from.z
    return {metres:Math.hypot(dx,dy,dz),bearing:bearing(from,at),rise:at.y-u.y,masked:!sees(state.terrain,from,at)}
  }
  return {
    get flying(){return left>0},
    /** One flight a turn. key: the turn. */
    can:key=>used!==key,
    launch(key) { if (used===key) return false; used=key; left=FLIGHT; return true },
    land() { left=0 },
    reset() { used=null; left=0; report=[] },
    under(camera,x,y,width,height,solid) {     // the place in the world at a pixel
      ray.setFromCamera(spot.set(x/width*2-1,1-y/height*2),camera)
      return meet(solid,ray.ray.origin,ray.ray.direction)
    },
    measure,
    /** Every opponent of the active unit with range and line of sight, worked out four times a second. */
    foes(state,u,now) {
      if (now-asked>250 || report.whose!==u.id) {
        asked=now
        report=state.units.filter(f=>f.alive && f.team!==u.team).map(f=>({id:f.id,...measure(state,u,{x:f.x,y:f.y+1,z:f.z})}))
        report.whose=u.id
      }
      return report
    },
    /** Moves the drone on. Returns what its camera looks at and from where, or null. */
    tick(dt,targets,solid,eye,calm=false) {
      if (left<=0) return null
      left-=dt
      const t=FLIGHT-left, u=targets[Math.floor(t/EVERY)%Math.max(1,targets.length)]
      if (!u || left<=0) { left=0; return null }
      const angle=calm ? 0 : t*.5
      let up=8
      while (up>2.5 && solid(u.x+Math.cos(angle)*up*.6,u.y+up,u.z+Math.sin(angle)*up*.6)) up-=.5      // under a roof it comes down low
      eye.position.set(u.x+Math.cos(angle)*up*.6,u.y+up,u.z+Math.sin(angle)*up*.6)
      eye.lookAt(u.x,u.y+.8,u.z)
      return u
    }
  }
}
