from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
import io,json
p=Path(__file__).parent;e=p/'evidence';html=(p/'preview-fixture.html').read_text()
with sync_playwright() as w:
 b=w.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900},device_scale_factor=1);page.set_content(html);page.wait_for_timeout(1050)
 loc=page.locator('.auth-intro .scene-mark'); samples=[];frames=[]
 for i in range(32):
  samples.append(loc.evaluate('(e)=>({d:getComputedStyle(e.querySelector("path")).d, transform:getComputedStyle(e).transform,shadow:getComputedStyle(e.closest(".login-scene").querySelector(".scene-shadow")).transform})'))
  if i==0:page.screenshot(path=e/'desktop.png')
  if i==14:page.locator('.mode-switch button').nth(1).click()
  if i==21:page.locator('summary').click()
  im=Image.open(io.BytesIO(page.screenshot())).convert('RGB');im.thumbnail((960,600));frames.append(im);page.wait_for_timeout(95)
 frames[0].save(e/'login-motion.gif',save_all=True,append_images=frames[1:],duration=150,loop=0,optimize=True)
 counts={k:len({v[k] for v in samples}) for k in samples[0]};assert min(counts.values())>10,counts
 page.locator('summary').click();page.wait_for_timeout(450);page.emulate_media(color_scheme='dark');page.wait_for_timeout(200);page.screenshot(path=e/'dark.png');page.set_viewport_size({'width':390,'height':844});page.emulate_media(color_scheme='light');page.wait_for_timeout(300);assert page.evaluate('document.documentElement.scrollWidth<=innerWidth');page.screenshot(path=e/'mobile.png',full_page=True);page.emulate_media(reduced_motion='reduce');assert loc.evaluate('(e)=>getComputedStyle(e).animationName')=='none';b.close()
 old=json.loads((e/'run.json').read_text());old.update({'shape_samples':counts,'desktop_1440x900':True,'dark_screenshot':True,'mobile_390x844':True});(e/'run.json').write_text(json.dumps(old,ensure_ascii=False,indent=2));print(old)
