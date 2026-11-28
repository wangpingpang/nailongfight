import assert from 'node:assert/strict';
import {randomBytes, randomUUID} from 'node:crypto';
import {readFile, writeFile, mkdtemp, rm} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {tmpdir} from 'node:os';
import {pathToFileURL} from 'node:url';
import {setTimeout as wait} from 'node:timers/promises';

const args=process.argv.slice(2);
const candidate=args.find(x=>!x.startsWith('--'));
if(!candidate)throw Error('Usage: node room-regression.mjs CANDIDATE.html [--live]');
const staging=await mkdtemp(join(tmpdir(),'room-regression-'));
const live=args.includes('--live');
const originalFetch=globalThis.fetch;
const origin='https://nailong-frog-duel.wangpingpang1025.chatgpt.site';
const resources=[];
const outputs=[];

function mockService(){
  const rooms=new Map();
  const control={pauseFromGuest:false,ageGuest:0,guestRequestFailed:false,mutedLeave:false};
  const json=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
  const makeSeat=role=>({role,token:randomUUID(),seq:0,seen:Date.now(),data:null});
  async function request(url,options){
    const {pathname}=new URL(url);
    const body=JSON.parse(options.body);const [,api,roomsPath,code,action]=pathname.split('/');
    assert.equal(api,'api');assert.equal(roomsPath,'rooms');
    if(!code){
      const key=randomBytes(4).toString('hex').toUpperCase();
      const host=makeSeat('host');rooms.set(key,{host,guest:null,closed:false});return json({room:key,role:host.role,token:host.token});
    }
    const room=rooms.get(code);if(!room)return json({},404);
    if(action==='join'){
      const guest=makeSeat('guest');room.guest=guest;return json({room:code,role:guest.role,token:guest.token});
    }
    const seat=[room.host,room.guest].find(x=>x && options.headers.Authorization==='Bearer '+x.token);
    assert.ok(seat);
    if(action==='leave'){
      if(!control.mutedLeave) room.closed=true;
      return json({});
    }
    assert.equal(action,'sync');
    if(seat.role==='guest' && control.pauseFromGuest) {
      control.guestRequestFailed=true;throw Error('scripted network interruption');
    }
    if(body.seq>seat.seq){seat.data=body.data;seat.seq=body.seq;seat.seen=Date.now();}
    const other=room[seat.role==='host'?'guest':'host'];
    return json({serverTime:Date.now(),closed:room.closed,peerJoined:!!other,peerSeen:other?other.seen-(seat.role==='host'?control.ageGuest:0):0,peerData:other?.data,peerSeq:other?.seq||0});
  }
  return {request,control};
}
async function awaitState(test,label,timeout=live?26000:6000) {
  const deadline=Date.now()+timeout;
  do { if(test())return;await wait(50); } while(Date.now()<deadline);
  throw Error('等待超时 · '+label);
}

