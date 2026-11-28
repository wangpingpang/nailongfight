import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';

const dir=resolve(process.env.T07_MODULES);
const {createBattle,stepBattle}=await import(pathToFileURL(join(dir,'combat.mjs')));
const {createInput}=await import(pathToFileURL(join(dir,'controls.mjs')));
const cfg=JSON.parse(readFileSync(join(dir,'inline-game-config.json')));
function key(code,type='keydown'){
  const e=new Event(type,{cancelable:true});
  Object.defineProperty(e,'code',{value:code});return e;
}
function arena({slot='p1',full=true,near=false}={}){
  const c=structuredClone(cfg);
  if(full)c.rules.energyStart=c.rules.energyMax;
  const ids=['p1','p2'];
  const b=createBattle(c,{id:'timing',mode:'pvp',actors:ids.map((id,i)=>({id,team:i+1,characterId:'laughing',x:i===0?4:(near?4.8:12),y:3}))});
  const a=b.actors.find(x=>x.id===slot);
  const target=new EventTarget(), input=createInput(c.input,target);input.setActive(true);
  const command=(s,k,override)=>{const code=override??c.input[s][k];target.dispatchEvent(key(code));target.dispatchEvent(key(code,'keyup'))};
  const tick=(...keys)=>{for(const k of keys)command(slot,k);
    stepBattle(b,{p1:input.read('p1'),p2:input.read('p2')});return b.events.map(e=>[e.type,e.actionId,e.sourceId]);};
  const window=(k='s1',remaining=5)=>{tick(k);for(let f=0;f<300 && a.duration-a.age>remaining;f++)tick();
    assert.equal(a.duration-a.age,remaining);};
  return {b,a,tick,window,command,target};
}
for(const slot of ['p1','p2'])test(slot+' 满能时优先执行预输入的奥义，次帧普攻抢不走收招窗口',()=>{
  const {b,a,tick,window}=arena({slot});
  window(); const at=b.frame+1;tick('ult');
  assert.equal(a.buffered?.button,'ult');
  tick('basic'); const queued=a.buffered?.button;
  const events=[];while(a.cast?.skill?.kind==='skill' && b.frame<at+15)events.push(...tick());
  console.log(JSON.stringify({slot,pressed:at,nextBuffer:queued,firstAction:events.find(x=>x[0]==='action'),frame:b.frame}));
  assert.equal(queued,'ult');assert.equal(a.cast?.skill?.kind,'ult');
});

test('从零能量经键位适配器普攻攒满，再在收招末尾按奥义并继续普攻',()=>{
  const {b,a,tick,target,window}=arena({full:false,near:true}),foe=b.actors[1];
  const dir=cfg.input.p1.right;
  for(let i=0;i<1100 && a.energy<cfg.rules.energyMax;i++){
    const toward=foe.x-a.x;
    target.dispatchEvent(key(dir,toward>.63?'keydown':'keyup'));
    if(toward>.9)tick();else tick('basic');
  }
  target.dispatchEvent(key(dir,'keyup'));
  assert.equal(a.energy,cfg.rules.energyMax);
  assert.ok(foe.hp>0 && foe.hp<foe.maxHp);
  while(a.cast || a.state==='HIT')tick();
  window();tick('ult');tick('basic');
  for(let f=0;f<6 && a.state!=='ULT';f++)tick();
  assert.equal(a.state,'ULT');assert.equal(a.energy,0);
});

test('动作尚有七帧时的奥义不会凭空保留到收招',()=>{
  const {a,tick,window}=arena();window('s1',cfg.rules.inputBuffer+1);tick('ult');
  assert.equal(a.buffered,null);for(let i=0;i<8;i++)tick();
  assert.equal(a.state,'IDLE');assert.equal(a.energy,cfg.rules.energyMax);
});

test('能量不足或奥义冷却中：合法普攻仍可缓冲',()=>{
  for(const kind of ['energy','cooldown']){
    const {a,tick,window}=arena({full:kind!=='energy'}); window();
    if(kind==='cooldown')a.cooldowns.ult=9;
    tick('ult','basic');assert.equal(a.buffered?.button,'basic');
    while(a.state==='SKILL')tick();assert.equal(a.state,'BASIC');
  }
});

test('在六帧内，后到的奥义可替换低优先级普攻；起手只扣一次',()=>{
  const {a,tick,window}=arena();window();tick('basic');assert.equal(a.buffered?.button,'basic');
  tick('ult');assert.equal(a.buffered?.button,'ult');
  while(a.state==='SKILL')tick();
  assert.equal(a.state,'ULT');assert.equal(a.energy,0);
  assert.equal(a.buffered,null);for(let i=0;i<5;i++)tick('ult');
  assert.equal(a.energy,0);
});

