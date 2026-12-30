// 2030 warfare: a training range on bright floating islands, seen through a tactical display. Looks, words and sounds only, all original.
import * as T from '../../three.module.min.js'
import {bumps,detail,meld,paint} from '../../shapes.js'

const TEAM=[{main:0x2f7fe0,light:0x7fd0ff,css:'#6cc4ff'},{main:0xd9482b,light:0xffa06a,css:'#ff8a5c'}]
const ARMOUR=0x4a5560, DARK=0x1d252d, STEEL=0x8b98a3, AMBER=0xffb52e
const box=(...a)=>new T.BoxGeometry(...a), tube=(...a)=>new T.CylinderGeometry(...a), ball=(r,...a)=>new T.SphereGeometry(r,...a)
// Roughness, metalness and glow by colour. Everything else is matt cloth and plastic.
const FINISH={[STEEL]:[.32,1,0],[AMBER]:[.5,0,.35],[TEAM[0].light]:[.5,0,.4],[TEAM[1].light]:[.5,0,.4],[ARMOUR]:[.55,0,0],[DARK]:[.7,0,0]}

const words={
  teams:['Blue Force','Red Force'],
  weapons:{rocket:'Strike Rocket',grenade:'Bounce Grenade',digger:'Breach Drone'},
  wind:'Wind',
  ready:'Pull the operator to aim',
  waiting:'Opponent is planning',
  flight:'Tracking shot',
  settle:'Assessing',
  locked:'Power locked',
  wins:name=>name+' wins the exercise',
  draw:'Exercise drawn',
  pass:name=>'Pass the phone to '+name,
  causes:{blast:'Hit',fall:'Hard landing',lost:'Signal lost'}
}

const icon=body=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">${body}</svg>`
const icons={
  rocket:icon('<path d="M20 4c-5 0-9 3-12 8l4 4c5-3 8-7 8-12zM8 12l-4 1 3-5h4M12 16l-1 4 5-3v-4M5 19l3-3"/>'),
  grenade:icon('<circle cx="12" cy="13" r="7"/><path d="M5 13h14M12 6v14M9 3h6"/>'),
  digger:icon('<path d="M3 12l8-5v10zM11 8h9v8h-9M6 10.500v3M8.500 9v6M13 19h7"/>')
}

const css=`
#sky{background:#0c1a26;--cyan:#8fe6ff;--panel:#0b1a26d9;--edge:#8fe6ff66}
#sky :is(header,footer,output,strong){background:none;border-radius:0;font-family:ui-monospace,Menlo,monospace}
#sky button{border-radius:4px;background:var(--panel);border:1px solid var(--edge);color:#e8f8ff;font:600 12px ui-monospace,Menlo,monospace;letter-spacing:.02em}
#sky button[aria-pressed=true]{background:#ffb52e;border-color:#ffe0a0;color:#101820}
#sky footer button{height:52px;min-width:88px;display:grid;justify-items:center;align-content:center;gap:1px;padding:0 6px;font-size:10px}
#sky footer svg{width:24px;height:24px;display:block}
#sky :is(output,strong,aside:not(:empty)){background:var(--panel);border:1px solid var(--edge);border-radius:4px;color:#e8f8ff}
#sky aside:not(:empty){font-family:ui-monospace,Menlo,monospace}
#sky strong{bottom:calc(max(6px,env(safe-area-inset-bottom)) + 66px)}
#sky output{gap:8px}
#sky output span:nth-child(2){color:inherit;font-size:inherit;line-height:inherit}
#sky .dial{display:inline-grid;place-items:center;width:24px;height:24px;border:1px solid var(--cyan);border-radius:50%;color:#ffb52e;font-size:16px;line-height:1}
#sky .clock{position:absolute;pointer-events:none;top:max(8px,env(safe-area-inset-top));left:50%;transform:translateX(-50%);width:52px;height:52px;border-radius:50%;display:grid;place-items:center;font:700 19px ui-monospace,Menlo,monospace;
 background:radial-gradient(#0b1a26 60%,transparent 62%),conic-gradient(var(--now,#8fe6ff) var(--left,100%),#8fe6ff30 0)}
#sky .clock.late{--now:#ff7a50;color:#ffb39a}
#sky .mark{position:absolute;left:0;top:0;width:54px;margin:-30px 0 0 -27px;pointer-events:none;color:var(--team);font:700 11px ui-monospace,Menlo,monospace;text-align:center;text-shadow:0 0 3px #000,0 0 3px #000}
#sky .mark u{display:block;height:7px;margin-top:2px;padding:1px;border:1px solid var(--team);border-width:1px 2px;background:#0b1a26b0;text-decoration:none}
#sky .mark u::before{content:"";display:block;height:100%;width:var(--health);background:var(--team)}
#sky .mark.now{color:#fff}
#sky .mark em{position:absolute;left:0;right:0;bottom:100%;color:#ffd27a;font-size:15px;font-style:normal}
#sky .scan{position:absolute;inset:0;pointer-events:none;overflow:hidden}
#sky .scan b{position:absolute;top:27%;left:50%;transform:translateX(-50%);padding:8px 22px;white-space:nowrap;border:solid var(--team);border-width:1px 0;background:#0b1a26e6;color:var(--team);font:700 19px ui-monospace,Menlo,monospace;letter-spacing:.12em;text-transform:uppercase;animation:show 1.5s both}
#sky .scan::before{content:"";position:absolute;inset:0 auto 0 0;width:26%;background:linear-gradient(90deg,transparent,var(--team));opacity:.3;animation:sweep .8s ease-in both}
@keyframes sweep{from{transform:translateX(-100%)}to{transform:translateX(500%)}}
@keyframes show{0%{opacity:0}12%,75%{opacity:1}100%{opacity:0}}
@media(prefers-reduced-motion:reduce){#sky .scan::before{display:none}}
@media(max-width:719px){#sky .clock{top:calc(max(6px,env(safe-area-inset-top)) + 102px)}}
@media(max-width:410px){#sky footer button{min-width:80px;font-size:9px;padding:0 4px}#sky output{gap:5px}}
`

