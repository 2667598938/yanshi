# 旧房主转让后的双方回读

[开发导航](../README.md) · [#199](https://github.com/2667598938/yanshi/issues/199) · [共享升级说明](../../room-sharing-2026-10-29.md) · [回放脚本](legacy_room.py)

**先验证旧房主是否确认共享，再判断转让后两人能否同时读取房间。** 2026-12-13 在 [#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) 和[第十段审阅分支](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262) 分别复现。两版的房间服务、迁移和相关后端用例相同，房间页面有差异。两版 OpenAPI 各有 24 条名称含 room 的路径，均未提供转让提议和接受接口。这里直接调用服务执行转让，登录、加入、共享确认和详情走 FastAPI TestClient。

## 结果与原因

在迁移版本 `c2e4f6a8b0d2` 创建两个普通合成账号、一间私密旧房和一条房主记录。升级到各自的 head 后，房间变成容量 50 的文字房。原房主 A 未开启共享，仍能打开房间。B 申请加入返回 410，收到 A 的邀请码并同意共享后加入。提议期间两人均读到 A 为房主。B 接受后，三组数据库记录都显示 A 为成员、B 为房主。

| A 确认共享的时点 | 接受后 A 打开详情 | B 看到的成员 | 后续操作 |
| --- | --- | --- | --- |
| 从未确认 | 403 | 仅 B | A 此时单独确认也返回 403。B 邀请 A 重新加入，A 同意共享后两人均可读回 |
| 发起提议前 | 200 | A 和 B | 双方立即读到 B 为房主 |
| 提议后、接受前 | 200 | A 和 B | 双方立即读到 B 为房主 |

[共享迁移](../../../server/alembic/versions/f0c3a7b9d2e4_room_sharing_consent.py)将旧成员的 `sharing_confirmed` 设为假。[候选服务](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/server/app/services/room_transfer.py#L51-L56)检查承接人的共享状态，[交换角色](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/server/app/services/room_transfer.py#L113-L115)时保留原房主的共享状态。[房间详情](../../../server/app/services/room.py#L805-L825)允许当前房主或已确认的成员读取。[确认共享](../../../server/app/services/room.py#L1027-L1032)先检查成员资格。A 失去房主身份后，两项条件都不满足。[原双方读回测试](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/server/app/tests/test_room_transfer_readback.py)从新建房开始，创建时已明确同意共享。

## 在临时副本复现

从整理分支根目录运行 Bash，需本地已有两个提交。实测使用 Python 3.12.16 和匹配两版锁文件的已安装依赖。下面提供全新环境命令。不要复制任何站点配置或数据。每例使用独立临时 SQLite 文件，五分钟期限仅用于合成提议。

```bash
(
  set -eo pipefail
  work=$(mktemp -d)
  echo "$work"
  for ref in 9a89aa829fca8bf29982ea04f6562b4abd1bd34e 0fb4da41a97b8a457e907e0101f81b5b0265f262; do
    mkdir "$work/$ref"
    git archive "$ref" server | tar -x -C "$work/$ref"
    cp docs/development/replay-236/legacy_room.py "$work/$ref/server/app/tests/"
    (
      cd "$work/$ref/server"
      python3.12 -m venv .venv
      .venv/bin/python -m pip install --require-hashes -r requirements.lock
      env -i HOME="$work" PATH="$PATH" ENVIRONMENT=test DATABASE_URL=sqlite:///:memory: \
        .venv/bin/python -m pytest -q --tb=short app/tests/legacy_room.py \
        app/tests/test_room_transfer_candidate.py app/tests/test_room_transfer_readback.py \
        app/tests/test_migration_consistency.py::test_room_upgrade_preserves_history_and_members_but_requires_new_sharing_consent
    )
  done
)
```

每版 11 项通过，含[工单独立复核](https://github.com/2667598938/yanshi/issues/199#issuecomment-7654808986)涉及的 7 项、1 项旧房迁移和本轮 3 项快照。**快照通过包含预期的 403。** 要检验无需重新加入就能双方回读，在 #236 临时副本的 server 目录执行下列对照。只在测试副本去掉 403 断言和再次邀请步骤，保留最后的双方读取断言。结果为 2 过 1 败，`never` 收到 403，退出码 1。

```bash
sed '/^    if confirm == "never":/,/^        invite(a, new_owner)/d' app/tests/legacy_room.py > app/tests/direct_room.py
env -i HOME="$PWD" PATH="$PATH" ENVIRONMENT=test DATABASE_URL=sqlite:///:memory: \
  .venv/bin/python -m pytest -q --tb=short app/tests/direct_room.py
```

[两版独立复验](https://github.com/2667598938/yanshi/issues/199#issuecomment-7668522047)发现，双方确认整房共享后、接受转让前，就已互见入房前的任务与错题各一条。按[历史范围独立同意](../../specification-baseline/spec/46-r0-11-ux-governance.md#L42)应为零条。开启隐私后对方重读返回 404。退出一间房时，另一已确认共同房间仍能读取记录。退出最后一间后互不可见，本人记录保留。复测时分别记录房间、全部好友入口和本人详情，避免把历史范围问题归因于转让。

## 接手时分开验收

- [主线](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)没有该转让服务。在独立导出的 server 中运行 `python -m pytest -q app/tests/test_rooms.py app/tests/test_room_seats.py app/tests/test_room_sharing.py app/tests/test_room_type_update.py app/tests/test_migration_consistency.py::test_room_upgrade_preserves_history_and_members_but_requires_new_sharing_consent`，32 项通过，覆盖既有准入、共享、席位、类型与升级。
- 落实[双方确认](../../specification-baseline/spec/46-r0-11-ux-governance.md#L95)时，单独处理未同意共享的原房主。若要求转让后立即共同读回，建议发起前说明共享范围并取得明确同意。拒绝共享时要明确能否继续、是否需要重新邀请。转让意愿不可替代共享同意。
- 待接口和页面接入后，用两个隔离会话验证发起、指定人接受、拒绝、取消和过期。检查未接受时归属不变，接受后分别刷新，复查成员可见性与学习数据隐私。此次未验证浏览器流程、媒体房、PostgreSQL 并发或上线环境。
