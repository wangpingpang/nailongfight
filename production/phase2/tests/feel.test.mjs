import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import test from 'node:test';

if(!process.env.T07_MODULES) throw Error('Set T07_MODULES to the extracted candidate module directory');
const dir=resolve(process.env.T07_MODULES), moduleUrl=name=>pathToFileURL(join(dir,name)).href;
const {createBattle,stepBattle}=await import(moduleUrl('combat.mjs'));
const {makeAI}=await import(moduleUrl('stages.mjs'));
const {projection,arenaFrame,fighterSize,tagTextSize}=await import(moduleUrl('arena-camera.mjs'));
const {impactHoldFrames}=await import(moduleUrl('impact-timing.mjs'));
const {createSceneMusic}=await import(moduleUrl('scene-music.mjs'));
const {createRound,recordTick,recordPaint,finishRound}=await import(moduleUrl('playtest-log.mjs'));
const cfg=JSON.parse(await readFile(join(dir,'inline-game-config.json')));
const hz=cfg.rules.tickRate;
function duel(x1=cfg.spawn.playerX,x2=cfg.spawn.opponentX,p1='laughing',p2='melancholy') {
  const actors=[{id:'p1',team:1,x:x1,y:cfg.spawn.playerY,characterId:p1},{id:'p2',team:2,x:x2,y:cfg.spawn.opponentY,characterId:p2}];
  const b=createBattle(cfg,{id:'test',mode:'pvp',actors});
  b.sceneId=cfg.defaultScene;return b;
}

for(const [width,height] of [[1366,768],[1024,576],[900,310]]){
  test('镜头在双侧走位保持交手者可见 '+width+'×'+height,()=>{
    const b=duel(), v=projection(width,height,cfg);
    const initial=arenaFrame(v,b);assert.equal(initial.size,2/3);
    const bounds=[initial.left];
    const inspect=()=>{
      const f=arenaFrame(v,b);
      assert.ok(f.left>=-1e-9&&f.left+f.size<=1+1e-9);
      for(const a of b.actors){
        const x=(v.x(a.x)/width-f.left)/f.size, foot=v.y(a.y)/height;
        const size=fighterSize(v,cfg.rules,a.y);
        const head=foot-(size*.94+tagTextSize(size)*1.4)/height;
        assert.ok(x>=-1e-6&&x<=1+1e-6,'fighter center clipped');
        assert.ok(head>=f.top-1e-6 && foot+size*.07/height<=f.top+f.size+1e-6,'nameplate or feet clipped');
      }
      return f.left;
    };
    for (const dx of [-1,1,-1]) {
      for(let i=0;i<270;i++){
        const intents={p1:{x:dx,y:dx},p2:{x:dx,y:-dx}};
        stepBattle(b,intents);inspect();
      }
      bounds.push(inspect());
    }
    assert.ok(bounds[1]<bounds[0] && bounds[2]>bounds[0] && bounds[3]<bounds[2]);
    assert.deepEqual(arenaFrame(v,b),arenaFrame(v,b));
  });
}

test('普攻命中后，反馈停顿、受击与脱身窗口同步',()=>{
  const b=duel(8,8.8), log=createRound(b), hp=b.actors[1].hp;
  const tick=(inputs={})=>{stepBattle(b,inputs);recordTick(log,b,inputs)};
  tick({p1:{basic:true}});
  while(!b.events.some(e=>e.type==='hit') && b.frame<60) tick();
  const hit=b.events.find(e=>e.type==='hit');assert.ok(hit);assert.ok(hit.damage>0);
  assert.equal(b.actors[1].hp,hp-hit.damage); assert.equal(b.actors[1].state,'HIT');
  assert.equal(impactHoldFrames(b.events,cfg.rules.impactHoldFrames),cfg.rules.impactHoldFrames[hit.impact]);
  assert.equal(log.record.players.p1.firstHitFrame,b.frame);
  assert.equal(b.actors[0].energy,cfg.rules.basicEnergy);
  tick({p2:{defend:true,x:1}});
  assert.equal(b.actors[1].state,'ESCAPE');assert.equal(b.actors[1].cooldowns.defend,cfg.rules.escapeCd);
  assert.equal(log.record.players.p2.longestHitDownGetupFrames,1);
  assert.equal(log.record.players.p2.escapes,1);
});

