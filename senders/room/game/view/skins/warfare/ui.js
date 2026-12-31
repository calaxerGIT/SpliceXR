export const words={
  editor:{open:'Map editor',seed:'Map seed',preview:'Preview',roll:'Randomize',apply:'Use map',chosen:n=>'Map '+n,
    invalid:'Enter a whole number from 0 to 4294967295',changed:'Preview this seed to use it',
    legend:'Circles show operators. Large squares mark bases and small squares mark heavy weapons.'},
  teams:['Blue Force','Red Force'],
  weapons:{rocket:'Strike Rocket',grenade:'Bounce Grenade',mortar:'Field Mortar',flak:'Flak Burst',pulse:'Pulse Charge',digger:'Breach Drone',breaker:'Wall Breaker',thermite:'Thermite Shell',seeker:'Seeker Drone',siege:'Siege Mortar',salvo:'Salvo Rack',rail:'Rail Lance'},
  armory:{title:'Armory',hint:n=>'Pick '+n+'. Win by taking out all operators or finishing the nuke',points:n=>n+' points',earned:n=>'+'+n+' points',start:'Start game',rival:name=>'vs '+name,back:'Back',always:'Always',locked:'Locked',pack:'Equip',packed:'Equipped',
    unlock:'Unlock',upgrade:'Upgrade',top:'Max level',map:'On the map',next:(n,text)=>'Tier '+'I'.repeat(n)+': '+text,level:(n,top)=>'Tier '+n+' of '+top,about:{rocket:'Explodes on contact',grenade:'Bounces, then explodes after 3 s',mortar:'Lobs over walls and cliffs',flak:'Explodes above the ground',pulse:'Throws people far, little damage',digger:'Tunnels 8 m, then explodes',breaker:'Wrecks bases, weak on people',thermite:'Sets people on fire for 2 turns',seeker:'Turns to an enemy within 7 m',siege:'Big gun, largest crater',salvo:'Big gun, five rockets at once',rail:'Big gun, straight through 5 m of rock'},
    tiers:{rocket:['faster, half the wind','bigger, stronger blast'],grenade:['stops rolling away','bigger blast and crater'],mortar:['heavy shell, hardly any wind','two shells'],flak:['wider burst','three shells'],pulse:['throws farther','wider and it hurts'],
      digger:['tunnels 13 m','stronger blast'],breaker:['a third more base damage','double crater'],thermite:['burns 3 turns','wider fire'],seeker:['sees 11 m','turns faster, hits harder'],siege:['faster, no wind','even bigger blast'],salvo:['seven rockets','stronger rockets'],rail:['through 10 m of rock','a third more damage']}},
  special:{aim:role=>role+': aim, then lock position',lock:'LOCK POSITION',locked:(role,n)=>role+' locked · fires '+n,unlock:'Unlock',
    execute:n=>'EXECUTE '+n,aiming:'aiming',order:n=>'LOCK '+n,wait:n=>n+' turn'+(n===1?'':'s'),out:'down',lost:role=>role+' moved. Lock again',refused:'Cannot strike now'},
  take:'Take',lift:'Pick up',place:'Put down',taken:(team,gun)=>team+' has the '+gun,readyBig:'Pull the big gun to aim',
  callsigns:['COBALT','RUST'],
  eye:'First person',
  setup:{hint:'Pick an operator, then tap where they start',ready:'Ready',next:team=>'Pass the phone to '+team,wait:'Waiting for the other team',yours:'Your turn',theirs:"Your opponent's turn",gone:'Opponent is offline',
    broken:'The two games differ. Start a new game',sure:'Restart for both?',stamina:'Team stamina in metres'},
  stick:'Walk with joystick or WASD',
  hud:{defaultClass:'ASSAULT',ammo:'AMMO',heading:'Heading',timer:'Turn seconds',air:'Wind',teams:'Team health',speed:'m/s²',wind:'to',health:'HP',dug:'DUG IN',lock:'LOCK',own:'FRIENDLY',
    fcs:{el:'ELEVATION',az:'BEARING',rng:'RANGE',tof:'FLIGHT'},
    flags:{blocked:'SHOT BLOCKED BY TERRAIN',off:'OFF THE MAP',wind:m=>'HIGH WIND DRIFT '+m+' m',masked:'NO LOS'},
    lay:{open:'Fire control',close:'Stand down',fire:'FIRE',up:'Raise the barrel',down:'Lower the barrel',left:'Turn left',right:'Turn right',more:'More charge',less:'Less charge'}},
  recon:{open:'Recon drone',spent:'The drone flies once a turn',masked:'MASKED',clear:'CLEAR',sees:(id,far,way,hidden)=>id+' '+far+' m '+way+'° '+(hidden ? 'MASKED' : 'CLEAR')},
  system:{open:'System',volume:n=>'Volume '+n+'%',quieter:'Quieter',louder:'Louder',first:'First person',follow:'Follow shot',lock:'Camera lock',map:'Map',crt:'Screen filter',on:'on',off:'off',
    keys:'Arrows aim, − and + charge, Shift fine, Space fires, Esc stands down. WASD walks, 1–9 and 0 weapons, Q and E operator, G fire control, R drone, M map, T first person, F follow, V lock, C centre, N sound. Wheel adjusts elevation, Shift-wheel charge. Pinch or Ctrl-wheel zooms, right drag or two fingers pan.'},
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
  refused:{'other-half':'Only on your half','no-room':'No room to stand there','already-placed':'Already in place','already-moved':'Only before anyone has moved','dead':'Out of action','researching':'Busy in the lab','falling':'Wait for the landing','no-route':'Out of reach on foot','no-walk-left':'No steps left this turn','no-fuel':'Jet pack is empty','no-jet':'No jet pack yet','not-researched':'Research it first','has-it':'Has it already','one-a-round':'One package a round for each operator','flown':'One flight a turn','not-at-base':'Go back to your base first','base-lost':'Your base is gone','needs-arms':'Finish the weapons lab first','researched':'Already done','no-researcher':'Nobody is working there','too-far':'Too far for one flight','blocked':'Something is in the way','no-footing':'No footing there','too-soon':'Put it down on your next turn','empty':'No rounds left','carried':'Put it down first'},
  baseName:'BASE',nukeWon:name=>name+' finished the nuke',
  lab:{open:'Research',title:'Research',hint:'This operator stays and works while the others fight',busy:id=>id+' is working. Changing the subject is free',recall:'Recall',start:'Start',change:'Switch',left:n=>n+(n===1 ? ' turn' : ' turns')+' left',tag:'LAB',drop:'Drop to',dropped:(id,name)=>'Care package for '+id+': '+name,back:'Back',done:'Done',progress:(n,of)=>'NUKE '+n+'/'+of,
    names:{walls:'Base walls',arms:'Weapons lab',jet:'Jet pack',nuke:'Nuke'},about:{walls:'+150 base health, takes 20% less damage',arms:'+12% damage for whoever gets the package',jet:'2 flights for whoever gets the package',nuke:'Finish it first and you win. Needs the full weapons lab'},
    materials:['Concrete','Steel','Composite'],began:(team,name)=>team+' is researching: '+name,told:(team,name,n,of)=>team+': '+name+' '+n+'/'+of},
  baseLost:team=>team+' base destroyed',
  causes:{blast:'Hit',fall:'Hard landing',lost:'Signal lost',fire:'Burnt'}
}

