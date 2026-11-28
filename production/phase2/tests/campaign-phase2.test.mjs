import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {registerHooks} from 'node:module';
const dir=process.env.GAME_MODULES ??
  dirname(fileURLToPath(import.meta.url));
registerHooks({ resolve(name,ctx,next) {
  if (name.startsWith('game/')) return {url:pathToFileURL(resolve(dir,name.slice(5))).href,shortCircuit:true};
  return next(name,ctx);
} });
const {loadConfig}=await import('game/config.mjs');
const {createBattle,stepBattle}=await import('game/combat.mjs');
const {makeAI,startStage,tickStage}=await import('game/stages.mjs');
const {createProgressStore}=await import('game/progress.mjs');
const data=await readFile(process.env.GAME_CONFIG ?? join(dir,'inline-game-config.json'),'utf8');
const cfg=await loadConfig(null,{getElementById:id=> id==='inline-game-config'?{textContent:data}:null});
const first=cfg.stages[cfg.economy.initialStage];
const starter=cfg.economy.initialCharacter;
const recruit=first.unlockCharacter;
const firstClear=(id,stageId=first.id)=>({id,mode:'pve',winner:1,stageId});
function memory(){
  const entries=new Map();
  return {entries,getItem:k=>entries.get(k)??null,setItem:(k,v)=>entries.set(k,v)};
}
function playStage(id, profile, challenger) {
  assert.ok(profile.levels[challenger], 'PVE requires an owned fighter');
  const player = {id:'p1', team:1, characterId:challenger, level:profile.levels[challenger], x:cfg.spawn.playerX, y:cfg.spawn.playerY};
  const battle = createBattle(cfg, {id, mode:'pve', actors:[player]});
  startStage(battle, id);
  const hero = battle.actors[0];
  const ai = makeAI();
  for (let elapsed = 0; elapsed < cfg.rules.tickRate * 180 && !battle.result; elapsed++) {
    const foes = battle.actors.filter(a => a.team === 2 && a.hp > 0);
    const inputs = {};
    if (foes.length) {
      const distance = a => Math.hypot(a.x - hero.x, a.y - hero.y);
      const target = foes.reduce((near,a) => distance(a) < distance(near) ? a : near);
      const dx = target.x - hero.x, dy = target.y - hero.y;
      // This simulated player sends the same intents as the keyboard adapter.
      const aligned = Math.abs(dy) < 0.21;
      inputs.p1 = {
        x:aligned && Math.abs(dx) > 0.15 ? Math.sign(dx) : 0,
        y:aligned ? 0 : Math.sign(dy),
        basic:aligned && Math.abs(dx) <= 1.35,
        s1:aligned && Math.abs(dx) > 0.6 && Math.abs(dx) < 2.5 && !hero.cooldowns.s1,
        ult:aligned && Math.abs(dx) < 2.6 && hero.energy >= cfg.rules.energyMax,
        defend:hero.state === 'HIT' && hero.lockFrames > 12
      };
      for (const foe of foes) inputs[foe.id] = ai(battle,foe);
    }
    stepBattle(battle,inputs);
    tickStage(battle);
  }
  assert.equal(battle.result?.winner,1, id + ' must be winnable via ordinary inputs');
  return battle;
}


test('new PVE has five starters and a configured stage reward while a local mirror can pick the sixth fighter', async()=>{
  const store=createProgressStore(cfg,memory());
  const profile=store.read().profile;
  assert.equal(recruit,'laughing');
  assert.equal(cfg.roster.length,6);
  assert.equal(Object.keys(profile.levels).length,5);
  assert.equal(profile.levels[recruit],undefined);
  assert.equal((await store.updateSettings({selectedCharacter:recruit})).changed,false);
  assert.equal((await store.upgrade(recruit,1)).changed,false);
  const battle=createBattle(cfg,{id:'fair',mode:'pvp',actors:[1,2].map(team=>({
    id:'p'+team,team,characterId:recruit,x:6+team,y:2,level:team===1?5:1
  }))});
  assert.ok(battle.actors.every(a=>a.level===1));
  assert.equal(battle.actors[0].attack,battle.actors[1].attack);
  assert.equal(battle.actors[0].maxHp,battle.actors[1].maxHp);
});

test('normal battle inputs clear all three stages, recruit and upgrade at first clear, then reload',async()=>{
  const storage=memory(),store=createProgressStore(cfg,storage);
  let profile=store.read().profile, stage=first, hero=starter;
  for(let number=1;number<=3;number++) {
    assert.ok(profile.unlockedStages.includes(stage.id));
    const battle=playStage(stage.id,profile,hero);
    assert.equal(battle.actors[0].characterId,hero);
    if(number===3){
      const boss=battle.actors.find(a=>a.team===2 && a.characterId==='sacred');
      assert.equal(boss.hp,0);
    }
    const result={id:battle.id,mode:battle.mode,winner:battle.result.winner,stageId:stage.id};
    const settled=await store.settle(result);
    profile=settled.profile;
    assert.equal(settled.receipt.first,true);
    assert.equal(settled.receipt.points,stage.firstReward);
    assert.equal(settled.receipt.unlockedCharacter,number===1?recruit:null);
    assert.deepEqual((await store.settle(result)).profile,profile);
    if(number===1){
      assert.equal(profile.points,50);
      assert.equal(profile.levels[recruit],1);
      assert.equal((await store.updateSettings({selectedCharacter:recruit})).changed,true);
      profile=(await store.upgrade(recruit,1)).profile;
      assert.equal(profile.levels[recruit],2);
      assert.equal(profile.points,0);
      hero=createProgressStore(cfg,storage).read().profile.settings.selectedCharacter;
      assert.equal(hero,recruit);
    }
    stage=cfg.stages[stage.unlockStage];
  }
  assert.deepEqual(createProgressStore(cfg,storage).read().profile,profile);
  const repeat=await store.settle(firstClear('replay'));
  assert.equal(repeat.receipt.unlockedCharacter,null);
  assert.equal(repeat.receipt.first,false);
  assert.equal(repeat.profile.levels[recruit],2);
  assert.equal(repeat.profile.points,profile.points+first.repeatReward);
});

