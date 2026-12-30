import * as T from './three.module.min.js'

// The tactical camera. It circles one point: the active operator, or the shot while it follows one, moved by however far the player has panned.
// Zoom goes towards the pointer. With the lock on nothing moves the view but the player: no following, no turning, no shake.
const NEAR=4, FAR=46, USUAL=10
export function tactical(camera, {calm}) {
  const focus=new T.Vector3(), offset=new T.Vector3(), target=new T.Vector3(), pan=new T.Vector3(), kick=new T.Vector3(), side=new T.Vector3(), over=new T.Vector3()
  let yaw=0, desired=0, tilt=.31, zoom=USUAL, wanted=USUAL, boom=1, jolt=0, age=0, stop=0, follow=true, lock=false
  const clampTilt=v=>T.MathUtils.clamp(v,.12,1.5)
  function hold() { if (pan.length()>48) pan.setLength(48) }
  const rig={
    get yaw(){return yaw}, get tilt(){return tilt}, get zoom(){return wanted}, get shake(){return jolt}, get follow(){return follow}, get lock(){return lock}, get panned(){return pan.lengthSq()>.25},
    set follow(on){follow=on}, set lock(on){lock=on; if (on) jolt=stop=0},
    turn(dx,dy=0) { desired+=dx; tilt=clampTilt(tilt+dy) },
    face(value,now=false) { if (lock && !now) return; desired=value; if (now) yaw=value },
    still() { desired=yaw },
    reset() { tilt=.31; wanted=zoom=USUAL; pan.set(0,0,0); jolt=stop=0; boom=1 },
    above(on) { tilt=on ? .95 : .31; wanted=on ? 24 : USUAL; pan.set(0,0,0) },      // from high up, to place operators
    centre() { pan.set(0,0,0) },               // back to the operator
    /** Slides the view by pixels, as if the ground were stuck to the pointer. */
    slide(dx,dy,height) {
      const k=2*zoom*Math.tan(camera.fov*Math.PI/360)/height, s=Math.sin(yaw), c=Math.cos(yaw), up=dy*k/Math.max(.45,Math.sin(tilt))
      pan.x-=dx*k*c+up*s
      pan.z-=-dx*k*s+up*c
      hold()
    },
    /** by: below 1 comes nearer. at: the place in the world under the pointer, which stays there. */
    zoomBy(by,at) {
      const was=wanted
      wanted=T.MathUtils.clamp(wanted*by,NEAR,FAR)
      if (!at || wanted>=was) { if (wanted>was) pan.multiplyScalar(.94); return }        // backing off finds the operator again
      pan.addScaledVector(over.copy(at).sub(focus),1-wanted/was)
      hold()
    },
    /** An explosion: pushes the camera away from it, less from afar. power: metres. */
    hit(at,power) {
      if (calm() || lock) return
      side.copy(camera.position).sub(at)
      const far=side.length()
      kick.copy(side).normalize().multiplyScalar(power/(1+far*.05))
      jolt=Math.max(jolt,.45)
      age=0
      if (power>.4 && far<60) stop=.05+Math.min(.05,power*.04)      // the world holds its breath for a few frames
    },
    /** Seconds of play that pass in this frame: none during a hit stop. */
    pass(dt) {
      if (stop<=0) return dt
      stop-=dt
      return 0
    },
    /** Once a frame. subject: what to look at. shot: what may be followed. solid(x,y,z): ground. */
    move(dt,{subject,shot,first,solid}) {
      const blend=first || calm() ? 1 : 1-Math.exp(-6*dt), chase=shot && follow && !lock && !calm()
      yaw+=Math.atan2(Math.sin(desired-yaw),Math.cos(desired-yaw))*blend
      zoom+=(wanted-zoom)*blend
      target.copy(subject).y+=.8
      let ahead=3                              // look past the operator, but never into the ground beside them
      while (ahead>0 && solid(target.x-Math.sin(yaw)*ahead,target.y,target.z-Math.cos(yaw)*ahead)) ahead-=.5
      target.x-=Math.sin(yaw)*Math.max(0,ahead-.5)
      target.z-=Math.cos(yaw)*Math.max(0,ahead-.5)
      if (chase) target.copy(shot)
      else target.add(pan)
      focus.lerp(target,blend)
      offset.setFromSphericalCoords(zoom,Math.PI/2-tilt,yaw)
      // Come closer when a roof or a wall is between the camera and what it follows. Panned or far out, the player looks from above anyway.
      let free=1
      if (zoom<18 && pan.lengthSq()<9) for (let s=.12;s<=1;s+=.04) if (solid(focus.x+offset.x*s,focus.y+offset.y*s,focus.z+offset.z*s)) { free=Math.max(.2,s-.17); break }
      boom=free<boom ? free : boom+(free-boom)*blend
      camera.position.copy(focus).addScaledVector(offset,boom)
      camera.lookAt(focus)
      rig.rattle(dt)
    },
    rattle(dt) {
      if (jolt<=0) return
      jolt=Math.max(0,jolt-dt)
      age+=dt
      const swing=Math.cos(age*46)*Math.exp(-age*7)          // away from the blast, back, and out
      camera.position.addScaledVector(kick,swing)
      side.set(-kick.z,0,kick.x)
      camera.position.addScaledVector(side,Math.sin(age*61)*Math.exp(-age*9)*.35)
    }
  }
  return rig
}

/** First person: moves the camera from where the rig put it to the eyes of whoever aims, and back. */
export function scope(camera) {
  const home=camera.fov, wide=62, at=new T.Vector3(), turn=new T.Quaternion(), look=new T.Euler(0,0,0,'YXZ')
  let on=0, was=false
  return {
    get on(){return on},                       // 0 outside, 1 looking through
    /** aim: {at, yaw, pitch, big} or null. Looks a third of the way up the barrel, so that ground and arc are both in view. */
    move(dt,aim,calm) {
      if (aim) {
        const s=Math.sin(aim.yaw), c=Math.cos(aim.yaw), ahead=aim.big ? -1.3 : -.2, left=aim.big ? 0 : .07      // the launcher lies on the right shoulder
        at.set(aim.at.x+s*ahead+c*left,aim.at.y+(aim.big ? 1.9 : 1.55),aim.at.z+c*ahead-s*left)
        turn.setFromEuler(look.set(aim.pitch*.3-.06,aim.yaw+Math.PI,0))
      }
      on=calm ? +!!aim : Math.max(0,Math.min(1,on+(aim ? dt : -dt)*4.5))
      const k=on*on*(3-2*on)
      if (!on && !was) return
      camera.position.lerp(at,k)
      camera.quaternion.slerp(turn,k)
      camera.fov=home+(wide-home)*k
      camera.updateProjectionMatrix()
      camera.updateMatrixWorld()
      was=on>0
    }
  }
}
