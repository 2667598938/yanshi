# PAY-01 支付与退款通知核验

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #280 559919826937b23c1c785be73b4e07c516b2d522。代码 2677aad1b8ddac3d7f61a19914afa5612dd0e907。

支付通知和退款结果绑定原交易，未知状态只查不重发。合成签名与沙箱回归 21 项通过，4 条依赖警告。

在 server 运行 python -m pytest -q --tb=line app/tests/test_commerce_notices.py，原实现 6 项失败，退出 1。重复事件忽略冲突金额，零金额或错误的渠道、退款单、渠道流水仍进入成功，微信退款无法接收。修复后另补支付宝查单、防重发、未签名回包。python -m pytest -n 3 -q --tb=line app/tests/test_{commerce*,payment*}.py 退出 0。Ruff 检查和格式通过。

微信 API v3 复用 cryptography 验签解密，支付宝请求签名包含 sign_type，回调验证排除该字段。未接触商户凭证或真实交易，未修改费率或开放收款。部分退款换算和并发冻结另核。回退到直父前须停止新申请、逐笔保留处理中退款，禁止删除记录或重发。

单写入者 AUTH-OWNER-SINGLE-20261207。独审、完整 CI、严格依赖审计和生产验收未通过放行，未合并或部署。
