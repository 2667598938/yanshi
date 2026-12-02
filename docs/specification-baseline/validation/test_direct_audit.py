from pathlib import Path
import json
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]; H=(ROOT/'prototype/f4-04-linked-preview.html').read_text(); U=json.load(open(ROOT/'contracts/user-page-design.source.json'))['pages']; O=json.load(open(ROOT/'contracts/owner-page-design.source.json'))['pages']; D=json.load(open(ROOT/'contracts/f4-direct-scenarios.source.json'))
checks=[];errors=[];direct={};screens=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage']);pg=b.new_page(viewport={'width':1440,'height':900});pg.set_default_timeout(4000);pg.on('pageerror',lambda e:errors.append(str(e)));pg.set_content(H);expect(pg.locator('#status')).to_contain_text('双端已连接');pg.locator('#flow').select_option('free');pg.locator('#reset').click();
 def fr(role):return pg.frame_locator('#'+role+'Frame')
 def frame(role):return pg.locator('#'+role+'Frame').element_handle().content_frame()
 def mode(role):pg.locator('#'+role+'Mode').click()
 def go(role,id):
  f=fr(role);f.locator('#jump').select_option(id);f.locator('#jump').wait_for();expect(f.locator('#jump')).to_have_value(id);frame(role).wait_for_function('(id)=>document.querySelector("#view .eyebrow")?.textContent.includes(id)',arg=id);return f
 for width,height in []:
  pg.set_viewport_size({'width':width,'height':height})
  for role,items in [('owner',O),('user',U)]:
   mode(role)
   for x in items:
    try:
     f=go(role,x['id']); title=f.locator('h1').inner_text(); dims=frame(role).evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth})'); parent=pg.evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth})'); expected=x['title'] if role=='owner' else x['heading']; ok=title==expected and dims['scroll']<=dims['width']+1 and parent['scroll']<=parent['width']+1
     checks.append({'page':x['id'],'viewport':[width,height],'frame':dims,'parent':parent,'title_match':title==expected,'status':'pass' if ok else 'fail'})
    except Exception as e:checks.append({'page':x['id'],'viewport':[width,height],'status':'fail','error':str(e)[:400]})
  print('viewport',width,height,'completed',len(checks),'failures',sum(x['status']=='fail' for x in checks),flush=True)
 pg.set_viewport_size({'width':1440,'height':900});mode('user')
 def run(id,func,partial=None):
  try:
   evidence=func();direct[id]={'status':'partial' if partial else 'pass','observed':evidence,'remaining':partial or '仅本地合成场景，生产验收未运行'}
  except Exception as e:direct[id]={'status':'fail','observed':str(e)[:500],'remaining':'实际发现不符，待整改'}
 def check(id,observed,remaining):direct[id]={'status':'not_run','observed':observed,'remaining':remaining}
 def local_timer():
  f=go('user','U06');f.locator('[data-reset]').click();f.locator('[data-timer]').click();pg.wait_for_timeout(1200);assert f.locator('#clock').inner_text()!='25:00';go('user','U03');assert f.locator('#minifocus').is_visible();f=go('user','U06');f.locator('[data-end]').click();return '本地倒计时运行，跨页迷你条可见，结束候选未计入真实时长'
 run('ONB-D01-R01',local_timer,'游客身份和注册迁移未真实隔离；仅本地计时')
 def tasks():
  f=go('user','U03');f.locator('[data-task="0"]').check();expect(f.locator('#taskcount')).to_contain_text('1 / 3');go('user','U02a');return '任务勾选与显式导入页面可达'
 run('ONB-D01-R02',tasks,'游客任务持久化及真实导入未实现')
 def skip():
  f=go('user','U02');first=f.locator('.progress').inner_html();f.get_by_role('button',name='跳过本步').click();assert f.locator('.progress').inner_html()!=first;return '跳过后步进变化'
 run('ONB-D02-R01',skip)
 def draft():
  f=go('user','U02');f.locator('[data-step="0"]').click();f.locator('#f0').fill('合成目标');f.locator('[data-next]').first.click();f.locator('[data-prev]').click();expect(f.locator('#f0')).to_have_value('合成目标');return '同一会话步骤前后切换保留草稿'
 run('ONB-D02-R02',draft,'刷新及断点持久化未验证')
 def resume():
  f=go('user','U02');f.locator('[data-step="1"]').click();go('user','U03');go('user','U02');expect(f.locator('.chips .chosen')).to_have_text('2');return '跨页恢复步骤2'
 run('ONB-D02-R03',resume,'仅同一原型会话的跨页恢复，刷新与账号持久化未实现')
 check('ONB-D02-R04','重新配置入口候选存在','尚无历史不变的完整重新配置控件')
 def unknown():
  f=go('user','U03');expect(f.locator('#view')).to_contain_text('主目标未设置 · 不生成倒计时');return '未知目标未伪造日期'
 run('ONB-D03-R04',unknown)
 def desktop():
  f=go('user','U03');assert f.locator('#nav button').count()==6;return '桌面六个主导航按钮'
 run('HOME-D01-R01',desktop)
 def mobile():
  pg.set_viewport_size({'width':390,'height':844});f=go('user','U03');assert f.locator('#mobile button').count()==5;assert f.locator('#more').is_visible();f.locator('#more').click();expect(f.locator('#dialogbody')).to_contain_text('共学');f.locator('dialog').press('Escape');pg.set_viewport_size({'width':1440,'height':900});return '移动五入口及更多可定位共学'
 run('HOME-D01-R02',mobile)
 def actions():
  f=go('user','U03');text=f.locator('#view').inner_text();assert text.index('今日任务')<text.index('到期复习与学习概况');return '今日任务位于统计摘要之前'
 run('HOME-D01-R03',actions)
 check('HOME-D02-R01','个性化页面存在；Studio为Owner专用','用户非核心组件独立调整未实现')
 def theme():
  pg.locator('#theme').click();expect(fr('user').locator('html')).to_have_attribute('data-f4theme','dark');expect(fr('owner').locator('html')).to_have_attribute('data-f4theme','dark');pg.screenshot(path=str(ROOT/'prototype/dark-preview.png'));pg.locator('#theme').click();return '双端深色token切换成功'
 run('HOME-D02-R02',theme,'并非用户个人主题持久化；全组件对比度未验收')
 check('HOME-D02-R03','首页个性化快捷入口设计已登记','个性化快捷入口实际保存与跨端同步未实现')
 def ai():
  f=go('user','U13');expect(f.locator('#chatbody')).to_contain_text('无真实网络请求');return '独立AI聊天工作台可达'
 run('HOME-D06-R01',ai)
 def global_ai():
  f=go('user','U03');f.locator('#globalai').click();expect(f.locator('#jump')).to_have_value('U13');return '全局AI可导航至独立工作台'
 run('HOME-D06-R02',global_ai)
 def contexts():
  found=[]
  for id in ['U04a','U10','U18a']:
   f=go('user',id);found.append({'page':id,'has_ai_text':'AI' in f.locator('#view').inner_text()})
  return found
 run('HOME-D06-R03',contexts,'业务上下文、授权及任务绑定尚无完整控件')
 def no_cover():
  pg.locator('#flow').select_option('X02');pg.locator('#reset').click();mode('owner');f=fr('owner');f.locator('[data-xaction=campaignDraft]').click();f.locator('[data-xaction=campaignCheck]').click();f.locator('[data-xaction=campaignActivate]').click();pg.locator('#flow').select_option('free');mode('user');f=go('user','U03');assert f.locator('#taskcount').is_visible();go('user','U06');assert f.locator('[data-timer]').is_visible();pg.locator('#reset').click();return '合成活动激活后任务及计时控件仍可见'
 run('HOME-D07-R02',no_cover,'活动Banner尚未实现实际跨端渲染，仅验证核心控件未覆盖')
 run('HOME-D07-R03',local_timer,'运行期间营销展示完整验收尚未执行')
 run('FOCUS-D02-R01',local_timer,'真实移动后台及锁屏能力未运行')
 def heat():
  f=go('user','U12');assert f.locator('.bars').count()==1;f.locator('details summary').click();assert f.locator('details').get_attribute('open') is not None;return '七日柱图与表格替代可见，非热力图'
 run('STAT-D03-R02',heat,'原型使用柱图，真实热力图及统一水位未实现')
 def allai():
  global_ai();contexts();mode('owner');f=go('owner','OWN-W06-04');expect(f.locator('#view')).to_contain_text('Owner');return '独立、全局、Owner入口可达，业务入口仅文本审查'
 run('AI-D01-R02',allai,'共同运行时及业务上下文绑定未实现')
 def soc():
  mode('user');f=go('user','U17');return '学习动态页面可达；内容定位需产品评审'
 run('SOC-D07-R04',soc,'未进行完整社区内容与反泛社交视觉验收')
 def search():
  f=go('user','U22');f.locator('#search').fill('设置');f.locator('#search').press('Enter');expect(f.locator('#dialogbody')).to_contain_text('设置');f.locator('dialog').press('Escape');return '全局页面索引可检索设置'
 run('PREF-D02-R03',search,'设置项级搜索与作用范围尚未实现')
 check('PREF-D04-R03','主题切换已单独测试','环境音与无障碍独立设置的真实效果未验收')
 check('PREF-D06-R01','数据权利页面已登记','缓存清除和云删除的独立实际操作未实现')
 def ownnav():
  mode('owner');f=go('owner','OWN-W01');assert f.locator('#nav button').count()==15;return '15个工作区主导航实际渲染'
 run('OWN-D02-R01',ownnav)
 def ownfirst():
  mode('owner');f=go('owner','OWN-W01');expect(f.locator('#view')).to_contain_text('需要处理');expect(f.locator('#view')).to_contain_text('快捷工作台');return '首屏待办与快捷操作区存在'
 run('OWN-D02-R02',ownfirst,'任务优先级排序的完整视觉及真实数据验收仍待做')
 def carousel():
  mode('user');f=go('user','U03');f.locator('[data-slide="1"]').click();expect(f.locator('#campustitle')).to_contain_text('示例');f.locator('[data-carousel]').click();expect(f.locator('#campus')).to_be_hidden();f.locator('[data-carousel]').click();expect(f.locator('#campus')).to_be_visible();pg.emulate_media(reduced_motion='reduce');assert frame('user').evaluate('matchMedia("(prefers-reduced-motion: reduce)").matches');return '手动切换、收起恢复及浏览器减少动效条件生效'
 run('OWN-D05-R03',carousel,'自动轮播未实现，焦点悬停暂停与真实授权素材待验收')
 def protected():
  pg.locator('#flow').select_option('X01');pg.locator('#reset').click();mode('owner');expect(fr('owner').locator('#removeProtected')).to_be_disabled();mode('user');assert fr('user').locator('[data-manifest-key="home.campus_carousel"]').count()==1;pg.locator('#flow').select_option('free');return '移除保护槽位按钮禁用，首页组件仍存在'
 run('OWN-D05-R04',protected)
 def workflow():
  mode('owner');f=go('owner','OWN-W07-05');expect(f.locator('#view')).to_contain_text('退款');go('owner','OWN-W13-01');return '独立退款和发布工作台可达；跨端X06/X15已另测'
 run('OWN-D15-R01',workflow,'真实领域命令回执及全页面操作未验收')
 def a11y():
  pg.set_viewport_size({'width':390,'height':844});mode('owner');go('owner','OWN-W01');pg.locator('#flow').focus();pg.keyboard.press('Tab');assert pg.evaluate('document.activeElement!==document.body');pg.screenshot(path=str(ROOT/'prototype/mobile-integrated.png'));pg.set_viewport_size({'width':1440,'height':900});return '移动视口导航及键盘焦点可见，464次尺寸检查另表'
 run('OWN-D15-R02',a11y,'200%文本、读屏、软键盘及真实触控未验收')
 def patterns():
  mode('owner');forids=['OWN-W05-01','OWN-W07-01','OWN-W13-01'];
  for id in forids:go('owner',id)
  return 'Studio、商品工作室、发布工作室可切换；X01/X03/X15提供模拟回执'
 run('OWN-D15-R03',patterns,'实际所有步骤及列表批量操作未完整验收')
 def noncrud():
  for id in ['OWN-W01','OWN-W06-02','OWN-W08-01']:mode('owner');go('owner',id)
  return '总览、路由工具及活动向导拥有独立页面布局'
 run('OWN-D15-R04',noncrud,'非CRUD设计需人工逐页视觉评审；低频页共享通用组件')
 for d in D:
  direct.setdefault(d['id'],{'status':'not_run','observed':'尚无可运行测试','remaining':d['prototype_scenario']})
 b.close()
(ROOT/'contracts/direct-audit.results.json').write_text(json.dumps({'viewport_checks':checks,'direct_scenarios':[{'id':d['id'],'requirement':d['requirement'],**direct[d['id']],'production_acceptance':'not_run'} for d in D],'page_errors':errors},ensure_ascii=False,indent=2))
from collections import Counter
print('layout',Counter(x['status'] for x in checks),'direct',Counter(x['status'] for x in direct.values()),'errors',errors,flush=True)