const SKY={high:0x2378d8,middle:0x6fbcf2,low:0xd9f1fb,under:0x8fc4e6}
// How the light is shared out. The environment map and the hemisphere light are both sky light, so when one is up the
// other is down: Lambert ground (low) cannot use the map, and standard ground (medium, high) takes most of it from there.
const LIGHT={low:{sky:2.6,map:.12},medium:{sky:.35,map:.8},high:{sky:.35,map:.8}}
function backdrop(scene, renderer) {
  renderer.toneMapping=T.ACESFilmicToneMapping
  renderer.toneMappingExposure=1.15
  renderer.shadowMap.enabled=true
  renderer.shadowMap.type=T.PCFShadowMap
  renderer.shadowMap.autoUpdate=false
  scene.fog=new T.Fog(0xb9dff2,40,135)
  const sun=new T.DirectionalLight(0xfff0d0,2.6)
  const middle=new T.Vector3(0,15,0), box=new T.Vector3()
  sun.position.set(-4,11,8).normalize().multiplyScalar(45).add(middle)
  sun.target.position.copy(middle)
  const hemisphere=new T.HemisphereLight(0xcfeaff,0x8a7358,1)
  scene.add(sun,sun.target,hemisphere)
  // The shadow camera is fitted to the islands once and never moves, so shadows do not crawl.
  const cast=sun.shadow.camera
  cast.position.copy(sun.position)
  cast.lookAt(middle)
  cast.updateMatrixWorld()
  const fit={left:0,right:0,top:0,bottom:0,near:99,far:0}
  for (const x of [-28,28]) for (const y of [8,22]) for (const z of [-13,13]) {
    box.set(x,y,z).applyMatrix4(cast.matrixWorldInverse.copy(cast.matrixWorld).invert())
    fit.left=Math.min(fit.left,box.x); fit.right=Math.max(fit.right,box.x)
    fit.bottom=Math.min(fit.bottom,box.y); fit.top=Math.max(fit.top,box.y)
    fit.near=Math.min(fit.near,-box.z-3); fit.far=Math.max(fit.far,-box.z+1)
  }
  Object.assign(cast,fit)
  cast.updateProjectionMatrix()
  sun.shadow.mapSize.set(1024,1024)
  sun.shadow.bias=-.0006
  sun.shadow.normalBias=.05
  const colour=c=>({value:new T.Color(c)})
  const dome=new T.Mesh(ball(125,24,16),new T.ShaderMaterial({side:T.BackSide,depthWrite:false,fog:false,
    uniforms:{high:colour(SKY.high),middle:colour(SKY.middle),low:colour(SKY.low),under:colour(SKY.under),sun:{value:sun.position.clone().sub(middle).normalize()}},
    vertexShader:'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`varying vec3 d;uniform vec3 high,middle,low,under,sun;void main(){vec3 n=normalize(d);
      vec3 c=n.y>0.?mix(mix(low,middle,smoothstep(0.,.28,n.y)),high,smoothstep(.2,.85,n.y)):mix(low,under,smoothstep(0.,-.45,n.y));
      float s=max(0.,dot(n,sun));c+=vec3(1.,.82,.5)*(pow(s,400.)*1.2+pow(s,14.)*.16);gl_FragColor=vec4(c,1.);
      #include <colorspace_fragment>
    }`}))
  dome.renderOrder=-1
  const copy=new T.Scene()                     // the same sky once more, small and blurred, for reflections and soft light
  copy.add(dome)
  const maker=new T.PMREMGenerator(renderer), map=maker.fromScene(copy,.02,1,200)
  maker.dispose()
  scene.environment=map.texture
  scene.add(dome)
  // Clouds: one puffy shape drawn many times in a single call, unlit, drifting round the islands.
  const puff=meld([[0,0,0,1],[1.1,-.15,.2,.75],[-1.15,-.1,-.1,.8],[.45,.5,-.2,.7],[-.5,.4,.3,.62],[2,-.35,0,.45],[-2,-.3,.1,.5]].map(([x,y,z,r])=>
    [new T.IcosahedronGeometry(r,2),0xffffff,[x,y*.7,z],[0,0,0],[1,.72,.85]]),null).geometry
  const shade=puff.attributes.color, top=new T.Color(0xffffff), base=new T.Color(0xa9cfe8), mixed=new T.Color()
  for (let i=0;i<shade.count;i++) mixed.lerpColors(base,top,T.MathUtils.smoothstep(puff.attributes.position.getY(i),-.6,.45)).toArray(shade.array,i*3)
  const clouds=new T.InstancedMesh(puff,new T.MeshBasicMaterial({vertexColors:true,fog:false,transparent:true,opacity:.93,toneMapped:false}),26)
  const ring=new T.Group(), m=new T.Matrix4(), q=new T.Quaternion(), up=new T.Vector3(0,1,0)
  for (let i=0;i<clouds.count;i++) {
    const a=i*2.39996, below=i%3===0, r=below ? 30+i*2 : 78+(i*37%30), size=below ? 5+i%4 : 4+(i*13%6)
    m.compose(new T.Vector3(Math.cos(a)*r,below ? -14-(i*7%9) : 4+(i*17%34),Math.sin(a)*r),q.setFromAxisAngle(up,-a+Math.PI/2),new T.Vector3(size*1.3,size,size))
    clouds.setMatrixAt(i,m)
  }
  clouds.frustumCulled=false
  ring.add(clouds)
  scene.add(ring)
  return {
    move(camera,dt) {
      dome.position.copy(camera.position)
      ring.rotation.y+=dt*.004
    },
    level(name) {
      sun.castShadow=name!=='low'
      hemisphere.intensity=LIGHT[name].sky
      scene.traverse(o=>{if (o.material?.isMeshStandardMaterial) o.material.envMapIntensity=LIGHT[name].map})
      renderer.shadowMap.needsUpdate=true
    },
    dispose() {
      map.dispose()
      sun.dispose()
      hemisphere.dispose()
      clouds.dispose()
    }
  }
}

// Grass, soil, clay, a cast concrete slab with steel ends, then rock. Craters cut into whichever layer they reach.
// Low: Lambert, no textures. Medium: standard material with a triplanar detail texture. High: normal maps as well.
function ground() {
  const made={}, textures={}
  function build(level) {
    const pbr=level!=='low', material=pbr ? new T.MeshStandardMaterial({metalness:0,envMapIntensity:LIGHT[level].map}) : new T.MeshLambertMaterial()
    if (pbr) textures.detail??=detail()
    if (level==='high') textures.bumps??=bumps()
    material.customProgramCacheKey=()=>'ground '+level
    material.onBeforeCompile=s=>{
      if (pbr) s.uniforms.detail={value:textures.detail}
      if (level==='high') s.uniforms.bumps={value:textures.bumps}
      s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute float depth,ao,burn;varying vec3 baked;varying vec3 at;varying vec3 up;')
        .replace('#include <begin_vertex>','#include <begin_vertex>\nbaked=vec3(depth,ao,burn);at=position;up=normal;')
      s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
        ${pbr ? '#define PBR\nuniform sampler2DArray detail;' : ''}
        ${level==='high' ? '#define BUMPS\nuniform sampler2DArray bumps;' : ''}
        varying vec3 baked;varying vec3 at;varying vec3 up;float open,worn,layer;vec3 side;
        float dots(vec3 p){return fract(sin(dot(floor(p),vec3(12.99,78.23,37.72)))*43758.55);}
        float wave(vec3 p){return sin(p.x*1.3+sin(p.z*.9)*1.4)*.5+sin(p.z*1.7+p.x*.6)*.5;}
        vec4 three(sampler2DArray t,float n,float s){return texture(t,vec3(at.zy*s,n))*side.x+texture(t,vec3(at.xz*s,n))*side.y+texture(t,vec3(at.xy*s,n))*side.z;}`)
        .replace('#include <color_fragment>',`
        float w=wave(at),d=baked.x+w*.12;
        vec3 turf=mix(vec3(.12,.36,.06),vec3(.34,.55,.09),smoothstep(-.5,.9,wave(at*.55+3.)));
        vec3 soil=vec3(.34,.17,.075),clay=vec3(.60,.33,.14),sand=vec3(.74,.55,.29),slab=vec3(.52,.56,.60),rock=vec3(.36,.35,.43);
        vec3 c=mix(soil,clay,step(.95,d));
        c=mix(c,sand,step(1.65,d));
        c=mix(c,slab,step(2.05,d));
        c=mix(c,rock,step(2.95,d));
        c=mix(c,vec3(.47,.45,.53),step(5.,d)*step(d,5.35));
        float grass=smoothstep(.42,.28,d)*smoothstep(.15,.5,up.y);
        c=mix(c,turf,grass);
        if(d>2.05&&d<2.95){float along=abs(up.x)>abs(up.z)?at.z:at.x;
          c*=1.-.45*step(abs(fract(along/3.)-.5),.012);
          vec2 r=vec2(fract(along/.75)-.5,(d-2.5)/.75);if(length(r)<.075)c=vec3(.26,.11,.05);}
        layer=grass>.5?0.:d<2.05?1.:2.;open=baked.y;
        side=pow(abs(up),vec3(4.));side/=side.x+side.y+side.z;
        float burnt=baked.z;
        #ifdef PBR
          vec4 fine=three(detail,layer,layer<.5?.42:.3);
          open*=mix(1.,fine.r,.6);worn=fine.g;c*=.62+.72*fine.a;burnt=clamp(burnt*1.25-(1.-burnt)*fine.a*.9,0.,1.);
        #else
          c*=.93+.14*dots(at*7.);
        #endif
        c=mix(c,vec3(.045,.036,.032),burnt*.9);worn=mix(worn,1.,burnt);
        diffuseColor.rgb=c*mix(.82,1.,baked.y);`)
        .replace('#include <roughnessmap_fragment>','float roughnessFactor=worn;')
        .replace('#include <normal_fragment_maps>',level!=='high' ? '' : `
        {float s=layer<.5?.42:.3;vec2 a=texture(bumps,vec3(at.zy*s,layer)).xy*2.-1.,b=texture(bumps,vec3(at.xz*s,layer)).xy*2.-1.,e=texture(bumps,vec3(at.xy*s,layer)).xy*2.-1.;
        vec3 n=normalize(up)+vec3(0.,a.y,a.x)*side.x+vec3(b.x,0.,b.y)*side.y+vec3(e,0.)*side.z;
        normal=normalize((viewMatrix*vec4(n,0.)).xyz);}`)
        .replace('#include <aomap_fragment>',`reflectedLight.indirectDiffuse*=open*open;
        #ifdef PBR
          reflectedLight.indirectSpecular*=open*open;
        #endif`)
    }
    return material
  }
  return {
    level:name=>made[name]??=build(name),
    dispose() {
      Object.values(made).forEach(m=>m.dispose())
      Object.values(textures).forEach(t=>t.dispose())
    }
  }
}