try{
  const html=await readFile(resolve(candidate),'utf8');
  const scripts=Array.from(html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script\s*>/gi));
  const inline=scripts.find(m=>m[1].includes('id="inline-game-config"'));
  const config=JSON.parse(inline[2]);
  const importMap=JSON.parse(scripts.find(m=>m[1].includes('type="importmap"'))[2]);
  for(const [key,url] of Object.entries(importMap.imports)){
    const name=key.split('/').pop();const [head,body]=url.split(',',2);
    const source=head.includes(';base64')?Buffer.from(body,'base64'):Buffer.from(decodeURIComponent(body));
    await writeFile(join(staging,name),source);
  }
  await writeFile(join(staging,'package.json'),'{"name":"game","type":"module","exports":{"./*":"./*"}}');
  const {createOnlineRoom,applyRoomFrame}=await import(pathToFileURL(join(staging,'online-room.mjs')));
  const {createBattle,stepBattle}=await import(pathToFileURL(join(staging,'combat.mjs')));
  const {makeAI}=await import(pathToFileURL(join(staging,'stages.mjs')));
  globalThis.window={SacredWardrobe:{forFighter:()=>undefined,get:()=>undefined}};
  globalThis.location=new URL('file:///phase2.html');
  const mock=mockService();
  if(!live)globalThis.fetch=mock.request;
  if(live && process.env.ROOM_TIMING==='1') {
    globalThis.fetch=async (url,options)=>{
      const started=Date.now(),action=new URL(url).pathname.split('/').at(-1);
      const body=JSON.parse(options.body),seq=body.seq;
      try {
        const outcome=await originalFetch(url,options);
        const data=await outcome.clone().json();
        console.log('relay',action==='sync'||action==='leave'||action==='join'?action:'create',seq,Date.now()-started,outcome.status,
          Boolean(body.data?.snapshot?.result),Boolean(data.peerData?.snapshot?.result),Boolean(data.peerData?.finished),data.closed);
        return outcome;
      } catch(err){console.log('relay interrupted', seq,Date.now()-started,err.name);throw err;}
    };
  }
  const newClient=(cfg=config)=>{
    const result={ended:[],hints:[],battle:null};
    const client=createOnlineRoom({origin,config:()=>cfg,view:()=>{},end:reason=>result.ended.push(reason),connection:text=>result.hints.push(text),
      begin:match=>{
        result.battle=createBattle(cfg,{id:match.networkMatch,mode:'pvp',actors:[
          {id:'p1',team:1,characterId:match.characterId,x:cfg.spawn.playerX,y:cfg.spawn.playerY},
          {id:'p2',team:2,characterId:match.opponentId,x:cfg.spawn.opponentX,y:cfg.spawn.opponentY}
        ]});
        return true;
      },
      receive:s=>applyRoomFrame(result.battle,s,()=>{})
    });
    resources.push(client);return {client,result};
  };
  const pair=()=>[newClient(),newClient()];
  async function enter(h,g){
    const host=h.client,guest=g.client;
    await host.connect('');
    assert.ok(host.state.code,'创建房间失败 · '+host.state.message);
    await guest.connect(host.state.code);
    assert.equal(guest.role,'guest','进入房间失败 · '+guest.state.message);
    host.start();assert.equal(h.result.battle,null);
    guest.select(config.roster[1]);guest.ready();
    await awaitState(()=>host.state.peerReady,'收到对方准备');
    assert.equal(host.state.peerBuild,config.version);
    host.start();
    await awaitState(()=>host.loaded && guest.loaded,'双方进入擂台');
    assert.equal(h.result.battle.id,g.result.battle.id);
  }
  async function finishMatch(kind,h,g,leaveAtKO=false) {
    await enter(h,g);
    const {client:host,result:{battle:b}}=h,{client:guest,result:{battle:copy}}=g;
    guest.localIntent({basic:true,x:-1});
    let remote;
    await awaitState(()=>{remote=host.peerIntent();return remote.basic && remote.x===-1;},'客机移动与普攻传到房主');
    assert.ok(!host.peerIntent().basic,'单次按键只传递一次');
    const ai=makeAI();
    for(let i=0;i<12;i++)stepBattle(b,{p1:{x:1},p2:remote});
    host.track(b);
    await awaitState(()=>copy.frame===b.frame,'首次中途状态同步');
    assert.deepEqual(copy.actors.map(a=>a.x),b.actors.map(a=>a.x));
    while(!b.result && b.frame<=config.rules.duelLimit){
      stepBattle(b,kind==='ko'?Object.fromEntries(b.actors.map(a=>[a.id,ai(b,a)])):{});
    }
    assert.equal(b.result?.reason,kind);
    if(leaveAtKO && !live)mock.control.pauseFromGuest=true;
    host.track(b);
    if(leaveAtKO)host.discard();
    if(leaveAtKO && !live) {
      // A terminal snapshot must outlive a transient outage even after host exits.
      await wait(4600);
      mock.control.pauseFromGuest=false;
    }
    try { await awaitState(()=>copy.result,'终局抵达客机'); }
    catch(error){console.error('客机状态',g.result.ended,g.result.hints.slice(-2),'帧',copy.frame,'房主终帧',b.frame);throw error;}
    assert.deepEqual(copy.result,b.result);assert.equal(copy.frame,b.frame);
    assert.deepEqual(copy.actors.map(a=>a.hp),b.actors.map(a=>a.hp));
    if(!leaveAtKO){
      guest.discard();
      await awaitState(()=>h.result.ended.length,'客机退出提示');
      assert.match(h.result.ended.at(-1),/离开|断开|关闭|中断/);
    } else {
      await awaitState(()=>g.result.ended.length,'房主退出提示');
    }
    host.discard();guest.discard();
    outputs.push((kind==='ko'?'KO':'超时')+' · 开房加入、准备、输入、中途帧和终局同步、退出');
  }
  const [h,g]=pair();
  await finishMatch('ko',h,g,true);
  h.result.battle=null;g.result.battle=null;h.result.ended=[];g.result.ended=[];
  await finishMatch('timeout',h,g);
  outputs.push('同一客户端回大厅再次开房');
  if(!live){
    const [a,b]=pair();
    await a.client.connect('');
    assert.equal(a.client.state.inviteUrl,'');
    globalThis.location=new URL('https://localhost/preview/phase2.html?mode=online');
    assert.equal(a.client.state.inviteUrl,'');
    globalThis.location=new URL('https://example.test/release/phase2.html?mode=online');
    const invitation=new URL(a.client.state.inviteUrl);
    assert.equal(invitation.pathname,'/release/phase2.html');
    assert.equal(invitation.searchParams.get('room'),a.client.state.code);
    assert.equal(invitation.hash,'');
    const fakeFragment='#t='+randomBytes(32).toString('base64url');
    globalThis.location.hash=fakeFragment;
    assert.equal(new URL(a.client.state.inviteUrl).hash,fakeFragment);
    globalThis.location=new URL('file:///phase2.html');
    a.client.discard();b.client.discard();
    outputs.push('本地只发房间码，站点邀请保留当前文件路径与有效邀请片段');
    const x=newClient();const old=newClient({...config,version:'t07-original-1'});
    await x.client.connect('');await old.client.connect(x.client.state.code);old.client.ready();
    await awaitState(()=>x.result.ended.length && old.result.ended.length,'不同版本退出');
    assert.match([...x.result.ended,...old.result.ended].join(' '),/构建号不同/);
    assert.equal(x.result.battle,null);assert.equal(old.result.battle,null);
    outputs.push('跨构建拒绝开战并说明重新建房办法');
    const [ws,wg]=pair();
    await enter(ws,wg);
    mock.control.pauseFromGuest=true;mock.control.ageGuest=5000;
    await awaitState(()=>mock.control.guestRequestFailed && !ws.client.loaded,'弱网暂停');
    assert.match(ws.result.hints.join(''),/等待同步/);
    mock.control.pauseFromGuest=false;mock.control.ageGuest=0;
    await awaitState(()=>ws.client.loaded && wg.client.loaded,'短断网恢复');
    mock.control.ageGuest=22000;
    await awaitState(()=>ws.result.ended.length,'持续断网退出');
    assert.match(ws.result.ended.at(-1),/中断/);
    wg.client.discard();ws.client.discard();
    outputs.push('短时丢联暂停后恢复、长时间对方未响应给出退出说明');
  }
  for(const s of outputs)console.log('PASS',s);
  console.log(live?'真实房间服务／同机协议客户端':'本地房间行为回归',config.version);
} finally{
  for(const resource of resources)resource.discard();
  await wait(live?2200:750);
  globalThis.fetch=originalFetch;
  await rm(staging,{recursive:true,force:true});
}
