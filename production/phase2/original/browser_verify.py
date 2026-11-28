"""Observe artwork and audio via the real desktop UI, both in file and HTTP modes."""
import argparse, pathlib, json, sys, tempfile, threading, http.server, hashlib, functools
from playwright.sync_api import sync_playwright
parser=argparse.ArgumentParser();parser.add_argument('file',type=pathlib.Path);parser.add_argument('--chromium',required=True);parser.add_argument('--result',type=pathlib.Path)
args=parser.parse_args()
root=args.file.resolve()
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(root.parent)))
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
out={}
try:
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=args.chromium,args=['--no-sandbox','--autoplay-policy=no-user-gesture-required','--disable-dev-shm-usage'])
  try:
   for label,url in [('file',root.as_uri()),('http',f'http://127.0.0.1:{server.server_port}/{root.name}')]:
    p=b.new_page(viewport={'width':1280,'height':800});p.set_default_timeout(8000);errs=[];p.on('pageerror',lambda x:errs.append(str(x)))
    p.add_init_script("""{const proto=CanvasRenderingContext2D.prototype, fn=proto.drawImage;
      proto.drawImage=function(im,...args){let n=this.canvas.dataset; n.imageCount=String((+n.imageCount||0)+1);
      if(args.length===8 && this.canvas.closest('dialog'))n.spriteCount=String((+n.spriteCount||0)+1);
      return fn.call(this,im,...args);};}""")
    p.goto(url); p.get_by_role('button',name='进入人机对战',exact=True).wait_for()
    p.get_by_role('button',name='角色档案',exact=True).click();dialog=p.locator('dialog[open]')
    names=dialog.locator('[data-fighter]').all();assert len(names)==6
    count=0
    for ix,btn in enumerate(names):
        btn.click()
        if ix==2:
            costume=dialog.get_by_role('button',name='夜标青铜',exact=True)
            costume.click();assert costume.get_attribute('aria-pressed')=='true'
        for a in dialog.locator('[data-action]').all():
            a.click()
            prev=dialog.locator('canvas').get_attribute('data-sprite-count') or '0'
            p.wait_for_function('(n) => +document.querySelector("dialog canvas").dataset.spriteCount>n',arg=int(prev)+1)
            assert dialog.locator('.fa-stage-error').is_hidden();count+=1
    assert count==48
    p.get_by_role('button',name='关闭角色档案').click();p.get_by_role('button',name='进入人机对战').click()
    p.get_by_role('button',name='开始人机对战').click()
    p.get_by_role('button',name='暂停',exact=True).wait_for()
    p.wait_for_function('()=> Array.from(document.querySelectorAll("canvas")).some(c => +c.dataset.imageCount>5)')
    p.get_by_role('button',name='暂停',exact=True).click()
    decoded=p.evaluate("""async () => {
      const g=JSON.parse(document.getElementById('inline-game-config').textContent);const a=new AudioContext();
      const bytes=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0)).buffer;
      const sounds=JSON.parse(document.getElementById('inline-fighter-audio').textContent);
      const tracks=await Promise.all(Object.values(g.sceneMusic.tracks).map(async t=>{
        const raw=document.getElementById('music-'+t.path.split('/').pop()).textContent;
        return Number((await a.decodeAudioData(bytes(raw))).duration.toFixed(3));}));
      const sfx=await Promise.all(Object.values(sounds).map(async s=>(await a.decodeAudioData(bytes(s))).duration));
      const assets=JSON.parse(document.getElementById('inline-game-assets').textContent);
      const dims=await Promise.all(Object.values(assets).map(async src=>{const img=new Image();img.src=src;await img.decode();return img.naturalWidth;}));await a.close();
      return {build:g.version,tracks,foley:sfx.length,images:dims.length};}""")
    assert len(decoded['tracks'])==5 and decoded['foley']==88 and decoded['images']==45 and not errs,(decoded,errs)
    out[label]=dict(archive=count,night_skin=True,battle_drawn=True,errors=errs,**decoded)
    print(label,out[label],flush=True);p.close()
  finally:b.close()
finally:server.shutdown()
if args.result:args.result.write_text(json.dumps(out,ensure_ascii=False,indent=2))
