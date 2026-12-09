from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
from io import BytesIO
import json
p=Path(__file__).parent;e=p/'evidence';checks={};errors=[];frames=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 page=b.new_page(viewport={'width':390,'height':844},device_scale_factor=1);page.on('pageerror',lambda err:errors.append(str(err)));page.set_content((p/'preview-fixture.html').read_text());page.wait_for_timeout(850)
 def click(id):page.locator('#'+id).click(timeout=3000)
 def wait(ms=380):page.wait_for_timeout(ms)
 def shot(name):page.screenshot(path=str(e/name))
 def record(n=4):
  for _ in range(n):frames.append(Image.open(BytesIO(page.screenshot())).convert('RGB').resize((312,675),Image.Resampling.LANCZOS).quantize(colors=128));wait(75)
 def opened():return page.locator('#overlay').is_visible()
 def close():click('close');wait(260)
 for w,h in [(390,844),(360,800),(390,700)]:
  page.set_viewport_size({'width':w,'height':h});wait(350)
  info=page.evaluate('''()=>({bottom:document.querySelector('.goal-ribbon').getBoundingClientRect().bottom,dock:document.querySelector('.mobile-dock').getBoundingClientRect().top,overflow:document.documentElement.scrollWidth>innerWidth})''');checks[f'{w}x{h}_first_screen']=info['bottom']<=info['dock'] and not info['overflow'];shot(f'mobile-{w}x{h}.png')
 page.set_viewport_size({'width':390,'height':844});wait(400);record(2)
 click('pause');wait(240);checks['carousel_pause_aria']=page.locator('#pause').get_attribute('aria-pressed')=='true';current=page.locator('#index').inner_text();wait(750);checks['carousel_paused']=page.locator('#index').inner_text()==current
 click('next');record();wait(450);checks['next_photo']=page.locator('#index').inner_text()!=current and page.locator('.slide-layer.current').count()==1
 click('prev');wait(800);checks['previous_photo']=page.locator('#index').inner_text()==current
 page.evaluate("for(let i=0;i<8;i++)document.getElementById('next').click()");wait(850);checks['rapid_slide_single_layer']=page.locator('.slide-layer').count()==1
 click('collapse');record();wait(450);checks['collapse']=page.locator('#herobody').is_hidden() and page.locator('#collapse').get_attribute('aria-expanded')=='false'
 click('collapse');record();wait(450);checks['expand']=page.locator('#album').is_visible() and page.locator('#herobody').get_attribute('hidden') is None and page.locator('#collapse').get_attribute('aria-expanded')=='true'
 click('album');record();wait();checks['album_grid']=opened() and page.locator('[data-photo]').count()==3;shot('mobile-album.png')
 page.locator('[data-photo="1"]').click();record();wait();checks['album_detail']=page.locator('#largephoto').is_visible();click('photoZoom');record();wait();checks['album_zoom']=page.locator('#largephoto').evaluate("e=>e.classList.contains('zoomed')");shot('mobile-album-detail.png');click('photoNext');wait();checks['album_next']='3/3' in page.locator('#content h2').inner_text();click('photoBack');wait();checks['album_back']=page.locator('[data-photo]').count()==3
 page.keyboard.press('Escape');wait(280);checks['modal_escape_focus']=not opened() and page.evaluate("document.activeElement.id==='album'")
 old=page.locator('#examdate').inner_text();click('edit');record();wait();page.locator('#exam').fill('2028-01-01');click('cancelDate');wait(280);checks['date_cancel']=page.locator('#examdate').inner_text()==old
 click('edit');wait();page.locator('#exam').fill('');click('save');wait(100);checks['date_invalid']=page.locator('#dateError').inner_text()!='';page.locator('#exam').fill('2028-01-01');click('save');record();wait();checks['date_save']='2028-01-01' in page.locator('#examdate').inner_text() and not opened()
 old=page.locator('#message').inner_text();click('nextnotice');record();wait();checks['notice_switch']=page.locator('#message').inner_text()!=old;click('allnotices');wait();checks['notices_all']=page.locator('.notice-row').count()==3;shot('mobile-notices.png');close()
 click('bell');wait();checks['bell_opens']=opened();close()
 for target,count in [('复盘',4),('伴学',3),('Unbound AI',1),('个人中心',4)]:
  page.locator(f'[data-dock="{target}"]').click();wait();checks[target+'_menu']=page.locator('.dock-links button').count()==count
  if target=='复盘':shot('mobile-review.png');record()
  close()
 click('focusentry');record();wait();checks['focus_entry']=page.locator('#focusview').is_visible() and page.locator('[data-dock="专注计时"]').get_attribute('aria-current')=='page';click('focustoggle');wait(1250);t=page.locator('#focustime').inner_text();page.locator('[data-dock="学习首页"]').click();wait(1250);page.locator('[data-dock="专注计时"]').click();wait(350);checks['focus_continuity']=page.locator('#focustime').inner_text()<t;click('focustoggle');t=page.locator('#focustime').inner_text();wait(1100);checks['focus_pause']=page.locator('#focustime').inner_text()==t;page.locator('[data-dock="学习首页"]').click();wait();checks['back_home']=page.locator('#homeview').is_visible()
 click('theme');record();wait();checks['dark_theme']=page.locator('body').evaluate("e=>e.classList.contains('dark')");shot('mobile-dark.png')
 page.set_viewport_size({'width':1440,'height':900});wait(350);click('theme');wait();shot('desktop.png');click('search');wait();page.locator('#query').fill('错题');wait(300);checks['search_filter']=page.locator('.searchresults button').count()==1;page.locator('#query').fill('notfound');checks['search_empty']=page.locator('.search-empty').is_visible();close()
 page.emulate_media(reduced_motion='reduce');wait(100);click('album');wait(100);checks['reduced_motion']=page.locator('.dialog').evaluate("e=>getComputedStyle(e).animationName==='none'");close()
 page.close();b.close()
checks['no_script_errors']=not errors
(e/'interaction-run.json').write_text(json.dumps({'checks':checks,'errors':errors},ensure_ascii=False,indent=2));print(json.dumps({'passed':sum(checks.values()),'total':len(checks),'failed':[k for k,v in checks.items() if not v],'errors':errors},ensure_ascii=False));frames[0].save(e/'interaction-motion.gif',save_all=True,append_images=frames[1:],duration=150,loop=0,optimize=False)
