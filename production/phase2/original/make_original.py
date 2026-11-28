"""Apply the opt-in original presentation after game overrides, before build fingerprinting."""
import base64
import importlib.util
import json
from pathlib import Path
import re
import urllib.parse
from functools import lru_cache

HERE=Path(__file__).resolve().parent
def sibling(name):
    spec=importlib.util.spec_from_file_location('phase2_original_'+name,HERE/(name+'.py'))
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod
art=sibling('visuals')
score=sibling('score')
cast=sibling('cast')
SCRIPTS = re.compile(r'(<script\b(?P<attrs>[^>]*)>)(?P<body>.*?)</script\s*>',re.I|re.S)
CUES=('basic1','basic2','basic3','skill1','skill2','ult','hit','block','move','evade','windup','victory')
KEYS=('entrance','basic1','basic2','basic3','skill1','skill2','ult','passive')
KINDS=('入场','普攻一段','普攻二段','普攻三段','技能一','技能二','奥义','被动')
STAGE_FX=('door-keeper','drum-fill','ovation','brake','market-ask','market-pledge','magnet','market-backpedal','porcelain','court-order','court-echo','brush','rain-stop','puddle','rain-count','basin')
LABELS=dict(zip(sum(art.ACTIONS,[]),'待机 移动 闪避 脱身 受击 倒地 起身 退场 轻击一 轻击二 重击 防御 技能一 技能二 奥义 胜利'.split()))
TEXT={'圣临法衣':'夜标青铜','原版联机版':'同构建联机版','原版联机文件':'同构建联机文件','神圣奶蛙':'折光栅','美团袋鼠':'刻距梭','饱腹':'压力','笑意':'余振','进食':'蓄压','气泡':'水珠','门神小戏':'校尺小戏','重播门神':'重播校尺','门够宽，你这胆量得侧着过。':'这条线量了三次，怎么每次都是我越界？','买主：这瓜熟透了？':'检定员：空盘怎么还有一格？','摊主：我拿这秤担保。':'管事：这把秤刚刚才归零。','摊主：……我拿别的担保。':'管事：糟了，归零夹还在下面。','主审：请证人指认茶盏。':'传讯台：请把蓝瓷插进空槽。','书记：请茶盏指认证人。':'接收台：收到，把空槽插进蓝瓷。','劝架员：都停一下！':'报时器：暂停，潮位计失准。','劝架员：五、六、七，走！':'报时器：修好了！刚才量的是脚步。'}
IDS=('echo-workshop','lantern-stage','melon-market','bamboo-hall','rain-tram')
def text_changes(s):
    for a,b in TEXT.items(): s=s.replace(a,b)
    return s
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
def b64(raw):return base64.b64encode(raw).decode()
def meta(key,path,use):
    return dict(id=key,path=path,use=use,author='回声练习场项目',source='原创机械角色、场景和几何绘制代码',license='本项目原创原型素材；使用范围随项目授权。',realPersonCheck='机械器物或场景，无人物肖像。',ipCheck='无参考图、商标或外部图像输入。',status='original-source')
def asset_slot(key,path,use,data,assets,manifest):
    assets[key]=meta(key,path,use);manifest[path]=art.uri(data)
def make_clip(idx,fighter,assets,manifest,skills,alt=False):
    actor_id=fighter['id']
    label='night' if alt else 'day'
    prefix=f'instrument-{idx+1}-{label}'
    profile=prefix+'-body'
    asset_slot(profile,'./assets/original/'+profile+'.svg','人物与头像',art.portrait(idx,alt),assets,manifest)
    clip=dict(id='night-grid' if alt else actor_id,prototype=profile,rows=4,columns=4,cell=[128,128],pivot=[64,109],sheets={},actions=[])
    sheet_keys='ABCD'
    for j,commands in enumerate(art.ACTIONS):
        sheet=sheet_keys[j]
        key=f'{prefix}-{sheet}'
        asset_slot(key,'./assets/original/'+key+'.svg','战斗和档案动作分格',art.sheet(idx,commands,alt),assets,manifest)
        clip['sheets'][sheet]=key
        for row,cmd in enumerate(commands):
            slot={'basic1':0,'basic2':1,'basic3':2}.get(cmd)
            sk=fighter['basic'][slot] if slot is not None else fighter.get({'skill1':'s1','skill2':'s2','ult':'ult'}.get(cmd,''))
            dur=[7,5,6,8]
            action=dict(id=cmd,label=LABELS[cmd],sheet=sheet,row=row,columns=[0,1,2,3],loop=cmd in ('idle','move'))
            if sk:
                s=skills[sk]
                delay=s['effect'].get('slideFrames',0)
                t=s['startup'] if delay else s['startup']//2
                dur=[t,s['startup']+delay-t,s['active'],s['recovery']]
                action.update(skillId=sk,label=s['name'],event={'field':'place_field','marker':'place_marker','backstep':'start_backstep','feed':'gain_fed'}.get(s['effect']['type'],'hitbox_active'))
            action['durations']=dur;clip['actions'].append(action)
    return clip,profile
