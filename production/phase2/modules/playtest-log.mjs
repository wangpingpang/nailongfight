// Opt-in playtest notes live in this browser. Records never contain room invitations or network credentials.
const SETTINGS = 'echo.playtest.v1.enabled';
const PREFIX = 'echo.playtest.v1.round.';
const STUN = new Set(['HIT','DOWN','GETUP']);
const roundTo = n => Math.round(n * 100) / 100;

export function createRound(battle) {
  const players = {};
  // The guest sees intermittent host snapshots. Only the authority can measure uninterrupted logic frames.
  if (battle.onlineRole !== 'guest') {
    for (const actor of battle.actors.filter(a => a.id === 'p1' || a.id === 'p2')) {
      players[actor.id] = {
        fighter:actor.characterId,
        controller:actor.id === 'p2' && battle.mode === 'vs_ai' ? 'ai' :
          actor.id === 'p2' && battle.mode === 'training' ? 'dummy' : 'player',
        firstHitFrame:null, firstFullFrame:null, firstUltPressFrame:null, firstUltFrame:null,
        longestHitDownGetupFrames:0, escapes:0,
      };
    }
  }
  return {
    record:{
      matchId:battle.id, build:battle.config.version, mode:battle.mode, networkRole:battle.onlineRole || null,
      scene:battle.sceneId, startedAt:new Date().toISOString(), tickRate:battle.config.rules.tickRate,
      players, durationFrames:0, outcome:null, feedback:null, render:null,
    },
    streak:{}, renderBins:new Uint32Array(501), renderCount:0, renderTotal:0, renderMax:0,
    previousPaint:null, lastTick:-1,
  };
}

export function recordTick(round, battle, intents) {
  if (!round || battle.frame === round.lastTick) return;
  round.lastTick = battle.frame;
  const {players} = round.record;
  for (const a of battle.actors) {
    const p = players[a.id];
    if (!p) continue;
    if (a.energy >= battle.config.rules.energyMax) p.firstFullFrame ??= battle.frame;
    if (intents[a.id]?.ult) p.firstUltPressFrame ??= battle.frame;
    round.streak[a.id] = STUN.has(a.state) ? (round.streak[a.id] || 0) + 1 : 0;
    p.longestHitDownGetupFrames = Math.max(p.longestHitDownGetupFrames, round.streak[a.id]);
  }
  for (const e of battle.events) {
    const p = players[e.sourceId];
    if (!p) continue;
    if (e.type === 'hit' && e.damage > 0) p.firstHitFrame ??= battle.frame;
    if (e.type === 'action' && battle.config.skills[e.actionId]?.kind === 'ult') p.firstUltFrame ??= battle.frame;
    if (e.type === 'evade' && battle.actors.find(a=>a.id===e.sourceId)?.state === 'ESCAPE') p.escapes++;
  }
}

export function recordPaint(round, now, active) {
  if (!round) return;
  if (!active) { round.previousPaint = null; return; }
  const previous = round.previousPaint;
  round.previousPaint = now;
  if (previous === null || now <= previous) return;
  const elapsed = now-previous;
  round.renderBins[Math.min(500,Math.ceil(elapsed))]++;
  round.renderTotal += elapsed;
  round.renderMax = Math.max(round.renderMax,elapsed);
  round.renderCount++;
}

export function finishRound(round, battle, reason) {
  const r = round.record;
  r.durationFrames = battle.frame;
  r.outcome = battle.result ? {...battle.result} : {winner:null,reason};
  if (round.renderCount) {
    const target = Math.ceil(round.renderCount * .95);
    let sum=0, upper=0;
    for (; upper<500; upper++) {
      sum += round.renderBins[upper];
      if (sum >= target) break;
    }
    r.render = {intervals:round.renderCount, visibleSeconds:roundTo(round.renderTotal/1000),
      meanFps:roundTo(1000*round.renderCount/round.renderTotal), worstMs:roundTo(round.renderMax),
      p95MsUpper:upper < 500 ? upper : null, p95AtLeast500:upper===500};
  }
  return r;
}

const element = (tag, text) => {
  const item=document.createElement(tag);
  if(text) item.textContent=text;
  return item;
};

