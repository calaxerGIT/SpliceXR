// 2030 warfare: a training range on bright floating islands, seen through a tactical display. Looks, words and sounds only, all original.
import * as T from '../../three.module.min.js'
import {horizon} from './horizon.js'
import {BEAMS,lightwork,skyCube,softShadows,sun} from '../../light.js'
import {GLARE,castAs,detail,isCoarse,lamp,loft,meld,paint,rig,simpler,soft} from '../../shapes.js'

const TEAM=[{main:0x2c5590,light:0x5cc4e0,css:'#7fc0ea'},{main:0xa8401f,light:0xf0a040,css:'#f08a60'}]
const ARMOUR=0x4a5560, DARK=0x1d252d, STEEL=0x8b98a3, AMBER=0xffb52e
const box=(...a)=>new T.BoxGeometry(...a), tube=(a,b,h,n=8)=>new T.CylinderGeometry(a,b,h,isCoarse() ? Math.max(5,n>>1) : n), ball=(r,a=32,b=16,...c)=>new T.SphereGeometry(r,isCoarse() ? Math.max(6,a*.5) : a,isCoarse() ? Math.max(4,b*.5) : b,...c)
// Roughness, metalness and glow by colour. Everything else is matt cloth and plastic.
const PLATE=0x62656a, BLACK=0x24272b, VEST=0x5d5746, STRAP=0x3b392f, CAMO=0x4a4d3a, WOOL=0x202226, GLOVE=0x1a1c1f, LEAF=0x474d36, LEAF2=0x5d5a42, BARK=0x3a332d
const KIT=0x4b4e41, TUBE=0x50554a, LENS=0x0d1218
const CONCRETE=0x7f8385, WORN=0x606467, HAZARD=0xb8862a, LAMP=0xffd9a0
const FINISH={[CONCRETE]:[.88,0,0],[WORN]:[.92,0,0],[HAZARD]:[.6,0,0],[LAMP]:[.4,0,1.8],[STEEL]:[.32,1,0],[AMBER]:[.5,0,.9],[TEAM[0].light]:[.5,0,1.5],[PLATE]:[.4,1,0],
  [ARMOUR]:[.5,.25,0],[KIT]:[.62,0,0],[TUBE]:[.55,.2,0],[LENS]:[.08,.3,0],[DARK]:[.7,0,0],[CAMO]:[.7,0,-1],[VEST]:[.7,0,-2],[STRAP]:[.7,0,-2],[WOOL]:[.7,0,-2],[BLACK]:[.55,0,0],[GLOVE]:[.6,0,0],[LEAF]:[.7,-1,0],[LEAF2]:[.7,-1,0],[BARK]:[.7,0,0],
  [TEAM[0].main]:[.5,0,0],[TEAM[1].main]:[.5,0,0]}