const icon=body=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true">${body}</svg>`
export const icons={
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
export const css=`
#sky{background:#0d1114;--cyan:#62d6e8;--amber:#ffb547;--red:#ff6b57;--ink:#e6eef0;--dim:#90a2a9;--panel:#0f1519d9;--edge:#5f757e66;--safeT:max(6px,env(safe-area-inset-top));--safeB:max(6px,env(safe-area-inset-bottom));--safeL:max(8px,env(safe-area-inset-left));--safeR:max(8px,env(safe-area-inset-right));font-family:${MONO};font-variant-numeric:tabular-nums;color:var(--ink)}
#sky [hidden]{display:none!important}
#sky :is(header,footer,output,strong){background:none;border-radius:0;font-family:${MONO}}
#sky button{border-radius:2px;background:var(--panel);border:1px solid var(--edge);color:var(--ink);font:600 11px ${MONO};letter-spacing:0;transition:background .12s,border-color .12s}
#sky button:focus-visible{outline:2px solid var(--cyan);outline-offset:1px}
#sky button[aria-pressed=true]{background:#3c2d10;border-color:var(--amber);color:#ffd894}
#sky button:active{background:#1d3a42}
#sky :is(strong,aside:not(:empty)){background:var(--panel);border:1px solid var(--edge);border-radius:2px;color:var(--ink);font:600 12px ${MONO}}
#sky aside:not(:empty){border-left:3px solid var(--cyan)}
#sky header{z-index:1;padding:0;left:var(--safeL)}
#sky :is(i,aside){z-index:3}

#sky output{left:calc(var(--safeL) + 236px);right:var(--safeR);top:var(--safeT);transform:none;height:42px;box-sizing:border-box;padding:0;gap:0;display:flex;align-items:stretch;background:transparent;color:#39FF68;font-size:12px;pointer-events:none;container-type:inline-size}
#sky header[hidden]~output{left:var(--safeL)}
#sky output>div{display:flex;align-items:center;gap:6px;padding:0 10px}
#sky output small{font-size:10px;font-weight:600}
#sky output b{font-weight:700}
#sky output .who{font-size:13px}
#sky output .who small{font-size:inherit}
#sky output .strip{position:relative;flex:1;min-width:0;padding:0;overflow:hidden}
#sky .strip canvas{position:absolute;inset:0;width:100%;height:100%}
#sky .strip::before{content:"";position:absolute;z-index:1;left:50%;bottom:0;height:11px;width:2px;background:currentColor}
#sky .strip b{position:absolute;left:50%;top:0;transform:translateX(-50%);font-size:12px;line-height:15px}
#sky output .clock{position:relative;min-width:30px;justify-content:center;font-size:19px;font-weight:700}
#sky .clock::after{content:"";position:absolute;left:0;bottom:0;height:3px;width:var(--left,100%);background:currentColor}
#sky .clock.late,#sky .wind.high b{text-decoration:underline}
#sky .wind .dial{width:20px;height:20px}
@container (max-width:610px){
 #sky output>div{padding:0 3px;gap:3px;font-size:11px}
 #sky output .who{font-size:11px}
 #sky output .wind{display:grid;grid-template-columns:auto auto;align-content:center}
 #sky output .dial{grid-row:span 2}
 #sky output .clock{font-size:14px}
}
@container (max-width:480px){
 #sky output .who{flex-direction:column;align-items:flex-start;justify-content:center}
 #sky output>div{font-size:10px}
}

#sky nav{left:var(--safeL);top:calc(var(--safeT) + 50px);gap:4px;transform:none}
#sky nav button{height:40px;width:116px;padding:0 6px;text-align:left}
#sky nav button.spent{opacity:.5}
#sky .system{position:absolute;z-index:2;left:calc(var(--safeL) + 124px);top:calc(var(--safeT) + 50px);width:min(300px,32vw);max-height:calc(100% - 70px);overflow:auto;touch-action:pan-y;display:grid;grid-template-columns:1fr 1fr;gap:4px;padding:6px;box-sizing:border-box;background:#0f1519f2;border:1px solid var(--edge);border-radius:2px}
#sky .system button{height:40px;padding:0 6px}
#sky .system .row{grid-column:1/-1;display:grid;grid-template-columns:40px 1fr 40px;align-items:center;text-align:center;font-size:11px}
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
#sky .pad{position:absolute;z-index:1;left:var(--safeL);bottom:var(--safeB);display:grid;grid-template-columns:repeat(3,44px);grid-template-rows:repeat(3,40px);gap:2px}
#sky .pad button{padding:0;height:40px;font-size:14px;touch-action:none}
#sky .pad button:nth-child(1){grid-area:1/2}#sky .pad button:nth-child(2){grid-area:2/1}#sky .pad button:nth-child(3){grid-area:2/3}#sky .pad button:nth-child(4){grid-area:3/2}
#sky .load{position:absolute;z-index:1;right:var(--safeR);bottom:var(--safeB);display:grid;grid-template-columns:52px 52px;gap:4px}
#sky .load button{height:40px;padding:0;font-size:18px;touch-action:none}
#sky .load .shoot{grid-column:1/3;height:46px;font-size:15px;font-weight:700;background:#8d2f20;border-color:var(--red);color:#fff}
#sky .load .leave{grid-column:1/3;height:40px;font-size:11px}
#sky.manual :is(.stick,.grab,.labopen){display:none}

#sky .lock{position:absolute;left:0;top:0;pointer-events:none;box-sizing:border-box;color:var(--amber);font:700 10px ${MONO};text-align:center;display:flex;justify-content:center;align-items:flex-end;line-height:16px;white-space:nowrap;text-shadow:0 0 3px #000,0 0 3px #000;
 --c:linear-gradient(currentColor,currentColor);background:var(--c) 0 0/28% 2px,var(--c) 0 0/2px 28%,var(--c) 100% 0/28% 2px,var(--c) 100% 0/2px 28%,var(--c) 0 100%/28% 2px,var(--c) 0 100%/2px 28%,var(--c) 100% 100%/28% 2px,var(--c) 100% 100%/2px 28%;background-repeat:no-repeat}
#sky .tick{position:absolute;left:0;top:0;margin:-17px 0 0 5px;pointer-events:none;font:600 10px ${MONO};color:#d5f4fa;text-shadow:0 0 3px #000,0 0 3px #000}
#sky .finder{position:absolute;left:0;top:0;margin:0;padding:3px 7px;pointer-events:none;white-space:pre;background:var(--panel);border-left:2px solid var(--cyan);font:600 11px ${MONO}}
#sky .finder.masked{border-color:var(--amber)}

#sky .squad{position:absolute;right:var(--safeR);top:calc(var(--safeT) + 148px);width:169px;display:grid;grid-template-columns:repeat(4,1fr);gap:3px}
#sky .squad button{position:relative;height:40px;padding:0 0 5px;font-size:12px;border-color:var(--team);overflow:hidden}
#sky .squad button[aria-pressed=true]{background:var(--team);color:#0d1114;border-color:#fff}
#sky .squad button:disabled:not([aria-pressed=true]){opacity:.4}
#sky .squad u{position:absolute;left:0;bottom:0;height:4px;background:var(--team);text-decoration:none}
#sky .squad button[aria-pressed=true] u{background:#0d1114}
#sky .wrist{position:absolute;right:var(--safeR);top:calc(var(--safeT) + 50px);width:150px;aspect-ratio:5/3;box-sizing:border-box;border:1px solid var(--edge);border-radius:2px;background:#0b1013d9;overflow:hidden;cursor:pointer}
#sky .wrist canvas{width:100%;height:100%}
#sky .peek{position:absolute;left:var(--safeL);top:calc(var(--safeT) + 50px);width:min(208px,34vw);height:auto;aspect-ratio:1.56;border:1px solid var(--amber);pointer-events:none}
#sky .eye{position:absolute;z-index:1;left:var(--safeL);top:calc(var(--safeT) + 188px);height:40px;display:none}
#sky.aiming:not(:has(.peek.drone)) .eye{display:block}
#sky.placing :is(footer,.stick,.grab,.labopen){display:none!important}
#sky.placing nav button:not([data-do=end],[data-do=system]){display:none}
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

#sky .mark{position:absolute;left:0;top:0;width:58px;margin-left:-29px;pointer-events:none;color:var(--team);font:700 11px ${MONO};text-align:center;text-shadow:0 0 2px #000,0 0 3px #000,0 0 3px #000}
#sky .mark u{display:block;height:6px;margin-top:2px;padding:1px;border:1px solid #0d1114;outline:1px solid var(--team);background:#0d1114cc;text-decoration:none}
#sky .mark u::before{content:"";display:block;height:100%;width:var(--health);background:var(--team)}
#sky .mark.dug u{outline:2px solid #dfe7ea}
#sky .mark s{display:block;height:3px;margin-top:2px;width:0;background:var(--amber);box-shadow:0 0 0 1px #0d1114cc}
#sky .mark:not(.now) s{visibility:hidden}
#sky .mark::after{content:attr(data-far);display:block;white-space:nowrap;margin:1px -30px 0;font-size:10px;font-weight:600;color:#d5f4fa}
#sky .mark.now{color:#fff}
#sky .mark em{position:absolute;left:-20px;right:-20px;bottom:100%;color:#ffd27a;font-size:15px;font-style:normal}
#sky .mark.base{width:78px;margin-left:-39px}
#sky .tag{position:absolute;left:0;top:0;width:100px;margin-left:-50px;pointer-events:none;color:var(--team,#fff);font:600 10px ${MONO};text-align:center;text-shadow:0 0 3px #000,0 0 3px #000}

#sky .armory{position:absolute;inset:0;padding:calc(var(--safeT) + 52px) max(10px,env(safe-area-inset-right)) max(8px,env(safe-area-inset-bottom)) max(10px,env(safe-area-inset-left));box-sizing:border-box;display:flex;flex-direction:column;gap:8px;overflow:auto;touch-action:pan-y;background:#0d1114ec;font:600 12px ${MONO}}
#sky .top{display:flex;align-items:center;gap:8px}
#sky .top>b{flex:1;font-size:16px}
#sky .top small{display:block;font-size:11px;font-weight:400;color:var(--dim)}
#sky .purse{color:var(--amber);font-size:14px}
#sky .armory .edit{color:var(--cyan)}
#sky .armory .top{flex-wrap:wrap}
#sky .armory .top>b{min-width:150px}
#sky .editor{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:14px;margin:auto;width:100%}
#sky .survey{position:relative;width:min(100%,48vw,520px);aspect-ratio:5/3;background:#0b1013;border:1px solid var(--edge)}
#sky .survey canvas{width:100%;height:100%}
#sky .tools{display:grid;width:min(100%,292px);grid-template-columns:1fr 1fr;align-items:center;gap:6px}
#sky .tools :is(b,label,small){grid-column:1/-1}
#sky .tools label{display:flex;align-items:center;gap:8px}
#sky .tools input{flex:1;min-width:0;height:40px;box-sizing:border-box;padding:6px;color:var(--cyan);background:var(--panel);font:600 16px ${MONO};border:1px solid var(--edge)}
#sky .tools input:focus{outline:2px solid var(--cyan)}
#sky .tools input[aria-invalid=true]{border-color:var(--red)}
#sky .tools small{line-height:1.4;color:var(--dim)}
@media(max-width:660px){#sky .survey{width:min(98%,400px)}}
#sky .tools .use,#sky .armory .start{background:var(--amber);color:#14100a}
#sky .card{display:flex;flex-direction:column;justify-content:space-between;gap:4px;padding:8px;border:1px solid var(--edge);border-radius:2px;background:var(--panel)}
#sky .cards{display:grid;gap:8px;flex:1;grid-template-columns:repeat(4,minmax(0,1fr));grid-auto-rows:minmax(max-content,1fr);min-height:0;overflow-y:auto;touch-action:pan-y}
#sky .card .perk{color:var(--amber)}
#sky .card.locked :is(.name,p){opacity:.6}
#sky .name{display:flex;align-items:center;gap:6px}
#sky .name svg{width:22px;height:22px;flex:none}
#sky .name b{flex:1}
#sky .level{color:var(--amber);letter-spacing:1px}
#sky .card p{margin:0;font-size:11px;font-weight:400}
#sky .row{display:grid;grid-template-columns:1fr 1.25fr;gap:6px}
#sky .row button{height:40px;padding:0 4px;font-size:11px}
#sky.packing :is(nav,output,strong,footer,.wrist,.squad,.stick,.grab,.labopen,.lab,.mark,.tag,.scan,.system,.fcs,.finder){display:none!important}
#sky .lab{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(720px,calc(100vw - 16px));grid-template-columns:1fr 1fr;box-sizing:border-box;padding:8px;display:grid;gap:5px;max-height:calc(100vh - 12px);overflow:auto;background:#0f1519f2;border:1px solid var(--edge);border-radius:2px;font:600 12px ${MONO};z-index:2}
#sky .lab .top{grid-column:1/3}
#sky .lab .drops{grid-column:1/3;display:flex;gap:4px;align-items:center;margin-top:5px}
#sky .lab .card .drops button{min-width:0;flex:1;height:40px;padding:0}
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
 #sky .wrist,#sky .squad{width:169px}
 #sky .squad{top:calc(var(--safeT) + 206px)}
 #sky .peek{width:min(42vw,calc(100vw - 196px))}
 #sky .eye{top:calc(var(--safeT) + 106px + min(42vw,100vw - 196px)/1.56)}
 #sky .system{left:var(--safeL);top:calc(var(--safeT) + 326px);max-height:calc(100% - 390px);width:min(300px,100% - 16px)}
}
@media(max-width:600px){
 #sky .top{flex-wrap:wrap}#sky .top>b{flex-basis:100%}#sky .top .purse{flex:1}#sky .armory .row button{height:40px}#sky .armory .row{grid-template-columns:1fr}#sky .name b{font-size:11px}
 #sky footer{flex-wrap:wrap;justify-content:center;box-sizing:border-box;width:calc(100% - 12px);max-width:420px}
 #sky footer button,#sky.testing footer button{width:calc(20% - 4px);min-width:0;padding:0 1px}
 #sky .fcs .charge b{font-size:11px}
 #sky .grab{bottom:calc(var(--safeB) + 270px)}#sky.testing .grab{bottom:calc(var(--safeB) + 320px)}
 #sky .labopen{bottom:calc(var(--safeB) + 316px)}#sky.testing .labopen{bottom:calc(var(--safeB) + 366px)}
}

#sky header button{padding:0 9px}
#sky .mark::before{content:"";position:absolute;left:50%;top:100%;width:var(--line);height:1px;background:var(--team);opacity:.65;transform-origin:left;transform:rotate(var(--angle))}
#sky .mark{line-height:13px}
#sky .mark::after{font-size:9px}
#sky .mark,#sky .tag,#sky .lock,#sky .tick{pointer-events:none}
#sky :is(.mark,.tag,.lock,.tick){z-index:0}
#sky :is(output,footer,strong,.wrist,.squad,.fcs,.peek,nav){z-index:1}
#sky .armory{z-index:2}
#sky.packing header{z-index:3}
#sky :is(.wrist,button):focus-visible{outline:2px solid var(--cyan);outline-offset:-3px}
#sky .fcs .alert{white-space:normal;line-height:13px}
#sky .lab{touch-action:pan-y}
#sky .lab .card .drops button{grid-area:auto;min-width:40px}
#sky .card{min-width:0}
#sky .name{flex-wrap:wrap}
#sky .peek b{overflow-wrap:anywhere}
#sky .system{grid-auto-rows:minmax(40px,auto);overscroll-behavior:contain}
#sky aside:not(:empty){top:calc(var(--safeT) + 48px);width:max-content;max-width:40%;box-sizing:border-box;font-size:11px;text-align:center;padding:5px}
#sky .scan b{top:18%;font-size:13px}
#sky:has(.peek.drone:not([hidden])) nav{visibility:visible;top:calc(var(--safeT) + 188px)}
#sky:has(.peek.drone:not([hidden])) nav button:not([data-do=recon]){display:none}
@media(min-width:601px){
 #sky footer{max-width:calc(100% - var(--safeL) - var(--safeR) - 280px);justify-content:center}
 #sky footer button,#sky.testing footer button{min-width:40px;flex:0 1 96px;white-space:normal;line-height:1.05;font-size:10px;padding:0 3px;overflow-wrap:anywhere}
 #sky.testing footer button{font-size:8px}
 #sky .fcs{max-width:calc(100% - 320px);font-size:12px;column-gap:9px;grid-template-columns:70px repeat(4,auto)}
}
@media(max-width:719px){
 #sky header{left:50%}
 #sky aside:not(:empty){top:calc(var(--safeT) + 278px);max-width:88%}
 #sky .scan b{top:34%}
 #sky .lab{grid-template-columns:1fr}
 #sky .lab .top{grid-column:1}
 #sky .lab .drops{flex-wrap:wrap}
 #sky .lab .drops small{flex-basis:100%}
 #sky .lab .card button{padding:0 4px}
 #sky:has(.peek.drone:not([hidden])) nav{top:calc(var(--safeT) + 220px)}
}
@media(max-width:600px){
 #sky output>div{padding:0 4px;gap:3px}
 #sky output .who b{font-size:11px}
 #sky .wind .dial{width:16px;height:16px}
 #sky output .score{font-size:10px}
 #sky footer button{font-size:9px;line-height:1.1;white-space:normal;overflow-wrap:anywhere}
 #sky .fcs{box-sizing:border-box;width:calc(100% - 16px);grid-template-columns:50px 1.6fr 1fr 1fr 1fr;gap:3px;padding:4px;font-size:10px}
 #sky .fcs small{font-size:9px}
 #sky .fcs b{white-space:normal}
 #sky :is(strong,.fcs){bottom:calc(var(--safeB) + 51px)}
 #sky.testing :is(strong,.fcs){bottom:calc(var(--safeB) + 101px)}
 #sky :is(.stick,.drop,.pad,.load){bottom:calc(var(--safeB) + 134px)}
 #sky.testing :is(.stick,.drop,.pad,.load){bottom:calc(var(--safeB) + 184px)}
 #sky strong{white-space:normal;text-align:center;width:max-content;max-width:85%}
 #sky .cards{grid-template-columns:repeat(2,minmax(0,1fr))}
 #sky .top button{padding:0 6px}
 #sky .card{padding:6px}
}
@media(max-width:600px) and (max-height:700px){
 #sky .grab{bottom:calc(var(--safeB) + 60px)}
 #sky .labopen{bottom:calc(var(--safeB) + 106px)}
 #sky.testing .grab{bottom:calc(var(--safeB) + 110px)}
 #sky.testing .labopen{bottom:calc(var(--safeB) + 156px)}
 #sky:has(:is(.grab,.labopen):not([hidden])) strong{display:none}
 #sky:has(.system:not([hidden])) :is(.stick,strong,footer,.labopen,.grab){visibility:hidden}
 #sky .system{max-height:calc(100% - 346px)}
 #sky.testing .stick{bottom:calc(var(--safeB) + 124px)}
}
@media(max-width:360px){
 #sky.aiming .wrist{width:124px}
 #sky.aiming .squad{top:calc(var(--safeT) + 180px);width:83px;grid-template-columns:repeat(2,40px)}
 #sky.aiming .pad{grid-template-columns:repeat(2,40px);grid-template-rows:repeat(2,40px)}
 #sky.aiming .pad button{grid-area:auto}
 #sky.aiming .pad button:nth-child(1){order:2}
 #sky.aiming .pad button:nth-child(4){order:3}
 #sky.aiming .load{grid-template-columns:40px 40px}
}
@media(max-width:600px) and (max-height:620px){
 #sky.testing strong{display:none}
 #sky.testing.aiming .wrist{width:104px}
 #sky.testing.aiming .squad{top:calc(var(--safeT) + 168px);width:83px;grid-template-columns:repeat(2,40px)}
 #sky.testing.aiming .load{bottom:calc(var(--safeB) + 176px);gap:2px}
 #sky.testing.aiming .shoot{height:40px}
}
@media(prefers-reduced-motion:reduce){
 #sky *{transition:none!important}
 #sky .scan{display:none}
}
/* Specials: one button an operator, under the squad. */
#sky .specials{position:absolute;z-index:2;right:var(--safeR);top:calc(var(--safeT) + 250px);width:169px;display:grid;grid-template-columns:1fr 1fr;gap:3px}
#sky .specials button{height:34px;padding:0 3px;display:flex;flex-direction:column;justify-content:center;align-items:center;line-height:12px;overflow:hidden}
#sky .specials small{font-size:9px;font-weight:600;color:var(--dim);white-space:nowrap}
#sky .specials button[data-state=ready]{border-color:var(--cyan)}
#sky .specials button[data-state=aiming]{border-color:#fff;background:#1d3a42}
#sky .specials button[data-state=locked]{border-color:var(--amber);background:#3c2d10}
#sky .specials button[data-state=locked] small{color:#ffd894}
#sky .specials .execute{grid-column:1/-1;background:var(--amber);border-color:var(--amber);color:#14191d;font-size:13px}
#sky .specials .unlock{grid-column:1/-1;height:28px}
#sky.aiming .specials,#sky.manual .specials{top:calc(var(--safeT) + 290px)}
#sky.packing .specials,#sky.placing .specials{display:none!important}
#sky .squad button{font-size:8px;padding-left:0;padding-right:0;letter-spacing:-.02em}
#sky aside:not(:empty){top:auto;bottom:calc(var(--safeB) + 150px);pointer-events:none;white-space:nowrap}
/* Two players: weapon silhouettes in one row where they fit (nine on a 390 px phone), wrapping only on narrower ones. */
#sky.rack.testing footer{display:flex;flex-wrap:wrap;justify-content:center;left:var(--safeL);right:var(--safeR);width:auto;max-width:none;transform:none;gap:2px;padding:0}
#sky.rack.testing footer button{flex:0 0 40px;width:40px;min-width:0;height:46px;padding:2px;font-size:0!important}
#sky.rack.testing footer button[hidden]{display:none}
@media(min-width:600px){#sky.rack.testing footer button{flex-basis:46px;width:46px}#sky.rack.testing footer button[aria-pressed=true]{flex-basis:96px;width:96px;font-size:9px!important}}
#sky.rack.special footer{display:none!important}
@media(orientation:landscape){#sky.rack.testing footer{left:calc(var(--safeL) + 104px)}#sky.rack.testing.manual footer{left:calc(var(--safeL) + 156px);right:calc(var(--safeR) + 128px)}}
/* Short screens: specials sit above the weapon row, and move out of the way of the fire buttons while aiming. */
@media(orientation:landscape) and (max-height:500px){#sky .specials{top:auto;bottom:calc(var(--safeB) + 54px);width:150px}#sky .specials button{height:30px}}
@media(orientation:landscape){#sky.manual .specials,#sky.aiming .specials{top:calc(var(--safeT) + 48px);bottom:auto;left:50%;right:auto;transform:translateX(-50%);width:240px}}
@media(max-width:360px){#sky.special .specials{top:calc(var(--safeT) + 58px);left:50%;right:auto;transform:translateX(-50%);width:104px}#sky.special .specials button[data-state]{display:none}}
`
