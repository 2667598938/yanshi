"""Apply candidate to exact known AuthView template; never touches auth business script."""
import argparse, pathlib, shutil
p=argparse.ArgumentParser();p.add_argument('repo', type=pathlib.Path);args=p.parse_args();repo=args.repo
root=pathlib.Path(__file__).parent
view=repo/'web/src/views/auth/AuthView.vue';src=view.read_text();old='''        <aside class="auth-intro">
          <div class="intro-brand">
            <InfinityMark />
            <p class="brand-name">{{ appearance.config.brand_name }}</p>
            <p class="brand-tagline">{{ appearance.config.tagline }}</p>
          </div>
        </aside>''';new='''        <aside class="auth-intro">
          <LoginBrandScene :name="appearance.config.brand_name" />
        </aside>'''
imp="import InfinityMark from '../../components/InfinityMark.vue'"
style='<style src="../../assets/styles/auth.css" scoped></style>'
directory_old='''            <details v-if="mode === 'login'" class="method-directory">
              <summary>查看全部登录方式 <ChevronDown :size="16" aria-hidden="true" /></summary>
              <ul aria-label="登录方式可用状态">
                <li v-for="method in loginMethods" :key="method.label">
                  <span>{{ method.label }}</span>
                  <span :class="{ available: method.available }">{{ method.status }}</span>
                </li>
              </ul>
            </details>'''
directory_new='''            <MoreLoginDialog v-if="mode === 'login'" :methods="loginMethods.filter(method => method.label !== '邮箱密码' && (method.label !== '邮箱验证码' || !emailCodeAvailable))" :loading="loading" @choose="chooseLoginMethod" />'''
choose='''function chooseLoginMethod(label) {
  if (loading.value || !loginMethods.value.some((method) => method.label === label && method.available)) return
  if (label === '邮箱验证码') useCodeLogin()
  else if (label === '邮箱密码') usePasswordLogin()
  else if (label === '手机号验证码') thirdParty('phone')
  else if (label === '微信') thirdParty('wechat')
  else if (label === 'QQ') thirdParty('qq')
  else if (label === 'GitHub') thirdParty('github')
}
'''
mobile_old='<InfinityMark /><span>{{ appearance.config.brand_name }}</span>'
mobile_new='<LoginBrandScene :name="appearance.config.brand_name" compact />'
if any(src.count(x)!=1 for x in (old,imp,style,directory_old,mobile_old,'function useCodeLogin() {','  Github,\n')) or 'LoginBrandScene' in src: raise SystemExit('Unexpected baseline; review manually, no files changed.')
for rel in ['web/src/components/LoginBrandScene.vue','web/src/components/MoreLoginDialog.vue','web/src/assets/styles/auth-redesign.css']:
    if (repo/rel).exists(): raise SystemExit('Candidate destination already exists: '+rel)
for rel in ['web/src/components/LoginBrandScene.vue','web/src/components/MoreLoginDialog.vue','web/src/assets/styles/auth-redesign.css']:
    shutil.copy2(root/rel,repo/rel)
view.write_text(src.replace(old,new).replace(mobile_old,mobile_new).replace(imp,"import LoginBrandScene from '../../components/LoginBrandScene.vue'\nimport MoreLoginDialog from '../../components/MoreLoginDialog.vue'").replace(directory_old,directory_new).replace('function useCodeLogin() {',choose+'function useCodeLogin() {').replace('  ChevronDown,\n','').replace(style,style+'\n<style src="../../assets/styles/auth-redesign.css" scoped></style>'))
print('Login R3 candidate applied; existing auth logic preserved. Run format/build and auth regression before commit.')
