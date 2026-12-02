from pathlib import Path
import json,sys
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1];H=(ROOT/'prototype/f4-04-linked-preview.html').read_text();U=json.load(open(ROOT/'contracts/user-page-design.source.json'))['pages'];O=json.load(open(ROOT/'contracts/owner-page-design.source.json'))['pages'];results=[];errors=[]
width,height=map(int,sys.argv[1:3]);dest=ROOT/f'contracts/viewport-{width}x{height}.results.json'
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage']);pg=b.new_page(viewport={'width':width,'height':height});pg.on('pageerror',lambda e:errors.append(str(e)));pg.set_content(H);expect(pg.locator('#status')).to_contain_text('双端已连接');pg.locator('#flow').select_option('free');pg.locator('#reset').click();frames={k:pg.locator('#'+k+'Frame').element_handle().content_frame() for k in ('owner','user')}
 for role,items in [('owner',O),('user',U)]:
   pg.locator('#'+role+'Mode').click();f=frames[role]
   for x in items:
    try:
     expected=x['title'] if role=='owner' else x['heading'];f.evaluate('(id)=>location.hash=id',x['id']);f.wait_for_function('(a)=>document.getElementById("jump").value===a[0]&&document.querySelector("#view h1")?.textContent===a[1]',arg=[x['id'],expected],timeout=2000);dims=f.evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth})');parent=pg.evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth})');ok=dims['scroll']<=dims['width']+1 and parent['scroll']<=parent['width']+1;results.append({'id':x['id'],'viewport':[width,height],'frame':dims,'parent':parent,'status':'pass' if ok else 'fail'})
    except Exception as e:results.append({'id':x['id'],'viewport':[width,height],'status':'fail','error':str(e)[:400]})
   dest.write_text(json.dumps({'checks':results,'errors':errors},ensure_ascii=False,indent=2));print(width,height,role,len(results),'fail',sum(x['status']=='fail' for x in results),flush=True)
 b.close()