test('loss, locked stage and all noncampaign modes never issue the unlock',async()=>{
  const store=createProgressStore(cfg,memory());
  await store.settle({...firstClear('lost'),winner:2});
  assert.equal((await store.settle(firstClear('locked',first.unlockStage))).changed,false);
  for(const mode of ['vs_ai','training','pvp']){
    const r=await store.settle({...firstClear(mode),mode});
    assert.equal(r.receipt.points,0); assert.equal(r.receipt.unlockedCharacter,null);
  }
  assert.equal(store.read().profile.levels[recruit],undefined);
});

test('duplicate, overlapping settlements issue a single currency and character reward',async()=>{
  const storage=memory(),a=createProgressStore(cfg,storage),b=createProgressStore(cfg,storage);
  const same=await Promise.all([a.settle(firstClear('same')),b.settle(firstClear('same'))]);
  assert.equal(same.filter(s=>s.changed).length,1);
  const following=await b.settle(firstClear('second'));
  assert.equal(following.receipt.unlockedCharacter,null);
  assert.equal(a.read().profile.points,first.firstReward+first.repeatReward);
  assert.equal(a.read().profile.levels[recruit],1);
});

test('quota failure can retry the whole first clear and recover from a later corrupt primary',async()=>{
  const storage=memory(),store=createProgressStore(cfg,storage),set=storage.setItem;
  storage.setItem=(key,value)=>{if(!key.endsWith('.backup'))throw Error('quota');set(key,value)};
  const fail=await store.settle(firstClear('retry'));
  assert.equal(fail.changed,false);assert.equal(fail.receipt,undefined);
  assert.equal(store.read().profile.points,0);assert.equal(store.read().profile.levels[recruit],undefined);
  storage.setItem=set;
  await store.settle(firstClear('retry'));
  await store.updateSettings({selectedCharacter:recruit});
  storage.setItem('echo-ring.progress.v1','broken');
  const recovered=store.read();
  assert.equal(recovered.blocked,false);
  assert.equal(recovered.profile.levels[recruit],1);assert.equal(recovered.profile.points,first.firstReward);
});

test('six-fighter legacy owner retains upgraded level, unspent points and choice, including before first clear',async()=>{
  const storage=memory(),store=createProgressStore(cfg,storage),before=store.read().profile;
  before.config_version='0.1.4-rc.2+fighters.0.4+R1.1';
  before.levels[recruit]=4;before.settings.selectedCharacter=recruit;before.points=73;
  storage.setItem('echo-ring.progress.v1',JSON.stringify(before));
  assert.deepEqual(store.read().profile,before);
  const clear=await store.settle(firstClear('old'));
  assert.equal(clear.receipt.unlockedCharacter,null);
  assert.equal(clear.profile.points,123);assert.equal(clear.profile.levels[recruit],4);
  assert.equal(clear.profile.settings.selectedCharacter,recruit);
  assert.deepEqual(createProgressStore(cfg,storage).read().profile,clear.profile);
});

test('older historical first clear grants the new entitlement once, preserving original receipts, points and preferences',async()=>{
  for(const schema of [1,2]){
    const storage=memory(),store=createProgressStore(cfg,storage),before=store.read().profile;
    before.schema_version=schema;before.config_version='older';
    if(schema===1)before.levels={shell:3,cloud:2};
    before.clearedStages=[first.id];before.unlockedStages=[first.id,first.unlockStage];
    before.points=86;before.settings.volume=.48;
    before.settlements.old={points:50,first:true,unlockedCharacter:schema===1?'cloud':null,nextStage:first.unlockStage};
    storage.setItem('echo-ring.progress.v1',JSON.stringify(before));
    const restored=store.read();assert.equal(restored.blocked,false);assert.equal(restored.profile.levels[recruit],1);
    assert.match(restored.notice,/已补发历史首通角色/);
    assert.equal(restored.profile.points,before.points);
    assert.equal(restored.profile.settings.volume,.48);assert.deepEqual(restored.profile.settlements,before.settlements);
    if(schema===1)assert.equal(restored.profile.levels.shell,3);
    const persisted=await store.updateSettings({selectedCharacter:recruit});
    assert.equal(persisted.changed,true);
    const second=store.read();assert.equal(second.notice,'');assert.equal(second.profile.levels[recruit],1);
    assert.deepEqual(second.profile.settlements,before.settlements);
  }
});