// A range operator: broad hood with one lamp set to the side, padded coat, field radio, shoulder launcher.
function operator(team) {
  const {main,light}=TEAM[team], root=new T.Group(), cloth=paint(light,.75)
  const body=meld([
    [box(.50,.50,.34),ARMOUR,[0,.90,0]],
    [box(.56,.17,.40),main,[0,1.09,0]],
    [box(.30,.22,.05),main,[.05,.86,.185]],
    [box(.13,.07,.03),light,[-.13,1.0,.20]],
    [box(.46,.12,.36),DARK,[0,.64,0]],
    [box(.11,.13,.10),STEEL,[.17,.64,.19]],[box(.11,.13,.10),STEEL,[-.02,.64,.19]],
    [box(.36,.40,.18),DARK,[0,.93,-.25]],
    [box(.28,.07,.02),light,[0,1.0,-.35]],[box(.28,.07,.02),light,[0,.86,-.35]],
    [tube(.012,.012,.46,5),STEEL,[.15,1.34,-.28]],[ball(.03,6,5),AMBER,[.15,1.575,-.28]],
    [tube(.15,.25,.23,8),main,[0,1.35,.0]],
    [tube(.27,.27,.04,8),DARK,[0,1.24,.01]],
    [box(.27,.10,.10),DARK,[0,1.31,.16]],
    [tube(.05,.05,.06,10),light,[.07,1.32,.22],[Math.PI/2,0,0]],
    [box(.14,.38,.17),ARMOUR,[.33,.90,.05],[-.25,0,.08]],[box(.15,.12,.18),main,[.33,1.02,.02],[0,0,.08]],
    [box(.13,.13,.15),DARK,[.33,.70,.13]],
  ],cloth,FINISH)
  const legs=[-1,1].map(side=>{
    const leg=meld([[box(.18,.44,.21),ARMOUR,[0,-.22,0]],[box(.19,.13,.07),main,[0,-.27,.12]],[box(.21,.14,.31),DARK,[0,-.53,.04]]],cloth,FINISH)
    leg.position.set(side*.135,.60,0)
    root.add(leg)
    return leg
  })
  const launcher=meld([
    [tube(.085,.085,.74,10),STEEL,[0,0,.06],[Math.PI/2,0,0]],[tube(.11,.11,.10,10),DARK,[0,0,.42],[Math.PI/2,0,0]],
    [tube(.105,.09,.12,10),main,[0,0,-.27],[Math.PI/2,0,0]],[box(.05,.09,.14),DARK,[0,.12,.05]],[box(.03,.04,.02),light,[0,.12,.13]],
    [box(.13,.32,.15),ARMOUR,[-.01,-.17,.02],[-.5,0,0]]
  ],cloth,FINISH)
  launcher.position.set(-.31,1.17,.02)
  root.add(body,launcher)
  root.traverse(o=>{o.castShadow=o.receiveShadow=!!o.isMesh})
  return {root,pose(stride,pitch) {
    legs[0].rotation.x=Math.sin(stride)*.65
    legs[1].rotation.x=-Math.sin(stride)*.65
    body.position.y=Math.abs(Math.sin(stride))*.03
    launcher.rotation.x=-pitch
  }}
}