export function createPlaytestLog(root) {
  let store=null;
  try { store=window.localStorage; } catch {}
  const memory=new Map();
  let enabled=false, current=null, latest=null, notice='';
  try { enabled=store?.getItem(SETTINGS)==='1'; } catch {}
  const keys = new WeakMap();
  const keep = r => {
    const key = keys.get(r);
    memory.set(key,r);
    try {
      if (!store) throw Error();
      store.setItem(PREFIX+key,JSON.stringify(r));
    } catch { notice='浏览器存储不可写，请在关闭页面前导出。'; }
  };
  const list = () => {
    const all=new Map();
    try {
      for(let i=0; i<(store?.length||0); i++){
        const k=store.key(i);
        if(k?.startsWith(PREFIX)) {
          try {
            const obj=JSON.parse(store.getItem(k));
            if(obj?.startedAt && obj?.matchId) all.set(k.slice(PREFIX.length),obj);
          } catch {}
        }
      }
    } catch {}
    for(const [id,r] of memory) all.set(id,r);
    return [...all.values()].sort((a,b)=>a.startedAt.localeCompare(b.startedAt));
  };
  function exportRows(rows) {
    const file=new Blob([JSON.stringify({schema:1,rounds:rows},null,2)],{type:'application/json'});
    const url=URL.createObjectURL(file);
    const anchor=element('a');
    anchor.download='T07-playtest-'+new Date().toISOString().slice(0,10)+'.json';
    anchor.href=url; document.body.append(anchor);anchor.click();anchor.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1200);
  }
  function button(text,action) {
    const b=element('button',text);
    b.type='button'; b.className='minor'; b.addEventListener('click',action); return b;
  }
  function field(text, type, items) {
    const label=element('label',text), input=element(type);
    if(items) for(const [id,name] of items){
      const opt=element('option',name); opt.value=id; input.append(opt);
    }
    label.append(input);return {label,input};
  }
  const panel=element('dialog'); panel.className='phase2-notes';
  panel.setAttribute('aria-label','试玩记录');
  document.body.append(panel);
  const style=element('style');
  style.textContent='.phase2-notes{color:#e9f2ef;background:#14272a;border:1px solid #547670;border-radius:12px;padding:20px;width:min(30rem,88vw);max-height:82vh;overflow:auto}.phase2-notes::backdrop{background:#081315ad}.phase2-notes h2{margin:0}.phase2-notes label{display:block;margin:10px 0}.phase2-notes select,.phase2-notes textarea{display:block;box-sizing:border-box;margin-top:5px;width:100%;padding:6px;color:inherit;background:#1a3434;border:1px solid #62837e}.phase2-notes button{margin:4px}.phase2-notes textarea{min-height:3rem}';
  document.head.append(style);
  function openPanel(edit) {
    panel.replaceChildren(element('h2','试玩记录'));
    const toggle = element('label');
    const box=element('input'); box.type='checkbox'; box.checked=enabled;
    toggle.append(box, ' 从下一局起在本机记录');
    box.addEventListener('change',()=>{
      enabled=box.checked;
      try { store?.setItem(SETTINGS,enabled?'1':'0'); } catch {}
    });
    const rows=list(), info=element('p','已记录 '+rows.length+' 局。可导出本机 JSON。');
    info.setAttribute('role','status');
    panel.append(toggle,info);
    if (edit) {
      const row=latest;
      const form=element('form'), title=element('b','本局反馈');
      const name=field('设备与键盘型号（选填）','input');
      name.input.maxLength=100;name.input.value=row.feedback?.device||'';
      const noticeOptions=[['','未填写'],['noticed','注意到了'],['missed','没有注意到'],['never_full','本局未满能'],['unsure','记不清']];
      const ready=field('交手时是否注意到满能提示','select',noticeOptions);
      const replay=field('愿意再开一局吗','select',[['','未填写'],['yes','愿意'],['no','不愿意'],['unsure','说不准']]);
      ready.input.value=row.feedback?.readyHint || ''; replay.input.value=row.feedback?.replay || '';
      const reason=field('原因，或最看不清、按不出的时刻','textarea');
      reason.input.maxLength=400; reason.input.value=row.feedback?.reason || '';
      const human=element('label'), check=element('input');
      check.type='checkbox';check.checked=row.feedback?.humanControlled===true;
      human.append(check,' 我实际操作了本局');
      const save=button('保存本局反馈',()=>{});
      save.type='submit';
      form.addEventListener('submit',e=>{
        e.preventDefault(); row.feedback={humanControlled:check.checked,device:name.input.value.trim(),readyHint:ready.input.value,
          replay:replay.input.value,reason:reason.input.value.trim()}; keep(row);info.textContent=notice||'本局反馈已保存。';
      });
      form.append(title,human,name.label,ready.label,replay.label,reason.label,save);
      panel.append(form);
    }
    const download=button('导出全部记录',()=>exportRows(list()));
    download.disabled=rows.length===0;
    panel.append(element('p',notice),download,button('关闭',()=>panel.close()));
    if(!panel.open) panel.showModal();
  }
  function install() {
    const footer=root.querySelector('footer');
    if (!footer || footer.querySelector('[data-test-log]')) return;
    const link=button('试玩记录',()=>openPanel(!!latest));
    link.dataset.testLog='true'; footer.insertBefore(link,footer.lastElementChild);
  }
  return {
    install,
    start(battle) { latest=null; current=enabled?createRound(battle):null; },
    tick(battle,intents){ if(current) recordTick(current,battle,intents); },
    paint(now,active){ if(current) recordPaint(current,now,active); },
    finish(battle,reason){
      if (!current || !battle || current.record.matchId!==battle.id) return;
      latest=finishRound(current,battle,reason);
      keys.set(latest,battle.id+'-'+(battle.onlineRole||'local')+'-'+latest.startedAt);
      keep(latest);current=null;
    },
    result(){
      if(!latest) return;
      const main=root.querySelector('main');
      if(!main || main.querySelector('[data-round-notes]'))return;
      const controls=main.querySelector('.actions') ?? main;
      const feedback=button('填写本局反馈',()=>openPanel(true));
      feedback.dataset.roundNotes='true';controls.append(feedback);
    }
  };
}
