// 2030 warfare: a training range on bright floating islands, seen through a tactical display. Looks, words and sounds only, all original.
import * as T from '../../three.module.min.js'
import {detail,loft,meld,paint,soft} from '../../shapes.js'

const TEAM=[{main:0x2c5590,light:0x5cc4e0,css:'#7fc0ea'},{main:0xa8401f,light:0xf0a040,css:'#f08a60'}]
const ARMOUR=0x4a5560, DARK=0x1d252d, STEEL=0x8b98a3, AMBER=0xffb52e
const box=(...a)=>new T.BoxGeometry(...a), tube=(...a)=>new T.CylinderGeometry(...a), ball=(r,...a)=>new T.SphereGeometry(r,...a)
// Roughness, metalness and glow by colour. Everything else is matt cloth and plastic.
const PLATE=0x62656a, BLACK=0x24272b, VEST=0x5d5746, STRAP=0x3b392f, CAMO=0x4a4d3a, WOOL=0x202226, GLOVE=0x1a1c1f, LEAF=0x474d36, LEAF2=0x5d5a42, BARK=0x3a332d
const CONCRETE=0x7f8385, WORN=0x606467, HAZARD=0xb8862a, LAMP=0xffd9a0
const FINISH={[CONCRETE]:[.88,0,0],[WORN]:[.92,0,0],[HAZARD]:[.6,0,0],[LAMP]:[.4,0,1.8],[STEEL]:[.32,1,0],[AMBER]:[.5,0,.9],[TEAM[0].light]:[.5,0,1.5],[PLATE]:[.4,1,0],
  [ARMOUR]:[.55,0,0],[DARK]:[.7,0,0],[CAMO]:[.7,0,-1],[VEST]:[.7,0,-2],[STRAP]:[.7,0,-2],[WOOL]:[.7,0,-2],[BLACK]:[.55,0,0],[GLOVE]:[.6,0,0],[LEAF]:[.7,0,0],[LEAF2]:[.7,0,0],[BARK]:[.7,0,0],
  [TEAM[0].main]:[.5,0,0],[TEAM[1].main]:[.5,0,0]}

const words={
  teams:['Blue Force','Red Force'],
  weapons:{rocket:'Strike Rocket',grenade:'Bounce Grenade',mortar:'Field Mortar',flak:'Flak Burst',pulse:'Pulse Charge',digger:'Breach Drone',breaker:'Wall Breaker',thermite:'Thermite Shell',seeker:'Seeker Drone',siege:'Siege Mortar',salvo:'Salvo Rack',rail:'Rail Lance'},
  armory:{title:'Armory',hint:n=>'Pick '+n+'. Win by taking out all operators or finishing the nuke',points:n=>n+' points',earned:n=>'+'+n+' points',start:'Start game',rival:name=>'vs '+name,back:'Back',always:'Always',locked:'Locked',pack:'Equip',packed:'Equipped',
    unlock:'Unlock',upgrade:'Upgrade',top:'Max level',map:'On the map',next:(n,text)=>'Tier '+'I'.repeat(n)+': '+text,level:(n,top)=>'Tier '+n+' of '+top,about:{rocket:'Explodes on contact',grenade:'Bounces, then explodes after 3 s',mortar:'Lobs over walls and cliffs',flak:'Explodes above the ground',pulse:'Throws people far, little damage',digger:'Tunnels 8 m, then explodes',breaker:'Wrecks bases, weak on people',thermite:'Sets people on fire for 2 turns',seeker:'Turns to an enemy within 7 m',siege:'Big gun, largest crater',salvo:'Big gun, five rockets at once',rail:'Big gun, straight through 5 m of rock'},
    tiers:{rocket:['faster, half the wind','bigger, stronger blast'],grenade:['stops rolling away','bigger blast and crater'],mortar:['heavy shell, hardly any wind','two shells'],flak:['wider burst','three shells'],pulse:['throws much farther','wider and it hurts'],
      digger:['tunnels 13 m','stronger blast'],breaker:['a third more base damage','double crater'],thermite:['burns 3 turns','wider fire'],seeker:['sees 11 m','turns faster, hits harder'],siege:['faster, no wind','even bigger blast'],salvo:['seven rockets','stronger rockets'],rail:['through 10 m of rock','a third more damage']}},
  take:'Take',lift:'Pick up',place:'Put down',taken:(team,gun)=>team+' has the '+gun,readyBig:'Pull the big gun to aim',
  wind:'Wind',
  ready:'Pull the operator to aim',
  waiting:'Opponent is planning',
  flight:'Tracking shot',
  settle:'Assessing',
  locked:'Power locked',
  wins:name=>name+' wins the exercise',
  draw:'Exercise drawn',
  pass:name=>'Pass the phone to '+name,
  dig:'Dig in, end turn',steady:'Steady',rushed:'Rushed',
  jet:'Jet pack',map:'Wrist map. Tap where to go',
  jetReady:'Tap where to fly',
  refused:{'no-route':'Out of reach on foot','no-walk-left':'No steps left this turn','no-fuel':'Jet pack is empty','no-jet':'No jet pack yet','not-researched':'Research it first','has-it':'Has it already','one-a-round':'One package a round for each operator','flown':'One flight a turn','not-at-base':'Go back to your base first','base-lost':'Your base is gone','needs-arms':'Finish the weapons lab first','researched':'Already done','no-researcher':'Nobody is working there','too-far':'Too far for one flight','blocked':'Something is in the way','no-footing':'No footing there','too-soon':'Put it down on your next turn','empty':'No rounds left','carried':'Put it down first'},
  baseName:'BASE',nukeWon:name=>name+' finished the nuke',
  lab:{open:'Research',title:'Research',hint:'This operator stays and works while the others fight',busy:id=>id+' is working. Changing the subject is free',recall:'Recall',start:'Start',change:'Switch',left:n=>n+(n===1 ? ' turn' : ' turns')+' left',tag:'LAB',drop:'Drop to',dropped:(id,name)=>'Care package for '+id+': '+name,back:'Back',done:'Done',progress:(n,of)=>'NUKE '+n+'/'+of,
    names:{walls:'Base walls',arms:'Weapons lab',jet:'Jet pack',nuke:'Nuke'},about:{walls:'+150 base health, takes 20% less damage',arms:'+12% damage for whoever gets the package',jet:'2 flights for whoever gets the package',nuke:'Finish it first and you win. Needs the full weapons lab'},
    materials:['Concrete','Steel','Composite'],began:(team,name)=>team+' is researching: '+name,told:(team,name,n,of)=>team+': '+name+' '+n+'/'+of},
  baseLost:team=>team+' base destroyed',
  causes:{blast:'Hit',fall:'Hard landing',lost:'Signal lost',fire:'Burnt'}
}

const icon=body=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">${body}</svg>`
const icons={
  rocket:icon('<path d="M20 4c-5 0-9 3-12 8l4 4c5-3 8-7 8-12zM8 12l-4 1 3-5h4M12 16l-1 4 5-3v-4M5 19l3-3"/>'),
  grenade:icon('<circle cx="12" cy="13" r="7"/><path d="M5 13h14M12 6v14M9 3h6"/>'),
  mortar:icon('<path d="M4 21h16M6 21l5-9M9.500 11l4 2-3 8M4 9c2-6 10-8 14-1M18 8l1-4M18 8l-4-1"/>'),
  flak:icon('<circle cx="12" cy="8" r="2.500"/><path d="M12 1v2M5 8h2M17 8h2M7 3l1.500 1.500M17 3l-1.500 1.500M8 13l-3 7M12 13v8M16 13l3 7"/>'),
  pulse:icon('<circle cx="12" cy="12" r="2.500"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="10" stroke-dasharray="5 4"/>'),
  breaker:icon('<path d="M3 5h9v14H3zM3 12h9M7 5v7M9 12v7M14 12h7M17 8l4 4-4 4"/>'),
  thermite:icon('<path d="M12 2c1 5 6 7 6 13a6 6 0 0 1-12 0c0-3 2-4 3-7 1 2 2 2 2 4 1-3 1-6 1-10z"/>'),
  seeker:icon('<path d="M12 9v6M9 12h6M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/><circle cx="12" cy="12" r="5"/>'),
  siege:icon('<path d="M4 20h16M7 20l3-6M10 15L15 4l4 2-5 11z"/>'),
  salvo:icon('<path d="M5 5h14v10H5zM9.700 5v10M14.300 5v10M5 10h14M12 15v5M7 20h10"/>'),
  rail:icon('<path d="M2 9h20M2 13h20M6 9v4M11 9v4M16 9v4M9 13l-3 7M12 13l3 7"/>'),
  digger:icon('<path d="M3 12l8-5v10zM11 8h9v8h-9M6 10.500v3M8.500 9v6M13 19h7"/>')
}