const HOT={...FINISH,[AMBER]:[.4,0,2.2],[0x6ff0ff]:[.4,0,1.8]}     // the parts of a shot that glow by themselves
function shots() {
  const hull=paint()
  const ring=y=>new T.TorusGeometry(.19,.025,5,18)
  return {
    rocket:meld([
      [tube(.11,.11,.52,10),0x77806a,[0,0,0],[Math.PI/2,0,0]],[new T.ConeGeometry(.11,.24,10),STEEL,[0,0,.38],[Math.PI/2,0,0]],
      [tube(.118,.118,.07,10),AMBER,[0,0,.12],[Math.PI/2,0,0]],
      [box(.44,.02,.17),DARK,[0,0,-.22]],[box(.02,.44,.17),DARK,[0,0,-.22]],[tube(.07,.10,.10,8),DARK,[0,0,-.31],[Math.PI/2,0,0]]
    ],hull,HOT),
    grenade:meld([[new T.IcosahedronGeometry(.185,1),0x313b44,[0,0,0]],[ring(),0x6ff0ff,[0,0,0]],[ring(),0x6ff0ff,[0,0,0],[0,Math.PI/2,0]],[tube(.06,.06,.07,8),AMBER,[0,.19,0]]],hull,HOT),
    digger:meld([
      [box(.27,.20,.34),0xe0a21c,[0,.03,-.08]],[box(.28,.05,.10),DARK,[0,.08,-.02]],[box(.09,.13,.44),DARK,[.17,-.06,-.06]],[box(.09,.13,.44),DARK,[-.17,-.06,-.06]],
      [new T.ConeGeometry(.17,.34,8),STEEL,[0,.02,.27],[Math.PI/2,0,0]],[tube(.175,.175,.05,8),DARK,[0,.02,.12],[Math.PI/2,0,0]]
    ],hull,HOT)
  }
}

