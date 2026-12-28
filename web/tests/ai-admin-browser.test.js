import { execFile } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { expect, test } from 'vitest'

const root = fileURLToPath(new URL('../../', import.meta.url))

// Build web/dist against a checkout with the AI Gateway, then set
// AI_ADMIN_BROWSER=1. The selected Python needs server requirements, pytest and
// Playwright. Install Playwright Chromium or set AI_ADMIN_CHROMIUM to its path.
const workflow = String.raw`
import json
import os
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

root = Path(sys.argv[1])
sys.path.insert(0, str(root / 'server'))
sys.path.insert(0, str(root / 'server/app/tests'))

import conftest
import test_ai_platform_gateway as gateway
from app.modules.ai.services.ai_litellm import adapters

# Uvicorn lifespan is disabled for the fixture. Match the wallet worker warmup.
adapters()

CHANNEL = 'TLS 回归渠道'
MODEL = 'public-alpha'
ADMIN = '/api/v1/admin/ai'


@contextmanager
def isolated_gateway():
    dist = root / 'web/dist'
    assert (dist / 'index.html').is_file(), 'Build web/dist before running the browser regression.'
    with tempfile.TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as patch:
        tmp = Path(directory)
        with contextmanager(conftest.client.__wrapped__)(tmp) as client:
            with contextmanager(gateway.upstream.__wrapped__)(tmp, patch) as upstream:
                gateway.platform.__wrapped__(client)
                app = client.app

                def frontend():
                    return FileResponse(dist / 'index.html')

                for path in ('/admin/ai', '/login', '/admin'):
                    app.add_api_route(path, frontend, include_in_schema=False)
                app.mount('/', StaticFiles(directory=dist, html=True))
                config = uvicorn.Config(app, host='127.0.0.1', port=0, lifespan='off', log_level='warning')
                with config.bind_socket() as listener:
                    server = uvicorn.Server(config)
                    worker = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
                    worker.start()
                    try:
                        yield 'http://127.0.0.1:' + str(listener.getsockname()[1]), upstream[2], conftest.workspace_fixture(app.state.settings)
                    finally:
                        server.should_exit = True
                        worker.join(timeout=10)


def verify_workflow(page, origin, controls, width, seed):
    def button(name, scope=page):
        return scope.get_by_role('button', name=name, exact=True)

    def row(text):
        return page.locator('tbody tr').filter(has_text=text)

    fixture_login = page.request.post(origin + '/api/v1/auth/login', data={
        'email': 'admin@test.com', 'password': 'Admin2028',
    })
    expect(fixture_login).to_be_ok()
    session = fixture_login.json()['data']
    for _ in range(2):
        unlocked = page.request.post(origin + '/api/v1/owner/workspace-session',
            headers={'Authorization':'Bearer '+session['access_token']},
            data=conftest.workspace_proof(seed))
        if unlocked.ok:
            break
    expect(unlocked).to_be_ok()
    user = session['user']
    page.add_init_script("localStorage.setItem('yanshi:session', JSON.stringify(" + json.dumps(user) + "))")
    page.goto(origin + '/admin/ai')
    expect(page.locator('.admin-ai')).to_contain_text('可访问')

    button('渠道与密钥').click()
    button('添加服务商').click()
    dialog = page.get_by_role('dialog')
    dialog.get_by_label('服务商名称').fill(CHANNEL)
    dialog.get_by_label('Base URL').fill('https://' + gateway.HOST + '/v1')
    dialog.get_by_label('API Key').fill(gateway.KEY)
    with page.expect_response(lambda response: response.url.endswith(ADMIN + '/connections')
                              and response.request.method == 'POST') as created:
        button('保存', dialog).click()
    assert created.value.ok, f"Channel create returned HTTP {created.value.status}"
    assert gateway.KEY not in created.value.text(), 'The connection response must not contain the saved key.'
    connection_id = created.value.json()['data']['id']
    connection = page.locator('[aria-labelledby="ai-connections-title"] tbody tr').filter(has_text=CHANNEL)
    expect(connection).to_contain_text('已配置 · ••••••••')
    expect(page.locator('.admin-ai')).not_to_contain_text(gateway.KEY)

    button('编辑', connection).click()
    expect(dialog.get_by_label('API Key')).to_have_value('')
    bounds = dialog.bounding_box()
    assert bounds and 0 <= bounds['x'] and bounds['x'] + bounds['width'] <= width + 1
    dialog.locator('details summary').click()
    dialog.locator('[name=channel-rpm]').fill('4')
    dialog.locator('[name=channel-failures]').fill('2')
    dialog.locator('[name=channel-cooldown]').fill('92')
    with page.expect_response(lambda r: r.request.method == 'PATCH' and r.url.endswith(connection_id)) as update:
        button('保存', dialog).click()
    assert update.value.ok
    assert 'api_key' not in update.value.request.post_data_json
    assert update.value.json()['data']['traffic_policy'] == {
        'requests_per_minute': 4, 'failure_threshold': 2, 'cooldown_seconds': 92,
    }
    expect(connection).to_contain_text('本分钟 0 / 4')
    button('编辑', connection).click()
    dialog.locator('details summary').click()
    expect(dialog.locator('[name=channel-cooldown]')).to_have_value('92')
    assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth + 1')
    button('取消', dialog).click()

    button('停用', connection).click()
    confirmation = page.get_by_role('dialog')
    expect(confirmation).to_contain_text(CHANNEL)
    button('取消', confirmation).click()
    response = page.request.get(origin + ADMIN + '/connections', headers={
        'Authorization': 'Bearer ' + session['access_token'],
    })
    expect(response).to_be_ok()
    assert any(item['id'] == connection_id and item['enabled'] for item in response.json()['data']['items'])

    button('发现模型', connection).click()
    button('前往模型与发布').click()
    model = row(MODEL)
    button('探测', model).click()
    expect(dialog).to_contain_text('请先声明要探测的模型能力')
    button('编辑能力、费率和探测上限', dialog).click()
    dialog.get_by_role('checkbox', name='文本', exact=True).check()
    dialog.get_by_label('币种').fill('USD')
    dialog.get_by_label('输入费率').fill('100000')
    dialog.get_by_label('输出费率').fill('200000')
    dialog.get_by_label('单次探测成本上限').fill('10')
    button('保存', dialog).click()
    expect(page.locator('.admin-ai')).to_contain_text('模型已保存')

    button('探测', model).click()
    expect(dialog.locator('[name=probe-output]')).to_have_value('32')
    try:
        controls['reject'] = True
        with page.expect_response(lambda response: response.url.endswith('/probe')
                                  and response.request.method == 'POST') as rejected:
            button('开始探测', dialog).click()
        assert rejected.value.ok, f"Failed probe returned HTTP {rejected.value.status}"
        assert gateway.KEY not in rejected.value.text(), 'The probe response must redact upstream credentials.'
        expect(dialog).to_contain_text('供应商拒绝请求')
        expect(dialog).not_to_contain_text(gateway.KEY)
    finally:
        controls['reject'] = False
    button('开始探测', dialog).click()
    expect(dialog).to_contain_text('探测结果 成功')
    expect(dialog).to_contain_text('估算成本 USD 2')
    expect(dialog).to_contain_text('供应商成本 待核')
    button('关闭', dialog.locator('.ai-dialog-actions')).click()

    button('发布', model).click()
    button('确认', confirmation).click()
    expect(model).to_contain_text('已发布')

    model_response = page.request.get(origin + ADMIN + '/models', headers={
        'Authorization': 'Bearer ' + session['access_token'],
    })
    model_id = next(item['id'] for item in model_response.json()['data']['items']
                    if item['provider_model_id'] == MODEL)
    button('供应商支出预算').click()
    expect(page.locator('.admin-ai')).to_contain_text('首次保存即启用')
    for scope, target in [('platform', 'default'), ('providers', connection_id), ('models', model_id)]:
        page.get_by_label('策略范围', exact=True).select_option(scope)
        if scope != 'platform':
            page.get_by_label('对象 ID', exact=True).fill(target)
        button('读取策略').click()
        form = page.locator('form.ai-form')
        form.get_by_label('币种', exact=True).fill('USD')
        form.get_by_label('每日预算', exact=True).fill('100')
        form.get_by_label('预警阈值（%）', exact=True).fill('80')
        if scope == 'models':
            form.get_by_label('模型单次成本上限', exact=True).fill('4')
        with page.expect_response(lambda r: r.request.method == 'PUT' and '/supplier-budgets/policies/' in r.url) as saved:
            button('保存策略').click()
        assert saved.value.ok
        expect(page.locator('.admin-ai')).to_contain_text('供应商支出策略已保存')
    assert page.get_by_label('策略范围', exact=True).locator('option[value=users]').count() == 0
    expect(page.get_by_label('供应商支出', exact=True)).not_to_contain_text('Token')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')

    button('用量与日志').click()
    button('请求日志').click()
    table = page.get_by_label('请求记录明细')
    successful = table.get_by_role('row').filter(has_text='10 / 3')
    expect(successful).to_contain_text('估算 USD 2')
    expect(successful).to_contain_text('待核')
    failed = page.get_by_label('当前页状态')
    failed.select_option('failed')
    expect(table.get_by_role('row').filter(has_text=MODEL)).to_contain_text('失败')
    expect(successful).to_have_count(0)
    failed.select_option('')
    button('详情', successful).click()
    expect(dialog).to_contain_text('缓存输入 Token')
    expect(dialog).to_contain_text('推理 Token')
    dialog.get_by_label('关闭').click()

    button('渠道与密钥').click()
    button('账单', connection).click()
    expect(page.locator('.admin-ai')).to_contain_text('该渠道暂无账单明细')
    button('录入账单明细').click()
    for name, value in {
        'statement_ref': 'fixture-statement',
        'line_ref': 'line-1',
        'provider_request_id': 'vendor-test-1',
        'statement_currency': 'USD',
        'amount_minor': '11',
    }.items():
        dialog.locator(f'input[name="{name}"]').fill(value)
    button('确认录入', dialog).click()
    expect(page.locator('.admin-ai')).to_contain_text('已匹配 · 金额有差异')

    button('用量记录').click()
    expect(successful).to_contain_text('USD 11')
    expect(successful).to_contain_text('估算 USD 2')
    table = page.get_by_label('请求记录明细')
    if width == 390:
        assert successful.evaluate("el => getComputedStyle(el).display === 'grid'"), 'Mobile usage rows must render as cards.'
        assert table.evaluate('el => el.scrollWidth <= el.clientWidth + 1'), 'Usage cards overflow their container.'
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'The document overflows horizontally.'

    button('运行概览').click()
    expect(page.locator('.admin-ai')).to_contain_text('今日已匹配账单超过探测预留')
    button('模型与发布').click()
    button('探测', model).click()
    expect(dialog).to_contain_text('账单超过探测预留')
    expect(button('开始探测', dialog)).to_be_disabled()
    dialog.get_by_label('关闭').click()
    button('渠道与密钥').click()
    button('删除渠道', connection).click()
    expect(dialog).to_contain_text('清除密钥')
    button('取消', dialog).click()
    expect(connection).to_have_count(1)
    button('删除渠道', connection).click()
    with page.expect_response(lambda r: r.request.method == 'DELETE' and r.url.endswith(connection_id)) as retired:
        button('确认', dialog).click()
    assert retired.value.ok
    expect(connection).to_have_count(0)
    expect(page.locator('.admin-ai')).to_contain_text('尚未配置服务商')
    print(f'Chromium {width}px: administrator workflow passed', flush=True)


with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.environ.get('AI_ADMIN_CHROMIUM'))
    try:
        for width, scheme in [(1280, 'light'), (390, 'dark')]:
            with isolated_gateway() as (origin, controls, seed):
                page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme=scheme,
                                        reduced_motion='reduce', base_url=origin)
                try:
                    # The app and its authenticated API share the loopback origin.
                    page.set_default_timeout(5000)
                    page.route('**/*', lambda route: route.continue_()
                               if route.request.url.startswith(origin + '/') else route.abort())
                    verify_workflow(page, origin, controls, width, seed)
                finally:
                    page.close()
    finally:
        browser.close()
`

test.runIf(process.env.AI_ADMIN_BROWSER === '1')(
  'administrator workflow in desktop and mobile Chromium',
  async () => {
    const { stdout } = await promisify(execFile)(
      process.env.AI_ADMIN_PYTHON || 'python3',
      ['-c', workflow, root],
      {
        cwd: root,
        timeout: 85_000,
      },
    ).catch((error) => {
      throw new Error(error.stdout + error.stderr || error.message)
    })
    expect(stdout).toContain('Chromium 1280px: administrator workflow passed')
    expect(stdout).toContain('Chromium 390px: administrator workflow passed')
  },
  90_000,
)
