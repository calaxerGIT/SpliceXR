"""Graphics checks. Run from senders with Playwright: python room/game/view/check.py
CHROMIUM selects a browser, SHOTS=folder saves a picture of each quality level. Everything is served from
memory and uses the software renderer, so it says nothing about speed on a phone."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOM = Path(__file__).resolve().parents[2]
html = (ROOM/"index.html").read_text().replace("function watch(now){", "window.test={openSky,closeSky,get sky(){return sky}}\nfunction watch(now){", 1)
INSIDE = """return {input,turn,renderer,scene,fx,setLook,crater(at){
    const ids=new Set(carve(state.terrain,at.x,at.y,at.z,at.radius)), s=performance.now()
    land.burn(at); ids.forEach(id=>land.rebuild(id)); const built=performance.now()-s
    land.relight(ids); return {lost:fort.settle().map(s=>s.kind),ids:[...ids],built,near:land.waiting.size}},
  project,get tier(){return tier},get ratio(){return ratio},get shake(){return rig.shake},get state(){return state},get land(){return land},get fort(){return fort},dispose"""

def serve(route):
    path = route.request.url.split("127.0.0.1/")[1]
    if not path:
        return route.fulfill(content_type="text/html", body=html)
    file = ROOM/path
    if not path.startswith("game/") or not file.is_file():
        return route.fulfill(status=404)
    body = file.read_text()
    if path.endswith("view/sky.js"):
        body = body.replace("crypto.getRandomValues(new Uint32Array(1))[0]", "7").replace("return {input,turn,dispose", INSIDE)
        body = "import {carve} from '../rules/terrain.js'\n" + body
    route.fulfill(content_type="text/javascript", body=body)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--enable-unsafe-swiftshader"])
    page = browser.new_page(viewport={"width": 852, "height": 393}, has_touch=True, device_scale_factor=2)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text[:600]) if m.type == "error" and "404" not in m.text else None)
    page.route("**/*", serve)
    page.goto("http://127.0.0.1/")

    # Automatic quality: only down, not for one slow second, and not when going down does not help.
    assert page.evaluate("""async()=>{
      const {governor,STEPS}=await import('/game/view/effects.js'), run=list=>{const g=governor();return list.map(f=>g.feed(f)).filter(x=>x!==null)}
      const twice=(a,n)=>Array(n).fill(a)
      return [run([...twice(20,2),...twice(60,30)]), run([60,60,...twice([40,60],20).flat()]),
        run([60,60,30,30,60,60,...twice(60,40)]), run(twice(30,60)), run(twice(0,60).map((_,i)=>10*1.02**i)).length<STEPS.length]
    }""") == [[], [], [1], [1, 2], True]

    page.evaluate("localStorage.setItem('splice-sky-quality','high');localStorage.setItem('splice-sky-armory',JSON.stringify({points:520,levels:{grenade:1,digger:1},picks:['grenade','digger']}));test.openSky()")
    page.wait_for_function("!!test.sky.view")
    page.evaluate("window.v=test.sky.view")

    # The armory: the game waits, points buy what they can pay for, two picks at most, and all of it is kept.
    print("armory", page.evaluate("""async()=>{
      const wait=()=>new Promise(r=>setTimeout(r,300)), $=s=>document.querySelector('#sky '+s), kept=()=>JSON.parse(localStorage.getItem('splice-sky-armory'))
      const tick=v.state.tick;await wait()
      if($('.armory').hidden||v.state.tick!==tick)throw Error('the game did not wait')
      if(!$('[data-buy=pulse]')||$('[data-pick=pulse]').disabled===false||!$('[data-pick=rocket]').disabled)throw Error('locks')
      $('[data-buy=pulse]').click()                     // 520-300
      if(kept().points!==220||!$('[data-buy=rocket]').disabled||$('[data-buy=flak]').disabled)throw Error('prices '+kept().points)
      $('[data-buy=rocket]').click();if(kept().points!==220)throw Error('bought without points')
      $('[data-pick=pulse]').click();if(kept().picks.join()!=='digger,pulse')throw Error(kept().picks)
      $('[data-pick=grenade]').click();$('[data-pick=digger]').click()
      if(kept().picks.join()!=='grenade,digger')throw Error(kept().picks)
      $('[data-pick=pulse]').click();$('.start').click();await wait()
      const packed=Object.keys(v.state.teams[0].loadout).join(), shown=[...document.querySelectorAll('#sky footer button:not([hidden])')].map(b=>b.dataset.weapon).join()
      if(packed!=='rocket,mortar,pulse,digger,siege,salvo,rail'||shown!=='rocket,mortar,pulse,digger'||!v.state.tick)throw Error(packed+' '+shown)
      return packed
    }"""))
    page.wait_for_timeout(700)

    # A crater where eight chunks meet: only those are rebuilt, and afterwards shape and light match a new build.
    print("crater", page.evaluate("""async()=>{
      const before=new Map(v.land.meshes), r=v.crater({x:-16,y:11,z:0,radius:3})
      for(const [id,m] of before)if(!r.ids.includes(id)&&v.land.meshes.get(id)!==m)throw Error('rebuilt '+id)
      if(!r.near)throw Error('no neighbours to light')
      while(v.land.waiting.size)v.land.tick(50)
      const {terrain}=await import('/game/view/terrain.js'), fresh=terrain(v.scene,v.state.terrain,null)
      fresh.burn({x:-16,y:11,z:0,radius:3})
      let burnt=0
      for(const id of [...fresh.meshes.keys()])fresh.rebuild(id)
      if(fresh.meshes.size!==v.land.meshes.size)throw Error('chunks')
      for(const [id,m] of fresh.meshes)for(const name of ['position','normal','ao','burn']){
        const a=m.geometry.attributes[name].array, b=v.land.meshes.get(id).geometry.attributes[name].array
        if(a.length!==b.length||a.some((x,i)=>Math.abs(x-b[i])>1e-5))throw Error(name+' differs in '+id)
        if(name==='burn')burnt+=a.filter(x=>x>.5).length
      }
      fresh.dispose()
      if(!burnt)throw Error('not scorched')
      return {rebuilt:r.ids.length,ms:+r.built.toFixed(1),neighbours:r.near,burnt}
    }"""))
    page.evaluate("v.crater({x:-6,y:11,z:-1,radius:2.5})")

    # The base: all kinds of pieces on both islands, and one breaks off when the ground that holds it goes, only once.
    print("base", page.evaluate("""()=>{
      const all=v.fort.spots, kinds=new Set(all.map(s=>s.kind)), wall=all.find(s=>s.kind==='wall'&&s.at.x>0)
      if(kinds.size!==12||all.filter(s=>s.at.x<0).length<18||all.filter(s=>s.at.x>0).length<18)throw Error([...kinds]+' '+all.length)
      const [x,y,z]=wall.hold, first=v.crater({x,y,z,radius:2}), again=v.crater({x,y,z,radius:2})
      if(!first.lost.includes('wall')||!wall.lost||again.lost.length)throw Error(JSON.stringify([first.lost,again.lost]))
      // Nothing may look like cover that is not there: whatever a shot can meet above the paths has ground behind it.
      for(const s of all)if(['barrier','bags','crate','screen'].includes(s.kind)&&!s.lost&&!v.land.solid(...s.hold))throw Error(s.kind+' without ground')
      return {pieces:all.length,lost:first.lost,calls:v.renderer.info.render.calls,triangles:v.renderer.info.render.triangles}
    }"""))

    for level, kind in (("low", "MeshLambertMaterial"), ("medium", "MeshLambertMaterial"), ("high", "MeshStandardMaterial")):
        page.evaluate("q=>v.setLook(q)", level)
        page.wait_for_timeout(1500)
        assert page.evaluate("v.tier") == level and page.evaluate("[...v.land.meshes.values()][0].material.type") == kind
        if os.getenv("SHOTS"):
            page.screenshot(path=f"{os.environ['SHOTS']}/{level}.png")
    assert not page.evaluate("(()=>{let n=0;v.scene.traverse(o=>{if(o.material?.isMeshPhysicalMaterial)n++});return n})()")

    load = page.evaluate("[v.renderer.info.render.calls,v.renderer.info.render.triangles]")
    assert load[0] < 150 and load[1] < 165000, load

    # A big weapon is taken from close by, aimed from anywhere, lifted, and put down a turn later. Fire changes the wood.
    print("guns", page.evaluate("""async()=>{
      const wait=()=>new Promise(r=>setTimeout(r,400)), s=v.state, u=s.units.find(u=>u.id===s.active), grab=document.querySelector('#sky .grab')
      const g=s.stations.find(g=>g.x*u.x>0&&g.weapon==='siege'), button=document.querySelector('#sky [data-weapon=siege]'), home={x:u.x,y:u.y,z:u.z}
      if(!grab.hidden||!button.hidden)throw Error('shown too early')
      Object.assign(u,{x:g.x+1.2,y:g.y,z:g.z});await wait()
      if(grab.dataset.act!=='take')throw Error('take '+grab.dataset.act)
      grab.click();await wait()
      if(u.weapon!=='siege'||button.hidden||grab.dataset.act!=='lift')throw Error('not taken')
      Object.assign(u,home);await wait()
      if(!grab.hidden||button.hidden||u.weapon!=='siege')throw Error('not controlled from afar')
      Object.assign(u,{x:g.x+1.2,y:g.y,z:g.z});await wait()
      grab.click();await wait()
      if(!g.carried||grab.dataset.act!=='place')throw Error('not lifted')
      grab.click();if(!g.carried)throw Error('put down too soon')
      g.since=-1;grab.click();await wait()
      if(g.carried||u.weapon!=='siege')throw Error('not put down')
      u.weapon='rocket';Object.assign(u,home)
      const w=s.wood.find(w=>w.kind==='tree'), seen=k=>{const m=v.fort.kinds[k];let n=0;for(let i=0;i<m.count;i++)n+=m.instanceMatrix.array[i*16]!==0;return n}, before=[seen('tree'),seen('char')]
      v.fort.change({...w,state:'burnt'})
      if(seen('tree')!==before[0]-1||seen('char')!==before[1]+1)throw Error('tree not burnt')
      v.fort.change(w)
      return {stations:s.stations.length,wood:s.wood.length}
    }"""))

    # Research: only beside the own base, from the panel, and stronger walls get a new look.
    print("research", page.evaluate("""async()=>{
      const wait=()=>new Promise(r=>setTimeout(r,400)), s=v.state, u=s.units.find(u=>u.id===s.active), b=s.bases[u.team], open=document.querySelector('#sky .labopen'), $=q=>document.querySelector('#sky .lab '+q)
      const home={x:u.x,y:u.y,z:u.z}, team=s.teams[u.team]
      if(!open.hidden)throw Error('research far from the base')
      Object.assign(u,{x:b.x+2.8,y:b.y,z:b.z});await wait()
      if(open.hidden)throw Error('no research button')
      open.click();await wait()
      $('[data-research=nuke]').click();if(team.lab)throw Error('nuke before the weapons lab')
      team.lab={id:'a4',name:'walls',left:2};await wait()
      $('[data-research=arms]').click();await wait()
      if(team.lab.name!=='arms'||s.phase!=='aim')throw Error('changing the subject')
      const look=()=>v.scene.children.filter(o=>o.isMesh&&o.position.x===b.x&&o.position.z===b.z).map(o=>o.geometry.uuid).join(), old=look()
      team.tech.walls=1;await wait()
      if(!old||look()===old)throw Error('walls look the same')
      team.tech.walls=0;team.lab=null;Object.assign(u,home);await wait()
      if(!open.hidden)throw Error('button stays')
      return s.units.length
    }"""))

    # Switching again and again, and new games, keep nothing.
    # Skeletons get their texture when they are first seen, so those are left out.
    memory = "(()=>{const m=v.renderer.info.memory;let bones=0;v.scene.traverse(o=>{if(o.isSkinnedMesh&&o.skeleton.boneTexture)bones++});return [m.geometries,m.textures-bones,v.renderer.info.programs.length]})()"
    for level in ("low", "medium", "high"):     # once first, so that everything in view has been drawn at least one time
        page.evaluate("q=>v.setLook(q)", level)
        page.wait_for_timeout(500)
    first = page.evaluate(memory)
    for level in ("low", "medium", "high") * 2:
        page.evaluate("q=>v.setLook(q)", level)
        page.wait_for_timeout(250)
    page.wait_for_timeout(300)
    assert page.evaluate(memory) == first, (first, page.evaluate(memory))
    new = page.locator("#sky [data-do=new]")
    system = page.locator("#sky [data-do=system]")
    start = page.get_by_text("Start game", exact=True)
    for _ in range(4):                          # an even number, so that a player starts
        system.tap()
        new.tap()
        start.tap()
        page.wait_for_timeout(300)
    after = page.evaluate(memory)
    assert after[0] < first[0]+45 and after[1] <= first[1] and after[2] <= first[2], (first, after)

    # Effects, with and without Reduce Motion. The pools never grow.
    boom = """()=>{v.fx.clear();v.fx.play('exploded',{x:-6,y:13,z:0});const n=k=>v.fx.live[k].filter(p=>p.life>0)
      return [n('spark').some(p=>p.size>6),n('chip').length+n('smoke').length+n('spark').length,Object.values(v.fx.live).map(a=>a.length).join()]}"""
    fire = "()=>{const i=v.input,{x,y}=v.project();i.begin(5,x,y,0);for(let k=1;k<9;k++)i.move(5,x,y-k*4,k);i.end(5,900)}"
    page.evaluate("v.setLook('low')")          # turns take real time, and the software renderer is slow
    page.evaluate("v.fx.share=1")
    lively = page.evaluate(boom)
    page.evaluate(fire)
    page.wait_for_function("v.shake>0", timeout=20000)
    if os.getenv("SHOTS"):
        page.screenshot(path=f"{os.environ['SHOTS']}/explosion.png")
    page.emulate_media(reduced_motion="reduce")
    calm = page.evaluate(boom)
    assert lively[0] and not calm[0] and calm[1] < lively[1]/2 and calm[2] == lively[2], (lively, calm)
    for _ in range(2):
        system.tap()
        new.tap()
        start.tap()
        page.wait_for_timeout(300)
    page.wait_for_function("!v.shake&&v.state.phase==='aim'", timeout=20000)
    page.evaluate("window.shaken=0;(function look(){shaken=Math.max(shaken,v.shake);requestAnimationFrame(look)})()")
    page.evaluate(fire)
    page.wait_for_function("v.state.phase==='settle'", timeout=20000)
    page.wait_for_timeout(300)
    assert page.evaluate("shaken") == 0

    # Closing gives everything back.
    page.evaluate("window.info=v.renderer.info;window.gone=v.renderer.getContext();test.closeSky()")
    left = page.evaluate("[info.memory.geometries,info.memory.textures,info.programs.map(p=>p.type)]")
    # Three.js keeps its own few shadow programs until the context goes, and closing ends the context.
    assert left[:2] == [0, 0] and set(left[2]) <= {"MeshDepthMaterial"} and len(left[2]) < 16, left
    assert page.evaluate("gone.isContextLost()")
    page.evaluate("test.openSky()")
    page.wait_for_function("!!test.sky.view")
    page.wait_for_timeout(300)
    assert not errors, errors
    print("Graphics checks passed, memory while playing", first, "after closing", left)
