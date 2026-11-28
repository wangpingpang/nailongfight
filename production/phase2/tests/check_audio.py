"""Decode every embedded scene track and check each configured loop against the real stream."""
from pathlib import Path
import base64, json, re, subprocess, sys, tempfile
html = Path(sys.argv[1]).read_text()
blocks = {m[1]:m[2] for m in re.finditer(r'<script[^>]*\bid="([^"]+)"[^>]*>(.*?)</script>',html,re.S|re.I)}
cfg=json.loads(blocks['inline-game-config'])
with tempfile.TemporaryDirectory() as tmp:
    for scene in cfg['scenes']:
        t=cfg['sceneMusic']['tracks'][scene]
        name=Path(t['path']).name
        path=Path(tmp)/name
        path.write_bytes(base64.b64decode(blocks['music-'+name].strip(),validate=True))
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(path),'-f','null','-'],check=True)
        data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','a:0','-show_entries','stream=sample_rate,duration','-of','json',str(path)]))['streams'][0]
        assert int(data['sample_rate'])==t['sampleRate']
        assert 0<=t['loopStartSample']<t['loopEndSample']<=round(float(data['duration'])*t['sampleRate'])+1
        print(scene,name,data['duration'])
