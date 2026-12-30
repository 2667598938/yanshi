# 2026-12-28 原生文本流式交接

- Repository: `2667598938/yanshi`
- Specification ref: `89aee4c75d0fcfc61aec987359e27d28b3112d67` (main, read-only)
- Code parent (remote): `1c92aad1ecf48974c1b918afa9cf12524b8607b1`, PR #252; exact parent tree `627a88e1b69ef64e9788e6c3870e25dc461f771a`
- Target: `integration/ai-native-stream-dec28`. Owner approved incremental pushes on 2026-12-28; draft candidate only. PR head identifies the exact submitted SHA. No change to main or production.
- Scope: free isolated text + administratively probed native streaming for both supported provider protocols. See [API contract](../../../ai-sprint/20261207/API-CONTRACT.md).
- Local/direct verification (not independent acceptance):
  - `cd server && python -m pytest -q app/tests/test_ai_platform_gateway.py app/tests/test_ai_isolated_wallet.py -k native`: **17 passed**, 89 deselected, 2 deprecation warnings. Tests include split UTF-8, secret split, exactly one dispatch, known/truncated usage, overrun/unknown usage, supplier refusal/incomplete protocol, revoked predispatch capability, real local HTTPS provider, first SSE text while provider pauses, actual client HTTP disconnect and preserved reservation.
  - `cd web && TZ=Asia/Shanghai npm test -- --maxWorkers=4`: **828 passed, 1 skipped**, 139 files passed; Vite production build succeeded.
  - Local Chromium at 390px and 1440px with the built UI and a synthetic HTTP SSE fixture: observed provisional text before terminal, one final reply, discarded failed preview; no page errors. This verifies browser behavior, not an external model account.
  - `ruff check` on all changed Python files and `git diff --check`: passed.
- PostgreSQL concurrency, real provider/account acceptance, actual supplier statements, full release CI, and production deployment: not signed off. Paid-mode native streaming remains intentionally gated pending a separate billing policy and acceptance; voice/file/vision and automatic provider failover are not implemented by this slice. Existing dependency security gate remains.
- Next bounded slice: fallback routing using published, user-authorized models; distinguish no-dispatch failures from ambiguous billed attempts, reserve each actual request, never silently duplicate a stream, and keep explicit user selection semantics. Audit and release gates stay separate.