def rewrite_tables(g):
    assets,paths,animations,archive={},{},{},[]
    for idx,(fid,data) in enumerate(cast.FIGHTERS.items()):
        name,role,bio,play,inspiration,moves,descs=data
        names=moves.split()
        fighter=g['characters'][fid]
        fighter.update(name=name,role=role,description=bio,theme=inspiration,playstyle=play,presentation='atlas',animation=fid,color=art.ROLE_COLORS[idx])
        fighter.pop('metadata',None)
        ids=[*fighter['basic'],fighter['s1'],fighter['s2'],fighter['ult'],fighter['passive']]
        entries=[]
        for j,key in enumerate(KEYS):
            if j==0:
                move=dict(name=name+'就位',description=bio,stats=[])
            else:
                sk=(g['passives'] if j==7 else g['skills'])[ids[j-1]]
                sk['name']=names[j-1];sk['description']=descs[j-1]
                stats=[] if j==7 else [f"前摇 {sk['startup']} 帧",f"生效 {sk['active']} 帧",f"收招 {sk['recovery']} 帧",f"冷却 {sk['cd']/g['rules']['tickRate']:.2f} 秒"]
                move=dict(name=sk['name'],description=sk['description'],stats=stats)
            move.update(key=key,kind=KINDS[j],icon=None)
            entries.append(move)
        clip,portrait=make_clip(idx,fighter,assets,paths,g['skills'])
        fighter['asset']=portrait;animations[fid]=clip
        archive.append(dict(id=fid,name=name,role=role,bio=bio,style=play,actions=entries,portrait=paths[assets[portrait]['path']]))
    costume,night=make_clip(2,g['characters']['sacred'],assets,paths,g['skills'],True)
    animations[costume['id']]=costume
    asset_slot('courier.dialogue','./assets/original/gauge-review.svg','校尺短戏',art.sheet(3,['victory']),assets,paths)
    for idx,key in enumerate(['shell','cloud','melee','ranged']):
        asset_slot(key,'./assets/original/'+key+'.svg','机关样机',art.floor_machine(idx),assets,paths)
    for idx,key in enumerate(IDS):
        scene=g['scenes'][key]
        scene['name'],scene['alt']=cast.SCENES[idx]
        asset_slot(scene['asset'],f'./assets/original/scene-{idx+1}.svg','场景原画',art.stage(idx),assets,paths)
    g['assets']=assets;g['animations']=animations
    role=g['roleModule']
    role.update(name='回声工坊六台机关',version='2.0-original',sourceCommit='phase2-original-instruments-v1',
                rightsStatus='原创几何器物、场景、表演、音色和乐谱，无外部参考图或录音输入。',scope='六台原创机关与五处工坊场景')
    for key in ('archiveOnly','legacySourceVersion','legacySourceCommit'):role.pop(key,None)
    for stage in g['stages'].values():stage['description']=text_changes(stage['description'])
    g['fighterAudio']['banks']={fid:'instrument-'+str(i+1) for i,fid in enumerate(cast.FIGHTERS)}
    g['sceneMusic'].update(source='score.py',credits='项目原创乐谱、程序振荡音色及混音。')
    for i,k in enumerate(IDS):
        title,bpm,*_=score.TRACKS[i]
        track=g['sceneMusic']['tracks'][k]
        track.update(title=title,sampleRate=score.RATE,loopStartSample=0,loopEndSample=round(score.RATE*60/bpm/2)*64)
    return paths,{'fighters':archive},paths[assets[night]['path']]

def replace_checked(text,old,new):
    if text.count(old)!=1:raise ValueError(f'Original presentation hook changed: {old[:68]}')
    return text.replace(old,new)