const words={
  teams:['Blue Force','Red Force'],
  weapons:{rocket:'Strike Rocket',grenade:'Bounce Grenade',mortar:'Field Mortar',flak:'Flak Burst',pulse:'Pulse Charge',digger:'Breach Drone',breaker:'Wall Breaker',thermite:'Thermite Shell',seeker:'Seeker Drone',siege:'Siege Mortar',salvo:'Salvo Rack',rail:'Rail Lance'},
  armory:{title:'Armory',hint:n=>'Pick '+n+'. Win by taking out all operators or finishing the nuke',points:n=>n+' points',earned:n=>'+'+n+' points',start:'Start game',rival:name=>'vs '+name,back:'Back',always:'Always',locked:'Locked',pack:'Equip',packed:'Equipped',
    unlock:'Unlock',upgrade:'Upgrade',top:'Max level',map:'On the map',next:(n,text)=>'Tier '+'I'.repeat(n)+': '+text,level:(n,top)=>'Tier '+n+' of '+top,about:{rocket:'Explodes on contact',grenade:'Bounces, then explodes after 3 s',mortar:'Lobs over walls and cliffs',flak:'Explodes above the ground',pulse:'Throws people far, little damage',digger:'Tunnels 8 m, then explodes',breaker:'Wrecks bases, weak on people',thermite:'Sets people on fire for 2 turns',seeker:'Turns to an enemy within 7 m',siege:'Big gun, largest crater',salvo:'Big gun, five rockets at once',rail:'Big gun, straight through 5 m of rock'},
    tiers:{rocket:['faster, half the wind','bigger, stronger blast'],grenade:['stops rolling away','bigger blast and crater'],mortar:['heavy shell, hardly any wind','two shells'],flak:['wider burst','three shells'],pulse:['throws farther','wider and it hurts'],
      digger:['tunnels 13 m','stronger blast'],breaker:['a third more base damage','double crater'],thermite:['burns 3 turns','wider fire'],seeker:['sees 11 m','turns faster, hits harder'],siege:['faster, no wind','even bigger blast'],salvo:['seven rockets','stronger rockets'],rail:['through 10 m of rock','a third more damage']}},
  take:'Take',lift:'Pick up',place:'Put down',taken:(team,gun)=>team+' has the '+gun,readyBig:'Pull the big gun to aim',
  callsigns:['COBALT','RUST'],
  hud:{speed:'m/s²',wind:'to',health:'HP',dug:'DUG IN',lock:'LOCK',own:'FRIENDLY',
    fcs:{el:'ELEVATION',az:'BEARING',rng:'RANGE',tof:'FLIGHT'},
    flags:{blocked:'SHOT BLOCKED BY TERRAIN',off:'OFF THE MAP',wind:m=>'HIGH WIND DRIFT '+m+' m',masked:'NO LOS'},
    lay:{open:'Fire control',close:'Stand down',fire:'FIRE',up:'Raise the barrel',down:'Lower the barrel',left:'Turn left',right:'Turn right',more:'More charge',less:'Less charge'}},
  recon:{open:'Recon drone',spent:'The drone flies once a turn',masked:'MASKED',clear:'CLEAR',sees:(id,far,way,hidden)=>id+' '+far+' m '+way+'° '+(hidden ? 'MASKED' : 'CLEAR')},
  system:{open:'System',volume:n=>'Volume '+n+'%',quieter:'Quieter',louder:'Louder',follow:'Follow shot',lock:'Camera lock',map:'Map',crt:'Screen filter',on:'on',off:'off',
    keys:'Arrows aim, − and + charge, Shift fine, Space fires, Esc stands down. WASD walks, 1–9 weapons, Q and E operator, G fire control, R drone, M map, F follow, V lock, C centre, N sound. Wheel or pinch zooms, right drag or two fingers pan.'},
  ready:'Pull the operator to aim',
  waiting:'Opponent is planning',
  flight:'Tracking shot',
  settle:'Assessing',
  locked:'Power locked',cancel:'Cancel shot',
  wins:name=>name+' wins the exercise',
  draw:'Exercise drawn',
  pass:name=>'Pass the phone to '+name,
  dig:'Dig in, end turn',steady:'Steady',rushed:'Rushed',
  jet:'Jet pack',map:'Wrist map. Tap where to go',
  jetReady:'Tap where to fly',
  peek:{hits:list=>'Hits '+list,clear:'Hits nobody',off:'Off the map',base:'base',own:' (yours)'},
  pick:id=>'Play operator '+id,
  refused:{'already-moved':'Only before anyone has moved','dead':'Out of action','researching':'Busy in the lab','falling':'Wait for the landing','no-route':'Out of reach on foot','no-walk-left':'No steps left this turn','no-fuel':'Jet pack is empty','no-jet':'No jet pack yet','not-researched':'Research it first','has-it':'Has it already','one-a-round':'One package a round for each operator','flown':'One flight a turn','not-at-base':'Go back to your base first','base-lost':'Your base is gone','needs-arms':'Finish the weapons lab first','researched':'Already done','no-researcher':'Nobody is working there','too-far':'Too far for one flight','blocked':'Something is in the way','no-footing':'No footing there','too-soon':'Put it down on your next turn','empty':'No rounds left','carried':'Put it down first'},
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

const MONO="ui-monospace,'SF Mono',Menlo,Consolas,monospace"
const css=`
#sky{background:#0d1114;--cyan:#62d6e8;--amber:#ffb547;--red:#ff6b57;--ink:#e6eef0;--dim:#90a2a9;--panel:#0f1519d9;--edge:#5f757e66;--safeT:max(6px,env(safe-area-inset-top));--safeB:max(6px,env(safe-area-inset-bottom));--safeL:max(8px,env(safe-area-inset-left));--safeR:max(8px,env(safe-area-inset-right));font-family:${MONO};font-variant-numeric:tabular-nums;color:var(--ink)}
#sky [hidden]{display:none!important}
#sky :is(header,footer,output,strong){background:none;border-radius:0;font-family:${MONO}}
#sky button{border-radius:2px;background:var(--panel);border:1px solid var(--edge);color:var(--ink);font:600 11px ${MONO};letter-spacing:0;transition:background .12s,border-color .12s}
#sky button:focus-visible{outline:2px solid var(--cyan);outline-offset:1px}
#sky button[aria-pressed=true]{background:#3c2d10;border-color:var(--amber);color:#ffd894}
#sky button:active{background:#1d3a42}
#sky :is(strong,aside:not(:empty)){background:var(--panel);border:1px solid var(--edge);border-radius:2px;color:var(--ink);font:600 12px ${MONO}}
#sky aside:not(:empty){border-left:3px solid var(--cyan)}
#sky header{z-index:1}
#sky :is(i,aside){z-index:3}

#sky output{left:246px;right:var(--safeR);top:var(--safeT);transform:none;height:42px;box-sizing:border-box;padding:0;gap:0;display:flex;align-items:stretch;background:var(--panel);border:1px solid var(--edge);border-radius:2px;font-size:12px}
#sky header[hidden]~output{left:var(--safeL)}
#sky output>div{display:flex;align-items:center;gap:6px;padding:0 10px;border-right:1px solid var(--edge)}
#sky output>div:last-child{border:0}
#sky output small{display:block;font-size:10px;font-weight:500;color:var(--dim)}
#sky output b{font-weight:700}
#sky output .who{flex-direction:column;align-items:flex-start;justify-content:center;gap:1px;min-width:74px;border-left:3px solid var(--team)}
#sky output .who b{color:var(--team);font-size:13px}
#sky output .strip{position:relative;flex:1;min-width:90px;padding:0;overflow:hidden}
#sky .strip canvas{position:absolute;inset:0;width:100%;height:100%}
#sky .strip::before{content:"";position:absolute;z-index:1;left:50%;top:0;height:100%;border-left:1px solid var(--cyan);opacity:.55}
#sky .strip b{position:absolute;z-index:1;left:50%;top:0;transform:translateX(-50%);padding:0 5px;background:#0f1519;color:var(--cyan);font-size:12px;line-height:15px}
#sky output .clock{position:relative;min-width:30px;justify-content:center;font-size:19px;font-weight:700;color:var(--ink)}
#sky .clock::after{content:"";position:absolute;left:0;bottom:0;height:3px;width:var(--left,100%);background:var(--now,var(--cyan))}
#sky .clock.late{--now:var(--red);color:var(--red)}
#sky .wind .dial{width:20px;height:20px;color:var(--cyan)}
#sky .wind.high :is(.dial,b){color:var(--amber)}

#sky nav{left:var(--safeL);top:calc(var(--safeT) + 50px);gap:4px;transform:none}
#sky nav button{height:32px;padding:0 10px;text-align:left}
#sky nav button.spent{opacity:.5}
#sky .system{position:absolute;z-index:2;left:calc(var(--safeL) + 118px);top:calc(var(--safeT) + 50px);width:300px;max-height:calc(100% - 70px);overflow:auto;touch-action:pan-y;display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:6px;box-sizing:border-box;background:#0f1519f2;border:1px solid var(--edge);border-radius:2px}
#sky .system button{height:34px;padding:0 6px}
#sky .system .row{display:grid;grid-template-columns:34px 1fr 34px;align-items:center;text-align:center;font-size:11px}
#sky .system .row button{padding:0;font-size:16px}
#sky .system :is(.help,.rate){grid-column:1/3;margin:2px 2px 0;font:500 10.5px/1.5 ${MONO};color:var(--dim)}

#sky footer{gap:4px;padding:0;bottom:var(--safeB)}
#sky footer button{position:relative;height:46px;min-width:64px;display:grid;justify-items:center;align-content:center;gap:2px;padding:0 4px 1px;font-size:9px}
#sky footer svg{width:19px;height:19px;display:block}
#sky footer .rounds{position:absolute;right:4px;top:2px;font-size:10px;color:var(--cyan)}
#sky footer button[data-big]{border-color:#9b7a3c}
#sky footer button[aria-pressed=true] .rounds{color:var(--amber)}
#sky.testing footer{gap:3px}
#sky.testing footer button{min-width:0;width:57px;padding:0 1px 1px;font-size:8px;white-space:normal;line-height:1}
#sky strong{bottom:calc(var(--safeB) + 54px);padding:5px 12px}
#sky.aiming:not(:has(.peek.drone)) strong,#sky.manual strong{display:none}

#sky .fcs{position:absolute;left:50%;bottom:calc(var(--safeB) + 54px);transform:translateX(-50%);display:grid;grid-template-columns:96px repeat(4,auto);column-gap:14px;align-items:center;padding:5px 12px;background:var(--panel);border:1px solid var(--edge);border-radius:2px;white-space:nowrap;pointer-events:none;font-size:13px}
#sky .fcs small{display:block;font-size:9.5px;color:var(--dim)}
#sky .fcs .charge{position:relative;height:22px;border:1px solid var(--edge);background:repeating-linear-gradient(90deg,transparent 0 calc(10% - 1px),#5f757e55 calc(10% - 1px) 10%)}
#sky .charge u{position:absolute;left:0;top:0;bottom:0;background:linear-gradient(90deg,#b0782a99,#ffb547cc)}
#sky .charge b{position:absolute;inset:0;display:grid;place-items:center;font-size:12px;text-shadow:0 0 3px #000,0 0 3px #000}
#sky .fcs .alert{grid-column:1/-1;margin-top:3px;text-align:center;font-size:11px;font-weight:700;color:var(--cyan)}
#sky .fcs.bad .alert{color:var(--red)}
#sky .pad{position:absolute;z-index:1;left:var(--safeL);bottom:var(--safeB);display:grid;grid-template-columns:repeat(3,44px);grid-template-rows:repeat(3,38px);gap:2px}
#sky .pad button{padding:0;height:38px;font-size:14px;touch-action:none}
#sky .pad button:nth-child(1){grid-area:1/2}#sky .pad button:nth-child(2){grid-area:2/1}#sky .pad button:nth-child(3){grid-area:2/3}#sky .pad button:nth-child(4){grid-area:3/2}
#sky .load{position:absolute;z-index:1;right:var(--safeR);bottom:var(--safeB);display:grid;grid-template-columns:52px 52px;gap:4px}
#sky .load button{height:40px;padding:0;font-size:18px;touch-action:none}
#sky .load .shoot{grid-column:1/3;height:46px;font-size:15px;font-weight:700;background:#8d2f20;border-color:var(--red);color:#fff}
#sky .load .leave{grid-column:1/3;height:30px;font-size:11px}
#sky.manual :is(.stick,.grab,.labopen){display:none}

#sky .lock{position:absolute;left:0;top:0;pointer-events:none;box-sizing:border-box;color:var(--amber);font:700 10px ${MONO};text-align:center;padding-top:100%;line-height:16px;white-space:nowrap;text-shadow:0 0 3px #000,0 0 3px #000;
 --c:linear-gradient(currentColor,currentColor);background:var(--c) 0 0/28% 2px,var(--c) 0 0/2px 28%,var(--c) 100% 0/28% 2px,var(--c) 100% 0/2px 28%,var(--c) 0 100%/28% 2px,var(--c) 0 100%/2px 28%,var(--c) 100% 100%/28% 2px,var(--c) 100% 100%/2px 28%;background-repeat:no-repeat}
#sky .tick{position:absolute;left:0;top:0;margin:-17px 0 0 5px;pointer-events:none;font:600 10px ${MONO};color:#d5f4fa;text-shadow:0 0 3px #000,0 0 3px #000}
#sky .finder{position:absolute;left:0;top:0;margin:16px 0 0 14px;padding:3px 7px;pointer-events:none;white-space:pre;background:var(--panel);border-left:2px solid var(--cyan);font:600 11px ${MONO}}
#sky .finder.masked{border-color:var(--amber)}

#sky .squad{position:absolute;right:var(--safeR);top:calc(var(--safeT) + 148px);width:150px;display:grid;grid-template-columns:repeat(4,1fr);gap:3px}
#sky .squad button{position:relative;height:34px;padding:0 0 5px;font-size:12px;border-color:var(--team);overflow:hidden}
#sky .squad button[aria-pressed=true]{background:var(--team);color:#0d1114;border-color:#fff}
#sky .squad button:disabled:not([aria-pressed=true]){opacity:.4}
#sky .squad u{position:absolute;left:0;bottom:0;height:4px;background:var(--team);text-decoration:none}
#sky .squad button[aria-pressed=true] u{background:#0d1114}
#sky .wrist{position:absolute;right:var(--safeR);top:calc(var(--safeT) + 50px);width:150px;aspect-ratio:5/3;box-sizing:border-box;border:1px solid var(--edge);border-radius:2px;background:#0b1013d9;overflow:hidden;cursor:pointer}
#sky .wrist canvas{width:100%;height:100%}
#sky .peek{position:absolute;left:var(--safeL);top:calc(var(--safeT) + 50px);width:min(236px,38vw);height:150px;border:1px solid var(--amber);pointer-events:none}
#sky .peek.drone{border-color:var(--cyan)}
#sky .peek.off{background:#0f1519d9}
#sky .peek b{position:absolute;left:0;right:0;bottom:0;padding:3px 6px;background:#0f1519d0;font:600 11px ${MONO};text-align:left}
#sky.aiming :is(nav,.tag){visibility:hidden}
#sky .drop{position:absolute;z-index:2;right:var(--safeR);bottom:var(--safeB);width:92px;height:92px;box-sizing:border-box;display:grid;place-items:center;text-align:center;padding:12px;border:1px solid var(--red);border-radius:50%;background:#1a0f0dcc;color:#ffb8a6;font:600 12px/1.2 ${MONO};pointer-events:none}
#sky .drop.over{background:#c2402c;color:#fff}
#sky .stick{position:absolute;z-index:1;left:var(--safeL);bottom:var(--safeB);width:96px;height:96px;box-sizing:border-box;border:1px solid #62d6e866;border-radius:50%;background:radial-gradient(circle,#0f151955 45%,#0f1519b0);touch-action:none;transition:opacity .2s}
#sky .stick b{position:absolute;inset:29px;border-radius:50%;background:#7fa9b3;border:1px solid #d5f4fa;pointer-events:none}
#sky .stick.off{opacity:.25}
#sky .grab{position:absolute;right:var(--safeR);bottom:calc(var(--safeB) + 54px);height:40px;border-color:var(--amber)}
#sky .labopen{position:absolute;right:var(--safeR);bottom:calc(var(--safeB) + 100px);height:40px;border-color:var(--cyan);color:var(--cyan)}

#sky .mark{position:absolute;left:0;top:0;width:58px;margin:-32px 0 0 -29px;pointer-events:none;color:var(--team);font:700 11px ${MONO};text-align:center;text-shadow:0 0 2px #000,0 0 3px #000,0 0 3px #000}
#sky .mark u{display:block;height:6px;margin-top:2px;padding:1px;border:1px solid #0d1114;outline:1px solid var(--team);background:#0d1114cc;text-decoration:none}
#sky .mark u::before{content:"";display:block;height:100%;width:var(--health);background:var(--team)}
#sky .mark.dug u{outline:2px solid #dfe7ea}
#sky .mark s{display:block;height:3px;margin-top:2px;width:0;background:var(--amber);box-shadow:0 0 0 1px #0d1114cc}
#sky .mark:not(.now) s{visibility:hidden}
#sky .mark::after{content:attr(data-far);display:block;white-space:nowrap;margin:1px -30px 0;font-size:10px;font-weight:600;color:#d5f4fa}
#sky .mark.now{color:#fff}
#sky .mark em{position:absolute;left:-20px;right:-20px;bottom:100%;color:#ffd27a;font-size:15px;font-style:normal}
#sky .mark.base{width:78px;margin-left:-39px}
#sky .tag{position:absolute;left:0;top:0;width:100px;margin:-14px 0 0 -50px;pointer-events:none;color:var(--team,#fff);font:600 10px ${MONO};text-align:center;text-shadow:0 0 3px #000,0 0 3px #000}

#sky .armory{position:absolute;inset:0;padding:calc(var(--safeT) + 52px) max(10px,env(safe-area-inset-right)) max(8px,env(safe-area-inset-bottom)) max(10px,env(safe-area-inset-left));box-sizing:border-box;display:flex;flex-direction:column;gap:8px;overflow:auto;touch-action:pan-y;background:#0d1114ec;font:600 12px ${MONO}}
#sky .top{display:flex;align-items:center;gap:8px}
#sky .top>b{flex:1;font-size:16px}
#sky .top small{display:block;font-size:11px;font-weight:400;color:var(--dim)}
#sky .purse{color:var(--amber);font-size:14px}
#sky .armory .start{background:var(--amber);color:#14100a}
#sky .card{display:flex;flex-direction:column;justify-content:space-between;gap:4px;padding:8px;border:1px solid var(--edge);border-radius:2px;background:var(--panel)}
#sky .cards{display:grid;gap:8px;flex:1;grid-template-columns:repeat(4,1fr);grid-auto-rows:minmax(122px,1fr);min-height:0;overflow-y:auto;touch-action:pan-y}
#sky .card .perk{color:var(--amber)}
#sky .card.locked :is(.name,p){opacity:.6}
#sky .name{display:flex;align-items:center;gap:6px}
#sky .name svg{width:22px;height:22px;flex:none}
#sky .name b{flex:1}
#sky .level{color:var(--amber);letter-spacing:1px}
#sky .card p{margin:0;font-size:11px;font-weight:400}
#sky .row{display:grid;grid-template-columns:1fr 1.25fr;gap:6px}
#sky .row button{height:38px;padding:0 4px;font-size:11px}
#sky.packing :is(nav,output,strong,footer,.wrist,.squad,.stick,.grab,.labopen,.lab,.mark,.tag,.scan,.system,.fcs,.finder){display:none!important}
#sky .lab{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(720px,calc(100vw - 16px));grid-template-columns:1fr 1fr;box-sizing:border-box;padding:8px;display:grid;gap:5px;max-height:calc(100vh - 12px);overflow:auto;background:#0f1519f2;border:1px solid var(--edge);border-radius:2px;font:600 12px ${MONO};z-index:2}
#sky .lab .top{grid-column:1/3}
#sky .lab .drops{grid-column:1/3;display:flex;gap:4px;align-items:center;margin-top:5px}
#sky .lab .card .drops button{min-width:0;flex:1;height:36px;padding:0}
#sky .lab .card{padding:5px 8px;display:grid;grid-template-columns:1fr auto;align-items:center}
#sky .lab .card button{grid-row:1/3;grid-column:2;min-width:96px}

#sky::after{content:"";position:absolute;inset:0;pointer-events:none;background:radial-gradient(ellipse at 50% 48%,transparent 58%,#070a0c70)}
#sky .crt{position:absolute;inset:0;z-index:2;pointer-events:none;background:repeating-linear-gradient(#0000 0 2px,#00000026 2px 3px),radial-gradient(ellipse at center,transparent 45%,#00000059)}
#sky .scan{position:absolute;inset:0;pointer-events:none;overflow:hidden}
#sky .scan b{position:absolute;top:27%;left:50%;transform:translateX(-50%);padding:8px 22px;white-space:nowrap;border:solid var(--team);border-width:1px 0;background:#0f1519e6;color:var(--team);font:700 18px ${MONO};animation:show 1.5s both}
@keyframes show{0%{opacity:0}12%,75%{opacity:1}100%{opacity:0}}
@media(max-width:719px){
 #sky output,#sky header[hidden]~output{left:var(--safeL);top:calc(var(--safeT) + 50px)}
 #sky header[hidden]~output{top:var(--safeT)}
 #sky output>div{padding:0 7px}
 #sky output .who{min-width:0}
 #sky .score{font-size:11px}
 #sky :is(nav,.wrist,.peek,.system){top:calc(var(--safeT) + 100px)}
 #sky .wrist,#sky .squad{width:136px}
 #sky .squad{top:calc(var(--safeT) + 190px)}
 #sky .peek{width:calc(50vw - 40px)}
 #sky .system{left:var(--safeL);top:calc(var(--safeT) + 290px);max-height:calc(100% - 420px)}
}
@media(max-width:600px){
 #sky .cards{grid-template-columns:1fr 1fr}#sky .top{flex-wrap:wrap}#sky .top>b{flex-basis:100%}#sky .top .purse{flex:1}#sky .armory .row button{height:34px}#sky .armory .row{grid-template-columns:1fr}#sky .name b{font-size:11px}
 #sky footer{flex-wrap:wrap;justify-content:center;box-sizing:border-box;width:min(100vw - 8px,372px)}
 #sky footer button,#sky.testing footer button{width:calc(20% - 4px);min-width:0;padding:0 1px}
 #sky .fcs{grid-template-columns:70px repeat(4,auto);column-gap:9px;padding:5px 8px;font-size:11px}
 #sky .fcs .charge b{font-size:11px}
 #sky :is(strong,.fcs){bottom:calc(var(--safeB) + 102px)}
 #sky.testing :is(strong,.fcs){bottom:calc(var(--safeB) + 152px)}
 #sky :is(.stick,.drop,.pad,.load){bottom:calc(var(--safeB) + 166px)}
 #sky.testing :is(.stick,.drop,.pad,.load){bottom:calc(var(--safeB) + 216px)}
 #sky .grab{bottom:calc(var(--safeB) + 270px)}#sky.testing .grab{bottom:calc(var(--safeB) + 320px)}
 #sky .labopen{bottom:calc(var(--safeB) + 316px)}#sky.testing .labopen{bottom:calc(var(--safeB) + 366px)}
}
@media(max-width:430px){#sky output .strip{min-width:60px}#sky .windfrom,#sky .wind small{display:none}}
`

const SKY={high:0x3f5870,middle:0x8b979f,low:0xc9b792,under:0x8d8474,lit:0xfff0d6,shade:0x6a7480}, BEAM=.55     // a hazy, dusty afternoon
// How the light is shared out. The environment map and the hemisphere light are both sky light, so when one is up the
// other is down: Lambert ground (low) cannot use the map, and standard ground (medium, high) takes most of it from there.
const LIGHT={low:{sky:2.6,map:.12},medium:{sky:.5,map:1},high:{sky:.5,map:1}}
function backdrop(scene, renderer) {
  renderer.toneMapping=T.ACESFilmicToneMapping
  renderer.toneMappingExposure=1.5
  renderer.shadowMap.enabled=true
  renderer.shadowMap.type=T.PCFShadowMap
  renderer.shadowMap.autoUpdate=false
  scene.fog=new T.Fog(0xc0b08f,18,120)
  const lamp0=new T.DirectionalLight(0xffdcae,3.1)
  const middle=new T.Vector3(0,15,0), box=new T.Vector3()
  lamp0.position.set(-4,8.5,8).normalize().multiplyScalar(60).add(middle)
  lamp0.target.position.copy(middle)
  const hemisphere=new T.HemisphereLight(0xcfd0c8,0x6b5a44,1)
  scene.add(lamp0,lamp0.target,hemisphere)
  // The shadow camera is fitted to the islands once and never moves, so shadows do not crawl.
  const cast=lamp0.shadow.camera
  cast.position.copy(lamp0.position)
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
  lamp0.shadow.mapSize.set(1536,1536)
  lamp0.shadow.bias=-.0006
  lamp0.shadow.normalBias=.05
  softShadows(fit.right-fit.left,fit.far-fit.near,1536)
  sun.sunWay.value.copy(lamp0.position).sub(middle).normalize()
  sun.beamMatrix.value=lamp0.shadow.matrix
  const picture=skyCube(renderer,SKY)
  const dome=new T.Mesh(ball(125,24,16),new T.ShaderMaterial({side:T.BackSide,depthWrite:false,fog:false,uniforms:lightwork({sky:{value:picture.texture},steps:{value:5}}),
    vertexShader:'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`varying vec3 d;uniform samplerCube sky;uniform float steps;${BEAMS}
      void main(){vec3 n=normalize(d);float s=max(0.,dot(n,sunWay));
      vec3 c=textureCube(sky,n).rgb+sunTint*smoothstep(.99935,.99965,s)*22.+haze(cameraPosition,cameraPosition+n*52.,steps,gl_FragCoord.xy);gl_FragColor=vec4(c,1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`}))
  dome.renderOrder=1                           // after the ground, so only the sky that shows is painted
  const maker=new T.PMREMGenerator(renderer), map=maker.fromCubemap(picture.texture)      // the same sky blurred, for reflections and soft light
  maker.dispose()
  scene.environment=map.texture
  scene.add(dome)
  // Clouds: one puffy shape drawn many times in a single call, unlit, drifting round the islands.
  const puff=meld([[0,0,0,1],[1.15,-.15,.2,.78],[-1.2,-.1,-.1,.82],[.45,.5,-.2,.7],[-.5,.4,.3,.62]].map(([x,y,z,r])=>
    [new T.IcosahedronGeometry(r,1),0xffffff,[x,y*.7,z],[0,0,0],[1,.72,.85]]),null).geometry
  const shade=puff.attributes.color, top=new T.Color(0xd3c8b2), base=new T.Color(0x978b78), mixed=new T.Color()
  for (let i=0;i<shade.count;i++) mixed.lerpColors(base,top,T.MathUtils.smoothstep(puff.attributes.position.getY(i),-.6,.45)).toArray(shade.array,i*3)
  const clouds=new T.InstancedMesh(puff,new T.MeshBasicMaterial({vertexColors:true,fog:false,transparent:true,opacity:.93,toneMapped:false}),7)
  const ring=new T.Group(), m=new T.Matrix4(), q=new T.Quaternion(), up=new T.Vector3(0,1,0)
  for (let i=0;i<clouds.count;i++) {        // below the islands only: the ones above are in the sky picture
    const a=i*2.39996, below=true, r=30+i*6, size=5+i%4
    m.compose(new T.Vector3(Math.cos(a)*r,below ? -14-(i*7%9) : 4+(i*17%34),Math.sin(a)*r),q.setFromAxisAngle(up,-a+Math.PI/2),new T.Vector3(size*1.3,size,size))
    clouds.setMatrixAt(i,m)
  }
  clouds.frustumCulled=false
  ring.add(clouds)
  scene.add(ring)
  const far=horizon(scene)
  return {
    move(camera,dt,wind) {
      dome.position.copy(camera.position)
      sun.beamMap.value=lamp0.shadow.map?.texture ?? null
      if (!sun.beamMap.value) sun.beam.value=0
      else if (lamp0.castShadow) sun.beam.value=BEAM
      far.move(dt,wind)
      ring.rotation.y+=dt*.004
    },
    level(name) {
      lamp0.castShadow=name!=='low'
      hemisphere.intensity=LIGHT[name].sky
      far.level(name,renderer.getPixelRatio())
      scene.environment=name==='low' ? null : map.texture
      scene.traverse(o=>{if (o.material?.isMeshStandardMaterial) o.material.envMapIntensity=LIGHT[name].map})
      sun.beam.value=name==='low' ? 0 : BEAM
      dome.material.uniforms.steps.value=name==='high' ? 10 : 5
      renderer.shadowMap.needsUpdate=true
    },
    dispose() {
      map.dispose()
      picture.dispose()
      sun.beamMap.value=null
      sun.beam.value=0
      lamp0.dispose()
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
      lamp(s.uniforms)
      if (fine) lightwork(s.uniforms)
      s.vertexShader=s.vertexShader.replace('#include <common>','#include <common>\nattribute float depth,ao,burn;attribute vec3 way;varying vec3 baked;varying vec3 trod;varying vec3 at;varying vec3 up;')
        .replace('#include <begin_vertex>','#include <begin_vertex>\nbaked=vec3(depth,ao,burn);trod=way;at=position;up=normal;')
      s.fragmentShader=s.fragmentShader.replace('#include <common>',`#include <common>
        ${fine ? '#define FINE\nuniform sampler2DArray detail;' : ''}
        ${pbr ? '#define SHINE' : ''}
        ${GLARE}
        ${fine ? BEAMS : ''}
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
          vec2 r=vec2(fract(along/.75)-.5,(b-2.5)/.75);if(length(r)<.075&&abs(up.y)<.4)c=vec3(.26,.11,.05);}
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
        .replace('#include <emissivemap_fragment>','totalEmissiveRadiance+=diffuseColor.rgb*lit(at);')
        .replace('#include <opaque_fragment>','#include <opaque_fragment>\n'+(fine ? `gl_FragColor.rgb+=haze(cameraPosition,at,${pbr ? '10.' : '5.'},gl_FragCoord.xy);` : ''))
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
  const pillow=(w,h,d)=>{                             // a filled sandbag: a coarse ball pressed towards a box
    const g=new T.SphereGeometry(1,8,5), p=g.attributes.position, press=v=>Math.sign(v)*Math.abs(v)**.42
    g.rotateY(Math.PI/8)
    for (let i=0;i<p.count;i++) p.setXYZ(i,press(p.getX(i))*w/2,press(p.getY(i))*h/2,press(p.getZ(i))*d/2)
    g.computeVertexNormals()
    return g
  }
  const crown=(size,x,y,r,fine=1)=>[leaves(r,fine),size%3 ? LEAF : LEAF2,[x,y,size%2 ? r*.35 : -r*.4],[size,size*2,0],[1,.8,1]]
  return {
    wall:[...wall,...stripes],
    vent:[...wall,[soft(1.1,.8,.1,.03),DARK,[0,-1.25,.34]],...[0,1,2,3].map(i=>[box(1,.06,.12),STEEL,[0,-.98-i*.18,.37],[.5,0,0]]),[box(.7,.07,.04),LAMP,[.75,-2.5,.34]]],
    door:[...wall,[soft(1.9,2,.16,.04),DARK,[0,-1.85,.32]],[soft(.84,1.84,.12,.03),ARMOUR,[-.44,-1.85,.38]],[soft(.84,1.84,.12,.03),ARMOUR,[.44,-1.85,.38]],
      [box(.8,.14,.03),HAZARD,[-.44,-1.5,.44]],[box(.8,.14,.03),HAZARD,[.44,-1.5,.44]],[box(1.5,.08,.06),LAMP,[0,-.78,.38]]],
    rib:[[soft(.6,3.1,1.7,.08),CONCRETE,[0,-1.95,-.35]],[soft(.7,.26,1.8,.05),WORN,[0,-.42,-.32]],[soft(.54,1.5,.9,.08),WORN,[0,-3.6,-.35],[-.5,0,0]],[box(.12,.5,.03),LAMP,[0,-1.2,.51]]],
    lamp:[[soft(1.7,1.5,1.3,.1,1.15),CONCRETE,[0,-1.5,-.45]],[soft(1.1,.24,.08,.03),DARK,[0,-1.5,.2]],[box(.94,.13,.04),LAMP,[0,-1.5,.245]]],
    // a corner block with heavy cables that sag to the next anchor
    cable:[[soft(1.5,1.1,1.5,.08),CONCRETE,[0,-.95,-.3]],[soft(.36,.42,.12,.03),PLATE,[0,-.9,.46]],[tube(.05,.05,.08,8),DARK,[0,-.9,.53],flat],
      ...[0,1,2].map(i=>[new T.TorusGeometry(1.05+i*.13,.055,6,14,Math.PI),BLACK,[1.05+i*.05,-1.15-i*.08,.38-i*.1],[Math.PI,0,0],[1,1.25,1]]),[soft(.7,.6,1.1,.06),WORN,[2.15,-1.15,-.15]]],
    scaffold:[...[-1.2,0,1.2].flatMap(x=>[rail(x,-4.6,-.5,.35),rail(x,-4.6,-.5,1.25)]),
      ...[-1.5,-2.9,-4.3].flatMap(y=>[[box(2.6,.07,1.05),ARMOUR,[0,y,.8]],[box(2.6,.05,.05),STEEL,[0,y+.8,1.25]],[box(2.6,.05,.05),HAZARD,[0,y+.42,1.25]]]),
      ...[-1.2,0,1.2].flatMap(x=>[-1.4,-2.8].map(y=>[box(.06,.06,1.6),STEEL,[x,y,.1]])),
      [box(.05,1.85,.05),STEEL,[-.6,-2.2,1.27],[0,0,.7]],[box(.05,1.85,.05),STEEL,[.6,-3.6,1.27],[0,0,-.7]],[soft(.4,.34,.4,.04),HAZARD,[-.8,-2.68,.75]]],
    column:[[tube(.62,.8,1.4,9),CONCRETE,[0,.2,0]],[tube(.5,.62,2.2,9),CONCRETE,[0,-1.4,0]],[tube(.68,.68,.22,9),STEEL,[0,-.55,0]],[tube(.36,.5,.5,12),DARK,[0,-2.7,0]],[tube(.24,.3,.14,12),LAMP,[0,-3,0]]],
    barrier:[[soft(1.95,1,1.3,.09,.82),CONCRETE,[0,.44,0]],[box(1.2,.05,.012),WORN,[0,.62,.535],[-.12,0,0]],[box(1.2,.05,.012),WORN,[0,.62,-.535],[.12,0,0]]],
    // three rows of sandbags, a stack of ammunition crates, and a tall concrete screen with a steel plate
    bags:[0,1,2].flatMap(row=>[-1,0,1].slice(row%2).map(i=>[pillow(.7,.4,1.06-row*.12),i%2 ? 0x716a55 : 0x625c4a,[(i-(row%2 ? .5 : 0))*.68,.14+row*.37,0],[0,(i+row)*.09,0]])),
    crate:[[soft(1.62,.7,1.62,.05),ARMOUR,[0,.32,0]],[soft(1.3,.6,1.2,.05),STEEL,[.08,.95,-.05],[0,.2,0]],...[-.45,.45].map(x=>[box(.1,.72,1.66),DARK,[x,.33,0]]),[box(1.0,.1,1.24),HAZARD,[.08,1.05,-.05],[0,.2,0]]],
    screen:[[soft(3,1.75,.96,.07,.86),CONCRETE,[0,.7,0]],[soft(3.1,.3,1.3,.05),WORN,[0,.08,0]],...[-1,1].flatMap(k=>[[box(1.3,.7,.04),PLATE,[-.5,.95,k*.47]],[box(.9,.06,.05),HAZARD,[.75,1.2,k*.46]]])],
    tree:[[loft([[1.15,.05,.05,.08],[.8,.07,.07,.02],[.4,.09,.09,-.03],[0,.15,.15],[-.2,.2,.2]],.04,8),BARK,[0,0,0]],[loft([[.4,.03,.03,.34],[.2,.04,.04,.16],[0,.06,.06]],0,6),BARK,[0,.72,0]],
      crown(1,.1,1.55,.5),crown(2,-.3,1.35,.4),crown(3,.45,1.3,.38,1),crown(4,.05,1.9,.36,1),crown(5,-.15,1.4,.42,1),crown(6,.28,1.65,.36,1)],
    // what fire leaves of a tree or a bush
    char:[[loft([[1.1,.03,.03,.1],[.8,.05,.05,.02],[.4,.08,.08,-.03],[0,.14,.14],[-.2,.19,.19]],.05,7),BLACK,[0,0,0]],[loft([[.45,.015,.015,.36],[.2,.03,.03,.16],[0,.05,.05]],0,5),BLACK,[0,.6,0]],[loft([[.4,.015,.015,-.3],[.2,.03,.03,-.14],[0,.04,.04]],0,5),BLACK,[0,.75,0]]],
    bush:[crown(1,0,.2,.27,1),crown(2,.21,.15,.22,1),crown(3,-.2,.13,.22,1)]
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
    for (const {kind,x,y,z,turn} of plan.blocks) add(kind==='wall' ? 'screen' : kind,x,y,z,[0,turn,0],[x,y+.3,z])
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
    many.castShadow=!['bush','char','bags','crate','screen','barrier'].includes(kind)      // small and many, or round ground that casts the same shadow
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

// An operator with a real figure: camouflage cloth with folds, plate carrier, high-cut helmet with goggles, armour in the
// team colour, a slim jet pack and a shoulder launcher. 1.6 m tall and 0.4 m to each side, the size that shots hit.
// One mesh on nine bones, so that knees, waist and head move and a soldier costs a single draw call.
const HIP=.783, KNEE=.45, ARMS=[-.24,1.235,-.005]
const BONES=[[-1,0,.8,0],[0,0,.86,0],[1,0,1.33,0],[1,...ARMS],...[-1,1].flatMap((s,i)=>[[0,s*.085,HIP,0],[4+i*2,s*.102,KNEE,0]])]
const calm=matchMedia('(prefers-reduced-motion: reduce)'), bodies=new Map()
function figure(team, cloth) {
  const {main,light}=TEAM[team], lean=[Math.PI/2,0,0], ease=(a,b,v)=>{v=Math.max(0,Math.min(1,(v-a)/(b-a)));return v*v*(3-2*v)}
  const hang=(bone,parts,[x,y,z]=[0,0,0])=>parts.map(([g,c,at,turn=[0,0,0],size=[1,1,1],own])=>[g,c,[at[0]+x,at[1]+y,at[2]+z],turn,size,own??bone])
  const waist=v=>[0,1,ease(.8,.98,v.y)], collar=v=>[1,2,ease(1.26,1.35,v.y)]
  const pouch=(x,y,z,w=.07,h=.11,turn=0,d=.042)=>[[soft(w,h,d,.013),VEST,[x,y,z],[0,turn,0]],[soft(w*1.03,h*.4,d+.008,.011),VEST,[x,y+h*.32,z],[0,turn,0]],[soft(w*.3,h*.16,d+.016,.004),STRAP,[x,y+h*.14,z],[0,turn,0]]]
  const trunk=[
    [loft([[1.325,.068,.068],[1.275,.1,.08,0,-.01],[1.235,.158,.094,0,-.012],[1.17,.182,.108,0,-.008],[1.05,.166,.108],[.93,.138,.096],[.84,.142,.1],[.76,.156,.11],[.69,.14,.1]],.014,18),CAMO,[0,0,0],undefined,undefined,waist],
    [loft([[1.35,.066,.07,0,.008],[1.315,.082,.084,0,.004],[1.28,.094,.092],[1.25,.085,.08]],.06,14),WOOL,[0,0,0],undefined,undefined,collar],
    // plate carrier: front and back, cut away at the shoulders, side straps, webbing and a flat admin panel
    [soft(.255,.2,.058,.024,.98),VEST,[0,1.02,.098]],[soft(.205,.13,.05,.022,.84),VEST,[0,1.15,.092],[-.08,0,0]],[soft(.27,.32,.055,.024,.9),VEST,[0,1.07,-.098]],
    ...[-1,1].flatMap(s=>[[soft(.035,.13,.19,.014),STRAP,[s*.153,.985,0]],[soft(.044,.03,.1,.008),VEST,[s*.157,1.01,0]],
      [loft([[.12,.026,.009],[.05,.029,.015],[-.06,.029,.014],[-.12,.026,.009]],0,10),VEST,[s*.09,1.243,.0],[Math.PI/2,0,s*.1]],[soft(.026,.03,.012,.004),PLATE,[s*.083,1.2,.113],[-.35,0,0]]]),
    ...[1.045,1.015,.985,.955].map(y=>[soft(.245,.011,.008,.003),STRAP,[0,y,.128]]),
    [soft(.13,.062,.014,.006),KIT,[0,1.155,.121],[-.08,0,0]],[soft(.05,.026,.008,.003),main,[-.032,1.163,.13],[-.08,0,0]],[soft(.045,.026,.008,.003),STRAP,[.034,1.163,.13],[-.08,0,0]],
    // three magazines in open pouches
    ...[-.078,0,.078].flatMap(x=>[[soft(.066,.1,.036,.01),VEST,[x,.965,.146]],[soft(.052,.05,.024,.008),BLACK,[x,1.03,.147]],[soft(.07,.018,.04,.006),STRAP,[x,.985,.147]]]),
    // radio, its aerial and a cable to the headset; a torch and shears on the other side
    [soft(.046,.11,.034,.01),BLACK,[.132,1.1,.105],[0,.35,0]],[tube(.004,.005,.2,6),BLACK,[.142,1.25,.1],[.08,0,-.08]],[tube(.009,.009,.022,8),PLATE,[.142,1.163,.1]],
    [loft([[.1,.005,.005,.02,.02],[.03,.005,.005,.03,.06],[-.06,.005,.005,.02,.05],[-.12,.005,.005,-.02,.02]],0,6),BLACK,[.09,1.2,.07]],
    [tube(.012,.015,.07,10),BLACK,[-.13,1.15,.1],[-.1,0,.1]],[tube(.011,.011,.006,10),light,[-.134,1.113,.104],[-.1,0,.1]],
    // jet pack: a slim shell, two canisters with nozzles, a light strip
    [soft(.17,.32,.07,.028,.92),KIT,[0,1.09,-.16]],[soft(.1,.2,.03,.012),TUBE,[0,1.11,-.2]],[soft(.012,.15,.008,.003),light,[0,1.11,-.217]],[soft(.19,.03,.05,.01),STRAP,[0,1.0,-.165]],
    ...[-1,1].flatMap(s=>[[loft([[.17,.016,.016],[.155,.034,.034],[.12,.04,.04],[-.1,.04,.04],[-.13,.03,.03],[-.15,.024,.024]],0,14),PLATE,[s*.085,1.05,-.185]],[tube(.041,.041,.016,14),BLACK,[s*.085,1.12,-.185]],[tube(.041,.041,.012,14),main,[s*.085,.985,-.185]],
      [tube(.022,.036,.06,12),BLACK,[s*.085,.875,-.185]],[tube(.007,.007,.16,6),BLACK,[s*.045,1.2,-.19],[0,0,s*.5]]])
  ]
  const hips=[
    [loft([[.822,.153,.112],[.8,.158,.116],[.775,.157,.114]],0,18,1),STRAP,[0,0,0]],[soft(.055,.04,.014,.006),BLACK,[0,.798,.118]],
    ...pouch(-.158,.755,.045,.06,.1,-1.1),...pouch(.158,.755,.045,.06,.1,1.1),...pouch(-.075,.765,-.128,.08,.09,Math.PI),...pouch(.08,.765,-.126,.07,.1,Math.PI),
    [tube(.022,.022,.09,10),KIT,[.158,.76,-.055],[0,0,.1]],[soft(.03,.05,.03,.008),BLACK,[-.1,.765,.112],[0,-.4,0]]
  ]
  const head=hang(2,[
    [new T.SphereGeometry(.09,12,10),WOOL,[0,1.418,.006],[0,0,0],[.92,1.14,1.05]],
    // a high-cut shell with a brim, a cover with a counterweight, side rails, ear cups
    [new T.SphereGeometry(.113,24,10,0,Math.PI*2,0,Math.PI*.5),KIT,[0,1.448,-.004],[-.1,0,0],[.96,1.06,1.12]],
    [loft([[.008,.108,.125],[0,.1115,.13],[-.022,.111,.129],[-.03,.106,.122]],0,24,1),KIT,[0,1.452,-.004],[-.1,0,0]],
    [soft(.034,.012,.15,.005),STRAP,[0,1.566,-.01],[-.04,0,0]],[soft(.045,.05,.014,.006),main,[0,1.485,-.126],[.32,0,0]],[soft(.06,.04,.03,.01),STRAP,[0,1.44,-.13]],
    [soft(.05,.045,.022,.008),BLACK,[0,1.515,.116],[-.5,0,0]],[soft(.028,.022,.03,.006),PLATE,[0,1.522,.13],[-.4,0,0]],
    ...[-1,1].flatMap(s=>[[soft(.01,.018,.12,.004),BLACK,[s*.109,1.468,.004],[-.1,0,0]],[soft(.008,.042,.06,.004),main,[s*.107,1.505,-.03],[-.1,0,s*.32]],
      [loft([[.04,.013,.024],[.022,.021,.034],[-.02,.021,.034],[-.042,.013,.022]],0,14),KIT,[s*.095,1.405,-.002]],[soft(.01,.035,.03,.005),BLACK,[s*.116,1.405,-.002]],
      [tube(.009,.01,.04,10),BLACK,[s*.118,1.482,.05],lean],[tube(.008,.008,.004,10),light,[s*.118,1.482,.072],lean],
      [soft(.007,.07,.012,.003),STRAP,[s*.075,1.365,.05],[.35,0,-s*.35]]]),
    // goggles: a dark curved lens in a frame, a thin display line at its lower edge, and a cloth mask
    [loft([[.03,.078,.046],[.024,.086,.055],[-.02,.086,.056],[-.03,.076,.048]],0,20,1),BLACK,[0,1.428,.045]],[loft([[.02,.074,.053],[.016,.079,.0585],[-.014,.079,.0595],[-.02,.072,.054]],0,20,1),LENS,[0,1.429,.046]],
    [soft(.07,.004,.006,.002),light,[0,1.414,.1045]],
    [loft([[.03,.066,.05],[0,.064,.056],[-.03,.052,.048],[-.045,.03,.03]],.03,14),STRAP,[0,1.372,.04]],[soft(.045,.02,.014,.006),BLACK,[0,1.365,.094],[.15,0,0]],
    [loft([[.02,.004,.004,.012,-.05],[0,.004,.004,.012,-.02],[-.03,.004,.004,-.004,.02],[-.035,.006,.006,-.03,.035]],0,6),BLACK,[.09,1.398,.05]]
  ])
  const legs=[-1,1].flatMap((side,i)=>{
    const thigh=4+i*2, shin=thigh+1, bend=v=>[thigh,shin,ease(KNEE+.05,KNEE-.05,v.y)], tilt=x=>[x[0]||0,x[1]||0,(x[2]||0)+side*.03]
    const top=[
      [loft([[.03,.076,.09],[-.06,.087,.098],[-.17,.08,.088,0,.004],[-.27,.066,.073,0,.008],[-.33,.06,.067,0,.01],[-.4,.061,.073,0,-.002],[-.5,.059,.07,0,-.01],[-.58,.053,.06],[-.63,.056,.062]],.045,14),CAMO,[0,0,0],[0,0,0],[1,1,1],bend],
      // a holster on one thigh, a dump pouch on the other
      ...(side<0 ? [[soft(.03,.15,.075,.012),KIT,[side*.092,-.15,.01],[.06,0,0]],[soft(.028,.07,.045,.01),BLACK,[side*.094,-.06,.0],[.35,0,0]]] : [[soft(.045,.12,.1,.018),VEST,[side*.088,-.14,0]],[soft(.05,.04,.104,.012),VEST,[side*.09,-.09,0]]]),
      ...[-.1,-.185].map(y=>[loft([[.011,.0885,.099],[-.011,.087,.097]],0,16,1),STRAP,[0,y,.002]])
    ]
    const low=[
      [loft([[.062,.036,.018],[.04,.05,.03],[-.02,.052,.032],[-.055,.036,.016]],0,14),KIT,[0,-.33,.056],[-.08,0,0]],[soft(.05,.05,.014,.006),BLACK,[0,-.335,.088],[-.08,0,0]],
      [loft([[.009,.066,.073],[-.009,.065,.072]],0,14,1),STRAP,[0,-.375,.004]],
      [loft([[-.57,.055,.062],[-.62,.055,.062],[-.68,.053,.066,0,.006],[-.725,.054,.09,0,.026]],.02,16),STRAP,[0,0,0]],
      [loft([[.032,.036,.075,0,-.004],[.02,.047,.105],[-.012,.052,.122],[-.03,.05,.12]],0,18,1),STRAP,[0,-.735,.042]],[loft([[.012,.053,.125],[-.016,.055,.128]],0,18,1),BLACK,[0,-.767,.042]],[soft(.075,.03,.05,.012),BLACK,[0,-.742,.142],[.25,0,0]],
      ...[0,1,2,3,4].map(k=>[soft(.045,.006,.008,.002),BLACK,[0,-.61-k*.021,.066+k*.0075]])
    ]
    const place=list=>list.map(([g,c,at,turn=[0,0,0],size,own])=>[g,c,[at[0]-side*Math.sin(.03)*at[1]*-1,at[1],at[2]],tilt(turn),size,own])
    return [...hang(thigh,place(top),[side*.085,HIP,0]),...hang(shin,place(low),[side*.085,HIP,0])]
  })
  // Both arms hold the launcher, so they turn with it.
  const limb=(from,to,rings,colour,folds)=>{
    const p=new T.Vector3(...from), d=new T.Vector3(...to).sub(p), turn=new T.Euler().setFromQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,-1,0),d.clone().normalize()))
    return [loft(rings.map(([t,r,q=r])=>[-t*d.length(),r,q]),folds,13),colour,from,[turn.x,turn.y,turn.z]]
  }
  const plate=(from,to,t,out,shape,colour,lift=.05)=>{       // armour on the outside of a limb
    const p=new T.Vector3(...from), d=new T.Vector3(...to).sub(p), y=d.clone().normalize().negate(), z=new T.Vector3(...out), x=new T.Vector3().crossVectors(y,z).normalize()
    z.crossVectors(x,y).normalize()
    const turn=new T.Euler().setFromRotationMatrix(new T.Matrix4().makeBasis(x,y,z)), at=p.addScaledVector(d,t).addScaledVector(z,lift)
    return [shape,colour,at.toArray(),[turn.x,turn.y,turn.z]]
  }
  const upper=[[-.14,.026],[-.02,.058],[.25,.063],[.65,.052],[1.04,.046]], lower=[[-.08,.043],[.15,.051],[.55,.044],[.95,.033]]
  const hand=(at,turn)=>[[soft(.052,.064,.042,.018),GLOVE,at,turn],[soft(.056,.02,.046,.008),KIT,[at[0],at[1]+.014,at[2]-.004],turn],...[0,1,2,3].map(i=>[soft(.0135,.044,.024,.006),GLOVE,[at[0]-.021+i*.014,at[1]+.03,at[2]+.024],turn])]
  const r0=[.055,-.035,0], r1=[-.03,-.225,.09], r2=[.05,-.09,.27], l0=[.425,-.035,0], l1=[.44,-.215,.15], l2=[.105,-.075,.42]
  const guard=()=>loft([[.052,.03,.012],[.03,.046,.024],[-.03,.05,.026],[-.062,.034,.014]],0,14)
  const arms=hang(3,[
    // launcher: a ribbed tube, flared front and rear, sleeve, optic on a rail, two grips, sling
    [tube(.054,.054,.74,20),TUBE,[.02,.085,.08],lean],[tube(.066,.057,.07,20),BLACK,[.02,.085,.475],lean],[tube(.05,.05,.004,20),LENS,[.02,.085,.512],lean],[tube(.057,.072,.09,20),BLACK,[.02,.085,-.31],lean],
    ...[.17,.2,.23,.26,.29].map(z=>[tube(.0585,.0585,.011,20),TUBE,[.02,.085,z],lean]),[tube(.0585,.0585,.02,20),HAZARD,[.02,.085,.4],lean],[tube(.06,.06,.16,20),KIT,[.02,.085,-.08],lean],[tube(.062,.062,.012,20),BLACK,[.02,.085,.005],lean],[tube(.062,.062,.012,20),BLACK,[.02,.085,-.165],lean],
    [soft(.022,.014,.24,.004),BLACK,[.02,.145,.12]],...[0,1,2,3,4,5].map(i=>[soft(.026,.006,.014,.002),BLACK,[.02,.153,.03+i*.036]]),
    [soft(.05,.06,.11,.014),KIT,[.07,.145,.12]],[tube(.021,.021,.05,12),BLACK,[.07,.15,.19],lean],[tube(.017,.017,.004,12),LENS,[.07,.15,.2155],lean],[tube(.017,.014,.05,12),BLACK,[.07,.15,.045],lean],[soft(.018,.01,.03,.003),light,[.07,.178,.12]],
    [soft(.026,.09,.036,.01),BLACK,[.03,-.012,.27],[.25,0,0]],[soft(.028,.085,.034,.01),BLACK,[.07,-.005,.42]],[soft(.018,.03,.05,.006),BLACK,[.028,.025,.22]],
    [loft([[.0,.004,.014,0,-.27],[-.09,.004,.014,-.02,-.17],[-.12,.004,.014,-.02,0],[-.05,.004,.014,0,.2]],0,8,4),STRAP,[-.03,.05,0]],
    limb(r0,r1,upper,CAMO,.045),limb(r1,r2,lower,CAMO,.045),limb(l0,l1,upper,CAMO,.045),limb(l1,l2,lower,CAMO,.045),
    ...hand([.045,-.075,.28],[-.3,0,0]),...hand([.085,-.06,.425],[-.2,.5,0]),
    // shoulder shells in the team colour over a dark pad, a light tab, forearm guards, elbow pads, watch
    ...[[r0,r1,-1],[l0,l1,1]].flatMap(([a,b,s])=>[plate(a,b,.2,[s,.12,0],soft(.1,.13,.036,.016,.86),KIT,.046),plate(a,b,.16,[s,.12,0],soft(.082,.1,.034,.014,.84),main,.058),plate(a,b,.3,[s,.12,0],soft(.03,.007,.006,.002),light,.077)]),
    plate(r1,r2,.45,[-1,-.5,0],soft(.06,.12,.02,.009,1.12),KIT,.044),plate(l1,l2,.42,[.6,-.7,.5],soft(.06,.16,.02,.009,1.12),KIT,.044),plate(l1,l2,.8,[.6,.5,.3],soft(.04,.03,.016,.006),BLACK,.036),plate(l1,l2,.8,[.6,.5,.3],soft(.028,.02,.004,.002),light,.045),
    [guard(),KIT,[r1[0]-.018,r1[1]-.02,r1[2]-.02],[1.9,0,0]],[guard(),KIT,[l1[0]+.012,l1[1]-.024,l1[2]-.014],[1.9,0,0]]
  ],ARMS)
  return meld([...hang(1,trunk),...hang(0,hips),...head,...legs,...arms],cloth,FINISH,BONES)
}
function operator(team) {
  const root=new T.Group(), cloth=paint(TEAM[team].light,.1), key=team+(isCoarse() ? ' far' : '')
  let mesh=bodies.get(key)                     // everyone in a team shares one shape
  if (mesh) mesh=rig(mesh.geometry,cloth,BONES)
  else bodies.set(key,mesh=figure(team,cloth))
  const [hips,spine,head,arms,...legs]=mesh.skeleton.bones
  mesh.castShadow=mesh.receiveShadow=true
  if (!isCoarse()) {                           // up close the shadow comes from the simpler figure: nobody sees the difference
    let plain
    if (!mesh.geometry.userData.parts) { plain=simpler(()=>figure(team,cloth),.09); plain.skeleton.dispose() }
    castAs(mesh,plain?.geometry)
  }
  root.add(mesh)
  let run=0, last=0, before=0
  return {root,pose(stride,pitch,up=0) {
    const now=performance.now(), dt=Math.min(.1,(now-before)/1000), going=up || Math.abs(stride-last)>1e-4 && stride>.03
    before=now
    last=stride
    run+=((going ? 1 : 0)-run)*(1-Math.exp(-9*dt))
    const breath=calm.matches ? 0 : Math.sin(now*.0016+team*2)
    let stand=-1
    for (const i of [0,1]) {                   // a loose stance, one foot ahead; walking bends the knee of the leg that swings
      const s=stride+i*Math.PI, a=up ? -.65+Math.sin(s)*.45 : (i ? -.24 : .1)*(1-run)+(Math.sin(s)*.58-.1)*run, k=up ? 1.1+Math.sin(s)*.4 : (i ? .3 : .16)*(1-run)+(.18+1.05*Math.max(0,-Math.cos(s)))*run
      legs[i*2].rotation.x=a
      legs[i*2+1].rotation.x=k
      stand=Math.max(stand,.333*Math.cos(a)+.45*Math.cos(a+k))
    }
    hips.position.y=.8+stand-.783
    hips.rotation.y=up ? 0 : Math.sin(stride)*.1*run
    spine.rotation.set((up ? .05 : .05+.11*run)+breath*.006,-hips.rotation.y*1.6,0)
    head.rotation.x=(up ? -.35 : -pitch*.35)-spine.rotation.x*.8
    arms.position.y=ARMS[1]-.86+breath*.003
    arms.rotation.x=up ? -1.5+Math.sin(stride)*.35 : -pitch*.8-spine.rotation.x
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
const mounts=new Map()                         // guns of one kind share their shapes
function station(kind) {
  const hull=paint(), root=new T.Group(), key=kind+isCoarse(), joints=[[-1,0,0,0],[0,0,1.05,0]], lie=[Math.PI/2,0,0]
  // three hinged legs with pads, a turntable with bolts and a motor, a yoke with bearings, a gunner's screen
  const legs=[.6,2.5,4.7].flatMap(a=>{const at=(r,y)=>[Math.sin(a)*r,y,Math.cos(a)*r];return [[soft(.13,.13,.62,.03),TUBE,at(.5,.24),[.2,a,0]],[soft(.17,.09,.2,.02),PLATE,at(.32,.32),[0,a,0]],[tube(.032,.032,.44,10),STEEL,at(.52,.36),[Math.PI/2+.42,a,0,'YXZ']],
    [tube(.13,.16,.07,14),BLACK,at(.86,.05)],[tube(.045,.045,.16,10),PLATE,at(.82,.14)]]})
  const bolts=(n,r,y,size=.02)=>Array.from({length:n},(_,i)=>[tube(size,size,.025,6),STEEL,[Math.sin(i/n*6.283)*r,y,Math.cos(i/n*6.283)*r]])
  const mount=[...legs,[tube(.3,.34,.16,24),TUBE,[0,.36,0]],[tube(.33,.33,.035,24),PLATE,[0,.45,0]],...bolts(10,.295,.475),[tube(.2,.24,.2,20),BLACK,[0,.56,0]],[tube(.255,.255,.03,20),PLATE,[0,.655,0]],[soft(.16,.2,.16,.03),TUBE,[-.24,.55,-.14]]]
  const yoke=[...[-1,1].flatMap(s=>[[soft(.09,.5,.3,.035,.8),TUBE,[s*.37,.94,0]],[soft(.05,.3,.16,.02),PLATE,[s*.415,.86,0]],[tube(.1,.1,.06,18),PLATE,[s*.43,1.05,0],[0,0,Math.PI/2]],[tube(.05,.05,.08,12),STEEL,[s*.44,1.05,0],[0,0,Math.PI/2]]]),
    [soft(.82,.1,.34,.03),TUBE,[0,.71,0]],[soft(.1,.16,.2,.02),BLACK,[-.49,.9,-.16]],[soft(.13,.1,.02,.006),BLACK,[-.49,1.02,-.28],[-.4,0,0]],[box(.1,.07,.004),LAMP,[-.49,1.024,-.292],[-.4,0,0]],[box(.012,.12,.02),AMBER,[.42,.86,.14]],[tube(.014,.014,.5,8),BLACK,[.3,.62,-.16],[.5,0,.4]]]
  const vents=(x,y,z,n,w=.02)=>Array.from({length:n},(_,i)=>[box(w,.09,.018),BLACK,[x,y,z+i*.045]])
  const barrel={
    siege:[[tube(.215,.25,1.15,26),TUBE,[0,0,.5],lie],[tube(.255,.235,.16,26),BLACK,[0,0,1.05],lie],[tube(.2,.2,.02,24),LENS,[0,0,1.128],lie],...[.25,.36,.47].map(z=>[tube(.262,.262,.045,26),PLATE,[0,0,z],lie]),[tube(.24,.24,.03,26),HAZARD,[0,0,.86],lie],
      [soft(.5,.48,.42,.07),TUBE,[0,0,-.22]],[tube(.17,.2,.14,20),PLATE,[0,0,-.48],lie],[soft(.3,.05,.05,.015),STEEL,[0,.05,-.57]],...[-1,1].flatMap(s=>[[tube(.034,.034,.62,12),STEEL,[s*.2,.25,.34],lie],[tube(.05,.05,.3,12),BLACK,[s*.2,.25,.1],lie],...vents(s*.252,.03,-.34,5)])],
    salvo:[[soft(.62,.46,.98,.045),TUBE,[0,0,.1]],[soft(.66,.5,.09,.02),PLATE,[0,0,.52]],[soft(.65,.49,.07,.02),PLATE,[0,0,-.3]],[box(.5,.36,.012),BLACK,[0,0,.566]],[box(.02,.03,.7),HAZARD,[.315,.16,.1]],[soft(.34,.09,.4,.02),BLACK,[0,.26,-.05]],[tube(.045,.045,.03,14),LENS,[.09,.27,.16],lie],
      ...[-.17,0,.17].flatMap(x=>[-.095,.095].flatMap(y=>[[tube(.072,.072,.05,16),PLATE,[x,y,.565],lie],[tube(.06,.06,.012,16),LENS,[x,y,.587],lie],[new T.ConeGeometry(.045,.05,12),0xb7421f,[x,y,.6],lie],[tube(.06,.06,.03,14),BLACK,[x,y,-.4],lie]])),...[-1,1].flatMap(s=>vents(s*.312,-.1,-.2,7))],
    rail:[...[-1,1].flatMap(s=>[[soft(.07,.15,1.85,.02),PLATE,[s*.1,0,.6]],[soft(.03,.06,1.7,.01),BLACK,[s*.145,0,.6]]]),[box(.035,.02,1.75),0x4fb4cc,[0,0,.6]],...[.14,.42,.7,.98,1.26].map(z=>[soft(.32,.24,.075,.02),TUBE,[0,0,z]]),...[.28,.56,.84,1.12].map(z=>[tube(.03,.03,.24,10),STEEL,[0,.1,z],lie]),
      [soft(.3,.22,.13,.025),BLACK,[0,0,1.5]],[box(.07,.13,.01),LENS,[0,0,1.567]],[soft(.46,.38,.62,.05),TUBE,[0,0,-.28]],[soft(.4,.12,.4,.03),KIT,[0,.23,-.28]],[tube(.05,.05,.16,14),BLACK,[.12,.33,-.16],lie],[tube(.042,.042,.01,14),LENS,[.12,.33,-.077],lie],...[-1,1].flatMap(s=>[...vents(s*.232,.05,-.5,9),[tube(.03,.03,.5,8),BLACK,[s*.17,-.17,.1],lie]]),[box(.2,.02,.01),LAMP,[0,.08,-.594]]]
  }[kind]
  const glow={...FINISH,[0x4fb4cc]:[.4,0,1.6]}, all=()=>meld([...mount,...yoke,...barrel.map(([g,c,[x,y,z],turn,size])=>[g,c,[x,y+1.05,z],turn,size,1])],hull,glow,joints)
  if (!mounts.has(key)) mounts.set(key,all().geometry)
  const mesh=rig(mounts.get(key),hull,joints)
  mesh.boundingSphere.radius=2.6
  mesh.castShadow=mesh.receiveShadow=true
  root.add(mesh)
  return {root,pose:pitch=>{mesh.skeleton.bones[1].rotation.x=-Math.max(-.5,Math.min(1.4,pitch))}}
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
  const front=(w,h,d,c,z,y,out=1.68,r=.03)=>[r ? soft(w,h,d,r) : box(w,h,d),c,[way*out,y,z],side]
  const bags=[-1,1].flatMap(q=>[0,1,2].flatMap(row=>[0,1,2].slice(row>1 ? 1 : 0).map(i=>[soft(.42,.17,.26,.075),i+row&1 ? 0x7d6d4e : 0x6d6045,[way*(1.95+i*.36+(row%2)*.14),.08+row*.145,q*1.12],[0,(i*7+row*3)%5*.05-.1,0]])))
  return meld([
    ...(walls ? [-1.3,0,1.3].flatMap(z=>[-1,1].map(s=>[soft(.14,1.8,.86,.03),trim,[s*1.68,1.1,z*1.0]])) : []),
    ...(walls>1 ? [-1,1].flatMap(s=>[-1,1].map(q=>[box(.05,1.9,.05),light,[s*1.7,1.1,q*2.08]])) : []),
    // walls with buttresses and joints, a parapet with a handrail, a team band under the roof
    [soft(3.3,2.3,4.1,.08),shell,[0,1.1,0]],[soft(3.62,.2,4.42,.05),trim,[0,2.32,0]],[soft(3.46,.16,4.26,.04),WORN,[0,.1,0]],[box(3.335,.09,4.135),main,[0,2.12,0]],
    ...[-1,1].flatMap(s=>[[soft(3.6,.22,.14,.04),trim,[0,2.52,s*2.12]],[soft(.14,.22,4.1,.04),trim,[s*1.72,2.52,0]],...[-1.05,0,1.05].map(x=>[soft(.26,2.1,.16,.03),WORN,[x,1.05,s*2.08]]),...[-.52,.52].map(x=>[box(.025,1.9,.01),DARK,[x,1.1,s*2.052]]),
      ...[-1.6,-.55,.55,1.6].map(x=>[tube(.02,.02,.4,8),STEEL,[x,2.8,s*2.12]]),[tube(.018,.018,3.3,8),STEEL,[0,2.98,s*2.12],[0,0,Math.PI/2]]]),
    // the door: a steel frame, two leaves with ribs, a keypad, a lamp under a hood
    front(1.36,1.86,.18,PLATE,0,.93),front(.56,1.62,.1,ARMOUR,-.29,.86,1.76),front(.56,1.62,.1,ARMOUR,.29,.86,1.76),...[-.29,.29].flatMap(z=>[.4,.86,1.32].map(y=>front(.44,.05,.05,PLATE,z,y,1.81,.012))),front(1.1,.07,.012,HAZARD,0,.12,1.815,0),
    front(1.5,.07,.42,trim,0,1.98,1.86),front(.7,.035,.05,LAMP,0,1.93,1.92,0),front(.13,.2,.06,BLACK,.86,1.05,1.68,.012),front(.08,.05,.01,light,.86,1.1,1.715,0),
    // window slits with shutters, grilles at the back, pipes up one corner
    ...[-1.42,1.42].flatMap(z=>[front(.86,.36,.1,DARK,z,1.5,1.66),front(.74,.13,.03,LAMP,z,1.5,1.7,0),front(.9,.06,.2,trim,z,1.7,1.72,.015),front(.03,.2,.05,PLATE,z,1.5,1.72,0)]),
    ...[-1.1,1.1].flatMap(z=>[front(.8,.6,.08,DARK,z,1.35,-1.66),...[0,1,2,3,4].map(i=>[box(.05,.03,.74),STEEL,[-way*1.71,1.13+i*.11,z],[0,0,way*.6]])]),...[0,1,2].map(i=>[tube(.035,.035,2.2,10),i ? STEEL : HAZARD,[-way*1.71,1.1,1.75+i*.1]]),
    ...bags,
    // on the roof: a dish on a mount, coolers with fans, crates, the mast and flag
    [tube(.3,.36,.3,16),PLATE,[-way*.7,2.55,1.1]],[tube(.05,.05,.4,10),STEEL,[-way*.7,2.85,1.1]],[new T.SphereGeometry(.6,20,6,0,Math.PI*2,0,1.05),STEEL,[-way*.52,2.95,1.1],[0,0,way*2.2]],[tube(.012,.012,.5,6),STEEL,[-way*.95,3.22,1.1],[0,0,way*.95]],[ball(.05,10,6),BLACK,[-way*1.15,3.36,1.1]],
    ...[-.2,-1.25].flatMap((z,i)=>[[soft(.74,.4,.8,.04),i ? PLATE : ARMOUR,[way*.7,2.62,z]],[tube(.27,.27,.05,18),BLACK,[way*.7,2.84,z]],[tube(.08,.08,.07,10),STEEL,[way*.7,2.85,z]],...[0,1.571].map(a=>[box(.52,.02,.05),STEEL,[way*.7,2.87,z],[0,a+i*.5,0]])]),[soft(.5,.34,.7,.03),TUBE,[way*.9,2.58,1.2]],
    [tube(.025,.05,2.1,10),STEEL,[-way*.9,3.4,-1.3]],...[0,1,2,3].map(i=>[box(.012,.46,.2),main,[-way*(.9+Math.sin(i*1.5)*.035),4.1,-1.18+i*.19],[0,way*Math.cos(i*1.5)*.26,0]]),[ball(.04,8,6),light,[-way*.9,4.47,-1.3]],[tube(.012,.012,1.4,6),BLACK,[-way*1.4,3.2,-1.7]],[tube(.012,.012,1.1,6),BLACK,[-way*1.4,3.05,-1.5]]
  ],hull,FINISH)
}

const DUST=[0x4f4132,0x6b5b48,0x352b22], FIRE=[0xfff2b0,0xffc040,0xff7a20], CYAN=[0x9df2ff,0x4fd0f0]
const SMOKE=[0xb5b2aa,0x918f89,0x74736f], SOOT=[0x3a3735,0x56524d,0x272524]
const effects={
  jet:{bursts:[{kind:'spark',count:3,colours:[0xfff2b0,0x8fe6ff],speed:.5,up:-3,size:.17,life:.35,drag:2},{count:1,colours:[0xb9c4c9],speed:.4,up:-2,size:.25,life:.5,drag:2,grow:1.5}]},
  fired:{light:{colour:0xffc070,reach:9,life:.2,power:5},bursts:[{kind:'spark',count:1,colours:[0xffd070],speed:0,size:3.4,life:.14,flash:true},{kind:'spark',count:1,colours:[0xffffff],speed:0,size:1.4,life:.08,flash:true},{kind:'spark',count:16,colours:FIRE,speed:5,size:.22,life:.3,drag:3},{count:10,colours:SMOKE,speed:1.2,up:.6,size:.6,life:1.7,drag:2,grow:1.8}]},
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
  pulseBlast:{light:{colour:0xb48cff,reach:14,life:.45,power:4},bursts:[{kind:'spark',count:1,colours:[0xd8c4ff],speed:0,size:10,life:.22,flash:true},{kind:'spark',count:50,colours:[0xd0b4ff,0x8c64ff,0xffffff],speed:16,size:.35,life:.6,drag:2.5},{count:8,colours:SMOKE,speed:5,size:1,life:.8,drag:3,grow:1}],ring:{colour:0xb48cff,from:.3,life:.5}},
  nuke:{light:{colour:0xffe0a0,reach:60,life:1.6,power:8},bursts:[{kind:'spark',count:1,colours:[0xfff4d0],speed:0,size:26,life:.6,flash:true},{kind:'spark',count:50,colours:FIRE,speed:20,up:9,size:1.2,life:1.4,fall:4,drag:1},{count:50,colours:SOOT,speed:7,up:9,size:4.5,life:3.2,drag:.9,grow:1.5}],ring:{colour:0xfff0c0,from:1,to:22,life:1.4}},
  dig:{bursts:[{kind:'chip',count:12,colours:DUST,speed:5,up:3,size:.26,life:.8,fall:11,drag:.8},{count:6,colours:[0xb08a5c,0x8a6840],speed:1.6,up:.8,size:.8,life:.9,drag:1.5,grow:1.2}]},
  exploded:{light:{colour:0xffa04a,reach:16,life:.7,power:7},bursts:[{kind:'spark',count:9,colours:[0xff8a2a,0xffc060],speed:2.2,up:2.4,size:2.6,life:.75,drag:2.2,grow:1.1},{kind:'spark',count:26,colours:[0xffb040,0xff6a1c],speed:3.5,up:4,size:.16,life:2.4,fall:1.6,drag:.7,drift:1},{kind:'spark',count:1,colours:[0xffe2a0],speed:0,size:11,life:.2,flash:true},{kind:'spark',count:14,colours:FIRE,speed:5,size:2,life:.38,drag:4,grow:.8},{kind:'spark',count:34,colours:FIRE,speed:15,up:3,size:.3,life:.7,fall:12,drag:1.2},
    {kind:'chip',count:42,colours:[...DUST,0x4c5230,0x6d6a66],speed:9,up:6,size:.34,life:2.6,fall:14,drag:.25},{count:20,colours:SOOT,speed:3,up:1.8,size:1.7,life:2,drag:1.4,grow:1.4},{count:7,colours:SMOKE,speed:1,up:2.6,size:1.5,life:4,drag:.7,grow:1.7}],ring:{colour:0xfff0c0,from:.4,life:.45}},
  broken:{bursts:[{kind:'chip',count:16,colours:[CONCRETE,WORN,STEEL],speed:4,up:2,size:.5,life:1.6,fall:13,drag:.4},{count:6,colours:SMOKE,speed:1.5,size:1.2,life:1.1,drag:1.5,grow:1}]},
  damaged:{bursts:[{kind:'spark',count:12,colours:[0xffe08a,0xffffff],speed:4,up:1,size:.24,life:.4,fall:6}]},
  died:{bursts:[{kind:'spark',count:40,colours:CYAN,speed:2,up:3,size:.3,life:1.1,drag:1}],ring:{colour:0x9df2ff,from:.2,to:1.6,life:.8}},
  turnStarted:{ring:{colour:0xffffff,from:.3,to:2.2,life:.7}}
}
const sounds={
  click:[{noise:1,from:5200,to:2400,time:.025,gain:.22,band:2}],
  select:[{noise:1,from:3800,to:1200,time:.04,gain:.35,band:2},{noise:1,from:1900,to:700,time:.05,gain:.4,band:3,wait:.06},{tone:'square',from:150,to:90,time:.05,gain:.08,wait:.06}],
  notch:[{noise:1,from:2600,to:1500,time:.022,gain:.2,band:4},{tone:'square',from:220,to:160,time:.018,gain:.04}],
  lock:[{tone:'square',from:1480,to:1480,time:.05,gain:.05},{tone:'square',from:1480,to:1480,time:.05,gain:.05,wait:.09},{tone:'square',from:1980,to:1980,time:.09,gain:.05,wait:.18}],
  drone:[{noise:1,from:2400,to:2000,time:.09,gain:.16,band:5},{tone:'sawtooth',from:90,to:240,time:.7,gain:.07,wait:.08},{from:1200,to:1700,time:.12,gain:.08,wait:.7}],
  jet:[{noise:1,from:500,to:1500,time:1.6,gain:.35}],
  fired:[{noise:1,from:7000,to:900,time:.06,gain:.7},{noise:1,from:2400,to:160,time:.4,gain:.7,echo:.35},{tone:'triangle',from:170,to:42,time:.32,gain:.9},{noise:1,from:3000,to:1400,time:.05,gain:.2,band:3,wait:.24}],
  exploded:[{noise:1,from:9000,to:1200,time:.07,gain:.8},{noise:1,from:1500,to:40,time:1.2,gain:1,echo:.7},{from:88,to:24,time:.95,gain:1.2,echo:.3},{from:48,to:20,time:1.5,gain:.7,wait:.05},
    ...[.32,.46,.55,.71,.9,1.12].map((wait,n)=>({noise:1,from:2600-n*220,to:900,time:.045,gain:.24-n*.025,band:3,wait}))],
  pulseBlast:[{from:70,to:420,time:.4,gain:.7},{noise:1,from:3000,to:200,time:.5,gain:.5,echo:.4}],
  fell:[{noise:1,from:420,to:60,time:1.2,gain:.8},...[.1,.24,.5].map(wait=>({noise:1,from:1500,to:500,time:.06,gain:.25,band:2,wait}))],
  wood:[{noise:1,from:3200,to:900,time:.6,gain:.3}],
  station:[{noise:1,from:1500,to:400,time:.12,gain:.5},{tone:'square',from:180,to:120,time:.12,gain:.15}],
  package:[{from:700,to:300,time:.5,gain:.15},{noise:1,from:300,to:80,time:.3,gain:.35,wait:.9}],
  researched:[{from:520,to:780,time:.16,gain:.25},{from:780,to:1040,time:.2,gain:.25,wait:.15}],
  nuke:[{noise:1,from:900,to:30,time:3,gain:1,echo:1},{from:70,to:22,time:2.6,gain:1}],
  dig:[{noise:1,from:700,to:160,time:.22,gain:.5},{tone:'sawtooth',from:95,to:62,time:.2,gain:.22}],
  damaged:[{tone:'square',from:520,to:330,time:.12,gain:.1},{noise:1,from:1600,to:300,time:.1,gain:.35}],
  died:[{noise:1,from:2000,to:1700,time:.5,gain:.16,band:3},{tone:'triangle',from:620,to:80,time:.7,gain:.3}],
  turnStarted:[{noise:1,from:2100,to:1700,time:.13,gain:.24,band:2.5},{from:1050,to:1050,time:.07,gain:.13,wait:.14},{from:1400,to:1400,time:.09,gain:.13,wait:.23},{noise:1,from:1800,to:2300,time:.07,gain:.2,band:2.5,wait:.36}],
  gameOver:[{from:440,to:440,time:.2,gain:.25},{from:660,to:660,time:.2,gain:.25,wait:.18},{from:880,to:880,time:.5,gain:.25,wait:.36}]
}

export default {words,icons,css,teams:TEAM,backdrop,ground,base,operator,station,hq,crate,shots,effects,sounds,map:[118,132,134],aim:{line:0xffb547,active:0xffb547,arc:{good:0x62d6e8,windy:0xffb547,bad:0xff6b57}}}
