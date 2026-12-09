from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
import io,json
p=Path(__file__).parent; e=p/'evidence'; html=(p/'preview-fixture.html').read_text(); report={}
with sync_playwright() as w:
 b=w.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox']); page=b.new_page(viewport={'width':1440,'height':900}); page.set_content(html);page.wait_for_timeout(800);page.screenshot(path=e/'desktop.png'); top=page.locator('.primary-btn').bounding_box();page.locator('.more-login-trigger').click();frames=[];states=[]
 for i in range(18):
  states.append(page.locator('.methods-dialog').evaluate('(e)=>getComputedStyle(e).transform')); im=Image.open(io.BytesIO(page.screenshot())).convert('RGB');im.thumbnail((960,600));frames.append(im);page.wait_for_timeout(30)
 assert len(set(states))>2;assert page.locator('.channel-tile svg').count()==11;assert page.locator('.primary-btn').bounding_box()==top
 page.screenshot(path=e/'desktop-modal.png');page.keyboard.press('Escape');assert not page.locator('.methods-dialog').evaluate('(e)=>e.open');assert page.locator('.more-login-trigger').evaluate('(e)=>document.activeElement===e');page.locator('.more-login-trigger').click();page.wait_for_timeout(450);page.locator('.channel-tile:not(:disabled)').click();assert page.locator('input[type=tel]').count()==1
 report.update(svg_icons=11,modal_motion_samples=len(set(states)),page_layout_unchanged=True,escape=True,focus_restored=True,channel_switch=True)
 page.set_viewport_size({'width':390,'height':844});page.set_content(html);page.locator('.more-login-trigger').click();page.wait_for_timeout(650);assert page.locator('.methods-dialog').evaluate('(e)=>e.scrollWidth<=e.clientWidth');page.screenshot(path=e/'mobile-modal.png');page.emulate_media(color_scheme='dark');page.screenshot(path=e/'dark-modal.png');page.emulate_media(reduced_motion='reduce');assert page.locator('.methods-dialog').evaluate('(e)=>getComputedStyle(e).animationName')=='none';report.update(mobile_no_overflow=True,reduced_motion=True)
 frames[0].save(e/'modal-motion.gif',save_all=True,append_images=frames[1:],duration=80,loop=0,optimize=True);b.close()
(e/'run.json').write_text(json.dumps(report,indent=2));print(report)
