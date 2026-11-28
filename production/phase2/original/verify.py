"""Structural and binary audit on an integrated, already built edition."""
from pathlib import Path
import argparse,base64,hashlib,io,json,re,subprocess,tempfile,wave,xml.etree.ElementTree as ET
from make_original import SCRIPTS,cast,art,HERE
def verify(path):
    s=path.read_text()
    docs={};mods={}
    for n in SCRIPTS.finditer(s):
        a=n['attrs'];m=re.search(r'\bid="([^"]+)"',a)
        if m:docs[m[1]]=n['body']
        if 'importmap' in a:mods={k:base64.b64decode(v.split(',',1)[1]).decode() for k,v in json.loads(n['body'])['imports'].items()}
    g=json.loads(docs['inline-game-config']); manifest=json.loads(docs['inline-game-assets']);archive=json.loads(docs['fighter-archive-content'])
    assert len(archive['fighters'])==6 and all(len(x['actions'])==8 for x in archive['fighters'])
    assert {f['id']:f['name'] for f in archive['fighters']}=={id:desc[0] for id,desc in cast.FIGHTERS.items()}
    for marker in ['奶蛙','奶龙','袋鼠','美团','豆包','圣临法衣','天使','第三方角色特征','data:image/webp','data:image/jpeg','data:image/png']:
        assert marker not in s and not any(marker in u for u in mods.values()), marker
    assert len(g['animations'])==7 and len(g['scenes'])==5
    for meta in g['assets'].values():
        img=manifest[meta['path']]
        assert img.startswith('data:image/svg+xml;base64,')
        raw=base64.b64decode(img.split(',')[1]); el=ET.fromstring(raw)
        assert 'svg' in el.tag and int(el.attrib['width'])>0
        assert not re.search(br'(<image|<script|href="(?:https?:|data:)|foreignObject|<!DOCTYPE)',raw)
    for char in [g['characters'][i] for i in g['roster']]:
        assert len(g['animations'][char['animation']]['actions'])==16
    assert all('instrument-' in g['assets'][g['animations'][a]['prototype']]['path'] for a in g['animations'])
    digests=[]
    for track in g['sceneMusic']['tracks'].values():
        raw=base64.b64decode(docs['music-'+track['path'].split('/')[-1]])
        assert raw.startswith(b'OggS')
        digests.append(hashlib.sha256(raw).hexdigest())
        with tempfile.NamedTemporaryFile(suffix='.ogg') as f:
            f.write(raw);f.flush()
            info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=duration,sample_rate','-of','json',f.name]))['streams'][0]
            assert int(info['sample_rate'])==track['sampleRate']
            assert abs(float(info['duration'])*track['sampleRate']-track['loopEndSample'])<2
    assert len(set(digests))==5
    sounds=json.loads(docs['inline-fighter-audio']);assert len(sounds)==88
    for key,bits in sounds.items():
        assert key.endswith('.wav')
        with wave.open(io.BytesIO(base64.b64decode(bits))) as f:
            assert f.getnchannels()==1 and f.getnframes()>300
    print(json.dumps({'build':g['version'],'roster':6,'actions_each':16,'archive':48,'art_assets':len(manifest),'original_costumes':2,'music':len(digests),'foley':len(sounds)},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('html',type=Path)
    verify(p.parse_args().html)
