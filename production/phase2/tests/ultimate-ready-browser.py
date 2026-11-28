"""Desktop game acceptance: normal training inputs plus deterministic host/guest HUD fixtures."""
import argparse
import json
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('html',type=Path)
parser.add_argument('--chromium',required=True)
parser.add_argument('--samples',type=Path,required=True)
args=parser.parse_args()
args.samples.mkdir(parents=True,exist_ok=True)

HARNESS=r'''async () => {
  const {createUI}=await import('game/ui.mjs'),{createBattle,stepBattle}=await import('game/combat.mjs');
  const {createProgressStore}=await import('game/progress.mjs'),{loadConfig}=await import('game/config.mjs');
  const {applyRoomFrame}=await import('game/online-room.mjs');
  const cfg=await loadConfig(),storage={getItem:()=>null,setItem(){}};
  const profile=createProgressStore(cfg,storage).read().profile;
  profile.settings={volume:0,reduceEffects:true,bindings:structuredClone(cfg.input)};
  profile.settings.bindings.p1.ult='KeyV';profile.settings.bindings.p2.ult='KeyB';
  const fixture=document.createElement('div');document.body.replaceChildren(fixture);
  const ui=createUI(fixture,{});
  ui.setData(cfg,profile);
  const make=(role,id,mode='pvp')=>{
    const actors=[{id:'p1',team:1,characterId:cfg.roster[0],x:6,y:3},{id:'p2',team:2,characterId:cfg.roster[1],x:10,y:3}];
    const b=createBattle(cfg,{id,mode,actors});b.onlineRole=role;return b;
  };
  const values=()=>Array.from(fixture.querySelectorAll('.ultimate-cue'),n=>n.textContent);
  const expect=(cond,why)=>{ if(!cond)throw Error(why); };
  const host=make('host','network'),guest=make('guest','network');
  const trails=[],authoritative=[],replayed=[];
  const tick=b=>{stepBattle(b);const filtered=b.events.filter(x=>x.type==='ultimate-ready');
    if(filtered.length){authoritative.push(...filtered);trails.push({frame:b.frame,events:structuredClone(b.events)});}
  };
  const sync=()=>{
    const snap={frame:host.frame,actors:host.actors.map(a=>({...a,cast:null})),entities:[],telegraphs:[],reaction:null,dialogue:null,trail:trails,result:null};
    applyRoomFrame(guest,snap,()=>replayed.push(...guest.events.filter(x=>x.type==='ultimate-ready')));
  };
  ui.renderBattle(host);expect(values().every(x=>x===''),'No ready cue on spawn');
  const setReady=(a,b)=>{a.energy=cfg.rules.energyMax;a.cooldowns.ult=b};
  setReady(host.actors[1],2);tick(host);sync();
  expect(authoritative.length===0,'Cooling down at full energy anticipates readiness');
  tick(host);tick(host);sync();sync();
  ui.renderBattle(host);expect(values().every(x=>x===''),'Host received the guest-only cue');
  // Use distinct UI roots per role (as on different browser clients).
  const guestRoot=document.createElement('div');document.body.append(guestRoot);
  const gu=createUI(guestRoot,{});gu.setData(cfg,profile);gu.renderBattle(guest);
  const gv=()=>Array.from(guestRoot.querySelectorAll('.ultimate-cue'),n=>n.textContent);
  expect(gv()[0]===''&&gv()[1]==='奥义就绪 · V','Guest does not see their local remapped key on P2');
  setReady(host.actors[0],0);tick(host);sync();ui.renderBattle(host);gu.renderBattle(guest);
  expect(values()[0]==='奥义就绪 · V'&&values()[1]==='','Host local-only check');
  expect(gv()[0]===''&&gv()[1]==='奥义就绪 · V','Guest was told about host readiness');
  expect(JSON.stringify(replayed)===JSON.stringify(authoritative),'Network replay order/content diverged');
  const local=make(null,'local');setReady(local.actors[0],0);setReady(local.actors[1],0);stepBattle(local);
  ui.renderBattle(local);
  expect(values().join('|')==='奥义就绪 · V|奥义就绪 · B','Local co-op split key rows');
  const hp=document.querySelector('.hud-top').getBoundingClientRect(),field=document.querySelector('.arena-wrap').getBoundingClientRect();
  expect(hp.bottom<=field.top+1,'Cue covers arena');
  const cue=fixture.querySelector('.ultimate-cue');
  expect(getComputedStyle(cue).animationName==='none','Unexpected cue animation');
  const mute=profile.settings.volume===0;
  const marks=local.actors.map(a=>a.ultimateReadyFrame);
  for(let j=0;j<cfg.rules.tickRate*3;j++){
     stepBattle(local);ui.renderBattle(local);
     expect(!local.events.some(e=>e.type==='ultimate-ready'),'Repeated full-frame cue');
  }
  expect(values().every(x=>x===''),'Flash did not expire');
  expect(local.actors.every((a,i)=>a.ultimateReadyFrame===marks[i]),'Latched event frame drifted');
  local.actors[0].energy=0;stepBattle(local);ui.renderBattle(local);
  setReady(local.actors[0],0);stepBattle(local);ui.renderBattle(local);
  expect(values()[0]==='奥义就绪 · V'&&values()[1]==='','Could not cue a new activation');
  local.actors[0].energy=0;stepBattle(local);ui.renderBattle(local);
  expect(values().every(x=>x===''),'Active cue not cleared on spend');
  const rematch=make(null,'rematch');ui.renderBattle(rematch);
  expect(values().every(x=>x===''),'Rematch retained HUD state');
  return {build:cfg.version,networkEvents:authoritative,guestReplayed:replayed,remappedKeys:['V','B'],timeoutSeconds:2.2,muted:mute,reduceEffects:profile.settings.reduceEffects};
}'''

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--disable-dev-shm-usage','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
    try:
        page=browser.new_page(viewport={'width':1280,'height':800},reduced_motion='reduce')
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(args.html.resolve().as_uri(),timeout=45000);page.get_by_role('button',name=re.compile('^训练')).click()
        page.get_by_role('button',name='进入训练',exact=True).click()
        page.get_by_role('button',name='暂停',exact=True).wait_for()
        hp=page.locator('[role=meter]').nth(1)
        ult=page.locator('.skill-strip .hud-skill').nth(4)
        basic=page.locator('.skill-strip .hud-skill kbd').first.inner_text().lower()
        key=ult.locator('kbd').inner_text().lower()
        cues=page.locator('.ultimate-cue');assert cues.count()==2
        page.evaluate("""() => {window.cueObservations=[];for(const n of document.querySelectorAll('.ultimate-cue')){
            new MutationObserver(()=>{if(n.textContent)window.cueObservations.push(n.textContent)}).observe(n,{childList:true,subtree:true});}}""")
        deadline=time.monotonic()+65
        since=time.monotonic();last=int(hp.get_attribute('aria-valuenow'))
        while time.monotonic()<deadline and not cues.first.inner_text():
            if time.monotonic()-since>1.55:
                page.keyboard.down('d');page.wait_for_timeout(220);page.keyboard.up('d');since=time.monotonic()
            page.keyboard.press(basic);page.wait_for_timeout(75)
            actual=int(hp.get_attribute('aria-valuenow'))
            if actual!=last:last=actual;since=time.monotonic()
        assert cues.first.inner_text()=='奥义就绪 · '+key.upper()
        assert not cues.nth(1).inner_text()
        page.screenshot(path=str(args.samples/'ultimate-ready.png'))
        page.keyboard.press(key);page.wait_for_function("!document.querySelector('.vitals .hud-meta').textContent.includes('能量 100')",timeout=3000)
        assert page.evaluate('window.cueObservations')==['奥义就绪 · '+key.upper()]
        assert not cues.first.inner_text()
        fixture=browser.new_page(viewport={'width':1280,'height':800},reduced_motion='reduce')
        fixture.on('pageerror',lambda e:errors.append(str(e)))
        fixture.goto(args.html.resolve().as_uri());fixture.get_by_role('button',name='进入人机对战',exact=True).wait_for()
        result=fixture.evaluate(HARNESS);assert not errors,errors
        result.update(training='actual keyboard and battle HUD; once on full and cleared after spending',errors=errors)
        (args.samples/'ultimate-ready.json').write_text(json.dumps(result,indent=2,ensure_ascii=False))
        print(json.dumps(result,ensure_ascii=False),flush=True)
    finally:browser.close()