test('六角色 36 组固定 AI 对局均可满能并经真实输入启动奥义',()=>{
  let completed=0,used=0, min=Infinity,max=0;
  for(const p1 of cfg.roster) for(const p2 of cfg.roster){
    const b=duel(cfg.spawn.playerX,cfg.spawn.opponentX,p1,p2);
    const ai=makeAI(),log=createRound(b);
    while(!b.result&&b.frame<cfg.rules.duelLimit+1) {
      const intents=Object.fromEntries(b.actors.map(a=>[a.id,ai(b,a)]));
      stepBattle(b,intents);recordTick(log,b,intents);
    }
    assert.ok(b.result);completed++;
    const cast=Object.values(log.record.players).filter(p=>p.firstUltFrame!==null);
    if(cast.length) used++;
    assert.ok(cast.length>0,p1+' / '+p2);
    assert.ok(cast.some(p=>p.firstFullFrame!==null && p.firstFullFrame<p.firstUltFrame && p.firstUltPressFrame<=p.firstUltFrame));
    min=Math.min(min,b.frame);max=Math.max(max,b.frame);
  }
  assert.equal(completed,36);assert.equal(used,36);
  console.log('AI 逻辑对局范围',min/hz,max/hz);
});

test('客机记录仅保留可观察的帧时与反馈；隐藏和暂停区间不算入帧时',()=>{
  const b=duel();b.onlineRole='guest';const log=createRound(b);assert.deepEqual(log.record.players,{});
  recordPaint(log,0,true);recordPaint(log,16,true);recordPaint(log,8010,false);
  recordPaint(log,8020,true);recordPaint(log,8037,true);
  const r=finishRound(log,b,'left');assert.equal(r.outcome.reason,'left');assert.equal(r.render.intervals,2);
  assert.equal(r.render.worstMs,17);assert.equal(r.render.p95MsUpper,17);
});

test('五场配乐检查启动、轮换、暂停、恢复与停止的运行路由',async()=>{
  const paths=[],active=new Set(),sources=[];
  const param=()=>({value:0,setTargetAtTime(){},cancelScheduledValues(){},setValueAtTime(){},linearRampToValueAtTime(){}});
  const audio={currentTime:10,destination:{},decodeAudioData:async()=>({duration:200}),
    createGain:()=>({gain:param(),connect(){},disconnect(){}}),
    createBufferSource:()=>{const s={context:audio,connect(){},disconnect(){},start(){active.add(s);sources.push(s)},stop(){active.delete(s)}};return s;}
  };
  const music=createSceneMusic(()=>audio,async path=>{paths.push(path);return new ArrayBuffer(0)});
  const flush=()=>new Promise(done=>setImmediate(done));
  music.setVolume(.5);
  assert.equal(Object.keys(cfg.scenes).length,5);
  for(const id of Object.keys(cfg.scenes)){
    const track=cfg.sceneMusic.tracks[id];
    music.start(track);await flush();
    assert.equal(active.size,1);assert.equal(paths.at(-1),track.path);
    assert.equal(sources.at(-1).loopEnd,track.loopEndSample/track.sampleRate);
    music.pause(); assert.equal(active.size,0);
    music.resume(); await flush();assert.equal(active.size,1);
  }
  music.stop();assert.equal(active.size,0);
});

for(const [scene,close] of [['echo-workshop',true],['lantern-stage',false],['melon-market',true],['bamboo-hall',true],['rain-tram',false]]) {
  test('场景演出与普通对局输入相连 '+scene,()=>{
    const b=duel(close?8:2,close?8.8:11,'laughing','laughing');b.sceneId=scene;
    const ai=makeAI();
    for(let i=0;!b.result&&i<cfg.rules.duelLimit;i++) {
      const inputs={};
      if (close || b.performance.reaction) {
        for(const a of b.actors) inputs[a.id]=ai(b,a);
      } else if(i===0 || i===5) inputs[i===0?'p1':'p2']={s1:true};
      stepBattle(b,inputs);
      if(b.performance.reaction && scene!=='rain-tram') break;
      if(b.performance.reaction?.interrupted) break;
    }
    if(scene==='echo-workshop') assert.equal(b.performance.reaction,null);
    else {
      assert.ok(b.performance.reaction?.frame>0);
      if(scene==='rain-tram')assert.ok(b.performance.reaction.interrupted,'contact interrupts the double-miss reaction');
    }
  });
}