def change_modules(imports):
    for name,src in list(imports.items()):
        prefix,payload=src.split(',',1)
        if not prefix.startswith('data:'):raise ValueError('Game module is not embedded')
        raw=(base64.b64decode(payload) if ';base64' in prefix else urllib.parse.unquote_to_bytes(payload)).decode()
        raw=text_changes(raw)
        if name.endswith('/art.mjs'):
            raw=replace_checked(raw,'battle.config.animations?.[profile.animation]',"battle.config.animations?.[globalThis.SacredWardrobe?.isEquipped(actor,battle) ? 'night-grid' : profile.animation]")
        if name.endswith('/scene-performance.mjs'):
            raw,n=re.subn(r'export const backgrounds = \{.*?\};','export const backgrounds = '+dump({k:v[2] for k,v in cast.FIGHTERS.items()})+';',raw,count=1,flags=re.S)
            if n!=1:raise ValueError('Missing dialogue data')
        if name.endswith('/stage-theatre.mjs'):raw=(HERE/'stage-theatre.mjs').read_text()
        if name.endswith(('/fighter-audio.mjs','/performance-score.mjs')):raw=raw.replace("'.mp3'","'.wav'")
        imports[name]='data:text/javascript;base64,'+b64(raw.encode())
def strip_wardrobe(raw,night):
    raw=raw.split('window.SacredWardrobe.setPortrait(')[0]
    raw,n=re.subn(r'const descriptions=\{.*?\n  \};','const descriptions={};',raw,count=1,flags=re.S)
    if n!=1:raise ValueError('Wardrobe schema changed')
    raw=text_changes(raw).replace("original:'原版',advent:'夜标青铜'","original:'晨班铜紫',advent:'夜标青铜'").replace('常态披麻袍，小技能展翼，奥义时红袍降临。','夜班涂装，镜栅增加三枚反光刻度。').replace('使用原版折光栅','使用晨班涂装')
    return raw+'\nwindow.SacredWardrobe.setPortrait('+dump(night)+');'
def apply_to_html(html):
    nodes=list(SCRIPTS.finditer(html))
    def sid(n):
        m=re.search(r'\bid=["\']([^"\']+)["\']',n['attrs'])
        return m[1] if m else ''
    byid={sid(n):n for n in nodes if sid(n)}
    cfg=json.loads(byid['inline-game-config']['body'])
    paths,archive,night=rewrite_tables(cfg)
    audio={f'./assets/audio/instrument-{idx+1}/{cue}.wav':score.effect(idx,j) for idx in range(6) for j,cue in enumerate(CUES)}
    audio.update({f'./assets/audio/performance/{cue}.wav':score.effect(7,j) for j,cue in enumerate(STAGE_FX)})
    updates={'inline-game-config':dump(cfg),'inline-game-assets':dump(paths),'fighter-archive-content':dump(archive),
             'inline-fighter-audio':dump(audio),'sacred-vestment-assets':'{}',
             'sacred-wardrobe-runtime':strip_wardrobe(byid['sacred-wardrobe-runtime']['body'],night),
             'sacred-vestment-runtime':'window.SacredVestment={prepare:()=>Promise.resolve(),drawBattle:()=>false,drawPreview:()=>false};'}
    for i,k in enumerate(IDS):
        oldid='music-'+cfg['sceneMusic']['tracks'][k]['path'].split('/')[-1]
        updates[oldid]=b64((HERE/'tracks'/f'room-{i+1}.ogg').read_bytes())
    missing=set(updates)-set(byid)
    if missing:raise ValueError(f'Embedded asset sections missing: {sorted(missing)}')
    def replace_script(n):
        key=sid(n);raw=n['body']
        if key in updates:raw=updates[key]
        elif 'importmap' in n['attrs']:
            table=json.loads(raw);change_modules(table['imports']);raw=dump(table)
        elif 'window.ARCHIVE=JSON.parse' in raw:
            raw=text_changes(raw)
            raw=replace_checked(raw,'config.animations[fighterId]',"config.animations[window.SacredWardrobe?.isEquipped(fighterId) ? 'night-grid' : fighterId]")
        return n[1]+raw+'</script>'
    return SCRIPTS.sub(replace_script,html)
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    opts=p.parse_args();opts.output.write_text(apply_to_html(opts.input.read_text()))
