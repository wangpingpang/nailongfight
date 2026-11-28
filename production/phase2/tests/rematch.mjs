import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import {readFile,writeFile,mkdtemp,rm} from 'node:fs/promises';
import {join,basename} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {setTimeout as wait} from 'node:timers/promises';
const [file,...flags]=process.argv.slice(2);
if(!file)throw Error('Run node rematch.mjs /path/to/package.html [--live]');
const html=await readFile(file,'utf8');
const scripts=[...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi)];
const config=JSON.parse(scripts.find(s=>s[1].includes('id="inline-game-config"'))[2]);
const modules=JSON.parse(scripts.find(s=>s[1].includes('type="importmap"'))[2]).imports;
const live=flags.includes('--live');
const staging=await mkdtemp(join(tmpdir(),'same-room-game-'));
const realFetch=globalThis.fetch;
let seats=[],closed=false,creationCount=0;
function localRelay(url,options){
  const path=url.pathname.split('/').at(-1),body=JSON.parse(options.body);
  const json=data=>new Response(JSON.stringify(data),{headers:{'Content-Type':'application/json'}});
  if(path==='rooms'||path==='join'){
    if(path==='rooms')creationCount++;
    const seat={role:path==='rooms'?'host':'guest',token:randomUUID(),data:null,seq:0,seen:Date.now()};
    seats.push(seat);return json({role:seat.role,token:seat.token,room:'UNITROOM'});
  }
  const own=seats.find(s=>'Bearer '+s.token===options.headers.Authorization),peer=seats.find(s=>s!==own);
  assert.ok(own);
  if(path==='leave'){closed=true;return json({closed:true});}
  assert.equal(path,'sync');if(body.seq>own.seq)Object.assign(own,{data:body.data,seq:body.seq,seen:Date.now()});
  return json({peerJoined:!!peer,peerSeq:peer?.seq??0,peerSeen:peer?.seen??0,peerData:peer?.data,closed,serverTime:Date.now()});
}
if(!live)globalThis.fetch=localRelay;
let host,guest;
async function until(predicate,label){
  const deadline=Date.now()+(live?40000:7000);
  do{if(predicate())return;await wait(60);}while(Date.now()<deadline);
  throw Error('等待超时：'+label);
}
try{
  await writeFile(join(staging,'package.json'),'{"name":"game","type":"module","exports":{"./*":"./*"}}');
  for(const [key,url] of Object.entries(modules)) {
    const body=url.slice(url.indexOf(',')+1),name=basename(key);
    const source=Buffer.from(body,'base64');
    await writeFile(join(staging,name),source);
  }
  const {createOnlineRoom,applyRoomFrame}=await import(pathToFileURL(join(staging,'online-room.mjs')));
  const {createBattle,stepBattle}=await import(pathToFileURL(join(staging,'combat.mjs')));
  const {makeAI}=await import(pathToFileURL(join(staging,'stages.mjs')));
  const origin=html.match(/<meta\s+name="room-api-origin"\s+content="([^"]+)"/i)[1];
  globalThis.location=new URL('file:///independent-test.html');globalThis.window={SacredWardrobe:{forFighter:(_fighter,style)=>style??'original',get:()=> 'original'}};
  function client(){
    const state={begins:[],ends:[],match:null,settled:new Map()};
    state.room=createOnlineRoom({origin,config:()=>config,view:()=>{},end:reason=>state.ends.push(reason),
      begin:async spec=>{
        state.begins.push(spec);await wait(25);
        state.match=createBattle(config,{id:spec.networkMatch,mode:'pvp',actors:[
          {id:'p1',team:1,characterId:spec.characterId,x:config.spawn.playerX,y:config.spawn.playerY},
          {id:'p2',team:2,characterId:spec.opponentId,x:config.spawn.opponentX,y:config.spawn.opponentY}]});
        return true;
      },receive:snapshot=>{
        applyRoomFrame(state.match,snapshot,()=>{});
        if(snapshot.result)state.settled.set(state.match.id,(state.settled.get(state.match.id)??0)+1);
      }});
    return state;
  }
  host=client();guest=client();const h=host.room,g=guest.room;
  await h.connect('');assert.equal(h.role,'host');const code=h.state.code;
  await g.connect(code);assert.equal(g.role,'guest');g.select(config.roster[1]);g.ready();
  await until(()=>h.state.peerReady,'客机准备');h.start();
  await until(()=>h.loaded && g.loaded,'第一局加载');
  const first=host.match.id;
  h.requestRematch(first);g.requestRematch(first);assert.equal(h.state.rematchRequested,false);assert.equal(g.state.rematchRequested,false);
  async function endRound(kind){
    const b=host.match,ai=makeAI();
    while(!b.result && b.frame<=config.rules.duelLimit){
      stepBattle(b,kind==='ko'?Object.fromEntries(b.actors.map(a=>[a.id,ai(b,a)])):{});
    }
    assert.equal(b.result.reason,kind);h.track(b);await until(()=>guest.match.result,'同步终局');
    assert.deepEqual(b.result,guest.match.result);assert.equal(guest.match.frame,b.frame);
    assert.deepEqual(guest.match.actors.map(a=>a.hp),b.actors.map(a=>a.hp));
  }
  await endRound('ko');const firstOutcome=JSON.stringify(guest.match.result);
  h.requestRematch(first);h.requestRematch(first);await until(()=>g.state.peerRequested,'客机看到对方请求');
  await wait(300);assert.equal(host.begins.length,1);assert.equal(guest.begins.length,1);assert.equal(firstOutcome,JSON.stringify(guest.match.result));
  g.requestRematch(first);g.requestRematch(first);
  await until(()=>h.loaded && g.loaded && host.match.id!==first && host.match.id===guest.match.id,'同房第二局');
  const second=host.match.id;assert.equal(h.state.code,code);assert.equal(g.state.code,code);
  assert.equal(host.begins.length,2);assert.equal(guest.begins.length,2);assert.equal(guest.settled.get(first),1);
  for(const client of [host,guest]){
    for(const a of client.match.actors){assert.equal(a.hp,a.maxHp);assert.equal(a.energy,0);assert.ok(Object.values(a.cooldowns).every(cd=>cd===0));}
    assert.equal(client.match.frame,0);assert.equal(client.match.result,null);
    for(const key of ['sceneId','characterId','opponentId','sacredSkins'])assert.deepEqual(client.begins[1][key],client.begins[0][key]);
  }
  assert.equal(h.peerIntent().basic,undefined);
  h.requestRematch(first);g.requestRematch(first);assert.equal(h.state.rematchRequested,false);assert.equal(g.state.rematchRequested,false);
  console.log('PASS 第一局 KO；仅房主同意时停留在结算，双方同意后原房间开启第二局，角色场景保留，状态全部重置。');
  await endRound('timeout');g.requestRematch(second);await until(()=>h.state.peerRequested,'房主收到客机请求');
  assert.equal(host.begins.length,2);g.discard();
  await until(()=>host.ends.length>0,'客机单方退出');
  assert.equal(host.begins.length,2);assert.equal(guest.begins.length,2);
  assert.equal(guest.settled.get(second),1);assert.equal(h.role,undefined);assert.equal(g.role,undefined);
  assert.ok(!host.match.result.winner && host.match.result.reason==='timeout');
  if(!live)assert.equal(creationCount,1);
  console.log('PASS 第二局超时平局；仅客机请求再战后单方离开，没有生成第三局，双方结算均只记录一次。');
  console.log(live?'真实私房服务双协议客户端':'隔离本地协议回归',config.version,'（最终 HTML 模块）');
}finally{
  host?.room.discard();guest?.room.discard();await wait(live?1000:200);globalThis.fetch=realFetch;await rm(staging,{recursive:true,force:true});
}