const css=`
#sky{background:#101316;--cyan:#ff9a3c;--panel:#101316cc;--edge:#ffffff2e}
#sky :is(header,footer,output,strong){background:none;border-radius:0;font-family:-apple-system,'Helvetica Neue',Arial,sans-serif}
#sky button{border-radius:1px;background:var(--panel);border:1px solid var(--edge);color:#eef1f3;font:600 12px -apple-system,'Helvetica Neue',Arial,sans-serif;letter-spacing:.02em}
#sky button[aria-pressed=true]{background:#ff8a1f;border-color:#ffc58a;color:#101316}
#sky footer button{height:47px;min-width:82px;display:grid;justify-items:center;align-content:center;gap:0;padding:0 4px;font-size:9px}
#sky footer button[hidden],#sky .grab[hidden]{display:none}
#sky footer button[data-big]{border-color:#ff8a1f}
#sky .grab{position:absolute;right:max(8px,env(safe-area-inset-right));bottom:calc(max(6px,env(safe-area-inset-bottom)) + 66px);height:44px;padding:0 12px;border-color:#ff8a1f}
#sky .armory{position:absolute;inset:0;padding:calc(max(6px,env(safe-area-inset-top)) + 52px) max(10px,env(safe-area-inset-right)) max(8px,env(safe-area-inset-bottom)) max(10px,env(safe-area-inset-left));box-sizing:border-box;display:flex;flex-direction:column;gap:8px;overflow:auto;touch-action:pan-y;background:#101316e8;font:600 12px -apple-system,'Helvetica Neue',Arial,sans-serif;color:#eef1f3}
#sky .armory[hidden],#sky .armory button[hidden]{display:none}
#sky .top{display:flex;align-items:center;gap:8px}
#sky .top>b{flex:1;font-size:16px}
#sky .top small{display:block;font-size:11px;font-weight:400;opacity:.8}
#sky .purse{color:#ff8a1f;font-size:14px}
#sky .armory .start{background:#ff8a1f;color:#101820}
#sky .cards{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;flex:1;max-height:320px}
#sky .card{display:flex;flex-direction:column;justify-content:space-between;gap:4px;padding:8px;border:1px solid var(--edge);border-radius:1px;background:var(--panel)}
#sky .cards{grid-template-columns:repeat(4,1fr);grid-auto-rows:minmax(122px,1fr);max-height:none;min-height:0;overflow-y:auto;touch-action:pan-y}
#sky .card .perk{color:#ff9a3c}
#sky.testing footer{gap:3px}
#sky.testing footer button{min-width:0;width:68px;padding:0 1px;font-size:8px;white-space:normal;line-height:1}
#sky .card.locked :is(.name,p){opacity:.6}
#sky .name{display:flex;align-items:center;gap:6px}
#sky .name svg{width:22px;height:22px;flex:none}
#sky .name b{flex:1}
#sky .level{color:#ff8a1f;letter-spacing:1px}
#sky .card p{margin:0;font-size:11px;font-weight:400}
#sky .row{display:grid;grid-template-columns:1fr 1.25fr;gap:6px}
#sky .row button{height:38px;padding:0 4px;font-size:11px}
#sky header{z-index:1}
#sky :is(i,aside){z-index:2}
#sky.packing :is(nav,output,strong,footer,.wrist,.grab,.labopen,.lab,.clock,.mark,.tag,.scan){display:none}
#sky .labopen{position:absolute;right:max(8px,env(safe-area-inset-right));bottom:calc(max(6px,env(safe-area-inset-bottom)) + 116px);height:44px;padding:0 12px;background:#ff8a1f;color:#101820}
#sky .labopen[hidden],#sky .lab[hidden],#sky .lab button[hidden],#sky .lab .drops[hidden]{display:none}
#sky .lab{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(720px,calc(100vw - 16px));grid-template-columns:1fr 1fr;box-sizing:border-box;padding:8px;display:grid;gap:5px;max-height:calc(100vh - 12px);overflow:auto;background:#101316f2;border:1px solid var(--edge);border-radius:1px;font:600 12px -apple-system,'Helvetica Neue',Arial,sans-serif;z-index:1}
#sky .lab .top{grid-column:1/3}
#sky .lab .drops{grid-column:1/3;display:flex;gap:4px;align-items:center;margin-top:5px}
#sky .lab .card .drops button{min-width:0;flex:1;height:36px;padding:0}
#sky .lab .card{padding:5px 8px;display:grid;grid-template-columns:1fr auto;align-items:center}
#sky .lab .card button{grid-row:1/3;grid-column:2;min-width:96px}
#sky .wrist{position:absolute;right:max(8px,env(safe-area-inset-right));top:62px;width:150px;aspect-ratio:5/3;box-sizing:border-box;border:solid #1b1f23;border-width:4px 7px;border-radius:9px;outline:1px solid #ff8a1f99;background:#0a0d10d9;box-shadow:0 -9px 0 -3px #2a2d2c,0 9px 0 -3px #2a2d2c;overflow:hidden;cursor:pointer}
#sky .wrist canvas{width:100%;height:100%}
#sky .mark.base{width:74px;margin-left:-37px}
#sky .tag{position:absolute;left:0;top:0;width:90px;margin:-14px 0 0 -45px;pointer-events:none;color:var(--team,#fff);font:600 10px -apple-system,'Helvetica Neue',Arial,sans-serif;text-align:center;text-shadow:0 0 3px #000,0 0 3px #000}
#sky footer svg{width:22px;height:22px;display:block}
#sky :is(output,strong,aside:not(:empty)){background:var(--panel);border:1px solid var(--edge);border-radius:1px;color:#eef1f3}
#sky aside:not(:empty){font-family:-apple-system,'Helvetica Neue',Arial,sans-serif}
#sky strong{bottom:calc(max(6px,env(safe-area-inset-bottom)) + 66px)}
#sky output{gap:8px}
#sky output span:nth-child(2){color:inherit;font-size:inherit;line-height:inherit}
#sky .dial{display:inline-grid;place-items:center;width:24px;height:24px;border:1px solid var(--cyan);border-radius:50%;color:#ff8a1f;font-size:16px;line-height:1}
#sky .clock{position:absolute;pointer-events:none;top:max(8px,env(safe-area-inset-top));left:50%;transform:translateX(-50%);width:52px;height:52px;border-radius:50%;display:grid;place-items:center;font:700 19px -apple-system,'Helvetica Neue',Arial,sans-serif;
 background:radial-gradient(#101316 60%,transparent 62%),conic-gradient(var(--now,#ff9a3c) var(--left,100%),#ff9a3c30 0)}
#sky .clock.late{--now:#ff7a50;color:#ffb39a}
#sky .mark{position:absolute;left:0;top:0;width:54px;margin:-30px 0 0 -27px;pointer-events:none;color:var(--team);font:700 11px -apple-system,'Helvetica Neue',Arial,sans-serif;text-align:center;text-shadow:0 0 3px #000,0 0 3px #000}
#sky .mark u{display:block;height:7px;margin-top:2px;padding:1px;border:1px solid var(--team);border-width:1px 2px;background:#101316b0;text-decoration:none}
#sky .mark u::before{content:"";display:block;height:100%;width:var(--health);background:var(--team)}
#sky .mark.now{color:#fff}
#sky .mark em{position:absolute;left:-20px;right:-20px;bottom:100%;color:#ffd27a;font-size:15px;font-style:normal}
#sky::after{content:"";position:absolute;inset:0;pointer-events:none;background:radial-gradient(ellipse at 50% 45%,transparent 50%,#080c1080)}
#sky .scan{position:absolute;inset:0;pointer-events:none;overflow:hidden}
#sky .scan b{position:absolute;top:27%;left:50%;transform:translateX(-50%);padding:8px 22px;white-space:nowrap;border:solid var(--team);border-width:1px 0;background:#101316e6;color:var(--team);font:700 19px -apple-system,'Helvetica Neue',Arial,sans-serif;letter-spacing:.12em;text-transform:uppercase;animation:show 1.5s both}
#sky .scan::before{content:"";position:absolute;inset:0 auto 0 0;width:26%;background:linear-gradient(90deg,transparent,var(--team));opacity:.3;animation:sweep .8s ease-in both}
@keyframes sweep{from{transform:translateX(-100%)}to{transform:translateX(500%)}}
@keyframes show{0%{opacity:0}12%,75%{opacity:1}100%{opacity:0}}
@media(prefers-reduced-motion:reduce){#sky .scan::before{display:none}}
@media(max-width:719px){#sky .clock{top:calc(max(6px,env(safe-area-inset-top)) + 102px)}#sky .wrist{top:calc(max(6px,env(safe-area-inset-top)) + 108px);width:130px}}
@media(max-width:600px){#sky .cards{grid-template-columns:1fr 1fr}#sky .top{flex-wrap:wrap}#sky .top>b{flex-basis:100%}#sky .top .purse{flex:1}#sky .row button{height:34px}#sky .row{grid-template-columns:1fr}#sky .name b{font-size:11px}#sky footer{flex-wrap:wrap;justify-content:center;box-sizing:border-box;width:min(100vw - 8px,372px)}#sky footer button{width:calc(25% - 5px);min-width:0;padding:0 2px;font-size:9px}#sky strong{bottom:calc(max(6px,env(safe-area-inset-bottom)) + 124px)}#sky .grab{bottom:calc(max(6px,env(safe-area-inset-bottom)) + 166px)}}
@media(max-width:410px){#sky output{gap:5px}}
`

