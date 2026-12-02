from pathlib import Path
import json, time, traceback
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]; html=(ROOT/'prototype/f4-04-linked-preview.html').read_text()
flows=json.load(open(ROOT/'contracts/cross-end-handoff.source.json'))['priority_flows']
reg=json.load(open(ROOT/'contracts/page-registry.source.json'))
print(reg.keys(),flush=True)
results=[];errors=[];requests=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage']); page=b.new_page(viewport={'width':1440,'height':900});page.set_default_timeout(5000);page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda req:requests.append(req.url) if req.url.startswith(('http:','https:')) else None);page.set_content(html,wait_until='load');expect(page.locator('#status')).to_contain_text('双端已连接');o=page.frame_locator('#ownerFrame');u=page.frame_locator('#userFrame');
 def setup(fid):
  page.locator('#flow').select_option(fid);page.locator('#reset').click();expect(o.locator('#linkedPanel')).to_contain_text(fid);expect(u.locator('#linkedPanel')).to_contain_text(fid)
 def click(f,id):f.locator(f'[data-xaction="{id}"]').click()
 def val(f,k,v):expect(f.locator('#linkedPanel').locator('[data-fact]').filter(has_text=str(v)).first).to_be_visible() if False else expect(f.locator(f'[data-fact="{k}"]')).to_have_text(str(v))
 def msg(f,s):expect(f.locator('#linkedReceipt')).to_contain_text(s)
 def test(fid):
  setup(fid)
  if fid=='X01':
   expect(o.locator('#removeProtected')).to_be_disabled();o.locator('#componentTitle').fill('今天的重点');o.locator('#componentCaption').fill('合成标题说明');expect(u.locator('[data-manifest-key="today.tasks"] h2')).to_have_text('今天的重点');expect(u.locator('[data-manifest-key="today.tasks"] .manifestCaption')).to_have_text('合成标题说明');o.locator('[data-move="1"]').click();expect(u.locator('#mfgrid > section').first).to_have_attribute('data-manifest-key','home.campus_carousel');click(o,'active');expect(u.locator('[data-manifest-key="today.tasks"] h2')).to_have_text('今日任务');click(o,'preview');expect(u.locator('[data-manifest-key="today.tasks"] h2')).to_have_text('今天的重点');click(o,'studioActivate');val(u,'generation',104);val(u,'预览来源','已模拟激活版本');o.locator('#componentTitle').fill('未激活修改');click(o,'studioUndo');expect(u.locator('[data-manifest-key="home.campus_carousel"] h2')).to_have_text('梦校与校园风景');return ['保护组件不可删','标题说明和DOM排序即时生效','草稿与激活版分离','撤销回到激活版']
  if fid=='X02':
   click(o,'campaignDraft');click(u,'quote');val(u,'当前报价','10 Token');expect(o.locator('[data-xaction=campaignActivate]')).to_be_disabled();click(o,'campaignCheck');click(o,'campaignActivate');click(u,'quote');val(u,'当前报价','0 Token');click(u,'acceptQuote');val(o,'减免剩余','10 Token');val(o,'成本剩余','1 分');click(o,'campaignExhaust');click(u,'quote');val(u,'当前报价','10 Token');val(u,'已接受报价','0 Token（锁定）');click(u,'deliver');msg(u,'锁定报价 0 Token');val(o,'模拟交付次数',1);return ['未激活不减免','双预算扣减','耗尽新报价恢复常规','旧接受报价不变']
  if fid=='X03':
   click(o,'memberDraft');val(u,'未来销售版本','v1');click(o,'memberActivate');val(u,'未来销售版本','v2');val(u,'本人已付版本','v1');val(u,'本人有效期','原期限 T1');return ['草稿不销售','未来版本变更','已付版本和期限不变']
  if fid=='X04':
   click(u,'walletReject');msg(u,'拒绝');val(o,'守恒合计',1300);click(u,'walletReserve');val(o,'本地可用',400);val(o,'通用可用',100);val(o,'本地预占',600);val(o,'通用预占',200);click(u,'walletRelease');val(o,'本地可用',1000);click(u,'walletReserve');click(u,'walletSettle');val(o,'已消费',800);val(o,'守恒合计',1300);return ['范围不足拒绝','全额预占','取消释放','交付结算守恒']
  if fid=='X05':
   click(o,'paymentQuery');val(u,'支付状态','unknown');click(o,'paymentRetry');msg(u,'禁止');val(u,'权益履约次数',0);click(o,'paymentEvidence');val(u,'权益履约次数',1);click(o,'paymentEvidence');val(u,'权益履约次数',1);return ['未知不履约','盲重试拒绝','合成证据触发唯一履约']
  if fid=='X06':
   expect(o.locator('[data-xaction=refundFreeze]')).to_be_disabled();click(o,'refundQuote');click(o,'refundFreeze');val(u,'退款冻结',100);val(u,'可用购买额度',200);click(o,'refundUnknown');click(o,'refundRetry');msg(u,'禁止');val(u,'退款冻结',100);click(o,'refundResolved');val(u,'已撤回额度',100);val(u,'退款冻结',0);return ['试算后冻结','未知保留冻结','拒绝重复提交','合成原路证据核定']
  if fid=='X07':
   click(o,'routeDraft');val(u,'策略','local');click(o,'routeActivate');val(u,'策略','external');click(u,'routeQuote');msg(u,'拒绝');click(o,'routeDirect');msg(u,'不可代确认');click(u,'consent');click(u,'routeQuote');click(u,'routeProposal');val(o,'业务草稿','待确认');click(u,'revokeConsent');val(o,'业务草稿','无');expect(u.locator('[data-xaction=routeConfirm]')).to_be_disabled();click(u,'consent');click(u,'routeQuote');click(u,'routeProposal');click(u,'routeConfirm');val(o,'模拟确认回执','已有');return ['策略草稿不生效','外发授权门','撤权作废旧草稿','独立确认']
  if fid=='X08':
   expect(u.locator('[data-xaction=recoverProof]')).to_be_disabled();click(o,'recoverRequest');click(o,'recoverSet');msg(u,'拒绝');click(u,'recoverProof');click(u,'recoverComplete');val(o,'会话epoch',2);val(o,'旧会话','已撤销');return ['工单及本人证明','拒绝代设密码','本人模拟恢复后撤销旧会话']
  if fid=='X09':
   click(o,'reviewPolicy');val(u,'当前实例固定版本',1);val(u,'后续实例候选版本',2);click(u,'reviewSettle');click(u,'reviewSettle');msg(u,'重复');click(u,'reviewFree');val(o,'R1正式结算次数',1);val(o,'自由练习记录',1);return ['当前规则固定','重复结算唯一','自由练习不推进']
  if fid=='X10':
   click(u,'examStart');val(o,'考试状态','running');expect(u.locator('#globalai')).to_be_disabled();click(o,'examBypass');msg(u,'拒绝');click(u,'examAI');msg(o,'考试进行中');u.locator('#jump').select_option('U13');expect(u.locator('#jump')).to_have_value('U23b');click(u,'examSeal');val(o,'正式封存','SUB-X10-v1');click(u,'examLate');val(o,'正式封存','SUB-X10-v1');val(o,'离线候选数',1);return ['运行期全局AI禁用','AI深链跳回考试','迟到候选不改封存']
  if fid=='X11':
   click(o,'catalogDraft');expect(o.locator('[data-xaction=catalogPublish]')).to_be_disabled();click(o,'catalogAudit');click(o,'catalogPublish');val(u,'年度目录版本',2);val(u,'个人采纳版本',1);val(u,'官方分数线','未知');click(u,'catalogAdopt');val(o,'个人采纳版本',2);return ['证据核对后模拟发布','个人采纳独立','未知不伪造']
  if fid=='X12':
   click(o,'roomHide');msg(u,'拒绝');click(u,'roomPrivacy');val(o,'成员状态','隐私中');click(o,'roomMedia');val(u,'房间访问','允许');val(u,'媒体授权','禁止');click(o,'roomAccess');val(u,'成员状态','不可见');return ['在线组件保护','隐私非离线','媒体授权独立','撤权隐藏']
  if fid=='X13':
   val(u,'正文','合成PDF摘录：高数资料示例');click(o,'materialRevoke');val(u,'正文','已隐藏');click(u,'materialOld');msg(o,'拒绝');expect(u.locator('text=合成PDF摘录：高数资料示例')).to_have_count(0);return ['撤销隐藏正文','旧链接拒绝']
  if fid=='X14':
   click(o,'ticketClose');val(u,'工单','已关闭');val(u,'领域退款','待核对');val(u,'通知送达','未知');click(o,'ticketNotify');val(u,'通知送达','合成已送达');val(u,'领域退款','待核对');return ['工单关闭不代表退款','送达独立']
  if fid=='X15':
   click(o,'releaseNew');val(u,'激活generation',104);expect(u.locator('[data-manifest-key="home.campus_carousel"] h2')).to_have_text('候选新版校园风景');click(o,'releaseRollback');val(u,'激活generation',105);expect(u.locator('[data-manifest-key="home.campus_carousel"] h2')).to_have_text('梦校与校园风景');click(o,'releaseOld');val(u,'激活generation',105);val(u,'学习事实','120 分钟（合成）');val(u,'钱包守恒',1300);val(u,'已付版本','v1');return ['回滚新generation','过期事件拒绝','非配置事实不变']
  if fid=='X16':
   click(o,'restoreStart');click(o,'restoreVerify');val(u,'墓碑','保留');click(o,'restoreCutover');msg(u,'禁止生产切换');click(u,'restoreRead');msg(o,'不复活');return ['隔离恢复','墓碑核验','生产切换禁止']
  if fid=='X17':
   click(o,'authRevoke');val(u,'授权epoch',2);val(u,'当前权限','已撤销');click(o,'authCache');click(u,'authRead');msg(o,'拒绝');u.locator('#jump').select_option('U09');expect(u.locator('#view')).to_contain_text('受保护内容已隐藏');return ['撤权epoch更新','旧缓存拒绝','其他页面隐藏']
  if fid=='X18':
   click(u,'export');val(o,'导出','合成本人最小字段清单 · 0 Token');click(u,'eraseRequest');click(o,'erase0');val(u,'进度','1/3');val(u,'完整删除','未完成');click(o,'erase1');click(o,'erase2');val(u,'进度','3/3');click(o,'eraseAudit');msg(u,'真实验收未运行');return ['本人导出免费','逐域删除','未完成不宣告全部删除']
 for f in flows:
  try:
   evidence=test(f['id']);page.screenshot(path=str(ROOT/'prototype'/f"{f['id']}-evidence.png"));results.append({'id':f['id'],'title':f['title'],'status':'pass','assertions':evidence,'screenshot':f"prototype/{f['id']}-evidence.png",'production_acceptance':'not_run'});print(f['id'],'PASS',flush=True)
  except Exception as e:
   results.append({'id':f['id'],'title':f['title'],'status':'fail','error':str(e)[:2000],'production_acceptance':'not_run'});print(f['id'],'FAIL',str(e)[:240],flush=True)
 # preserve initial result before exhaustive navigation
 (ROOT/'contracts/cross-end-validation.results.json').write_text(json.dumps({'flows':results,'page_errors':errors,'http_requests':requests},ensure_ascii=False,indent=2))
 b.close()