test('普通命中连段仍可提前接技能；奥义不能取消普攻前摇或后摇',()=>{
  const {a,b,tick}=arena({near:true});tick('basic');
  while(!b.events.some(e=>e.type==='hit'))tick();
  assert.ok(a.duration-a.age>cfg.rules.inputBuffer);
  tick('ult','s1');assert.equal(a.buffered?.button,'s1');
  for(let i=0;i<cfg.rules.cancelAfterHitFrames+1&&a.state==='BASIC';i++)tick();
  assert.equal(a.state,'SKILL');assert.equal(a.energy,cfg.rules.energyMax);
});

test('命中后合法普攻连段不会在收招末尾抢走已预约的奥义',()=>{
  const {a,b,tick}=arena({near:true});
  tick('basic');
  while(!b.events.some(e=>e.type==='hit'))tick();
  while(a.duration-a.age>4)tick();
  tick('ult','basic'); assert.equal(a.buffered?.button,'ult'); assert.equal(a.cast.basicIndex,0);
  tick('basic'); assert.equal(a.cast.basicIndex,0);
  while(a.state==='BASIC')tick();
  assert.equal(a.state,'ULT');
});

test('防御允许时优先于已预约奥义；收招期间无法预存闪避',()=>{
  for(const late of [false,true]){
    const {a,b,tick,window}=arena();window();tick('ult');tick('defend');assert.equal(a.buffered.button,'ult');
    if(late) {
      while(a.age<a.duration)tick(); tick('defend');
      assert.equal(a.state,'EVADE');assert.equal(a.energy,b.config.rules.energyMax);
      assert.equal(a.cooldowns.defend,b.config.rules.evadeCd);
    } else {
      while(a.state==='SKILL')tick();
      assert.equal(a.state,'ULT');assert.equal(a.cooldowns.defend,0);
    }
  }
});

test('受击立即清空预约，U 键边沿触发脱身且保留原 CD',()=>{
  const {a,b,command,target,tick}=arena({near:true});
  const turn=cfg.input.p1.left;target.dispatchEvent(key(turn));tick('basic');target.dispatchEvent(key(turn,'keyup'));
  // Opponent interrupts almost after this cast's recovery. Start an ordinary attack 7 frames beforehand.
  while(a.duration-a.age>10)tick();
  command('p2','basic');tick();
  while(a.duration-a.age>cfg.rules.inputBuffer)tick();
  tick('ult');assert.equal(a.buffered?.button,'ult');
  while(a.state==='BASIC' && b.frame<32)tick();assert.equal(a.state,'HIT');assert.equal(a.buffered,null);
  tick('defend','ult');assert.equal(a.state,'ESCAPE');assert.equal(a.cooldowns.defend,cfg.rules.escapeCd);
  tick('defend');assert.equal(a.cooldowns.defend,cfg.rules.escapeCd-1);
});

test('P2 数字小键盘及改键使用同一套归一化映射',()=>{
  const {a,b,command,tick}=arena({slot:'p2'});
  command('p2','ult','Numpad5');tick();assert.equal(a.state,'ULT');
  assert.equal(b.actors[0].state,'IDLE');
  const target=new EventTarget(),bindings=structuredClone(cfg.input);
  [bindings.p1.defend,bindings.p1.ult]=[bindings.p1.ult,bindings.p1.defend];
  const k=createInput(bindings,target);k.setActive(true);
  target.dispatchEvent(key(bindings.p1.ult));assert.ok(k.read('p1').ult);assert.ok(!k.read('p2').ult);
});

test('受击六连保护仍触发倒地，同一击不会重复结算',()=>{
  const {a,b,tick}=arena({near:true});
  const foe=b.actors[1],cap=cfg.rules.comboHitLimit;
  // Place the defender one legal hit from the existing protection threshold.
  foe.comboHits=cap-1;
  tick('basic');
  while(!b.events.some(e=>e.type==='hit')&&b.frame<50)tick();
  assert.equal(foe.state,'DOWN');
  assert.equal(foe.duration,cfg.rules.downFrames);assert.equal(b.events.filter(e=>e.type==='hit').length,1);
  const hp=foe.hp;
  for(let i=0;i<6;i++)tick('basic');
  assert.equal(foe.hp,hp);
});