const SKY={high:0x6b7780,middle:0xa8a493,low:0xd6c5a3,under:0xa1937b}     // a hazy, dusty afternoon
// How the light is shared out. The environment map and the hemisphere light are both sky light, so when one is up the
// other is down: Lambert ground (low) cannot use the map, and standard ground (medium, high) takes most of it from there.
const LIGHT={low:{sky:2.6,map:.12},medium:{sky:.35,map:.8},high:{sky:.35,map:.8}}
function backdrop(scene, renderer) {
  renderer.toneMapping=T.ACESFilmicToneMapping
  renderer.toneMappingExposure=1.05
  renderer.shadowMap.enabled=true
  // Shadow edges: 5 samples turned a little differently for every pixel instead of the 17 of the built-in filter. Grainy and cheap.
  T.ShaderChunk.shadowmap_pars_fragment=T.ShaderChunk.shadowmap_pars_fragment.replace(/#if defined\( SHADOWMAP_TYPE_PCF \)[\s\S]*?#elif/,`#if defined( SHADOWMAP_TYPE_PCF )
    float turn=6.2832*fract(52.98*fract(dot(gl_FragCoord.xy,vec2(.0671,.00584))));vec2 a=vec2(cos(turn),sin(turn))*1.3/shadowMapSize,b=vec2(-a.y,a.x);
    shadow=.2*(texture2DCompare(shadowMap,shadowCoord.xy,shadowCoord.z)+texture2DCompare(shadowMap,shadowCoord.xy+a,shadowCoord.z)+texture2DCompare(shadowMap,shadowCoord.xy-a,shadowCoord.z)
      +texture2DCompare(shadowMap,shadowCoord.xy+b*.6,shadowCoord.z)+texture2DCompare(shadowMap,shadowCoord.xy-b*.6,shadowCoord.z));
  #elif`)
  renderer.shadowMap.type=T.PCFShadowMap
  renderer.shadowMap.autoUpdate=false
  scene.fog=new T.Fog(0xc0b08f,18,120)
  const sun=new T.DirectionalLight(0xffdcae,3.1)
  const middle=new T.Vector3(0,15,0), box=new T.Vector3()
  sun.position.set(-4,11,8).normalize().multiplyScalar(60).add(middle)
  sun.target.position.copy(middle)
  const hemisphere=new T.HemisphereLight(0xcfd0c8,0x6b5a44,1)
  scene.add(sun,sun.target,hemisphere)
  // The shadow camera is fitted to the islands once and never moves, so shadows do not crawl.
  const cast=sun.shadow.camera
  cast.position.copy(sun.position)
  cast.lookAt(middle)
  cast.updateMatrixWorld()
  const fit={left:0,right:0,top:0,bottom:0,near:99,far:0}
  for (const x of [-38,38]) for (const y of [4,22]) for (const z of [-22,22]) {
    box.set(x,y,z).applyMatrix4(cast.matrixWorldInverse.copy(cast.matrixWorld).invert())
    fit.left=Math.min(fit.left,box.x); fit.right=Math.max(fit.right,box.x)
    fit.bottom=Math.min(fit.bottom,box.y); fit.top=Math.max(fit.top,box.y)
    fit.near=Math.min(fit.near,-box.z-3); fit.far=Math.max(fit.far,-box.z+1)
  }
  Object.assign(cast,fit)
  cast.updateProjectionMatrix()
  sun.shadow.mapSize.set(1536,1536)
  sun.shadow.bias=-.0006
  sun.shadow.normalBias=.05
  const colour=c=>({value:new T.Color(c)})
  const dome=new T.Mesh(ball(125,24,16),new T.ShaderMaterial({side:T.BackSide,depthWrite:false,fog:false,
    uniforms:{high:colour(SKY.high),middle:colour(SKY.middle),low:colour(SKY.low),under:colour(SKY.under),sun:{value:sun.position.clone().sub(middle).normalize()}},
    vertexShader:'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`varying vec3 d;uniform vec3 high,middle,low,under,sun;void main(){vec3 n=normalize(d);
      vec3 c=n.y>0.?mix(mix(low,middle,smoothstep(0.,.28,n.y)),high,smoothstep(.2,.85,n.y)):mix(low,under,smoothstep(0.,-.45,n.y));
      float s=max(0.,dot(n,sun));c+=vec3(1.,.8,.55)*(pow(s,60.)*.3+pow(s,8.)*.14);gl_FragColor=vec4(c,1.);
      #include <colorspace_fragment>
    }`}))
  dome.renderOrder=1                           // after the ground, so only the sky that shows is painted
  const copy=new T.Scene()                     // the same sky once more, small and blurred, for reflections and soft light
  copy.add(dome)
  const maker=new T.PMREMGenerator(renderer), map=maker.fromScene(copy,.02,1,200)
  maker.dispose()
  scene.environment=map.texture
  scene.add(dome)
  // Clouds: one puffy shape drawn many times in a single call, unlit, drifting round the islands.
  const puff=meld([[0,0,0,1],[1.1,-.15,.2,.75],[-1.15,-.1,-.1,.8],[.45,.5,-.2,.7],[-.5,.4,.3,.62],[2,-.35,0,.45],[-2,-.3,.1,.5]].map(([x,y,z,r])=>
    [new T.IcosahedronGeometry(r,1),0xffffff,[x,y*.7,z],[0,0,0],[1,.72,.85]]),null).geometry
  const shade=puff.attributes.color, top=new T.Color(0xd3c8b2), base=new T.Color(0x978b78), mixed=new T.Color()
  for (let i=0;i<shade.count;i++) mixed.lerpColors(base,top,T.MathUtils.smoothstep(puff.attributes.position.getY(i),-.6,.45)).toArray(shade.array,i*3)
  const clouds=new T.InstancedMesh(puff,new T.MeshBasicMaterial({vertexColors:true,fog:false,transparent:true,opacity:.93,toneMapped:false}),20)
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
      scene.environment=name==='low' ? null : map.texture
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
// Low: no textures. Medium: relief and shade from the textures in shapes.js. High: reflected sky light as well.
function ground() {
  const made={}, textures={}
  function build(level) {
    const fine=level!=='low', pbr=level==='high', material=pbr ? new T.MeshStandardMaterial({metalness:0,envMapIntensity:LIGHT[level].map}) : new T.MeshLambertMaterial()
    if (fine) textures.detail??=detail()
    material.customProgramCacheKey=()=>'ground '+level
    material.onBeforeCompile=s=>{
      if (fine) s.uniforms.detail={value:textures.detail}
      s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute float depth,ao,burn;attribute vec3 way;varying vec3 baked;varying vec3 trod;varying vec3 at;varying vec3 up;')
        .replace('#include <begin_vertex>','#include <begin_vertex>\nbaked=vec3(depth,ao,burn);trod=way;at=position;up=normal;')
      s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
        ${fine ? '#define FINE\nuniform sampler2DArray detail;' : ''}
        ${pbr ? '#define SHINE' : ''}
        varying vec3 baked;varying vec3 trod;varying vec3 at;varying vec3 up;float open,worn,layer,paved;vec3 side;
        float dots(vec3 p){return fract(sin(dot(floor(p),vec3(12.99,78.23,37.72)))*43758.55);}
        float wave(vec3 p){return sin(p.x*1.3+sin(p.z*.9)*1.4)*.5+sin(p.z*1.7+p.x*.6)*.5;}
        ${fine ? `vec3 lean;vec4 three(sampler2DArray t,float n,float s){        // only the sides that count are read
          vec3 u=dFdx(at)*s,w=dFdy(at)*s,k=max(side-.12,0.);k/=k.x+k.y+k.z;vec4 o=vec4(0.),r;lean=vec3(0.);
          if(k.x>0.){r=textureGrad(t,vec3(at.zy*s,n),u.zy,w.zy);o+=r*k.x;lean+=vec3(0.,r.y-.5,r.x-.5)*k.x;}
          if(k.y>0.){r=textureGrad(t,vec3(at.xz*s,n),u.xz,w.xz);o+=r*k.y;lean+=vec3(r.x-.5,0.,r.y-.5)*k.y;}
          if(k.z>0.){r=textureGrad(t,vec3(at.xy*s,n),u.xy,w.xy);o+=r*k.z;lean+=vec3(r.x-.5,r.y-.5,0.)*k.z;}return o;}` : ''}`)
        .replace('#include <color_fragment>',`
        float w=wave(at),d=baked.x+w*.12,b=trod.x+w*.16+.1*wave(at*3.1);
        vec3 turf=mix(vec3(.085,.095,.058),vec3(.175,.165,.105),smoothstep(-.5,.9,wave(at*.55+3.)));
        vec3 soil=vec3(.095,.078,.064),clay=vec3(.165,.135,.11),sand=vec3(.235,.21,.175),slab=vec3(.27,.28,.285),rock=vec3(.165,.172,.18);
        vec3 c=mix(soil,clay,step(.95,b));
        c=mix(c,sand,step(1.65,b));
        c=mix(c,slab,step(2.05,b));
        c=mix(c,rock,step(2.95,b));
        c=mix(c,vec3(.215,.22,.225),step(5.,b)*step(b,5.35)+step(7.,b)*step(b,7.2));
        float grass=smoothstep(.42,.28,d)*smoothstep(.15,.5,up.y);
        turf=mix(turf,vec3(.095,.083,.068),smoothstep(.25,.7,wave(at*.9+7.)+.3*wave(at*4.)));      // bare mud between the grass
        c=mix(c,turf,grass);
        // Paths: broken flagstones that grass creeps over. Tunnels: a cast lining and a marked road.
        float even=step(d,.6)*smoothstep(.45,.75,up.y),trail=smoothstep(1.02,.78,trod.y+.2*wave(at*2.1)+.1*wave(at*6.3))*even;
        vec2 f=at.xz*.95+vec2(wave(at*.8),wave(at.zyx*.9))*.35;vec2 cell=floor(f+vec2(0.,.5*mod(floor(f.x),2.)));vec2 e2=abs(fract(f+vec2(0.,.5*mod(floor(f.x),2.)))-.5);
        vec3 flag=vec3(.225,.23,.235)*(.82+.3*fract(sin(dot(cell,vec2(12.9,78.2)))*437.5))*(1.-.38*smoothstep(.43,.48,max(e2.x,e2.y)));
        c=mix(c,flag,trail);grass*=1.-trail;
        float side2=abs(trod.z),lined=step(side2,2.75)*step(abs(at.z),8.2),drive=step(side2,1.55)*step(abs(at.z),10.)*even;
        if(lined>0.&&d>.35&&grass<.5&&trod.y>1.2){c=vec3(.25,.25,.24)*(1.-.35*step(.47,abs(fract(at.z/1.2)-.5)));}
        if(drive>0.){c=vec3(.17,.17,.168)*(1.-.3*step(.475,abs(fract(at.z/1.6)-.5)));
          c=mix(c,vec3(.55,.37,.08),step(abs(side2-1.22),.06)*step(.28,fract(at.z*.55)));grass=0.;}
        float slabs=max(trail*.75,max(drive,lined*step(.35,d)));
        paved=slabs;
        if(b>2.05&&b<2.95&&lined<.5){float along=abs(up.x)>abs(up.z)?at.z:at.x;
          c*=1.-.45*step(abs(fract(along/3.)-.5),.012);
          vec2 r=vec2(fract(along/.75)-.5,(b-2.5)/.75);if(length(r)<.075)c=vec3(.26,.11,.05);}
        layer=grass>.5?0.:b<2.05?1.:2.;open=baked.y;
        side=pow(abs(up),vec3(4.));side/=side.x+side.y+side.z;
        float burnt=baked.z;
        // Sand drifts lie on flat, open ground, thinner on paths and gone where something burnt.
        float drift=smoothstep(.62,.9,up.y)*smoothstep(.45,.85,baked.y)*smoothstep(.15+.3*paved,.6+.3*paved,wave(at*.7+11.)+.45*wave(at*2.7)+.15*wave(at*9.))*step(d,.6)*(1.-smoothstep(0.,.25,burnt));
        vec3 sandy=vec3(.40,.30,.185)*(.92+.12*wave(at*.4));
        #ifdef FINE
          if(drift>.5)layer=3.;
          float size=layer<.5?.4:layer<1.5?.34:layer<2.5?.2:.28;vec4 fine=three(detail,layer,size);float h=fine.b;
          drift=smoothstep(.3,.62,drift+(.5-h)*(layer>2.5?.1:.5));                    // sand settles in the hollows first
          open*=mix(1.,fine.a,.85);worn=.95-.25*h*step(layer,2.5)*step(1.5,layer);
          c*=mix(.38+1.2*h,.7+.55*h,paved);
          c*=1.-.3*smoothstep(.1,.8,wave(vec3(at.x*2.6,at.y*.35,at.z*2.6)))*(1.-smoothstep(.2,.6,abs(up.y)));      // water stains down the cliffs
          if(layer>.5&&layer<1.5)c=mix(c,vec3(.24,.225,.2)*(.6+.8*h),smoothstep(.5,.75,h)*(1.-paved));                // pebbles
          lean*=1.-.6*paved;burnt=clamp(burnt*1.25-(1.-burnt)*h*.9,0.,1.);
        #else
          c*=.93+.14*dots(at*7.);
        #endif
        c=mix(c,sandy,drift);worn=mix(worn,.98,drift);
        c=mix(c,vec3(.045,.036,.032),burnt*.9);worn=mix(worn,1.,burnt);
        diffuseColor.rgb=c*mix(.82,1.,baked.y);`)
        .replace('#include <roughnessmap_fragment>','float roughnessFactor=worn;')
        .replace('#include <normal_fragment_maps>',!fine ? '' : 'normal=normalize((viewMatrix*vec4(normalize(up)+lean*(1.2-.5*drift),0.)).xyz);')
        .replace('#include <aomap_fragment>',`reflectedLight.indirectDiffuse*=open*open${level==='medium' ? '*vec3(4.6,4.7,4.8)' : ''};     // medium: stands in for the light of the sky picture
        #ifdef SHINE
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

// The base the islands were built round, and what grows on it. All of it is looks only: cliff pieces stay below the edge, stones
// and barriers wrap ground of the same size that shots really hit, and leaves stop nothing. Each piece holds on to a point
// inside the ground and breaks off when that is gone.
function pieces() {
  const rail=(x,y0,y1,z)=>[box(.07,y1-y0,.07),STEEL,[x,(y0+y1)/2,z]], flat=[Math.PI/2,0,0]
  const wall=[[soft(2.95,2.7,1.5,.09),CONCRETE,[0,-1.75,-.42]],[soft(3.05,.24,1.64,.05),WORN,[0,-.44,-.4]],[soft(3.05,.32,1.66,.05),WORN,[0,-3.05,-.4]],
    [box(.05,2.3,.02),DARK,[-.72,-1.7,.33]],[box(.05,2.3,.02),DARK,[.72,-1.7,.33]],[box(2.8,.05,.02),DARK,[0,-1.75,.33]],
    ...[-1.1,-.36,.36,1.1].flatMap(x=>[-1.1,-2.4].map(y=>[tube(.05,.05,.03,8),DARK,[x,y,.33],flat]))]
  const stripes=[-1.2,-.8,-.4,0,.4,.8,1.2].map(x=>[box(.2,.16,.03),HAZARD,[x,-.74,.33],[0,0,-.5]])
  const half=(n,radius,make)=>Array.from({length:n},(_,i)=>{const a=(i+.5)/n*Math.PI;return make(Math.cos(a)*radius,Math.sin(a)*radius,a)}).flat()
  const leaves=(r,fine)=>{                            // a lump of leaves: every corner of a ball pushed in or out, with hard facets
    const g=new T.IcosahedronGeometry(r,fine), p=g.attributes.position
    for (let i=0;i<p.count;i++) {
      const x=p.getX(i)/r, y=p.getY(i)/r, z=p.getZ(i)/r, h=Math.sin(Math.round(x*50)*12.9+Math.round(y*50)*78.2+Math.round(z*50)*37.7)*43758.5, k=.84+.3*(h-Math.floor(h))
      p.setXYZ(i,x*r*k,y*r*k,z*r*k)
    }
    g.computeVertexNormals()
    return g
  }
  const crown=(size,x,y,r,fine=2)=>[leaves(r,fine),size%3 ? LEAF : LEAF2,[x,y,size%2 ? r*.35 : -r*.4],[size,size*2,0],[1,.8,1]]
  return {
    wall:[...wall,...stripes],
    vent:[...wall,[soft(1.1,.8,.1,.03),DARK,[0,-1.25,.34]],...[0,1,2,3].map(i=>[box(1,.06,.12),STEEL,[0,-.98-i*.18,.37],[.5,0,0]]),[box(.7,.07,.04),LAMP,[.75,-2.5,.34]]],
    door:[...wall,[soft(1.9,2,.16,.04),DARK,[0,-1.85,.32]],[soft(.84,1.84,.12,.03),ARMOUR,[-.44,-1.85,.38]],[soft(.84,1.84,.12,.03),ARMOUR,[.44,-1.85,.38]],
      [box(.8,.14,.03),HAZARD,[-.44,-1.5,.44]],[box(.8,.14,.03),HAZARD,[.44,-1.5,.44]],[box(1.5,.08,.06),LAMP,[0,-.78,.38]]],
    rib:[[soft(.6,3.1,1.7,.08),CONCRETE,[0,-1.95,-.35]],[soft(.7,.26,1.8,.05),WORN,[0,-.42,-.32]],[soft(.54,1.5,.9,.08),WORN,[0,-3.6,-.35],[-.5,0,0]],[box(.12,.5,.03),LAMP,[0,-1.2,.51]]],
    lamp:[[soft(1.7,1.5,1.3,.1,1.15),CONCRETE,[0,-1.5,-.45]],[soft(1.1,.24,.08,.03),DARK,[0,-1.5,.2]],[box(.94,.13,.04),LAMP,[0,-1.5,.245]]],
    // a corner block with heavy cables that sag to the next anchor
    cable:[[soft(1.5,1.1,1.5,.08),CONCRETE,[0,-.95,-.3]],[soft(.36,.42,.12,.03),PLATE,[0,-.9,.46]],[tube(.05,.05,.08,8),DARK,[0,-.9,.53],flat],
      ...[0,1,2].map(i=>[new T.TorusGeometry(1.05+i*.13,.055,8,18,Math.PI),BLACK,[1.05+i*.05,-1.15-i*.08,.38-i*.1],[Math.PI,0,0],[1,1.25,1]]),[soft(.7,.6,1.1,.06),WORN,[2.15,-1.15,-.15]]],
    scaffold:[...[-1.2,0,1.2].flatMap(x=>[rail(x,-4.6,-.5,.35),rail(x,-4.6,-.5,1.25)]),
      ...[-1.5,-2.9,-4.3].flatMap(y=>[[box(2.6,.07,1.05),ARMOUR,[0,y,.8]],[box(2.6,.05,.05),STEEL,[0,y+.8,1.25]],[box(2.6,.05,.05),HAZARD,[0,y+.42,1.25]]]),
      ...[-1.2,0,1.2].flatMap(x=>[-1.4,-2.8].map(y=>[box(.06,.06,1.6),STEEL,[x,y,.1]])),
      [box(.05,1.85,.05),STEEL,[-.6,-2.2,1.27],[0,0,.7]],[box(.05,1.85,.05),STEEL,[.6,-3.6,1.27],[0,0,-.7]],[soft(.4,.34,.4,.04),HAZARD,[-.8,-2.68,.75]]],
    column:[[tube(.62,.8,1.4,12),CONCRETE,[0,.2,0]],[tube(.5,.62,2.2,12),CONCRETE,[0,-1.4,0]],[tube(.68,.68,.22,12),STEEL,[0,-.55,0]],[tube(.36,.5,.5,12),DARK,[0,-2.7,0]],[tube(.24,.3,.14,12),LAMP,[0,-3,0]]],
    barrier:[[soft(1.95,1,1.3,.09,.82),CONCRETE,[0,.44,0]],[box(1.2,.05,.012),WORN,[0,.62,.535],[-.12,0,0]],[box(1.2,.05,.012),WORN,[0,.62,-.535],[.12,0,0]]],
    tree:[[loft([[1.15,.05,.05,.08],[.8,.07,.07,.02],[.4,.09,.09,-.03],[0,.15,.15],[-.2,.2,.2]],.04,8),BARK,[0,0,0]],[loft([[.4,.03,.03,.34],[.2,.04,.04,.16],[0,.06,.06]],0,6),BARK,[0,.72,0]],
      crown(1,.1,1.55,.5),crown(2,-.3,1.35,.4),crown(3,.45,1.3,.38,1),crown(4,.05,1.9,.36,1),crown(5,-.15,1.4,.42,1),crown(6,.28,1.65,.36,1)],
    // what fire leaves of a tree or a bush
    char:[[loft([[1.1,.03,.03,.1],[.8,.05,.05,.02],[.4,.08,.08,-.03],[0,.14,.14],[-.2,.19,.19]],.05,7),BLACK,[0,0,0]],[loft([[.45,.015,.015,.36],[.2,.03,.03,.16],[0,.05,.05]],0,5),BLACK,[0,.6,0]],[loft([[.4,.015,.015,-.3],[.2,.03,.03,-.14],[0,.04,.04]],0,5),BLACK,[0,.75,0]]],
    bush:[crown(1,0,.2,.27,1),crown(2,.2,.14,.21,1),crown(3,-.19,.12,.2,1),crown(4,.04,.3,.18,1)]
  }
}
// Which piece stands at each of the 24 places round an island. Open earth in between.
const RING=['wall','cable',,'rib','lamp',,'scaffold',,'rib','door','wall',,'lamp','cable',,'vent','rib',,'lamp',,'scaffold','rib','lamp',,]
function base(scene, solid, plan, wood) {
  const hull=paint(), shapes=pieces(), kinds={}, spots=[], hidden=new T.Matrix4().makeScale(0,0,0)
  const top=(x,z,from=31)=>{for (let y=from;y>1;y-=.1) if (solid(x,y,z)) return y;return null}
  const add=(kind,x,y,z,[a,b,c],hold,size=1)=>{
    if (solid(...hold)) spots.push({kind,hold,at:new T.Vector3(x,y,z),matrix:new T.Matrix4().compose(new T.Vector3(x,y,z),new T.Quaternion().setFromEuler(new T.Euler(a,b,c,'YXZ')),new T.Vector3(size,size,size))})
  }
  let n=plan?.seed|0
  const luck=()=>{n=Math.imul(n^n>>>15,1|n)+0x6d2b79f5|0;return ((n^n>>>14)>>>0)/4294967296}
  if (plan) {
    for (const {x,y,z,turn} of plan.blocks) add('barrier',x,y,z,[0,turn,0],[x,y+.3,z])
  }
  if (plan) for (const side of [-1,1]) for (const way of [-1,1]) {      // the base shows in the long cliffs beside the tunnel
    for (const [off,kind] of way*plan.flip>0 ? [[-8.2,'lamp'],[-5.6,'cable'],[4.4,'wall'],[7.2,'rib']] : [[-6.4,'rib'],[-4.2,'vent'],[4.2,'door'],[6.6,'cable']]) {
      const x=side*(plan.road.u+off), y=plan.road.y+3.9
      let z=12
      while (z>3 && !(solid(x,y-1.6,way*z) && solid(x,y-1.6,way*(z-.5)))) z-=.1
      const lip=z>3 && top(x,way*(z-1.6))
      if (lip && lip>plan.road.y+3) add(kind,x,lip,way*z,[0,way>0 ? 0 : Math.PI,0],[x,lip-1.5,way*(z-.7)])
    }
  }
  for (const side of [-1,1]) {                // pieces in the outer cliffs, and columns below
    const cx=side*18
    for (let i=0;i<24;i++) {
      if (!RING[i]) continue
      const a=(i+.5)/24*Math.PI*2, dx=Math.cos(a)*side, dz=Math.sin(a)
      let r=25, lip=null
      for (;r>4;r-=.1) if ((lip=top(cx+dx*r,dz*r))!==null) break
      lip=top(cx+dx*(r-.7),dz*(r-.7))
      if (lip===null || Math.abs(cx+dx*r)<8 || !solid(cx+dx*(r-1.2),lip-3.8,dz*(r-1.2)) || [-1.3,1.3].some(k=>!solid(cx+dx*(r-1)-dz*k,lip-1.6,dz*(r-1)+dx*k))) continue     // too thin to carry anything
      for (r+=1;r>3 && !solid(cx+dx*r,lip-1.4,dz*r);) r-=.1
      add(RING[i],cx+dx*r,lip,dz*r,[0,Math.atan2(dx,dz),0],[cx+dx*(r-.7),lip-1.5,dz*(r-.7)])
    }
    for (const [x,z] of [[cx,1],[cx+side*5,-6],[cx+side*5,6],[cx-side*5,-7],[cx-side*5,7]])
      for (let y=.5;y<12;y+=.1) if (solid(x,y,z)) { add('column',x,y,z,[0,0,0],[x,y+.8,z]); break }
  }
  const grown=wood.flatMap(w=>[[w.kind,1],['char',w.kind==='tree' ? 1 : .55]].map(([kind,size])=>({id:w.id,kind,
    matrix:new T.Matrix4().compose(new T.Vector3(w.x,w.y-.03,w.z),new T.Quaternion().setFromEuler(new T.Euler(0,w.turn,0)),new T.Vector3().setScalar(w.size*size))})))
  const plain=new T.Color(1,1,1), scorched=new T.Color(.5,.32,.2)
  for (const kind in shapes) {
    const mine=[...spots,...grown].filter(s=>s.kind===kind), model=meld(shapes[kind],hull,FINISH), many=new T.InstancedMesh(model.geometry,hull,Math.max(1,mine.length))
    mine.forEach((s,i)=>{s.index=i;many.setMatrixAt(i,s.matrix);if (s.id && kind!=='char') many.setColorAt(i,plain)})
    many.count=mine.length
    many.frustumCulled=false
    many.receiveShadow=true
    many.castShadow=kind!=='bush' && kind!=='char'      // small, and they stand in many places
    scene.add(many)
    kinds[kind]=many
  }
  function change({id,state}) {                // whole, burning, burnt or gone
    for (const g of grown) {
      if (g.id!==id) continue
      const many=kinds[g.kind], seen=state==='whole' || state==='burning'
      if (g.kind==='char') {                   // only the burnt ones are drawn
        g.seen=state==='burnt'
        many.count=0
        for (const c of grown) if (c.seen) many.setMatrixAt(many.count++,c.matrix)
        many.instanceMatrix.needsUpdate=true
        continue
      }
      many.setMatrixAt(g.index,seen ? g.matrix : hidden)
      many.setColorAt(g.index,state==='burning' ? scorched : plain)
      many.instanceMatrix.needsUpdate=many.instanceColor.needsUpdate=true
    }
  }
  wood.forEach(change)
  return {
    spots,kinds,change,
    settle() {                                  // after the ground changed: the pieces that have nothing left to hold
      const lost=spots.filter(s=>!s.lost && !solid(...s.hold))
      for (const s of lost) {
        s.lost=true
        kinds[s.kind].setMatrixAt(s.index,hidden)
        kinds[s.kind].instanceMatrix.needsUpdate=true
      }
      return lost
    },
    dispose() {
      for (const many of Object.values(kinds)) { scene.remove(many); many.geometry.dispose(); many.dispose() }
      hull.dispose()
    }
  }
}

// An operator with a real figure: camouflage cloth with folds, load vest, padded helmet with a lit visor, armour plates in the
// team colour, a slab of a jet pack and a shoulder launcher. 1.6 m tall and 0.4 m to each side, the size that shots hit.
function operator(team) {
  const {main,light}=TEAM[team], root=new T.Group(), cloth=paint(light,.22), lean=[Math.PI/2,0,0]
  const pouch=(x,y,z,w=.085,h=.13,turn=0)=>[[soft(w,h,.06,.018),VEST,[x,y,z],[0,turn,0]],[soft(w*1.04,h*.36,.066,.014),STRAP,[x,y+h*.33,z],[0,turn,0]]]
  const buckle=(x,y,z,s=.03)=>[soft(s,s*.8,.014,.005),PLATE,[x,y,z]]
  const body=meld([
    // trunk, neck and hips
    [loft([[1.33,.07,.07],[1.275,.1,.085,0,-.01],[1.235,.165,.1,0,-.012],[1.17,.19,.118,0,-.008],[1.05,.178,.12],[.93,.152,.108],[.84,.155,.11],[.76,.168,.12],[.69,.15,.112]],.012,16),CAMO,[0,0,0]],
    [loft([[1.37,.078,.082,0,.008],[1.335,.092,.094,0,.004],[1.295,.1,.098],[1.26,.09,.085]],.05,12),WOOL,[0,0,0]],
    // vest: front and back plates, shoulder straps, ladder of webbing
    [soft(.29,.33,.09,.04,.88),VEST,[0,1.055,.098]],[soft(.3,.34,.08,.035,.92),VEST,[0,1.06,-.1]],[soft(.06,.2,.2,.03),VEST,[-.158,.99,0]],[soft(.06,.2,.2,.03),VEST,[.158,.99,0]],
    ...[-1,1].map(s=>[loft([[.13,.034,.014],[.05,.036,.02],[-.06,.036,.018],[-.13,.034,.014]],0,10),STRAP,[s*.105,1.245,.005],[Math.PI/2,0,s*.12]]),
    [soft(.17,.075,.02,.008),STRAP,[0,1.165,.142]],[soft(.12,.045,.012,.005),BLACK,[0,1.165,.154]],...[1.0,.955,.91].map(y=>[soft(.275,.014,.012,.004),STRAP,[0,y,.142]]),
    ...pouch(-.092,.985,.162,.082,.15,-.12),...pouch(0,.985,.168,.082,.15),...pouch(.092,.985,.162,.082,.15,.12),
    ...[-.092,0,.092].map(x=>[soft(.05,.05,.03,.008),BLACK,[x,1.065,.16]]),
    // radio with its aerial and cord
    [soft(.055,.12,.045,.012),BLACK,[.155,1.1,.13],[0,.3,0]],[tube(.006,.006,.2,6),BLACK,[.17,1.25,.125]],[tube(.012,.012,.03,8),PLATE,[.17,1.165,.125]],
    // belt, pouches, buckles
    [loft([[.825,.168,.123],[.8,.172,.127],[.775,.17,.125]],0,14,1),STRAP,[0,0,0]],[soft(.07,.05,.02,.008),PLATE,[0,.8,.132]],
    ...pouch(-.165,.765,.06,.075,.12,-1),...pouch(.165,.765,.06,.075,.12,1),...pouch(-.09,.77,-.135,.09,.11,Math.PI),...pouch(.09,.77,-.135,.09,.11,Math.PI),buckle(-.1,.8,.12),buckle(.1,.8,.12),
    // jet pack
    [soft(.2,.44,.085,.03),PLATE,[0,1.07,-.19]],[soft(.145,.5,.06,.026),PLATE,[0,1.07,-.215]],[soft(.085,.05,.02,.01),BLACK,[0,1.23,-.243]],[soft(.085,.05,.02,.01),BLACK,[0,.91,-.243]],
    [soft(.018,.2,.012,.005),light,[0,1.07,-.247]],...[-1,1].map(s=>[tube(.028,.042,.07,8),GLOVE,[s*.062,.825,-.2]]),
    // head: balaclava, helmet with rails, ear cups, visor and mask
    [new T.SphereGeometry(.102,10,8),WOOL,[0,1.43,.004],[0,0,0],[.95,1.12,1.06]],
    [new T.SphereGeometry(.128,20,8,0,Math.PI*2,0,Math.PI*.53),STRAP,[0,1.455,-.006],[-.09,0,0],[.96,1.04,1.1]],
    [new T.SphereGeometry(.1305,5,8,-.24+Math.PI/2*3,.48,0,Math.PI*.5),main,[0,1.456,-.006],[-.09,0,0],[.96,1.045,1.1]],
    [new T.SphereGeometry(.1305,5,8,-.24+Math.PI/2,.48,0,Math.PI*.5),main,[0,1.456,-.006],[-.09,0,0],[.96,1.045,1.1]],
    [new T.TorusGeometry(.125,.008,5,20),BLACK,[0,1.447,-.004],[Math.PI/2-.09,0,0],[.965,1.1,1]],
    [soft(.055,.05,.028,.008),PLATE,[0,1.53,.118],[-.5,0,0]],[soft(.03,.032,.04,.008),BLACK,[0,1.528,.138],[-.4,0,0]],
    [loft([[.028,.092,.05],[0,.099,.058],[-.03,.09,.052]],0,14),GLOVE,[0,1.435,.058]],[soft(.135,.011,.012,.005),light,[0,1.437,.113]],
    [loft([[.035,.066,.05],[0,.064,.056],[-.035,.045,.04]],0,10),BLACK,[0,1.375,.062]],...[-1,1].map(s=>[tube(.016,.018,.024,8),PLATE,[s*.034,1.366,.105],[Math.PI/2,0,s*.4]]),
    ...[-1,1].flatMap(s=>[[loft([[.045,.02,.032],[.02,.027,.043],[-.02,.027,.043],[-.05,.02,.03]],0,12),BLACK,[s*.112,1.42,-.004]],[soft(.012,.02,.13,.005),PLATE,[s*.126,1.482,-.005]],[tube(.013,.015,.028,8),PLATE,[s*.132,1.485,.052],lean],[tube(.009,.009,.03,8),light,[s*.132,1.485,.054],lean]]),
    [loft([[.05,.006,.006,.02],[0,.006,.006,0,.03],[-.03,.008,.008,-.05,.045]],0,6),BLACK,[.108,1.39,.03]]
  ],cloth,FINISH)
  const legs=[-1,1].map(side=>{
    const leg=meld([
      [loft([[.02,.085,.095],[-.06,.094,.102],[-.17,.088,.094,0,.004],[-.28,.072,.078,0,.01],[-.35,.064,.07,0,.012],[-.43,.068,.078,0,-.004],[-.53,.064,.073,0,-.01],[-.6,.054,.06],[-.64,.056,.06]],.03,12),CAMO,[0,0,0]],
      [soft(.055,.15,.12,.02),VEST,[side*.092,-.15,0]],[soft(.06,.055,.125,.014),STRAP,[side*.093,-.095,0]],
      ...[-.235,-.395,-.55].map(y=>[loft([[.014,.079,.086],[-.014,.077,.084]],0,12,1),STRAP,[0,y,y<-.5 ? -.008 : .008],[0,0,0],y<-.3 ? [.88,1,.92] : [1,1,1]]),
      [soft(.115,.135,.05,.022,1.1),PLATE,[0,-.325,.082],[-.1,0,0]],[soft(.085,.075,.03,.014),PLATE,[0,-.33,.108],[-.1,0,0]],[soft(.055,.012,.012,.004),light,[0,-.283,.113]],
      [soft(.09,.14,.04,.02,1.25),PLATE,[0,-.47,.072],[.08,0,0]],[tube(.022,.022,.016,8),PLATE,[side*.077,-.33,.03],[0,0,Math.PI/2]],[tube(.012,.012,.02,8),light,[side*.078,-.33,.03],[0,0,Math.PI/2]],
      [loft([[-.59,.06,.064],[-.64,.06,.066],[-.7,.058,.075,0,.008],[-.74,.06,.1,0,.03]],.015,14),GLOVE,[0,0,0]],[soft(.112,.075,.25,.036),GLOVE,[0,-.735,.045]],[soft(.122,.03,.265,.012),BLACK,[0,-.768,.045]],
      ...[0,1,2,3].map(i=>[soft(.05,.007,.01,.003),STRAP,[0,-.63-i*.022,.07+i*.008]])
    ],cloth,FINISH)
    leg.position.set(side*.09,.783,0)
    leg.rotation.z=side*.05
    root.add(leg)
    return leg
  })
  // Both arms hold the launcher, so they turn with it.
  const limb=(from,to,rings,colour,folds)=>{
    const p=new T.Vector3(...from), d=new T.Vector3(...to).sub(p), turn=new T.Euler().setFromQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,-1,0),d.clone().normalize()))
    return [loft(rings.map(([t,r,q=r])=>[-t*d.length(),r,q]),folds,12),colour,from,[turn.x,turn.y,turn.z]]
  }
  const plate=(from,to,t,out,shape,colour=main)=>{       // armour on the outside of a limb
    const p=new T.Vector3(...from), d=new T.Vector3(...to).sub(p), y=d.clone().normalize().negate(), z=new T.Vector3(...out), x=new T.Vector3().crossVectors(y,z).normalize()
    z.crossVectors(x,y).normalize()
    const turn=new T.Euler().setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z)), at=p.addScaledVector(d,t).addScaledVector(z,.058)
    return [shape,colour,at.toArray(),[turn.x,turn.y,turn.z]]
  }
  const upper=[[-.12,.03],[0,.066],[.3,.07],[.7,.056],[1.05,.05]], lower=[[-.08,.046],[.15,.056],[.55,.05],[1,.036]]
  const hand=(at,turn)=>[[soft(.062,.075,.05,.022),GLOVE,at,turn],...[0,1,2,3].map(i=>[soft(.017,.05,.028,.008),GLOVE,[at[0]-.024+i*.016,at[1]+.03,at[2]+.026],turn])]
  const r0=[.045,-.035,0], r1=[-.045,-.225,.09], r2=[.05,-.09,.27], l0=[.435,-.035,0], l1=[.455,-.215,.15], l2=[.105,-.075,.42]
  const launcher=meld([
    [tube(.062,.062,.78,16),PLATE,[.02,.085,.08],lean],[tube(.082,.07,.1,16),GLOVE,[.02,.085,.49],lean],[tube(.064,.064,.012,16),BLACK,[.02,.085,.545],lean],[tube(.066,.066,.045,16),AMBER,[.02,.085,.37],lean],
    [tube(.084,.062,.13,16),STRAP,[.02,.085,-.31],lean],[tube(.068,.068,.14,16),BLACK,[.02,.085,-.05],lean],[tube(.068,.068,.03,16),BLACK,[.02,.085,.24],lean],
    [soft(.042,.075,.15,.014),BLACK,[.085,.14,.1]],[tube(.024,.024,.13,8),BLACK,[.085,.185,.1],lean],[tube(.018,.018,.006,8),light,[.085,.185,.167],lean],
    [soft(.03,.1,.045,.012),BLACK,[.03,-.02,.27],[.25,0,0]],[soft(.03,.09,.04,.012),BLACK,[.07,-.01,.42]],
    limb(r0,r1,upper,CAMO,.03),limb(r1,r2,lower,CAMO,.03),limb(l0,l1,upper,CAMO,.03),limb(l1,l2,lower,CAMO,.03),
    ...hand([.045,-.075,.28],[-.3,0,0]),...hand([.085,-.06,.425],[-.2,.5,0]),
    // team plates: shoulders in two leaves, forearms
    [soft(.1,.125,.155,.04,.8),main,[.015,-.03,0],[0,0,-.3]],[soft(.085,.07,.14,.028),main,[-.012,-.1,.018],[-.3,0,-.15]],[soft(.1,.125,.155,.04,.8),main,[.465,-.03,0],[0,0,.3]],[soft(.085,.07,.14,.028),main,[.492,-.1,.022],[-.35,0,.15]],
    buckle(.0,-.02,.08,.018),buckle(.48,-.02,.08,.018),
    plate(r1,r2,.42,[-1,-.5,0],soft(.075,.15,.026,.012,1.12)),plate(l1,l2,.42,[.6,-.7,.5],soft(.075,.19,.026,.012,1.12)),
    [new T.SphereGeometry(.05,10,7),STRAP,r1,[0,0,0],[1,1,1]],[new T.SphereGeometry(.05,10,7),STRAP,l1]
  ],cloth,FINISH)
  launcher.position.set(-.24,1.235,-.005)
  root.add(body,launcher)
  root.traverse(o=>{o.castShadow=o.receiveShadow=!!o.isMesh})
  return {root,pose(stride,pitch,up=0) {
    legs[0].rotation.x=Math.sin(stride)*.6
    legs[1].rotation.x=-Math.sin(stride)*.6
    body.position.y=Math.abs(Math.sin(stride))*.02
    launcher.rotation.x=up ? -1.5+Math.sin(stride)*.35 : -pitch*.8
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
    mortar:meld([[new T.SphereGeometry(.14,10,8),0x59614f,[0,0,.08],[0,0,0],[1,1,1.35]],[tube(.05,.1,.24,8),0x59614f,[0,0,-.14],[-Math.PI/2,0,0]],[tube(.143,.143,.05,10),AMBER,[0,0,.08],[Math.PI/2,0,0]],[box(.3,.02,.12),DARK,[0,0,-.25]],[box(.02,.3,.12),DARK,[0,0,-.25]]],hull,HOT),
    flak:meld([[tube(.1,.1,.3,8),0x5c6470,[0,0,0],[Math.PI/2,0,0]],[new T.SphereGeometry(.1,8,5),0xff5a3c,[0,0,.15]],[tube(.112,.112,.05,8),0xff5a3c,[0,0,-.05],[Math.PI/2,0,0]]],hull,{...HOT,[0xff5a3c]:[.4,0,1.8]}),
    pulse:meld([[new T.IcosahedronGeometry(.13,1),0xb48cff,[0,0,0]],[ring(),STEEL,[0,0,0],[.6,0,0]],[ring(),STEEL,[0,0,0],[-.6,.8,0]]],hull,{...HOT,[0xb48cff]:[.4,0,2]}),
    breaker:meld([[tube(.13,.13,.5,10),0x5a5f58,[0,0,0],[Math.PI/2,0,0]],[tube(.05,.13,.2,10),STEEL,[0,0,.35],[Math.PI/2,0,0]],[tube(.14,.14,.06,10),HAZARD,[0,0,.1],[Math.PI/2,0,0]],[box(.4,.03,.14),DARK,[0,0,-.22]],[box(.03,.4,.14),DARK,[0,0,-.22]]],hull,HOT),
    thermite:meld([[tube(.11,.11,.36,10),0x6d2f22,[0,0,0],[Math.PI/2,0,0]],[new T.SphereGeometry(.11,10,6),AMBER,[0,0,.18]],[tube(.12,.12,.04,10),DARK,[0,0,-.08],[Math.PI/2,0,0]]],hull,HOT),
    seeker:meld([[soft(.2,.12,.34,.04),ARMOUR,[0,0,0]],[new T.SphereGeometry(.06,8,6),0xff5a3c,[0,0,.18]],[box(.62,.02,.1),DARK,[0,.05,-.02]],...[-.3,.3].map(x=>[tube(.09,.09,.02,10),DARK,[x,.07,-.02]])],hull,{...HOT,[0xff5a3c]:[.4,0,1.8]}),
    siege:meld([[tube(.2,.2,.5,12),0x4e5648,[0,0,0],[Math.PI/2,0,0]],[new T.ConeGeometry(.2,.4,12),STEEL,[0,0,.45],[Math.PI/2,0,0]],[tube(.21,.21,.08,12),AMBER,[0,0,.14],[Math.PI/2,0,0]],[box(.6,.03,.2),DARK,[0,0,-.24]],[box(.03,.6,.2),DARK,[0,0,-.24]]],hull,HOT),
    salvo:meld([[tube(.07,.07,.4,8),0xc9ced2,[0,0,0],[Math.PI/2,0,0]],[new T.ConeGeometry(.07,.16,8),0xf04e23,[0,0,.28],[Math.PI/2,0,0]],[box(.26,.02,.1),DARK,[0,0,-.18]]],hull,HOT),
    rail:meld([[tube(.035,.05,.9,6),0x6ff0ff,[0,0,0],[Math.PI/2,0,0]],[new T.ConeGeometry(.05,.2,6),STEEL,[0,0,.54],[Math.PI/2,0,0]]],hull,HOT),
    digger:meld([
      [box(.27,.20,.34),0xe0a21c,[0,.03,-.08]],[box(.28,.05,.10),DARK,[0,.08,-.02]],[box(.09,.13,.44),DARK,[.17,-.06,-.06]],[box(.09,.13,.44),DARK,[-.17,-.06,-.06]],
      [new T.ConeGeometry(.17,.34,8),STEEL,[0,.02,.27],[Math.PI/2,0,0]],[tube(.175,.175,.05,8),DARK,[0,.02,.12],[Math.PI/2,0,0]]
    ],hull,HOT)
  }
}

// The big weapons. The mount turns, the barrel also tips; both face +Z, and shots leave from about 1.3 m up.
function station(kind) {
  const hull=paint(), root=new T.Group(), head=new T.Group(), lie=[Math.PI/2,0,0]
  const legs=[.6,2.5,4.7].map(a=>[box(.16,.12,.95),ARMOUR,[Math.sin(a)*.45,.14,Math.cos(a)*.45],[.18,a,0]])
  const mount=[...legs,[tube(.3,.38,.22,10),DARK,[0,.28,0]],[tube(.18,.22,.4,12),PLATE,[0,.55,0]]]
  const yoke=[[box(.12,.6,.36),ARMOUR,[-.36,.98,0]],[box(.12,.6,.36),ARMOUR,[.36,.98,0]],[soft(.84,.12,.4,.03),ARMOUR,[0,.72,0]],[box(.03,.3,.05),AMBER,[-.43,1,0]],[box(.03,.3,.05),AMBER,[.43,1,0]]]
  const barrel={
    siege:[[tube(.25,.29,1.3,12),0x59614f,[0,0,.42],lie],[tube(.3,.3,.14,12),DARK,[0,0,1.02],lie],[tube(.19,.19,.02,12),BLACK,[0,0,1.1],lie],[tube(.31,.31,.09,12),HAZARD,[0,0,.5],lie],[soft(.5,.5,.4,.08),0x59614f,[0,0,-.3]],[tube(.05,.05,.7,8),STEEL,[.2,.27,.3],lie]],
    salvo:[[soft(.62,.5,1,.05),0x59614f,[0,0,.1]],[box(.64,.05,.1),HAZARD,[0,.24,.35]],...[-.2,0,.2].flatMap(x=>[-.12,.12].flatMap(y=>[[tube(.085,.085,.03,10),BLACK,[x,y,.61],lie],[new T.ConeGeometry(.055,.1,8),0xf04e23,[x,y,.62],lie]]))],
    rail:[[box(.09,.16,1.9),PLATE,[-.12,0,.55]],[box(.09,.16,1.9),PLATE,[.12,0,.55]],[box(.06,.05,1.8),LAMP,[0,0,.55]],...[0,.5,1,1.4].map(z=>[box(.4,.3,.12),ARMOUR,[0,0,z]]),[soft(.5,.42,.55,.07),0x59614f,[0,0,-.36]],[box(.3,.05,.02),LAMP,[0,.08,-.64]]]
  }[kind]
  const base=meld([...mount,...yoke],hull,FINISH), top=meld(barrel,hull,FINISH)
  head.position.y=1.05
  head.add(top)
  root.add(base,head)
  for (const m of [base,top]) m.castShadow=m.receiveShadow=true
  return {root,pose:pitch=>{head.rotation.x=-Math.max(-.5,Math.min(1.4,pitch))}}
}

// A command post round the solid block that shots hit: 3.2 by 4 m and 2.6 m high. The door faces the middle of the map.
/** A care package under a parachute. It comes down beside the operator it is for. */
function crate(team) {
  const {main,light}=TEAM[team], up=new T.SphereGeometry(1.1,10,4,0,Math.PI*2,0,Math.PI*.42)
  return meld([[soft(.7,.55,.7,.04),PLATE,[0,.28,0]],[box(.74,.1,.74),main,[0,.3,0]],[box(.2,.02,.2),light,[0,.57,0]],[up,main,[0,1.3,0]],
    ...[[1,1],[1,-1],[-1,1],[-1,-1]].map(([x,z])=>[box(.02,1.45,.02),DARK,[x*.5,1.25,z*.5],[z*.3,0,-x*.3]])],paint())
}

function hq(team, walls=0) {                // concrete, then steel plates, then dark composite with light strips
  const shell=[CONCRETE,STEEL,ARMOUR][walls], trim=[WORN,PLATE,DARK][walls], hull=paint(), {main,light}=TEAM[team], way=team ? -1 : 1, side=[0,way*Math.PI/2,0]
  return meld([
    ...(walls ? [-1.3,0,1.3].flatMap(z=>[-1,1].map(s=>[box(.14,1.9,.9),trim,[s*1.68,1.1,z*1.0]])) : []),
    ...(walls>1 ? [-1,1].flatMap(s=>[-1,1].map(q=>[box(.16,2.1,.16),light,[s*1.68,1.1,q*2.06]])) : []),
    [soft(3.3,2.3,4.1,.12),shell,[0,1.1,0]],[soft(3.7,.3,4.5,.08),trim,[0,2.4,0]],[box(3.5,.3,4.3),DARK,[0,.1,0]],[box(3.72,.12,4.52),main,[0,2.2,0]],
    [soft(1.3,1.7,.2,.05),ARMOUR,[way*1.68,.95,0],side],[box(1.1,.08,.06),light,[way*1.8,1.9,0],side],[box(.5,1.5,.04),HAZARD,[way*1.8,.9,0],side],
    ...[-1.45,1.45].flatMap(z=>[[box(.8,.3,.08),DARK,[way*1.68,1.5,z],side],[box(.7,.12,.1),LAMP,[way*1.69,1.5,z],side]]),
    ...[[-1.68,-1.4],[-1.68,1.4]].map(([x,z])=>[soft(.3,2.2,.6,.05),WORN,[way*x,1.05,z]]),
    [tube(.5,.6,.35,10),PLATE,[-way*.7,2.7,1.1]],[new T.SphereGeometry(.62,12,5,0,Math.PI*2,0,1.1),STEEL,[-way*.7,2.95,1.1],[0,0,way*2.3]],
    [tube(.05,.07,1.9,6),STEEL,[-way*.9,3.4,-1.3]],[box(.05,.5,.9),main,[-way*.9,4,-.85]],[ball(.09,6,4),light,[-way*.9,4.4,-1.3]],[box(.9,.4,1),ARMOUR,[way*.6,2.7,-.9]]
  ],hull,FINISH)
}

const DUST=[0x4f4132,0x6b5b48,0x352b22], FIRE=[0xfff2b0,0xffc040,0xff7a20], CYAN=[0x9df2ff,0x4fd0f0]
const SMOKE=[0xb5b2aa,0x918f89,0x74736f], SOOT=[0x3a3735,0x56524d,0x272524]
const effects={
  jet:{bursts:[{kind:'spark',count:3,colours:[0xfff2b0,0x8fe6ff],speed:.5,up:-3,size:.17,life:.35,drag:2},{count:1,colours:[0xb9c4c9],speed:.4,up:-2,size:.25,life:.5,drag:2,grow:1.5}]},
  fired:{bursts:[{kind:'spark',count:1,colours:[0xffd070],speed:0,size:2.6,life:.16,flash:true},{kind:'spark',count:16,colours:FIRE,speed:5,size:.22,life:.3,drag:3},{count:10,colours:SMOKE,speed:1.2,up:.6,size:.6,life:.9,drag:2,grow:1.6}]},
  rocket:{glow:{colour:0xff9a30,size:1.7},bursts:[{kind:'spark',count:1,colours:FIRE,speed:.4,size:.34,life:.3},{count:1,colours:SMOKE,speed:.3,size:.4,life:.9,drag:1,grow:2}]},
  grenade:{glow:{colour:0x49d8ff,size:1.3},bursts:[{kind:'spark',count:1,colours:CYAN,speed:.1,size:.26,life:.4}]},
  digger:{glow:{colour:0xffc040,size:1.1},bursts:[{kind:'chip',count:1,colours:DUST,speed:1,size:.12,life:.4,fall:5}]},
  mortar:{glow:{colour:0xffb040,size:1.4},bursts:[{count:1,colours:SMOKE,speed:.2,size:.32,life:.8,drag:1,grow:1.6}]},
  flak:{glow:{colour:0xff5a3c,size:1.3},bursts:[{kind:'spark',count:1,colours:FIRE,speed:.2,size:.24,life:.3}]},
  pulse:{glow:{colour:0xb48cff,size:1.7},bursts:[{kind:'spark',count:1,colours:[0xd0b4ff,0x8c64ff],speed:.3,size:.3,life:.4}]},
  breaker:{glow:{colour:0xffa040,size:1.3},bursts:[{count:1,colours:SMOKE,speed:.3,size:.4,life:.8,drag:1,grow:1.6}]},
  thermite:{glow:{colour:0xff7a20,size:1.7},bursts:[{kind:'spark',count:3,colours:FIRE,speed:.7,size:.24,life:.5,fall:3}]},
  seeker:{glow:{colour:0xff5a3c,size:1.1},bursts:[{kind:'spark',count:1,colours:[0xff8a5c],speed:.1,size:.18,life:.3}]},
  siege:{glow:{colour:0xffa040,size:1.6},bursts:[{count:1,colours:SOOT,speed:.3,size:.4,life:.8,drag:1,grow:1.4}]},
  salvo:{glow:{colour:0xff9a30,size:1.3},bursts:[{kind:'spark',count:1,colours:FIRE,speed:.3,size:.3,life:.3}]},
  rail:{glow:{colour:0x6ff0ff,size:1.6},bursts:[{kind:'spark',count:2,colours:CYAN,speed:.2,size:.4,life:.5}]},
  burning:{bursts:[{kind:'spark',count:2,colours:FIRE,speed:.5,up:1.6,size:.65,life:.6,drag:.6},{count:1,colours:SOOT,speed:.3,up:1.5,size:.6,life:1.5,drag:.3,grow:1.6}]},
  fell:{bursts:[{kind:'chip',count:10,colours:[...DUST,0x8d8a98],speed:2.5,size:.5,life:1.3,fall:14,drag:.3},{count:3,colours:[0xb08a5c,0x8a6840],speed:1.4,size:1.3,life:1.3,drag:1,grow:1.2}]},
  pulseBlast:{bursts:[{kind:'spark',count:1,colours:[0xd8c4ff],speed:0,size:10,life:.22,flash:true},{kind:'spark',count:50,colours:[0xd0b4ff,0x8c64ff,0xffffff],speed:16,size:.35,life:.6,drag:2.5},{count:8,colours:SMOKE,speed:5,size:1,life:.8,drag:3,grow:1}],ring:{colour:0xb48cff,from:.3,life:.5}},
  nuke:{bursts:[{kind:'spark',count:1,colours:[0xfff4d0],speed:0,size:26,life:.6,flash:true},{kind:'spark',count:50,colours:FIRE,speed:20,up:9,size:1.2,life:1.4,fall:4,drag:1},{count:50,colours:SOOT,speed:7,up:9,size:4.5,life:3.2,drag:.9,grow:1.5}],ring:{colour:0xfff0c0,from:1,to:22,life:1.4}},
  dig:{bursts:[{kind:'chip',count:12,colours:DUST,speed:5,up:3,size:.26,life:.8,fall:11,drag:.8},{count:6,colours:[0xb08a5c,0x8a6840],speed:1.6,up:.8,size:.8,life:.9,drag:1.5,grow:1.2}]},
  exploded:{bursts:[{kind:'spark',count:1,colours:[0xffe2a0],speed:0,size:11,life:.2,flash:true},{kind:'spark',count:14,colours:FIRE,speed:5,size:2,life:.38,drag:4,grow:.8},{kind:'spark',count:34,colours:FIRE,speed:15,up:3,size:.3,life:.7,fall:12,drag:1.2},
    {kind:'chip',count:42,colours:[...DUST,0x4c5230,0x6d6a66],speed:9,up:6,size:.34,life:1.5,fall:14,drag:.4},{count:22,colours:SOOT,speed:3,up:1.8,size:1.7,life:1.7,drag:1.4,grow:1.4}],ring:{colour:0xfff0c0,from:.4,life:.45}},
  broken:{bursts:[{kind:'chip',count:16,colours:[CONCRETE,WORN,STEEL],speed:4,up:2,size:.5,life:1.6,fall:13,drag:.4},{count:6,colours:SMOKE,speed:1.5,size:1.2,life:1.1,drag:1.5,grow:1}]},
  damaged:{bursts:[{kind:'spark',count:12,colours:[0xffe08a,0xffffff],speed:4,up:1,size:.24,life:.4,fall:6}]},
  died:{bursts:[{kind:'spark',count:40,colours:CYAN,speed:2,up:3,size:.3,life:1.1,drag:1}],ring:{colour:0x9df2ff,from:.2,to:1.6,life:.8}},
  turnStarted:{ring:{colour:0xffffff,from:.3,to:2.2,life:.7}}
}
const sounds={
  jet:[{noise:1,from:500,to:1500,time:1.6,gain:.35}],
  fired:[{noise:1,from:2600,to:250,time:.35,gain:.7},{tone:'triangle',from:190,to:55,time:.28,gain:.7}],
  exploded:[{noise:1,from:1800,to:45,time:1.1,gain:1},{from:105,to:28,time:.75,gain:1}],
  pulseBlast:[{from:70,to:420,time:.4,gain:.7},{noise:1,from:3000,to:200,time:.5,gain:.5}],
  fell:[{noise:1,from:420,to:60,time:1.2,gain:.8}],
  wood:[{noise:1,from:3200,to:900,time:.6,gain:.3}],
  station:[{noise:1,from:1500,to:400,time:.12,gain:.5},{tone:'square',from:180,to:120,time:.12,gain:.15}],
  package:[{from:700,to:300,time:.5,gain:.15},{noise:1,from:300,to:80,time:.3,gain:.35,wait:.9}],
  researched:[{from:520,to:780,time:.16,gain:.25},{from:780,to:1040,time:.2,gain:.25,wait:.15}],
  nuke:[{noise:1,from:900,to:30,time:3,gain:1},{from:70,to:22,time:2.6,gain:1}],
  dig:[{noise:1,from:700,to:160,time:.22,gain:.5},{tone:'sawtooth',from:95,to:62,time:.2,gain:.22}],
  damaged:[{tone:'square',from:520,to:330,time:.12,gain:.12}],
  died:[{tone:'triangle',from:760,to:90,time:.7,gain:.35}],
  turnStarted:[{from:660,to:660,time:.09,gain:.2},{from:990,to:990,time:.14,gain:.2,wait:.1}],
  gameOver:[{from:440,to:440,time:.2,gain:.25},{from:660,to:660,time:.2,gain:.25,wait:.18},{from:880,to:880,time:.5,gain:.25,wait:.36}]
}

export default {words,icons,css,teams:TEAM,backdrop,ground,base,operator,station,hq,crate,shots,effects,sounds,map:[176,158,126],aim:{line:0xff5a1f,active:0xff8a1f}}
