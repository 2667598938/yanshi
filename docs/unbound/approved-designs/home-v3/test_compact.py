from pathlib import Path
from playwright.sync_api import sync_playwright
import json
p=Path(__file__).parent;e=p/'evidence'; results={};errors=[]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 for w,h in [(390,844),(360,800),(390,700),(1440,900)]:
  page=b.new_page(viewport={'width':w,'height':h},device_scale_factor=1);page.on('pageerror',lambda x:errors.append(str(x)));page.set_content((p/'preview-fixture.html').read_text());page.wait_for_timeout(1200)
  info=page.evaluate('''()=>({width:innerWidth,height:innerHeight,scrollWidth:document.documentElement.scrollWidth,scrollHeight:document.documentElement.scrollHeight,summaryBottom:document.querySelector('.goal-ribbon').getBoundingClientRect().bottom,dockTop:document.querySelector('.mobile-dock').getBoundingClientRect().top,ctaBottom:document.querySelector('.focuscta').getBoundingClientRect().bottom})''');results[f'{w}x{h}']=info
  if w<800:
   page.screenshot(path=str(e/f'mobile-{w}x{h}.png'))
   page.locator('[data-dock="复盘"]').click();results[f'{w}x{h}_review']=page.locator('#overlay').is_visible() and page.locator('.dock-links button').count()==4;page.locator('#close').click()
   page.locator('[data-dock="专注计时"]').click();results[f'{w}x{h}_focus']=page.locator('#focusview').is_visible();page.locator('[data-dock="学习首页"]').click();results[f'{w}x{h}_home']=page.locator('#homeview').is_visible()
   if w==390 and h==844:
    page.locator('#theme').click();page.wait_for_timeout(250);page.screenshot(path=str(e/'mobile-dark.png'))
  else: page.screenshot(path=str(e/'desktop.png'))
  page.close()
 b.close()
results['errors']=errors;(e/'run.json').write_text(json.dumps(results,ensure_ascii=False,indent=2));print(json.dumps(results,ensure_ascii=False,indent=2))