const DUST=[0x6b4a2e,0x8a6840,0x4b3424], FIRE=[0xfff2b0,0xffc040,0xff7a20], CYAN=[0x9df2ff,0x4fd0f0]
const SMOKE=[0xdfe7ea,0xb9c4c9,0x98a4aa], SOOT=[0x5a5654,0x7d776f,0x3f3c3b]
const effects={
  fired:{bursts:[{kind:'spark',count:1,colours:[0xffd070],speed:0,size:2.6,life:.16,flash:true},{kind:'spark',count:16,colours:FIRE,speed:5,size:.22,life:.3,drag:3},{count:10,colours:SMOKE,speed:1.2,up:.6,size:.6,life:.9,drag:2,grow:1.6}]},
  rocket:{glow:{colour:0xff9a30,size:1.7},bursts:[{kind:'spark',count:1,colours:FIRE,speed:.4,size:.34,life:.3},{count:1,colours:SMOKE,speed:.3,size:.4,life:.9,drag:1,grow:2}]},
  grenade:{glow:{colour:0x49d8ff,size:1.3},bursts:[{kind:'spark',count:1,colours:CYAN,speed:.1,size:.26,life:.4}]},
  digger:{glow:{colour:0xffc040,size:1.1},bursts:[{kind:'chip',count:1,colours:DUST,speed:1,size:.12,life:.4,fall:5}]},
  dig:{bursts:[{kind:'chip',count:12,colours:DUST,speed:5,up:3,size:.26,life:.8,fall:11,drag:.8},{count:6,colours:[0xb08a5c,0x8a6840],speed:1.6,up:.8,size:.8,life:.9,drag:1.5,grow:1.2}]},
  exploded:{bursts:[{kind:'spark',count:1,colours:[0xffe2a0],speed:0,size:11,life:.2,flash:true},{kind:'spark',count:14,colours:FIRE,speed:5,size:2,life:.38,drag:4,grow:.8},{kind:'spark',count:34,colours:FIRE,speed:15,up:3,size:.3,life:.7,fall:12,drag:1.2},
    {kind:'chip',count:42,colours:[...DUST,0x5f9a2e,0x8d8a98],speed:9,up:6,size:.34,life:1.5,fall:14,drag:.4},{count:22,colours:SOOT,speed:3,up:1.8,size:1.7,life:1.7,drag:1.4,grow:1.4}],ring:{colour:0xfff0c0,from:.4,life:.45}},
  damaged:{bursts:[{kind:'spark',count:12,colours:[0xffe08a,0xffffff],speed:4,up:1,size:.24,life:.4,fall:6}]},
  died:{bursts:[{kind:'spark',count:40,colours:CYAN,speed:2,up:3,size:.3,life:1.1,drag:1}],ring:{colour:0x9df2ff,from:.2,to:1.6,life:.8}},
  turnStarted:{ring:{colour:0xffffff,from:.3,to:2.2,life:.7}}
}
const sounds={
  fired:[{noise:1,from:2600,to:250,time:.35,gain:.7},{tone:'triangle',from:190,to:55,time:.28,gain:.7}],
  exploded:[{noise:1,from:1800,to:45,time:1.1,gain:1},{from:105,to:28,time:.75,gain:1}],
  dig:[{noise:1,from:700,to:160,time:.22,gain:.5},{tone:'sawtooth',from:95,to:62,time:.2,gain:.22}],
  damaged:[{tone:'square',from:520,to:330,time:.12,gain:.12}],
  died:[{tone:'triangle',from:760,to:90,time:.7,gain:.35}],
  turnStarted:[{from:660,to:660,time:.09,gain:.2},{from:990,to:990,time:.14,gain:.2,wait:.1}],
  gameOver:[{from:440,to:440,time:.2,gain:.25},{from:660,to:660,time:.2,gain:.25,wait:.18},{from:880,to:880,time:.5,gain:.25,wait:.36}]
}

export default {words,icons,css,teams:TEAM,backdrop,ground,operator,shots,effects,sounds,aim:{line:0xff5a1f,active:0xffb52e}}
