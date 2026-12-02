from pathlib import Path
import json, hashlib
from playwright.sync_api import sync_playwright
R=Path(__file__).resolve().parents[1]; html=(R/'prototype/f4-03-owner-preview.html').read_text(); pages=json.loads((R/'contracts/owner-page-design.candidate.json').read_text())['pages']; errors=[]; checks=[]; tests=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']); page=b.new_page();page.set_default_timeout(4000);page.on('pageerror',lambda err:errors.append(str(err)));page.goto('about:blank');page.set_content(html,wait_until='load');
 def nav(pid):
  page.evaluate('(id)=>{location.hash=id}',pid);page.wait_for_function('(id)=>document.querySelector("#jump").value===id && document.querySelector(".eyebrow").textContent.includes(id)',arg=pid,timeout=3000)
 for w,h in [(1440,900),(1280,800),(768,1024),(390,844),(390,560)]:
  page.set_viewport_size({'width':w,'height':h});
  for x in pages:
   nav(x['id']);actual=page.locator('h1').inner_text(); dims=page.evaluate('({scroll:document.documentElement.scrollWidth,width:innerWidth})');checks.append({'id':x['id'],'viewport':[w,h],'title_match':actual==x['title'],'overflow':max(0,dims['scroll']-dims['width'])})
 print('layout',len(checks),sum(not x['title_match'] or x['overflow']>1 for x in checks),errors[:5],flush=True)
 page.set_viewport_size({'width':1440,'height':900})
 def test(name,fn):
  try:fn();tests.append({'name':name,'passed':True})
  except Exception as e:tests.append({'name':name,'passed':False,'error':str(e)[:350]})
  print(tests[-1],flush=True)
 def studio():
  nav('OWN-W05-01');page.locator('[data-studio="1"]').click();page.locator('[data-move="-1"]').click();assert page.locator('.canvas .mini').first.inner_text().startswith('home.campus_carousel');assert page.locator('#removeProtected').is_disabled()
 def preview():
  nav('OWN-W05-02');page.locator('[data-device="mobile"]').click();page.wait_for_function('document.querySelector(".device").getBoundingClientRect().width<=390');page.locator('#previewPage').select_option('U13');page.wait_for_timeout(200);fr=page.frame_locator('#userFrame');assert fr.locator('#jump').input_value()=='U13'
 def campaign():
  nav('OWN-W08-01');
  for _ in range(4):page.locator('[data-step="1"]').click()
  page.locator('#tokenBudget').fill('800');page.locator('[data-action="campaign"]').click();assert page.locator('#confirmDraft').is_disabled();page.locator('#why').fill('合成活动评审');page.locator('#agree').check();page.locator('#confirmDraft').click();assert '未发生' in page.locator('#receipt').inner_text()
 def wallet():
  nav('OWN-W07-03');page.locator('#external').fill('400');page.locator('[data-wallet]').click();assert '不足' in page.locator('#walletResult').inner_text();page.locator('#external').fill('200');page.locator('[data-wallet]').click();assert '存在可行' in page.locator('#walletResult').inner_text()
 def ai():
  nav('OWN-W06-04');page.locator('#aiText').fill('本地AI活动');page.locator('[data-ai]').click();assert '不扣个人Token' in page.locator('#receipt').inner_text()
 def release():
  nav('OWN-W13-01');page.locator('[data-preflight]').click();assert '未通过' in page.locator('#preflightResult').inner_text();page.locator('#depReady').check();page.locator('[data-preflight]').click();assert '仍缺失' in page.locator('#preflightResult').inner_text();assert page.get_by_role('button',name='正式激活（真实审批缺失）').is_disabled()
 def generation():
  nav('OWN-W13-02');page.locator('#eventGen').fill('102');page.locator('[data-generation]').click();assert '拒绝覆盖' in page.locator('#genResult').inner_text();page.locator('#eventGen').fill('104');page.locator('[data-generation]').click();assert '不自行激活' in page.locator('#genResult').inner_text()
 def order():
  nav('OWN-W07-04');page.locator('[data-query]').click();assert '仍未知' in page.locator('#queryResult').inner_text();assert page.get_by_role('button',name='实际履约（渠道未验证）').is_disabled()
 def refund():
  nav('OWN-W07-05');page.locator('[data-query]').click();assert '禁止重发' in page.locator('#queryResult').inner_text();assert page.get_by_role('button',name='真实退款（渠道未验证）').is_disabled()
 def revoke():
  nav('OWN-W02');page.locator('#scenario').select_option('permission');assert page.locator('#records').count()==0;assert page.locator('[data-primary]').is_disabled();page.locator('[data-normal]').click();assert page.locator('#records').count()==1
 def restore():
  nav('OWN-W14-03');page.locator('[data-check]').first.check();assert page.get_by_role('button',name='生产切换（阻断）').is_disabled()
 def roles():
  nav('OWN-W15-01');page.locator('[data-check]').first.check();assert page.get_by_role('button',name='正式权限变更（阻断）').is_disabled()
 def props():
  nav('OWN-W05-01');page.locator('#componentTitle').fill('校园轮播标题示例');assert page.locator('.canvas .mini').first.inner_text().startswith('校园轮播标题示例')
 def offers():
  nav('OWN-W07-01');page.locator('[data-entitlement]').first.check();page.locator('#offerPrice').fill('100');page.locator('[data-action]').first.click();page.locator('#why').fill('未来版本草稿');page.locator('#agree').check();page.locator('#confirmDraft').click();assert '未发生' in page.locator('#receipt').inner_text()
 def filt():
  nav('OWN-W02');page.locator('#filter').fill('A-103');assert page.locator('#records .record:visible').count()==1
 for name,fn in [('Studio保护及顺序',studio),('F4-02源预览设备及路由',preview),('五步活动草稿明确确认',campaign),('范围钱包两桶试算',wallet),('Owner AI固定草稿不扣费',ai),('发布预检阻断',release),('旧及未知generation裁决',generation),('未知付款查证',order),('退款未知不重发',refund),('权限撤销隐藏记录',revoke),('恢复切换阻断',restore),('权限修改阻断',roles),('账户搜索筛选',filt),('Studio属性反馈',props),('权益选择与未来SKU草稿',offers)]:test(name,fn)
 for name,pid,w,h in [('owner-overview','OWN-W01',1440,900),('owner-studio','OWN-W05-01',1440,900),('owner-ai','OWN-W06-04',1440,900),('owner-campaign','OWN-W08-01',1440,900),('owner-release','OWN-W13-01',1440,900),('owner-mobile','OWN-W01',390,844)]:
  page.set_viewport_size({'width':w,'height':h});nav(pid);page.screenshot(path=str(R/'prototype'/f'{name}.png'),full_page=True,timeout=5000)
 b.close()
 report={'source_commit':'f19df568d04da287dcc69a6975970c342a8dfb3d','method':'Chromium about:blank set_content same HTML; no production service; not actual file URL/mobile keyboard/assistive technologies','layout_checks':checks,'layout_pass':sum(x['title_match'] and x['overflow']<=1 for x in checks),'layout_total':len(checks),'max_horizontal_overflow':max(x['overflow'] for x in checks),'page_errors':errors,'interaction_tests':tests,'interaction_pass':sum(x['passed'] for x in tests),'interaction_total':len(tests),'business_tests':'not_run'}
 (R/'contracts/browser-validation.results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print('RESULT',report['layout_pass'],report['layout_total'],report['interaction_pass'],report['interaction_total'],errors[:10],flush=True)
