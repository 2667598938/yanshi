<script setup>
// 多设备同步冲突裁决：40902 时由 sync/engine 把冲突记录挂起到 syncState.pendingConflicts，
// 本组件弹层让用户选择「保留本机（覆盖云端）」或「采用云端（丢弃本机改动）」，
// 保证冲突可收敛、不再无限重试。
import { syncState, resolveConflict } from '../sync/engine'
import { askConfirm } from '../composables/useConfirm'

async function choose(entry, choice) {
  if (
    entry.invalidSession &&
    !(await askConfirm('确认放弃这条本机无效修改？云端有效版本会保留，若云端没有则删除本机记录。'))
  )
    return
  resolveConflict(entry.id, choice)
}
</script>

<template>
  <div v-if="syncState.pendingConflicts.length" class="cf-mask">
    <div
      v-for="c in syncState.pendingConflicts"
      :key="c.id"
      class="cf-card"
      role="dialog"
      aria-modal="true"
    >
      <div class="cf-title">
        {{ c.invalidSession ? '计时校验未通过' : '同步冲突' }} · {{ c.label }}
      </div>
      <p class="cf-desc">
        <template v-if="c.invalidSession"
          >{{ c.message }}。本机记录已挂起且不计入统计，其他记录仍可同步。</template
        ><template v-else
          >这条{{
            c.label
          }}在另一台设备上被改动过，与本机待同步内容不一致。请选择保留哪一份。</template
        >
      </p>
      <div class="cf-hint">
        <span class="ub-tag ub-tag--blue" :class="{ del: !c.localRecord }">
          本机：{{ c.localRecord ? '已修改' : '已删除' }}
        </span>
        <span class="ub-tag ub-tag--blue" :class="{ del: !c.serverRecord }">
          云端：{{ c.serverRecord ? '已修改' : '已删除' }}
        </span>
      </div>
      <p
        v-if="
          c.type === 'task' &&
          c.localRecord &&
          c.serverRecord &&
          (c.localRecord.scheduledDay || '') !== (c.serverRecord.scheduledDay || '')
        "
        class="cf-desc"
      >
        排期 · 本机 {{ c.localRecord.scheduledDay || '待排' }} · 云端
        {{ c.serverRecord.scheduledDay || '待排' }}
      </p>
      <p
        v-if="
          c.type === 'preferences' &&
          (c.localRecord?.value?.planningBudgetMin || 0) !==
            (c.serverRecord?.value?.planningBudgetMin || 0)
        "
        class="cf-desc"
      >
        每日时间预算 · 本机
        {{
          c.localRecord?.value?.planningBudgetMin
            ? `${c.localRecord.value.planningBudgetMin} 分钟`
            : '未设置'
        }}
        · 云端
        {{
          c.serverRecord?.value?.planningBudgetMin
            ? `${c.serverRecord.value.planningBudgetMin} 分钟`
            : '未设置'
        }}
      </p>
      <div class="cf-actions">
        <button class="cf-btn cloud" @click="choose(c, 'cloud')">
          {{ c.invalidSession ? '确认后放弃本机无效修改' : '用云端' }}
          <small>{{
            c.invalidSession ? '云端有效版本保留；云端无此项则删除本机记录' : '丢弃本机改动'
          }}</small>
        </button>
        <button v-if="!c.invalidSession" class="cf-btn local" @click="choose(c, 'local')">
          保留本机
          <small>覆盖云端</small>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cf-mask {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(16, 24, 40, 0.45);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 20px;
  overflow-y: auto;
}
.cf-card {
  width: 100%;
  max-width: 420px;
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  box-shadow: var(--ub-shadow-raised);
  padding: 22px 20px 18px;
  animation: cf-in 220ms var(--ub-ease-control) both;
}
@keyframes cf-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.cf-title {
  font-size: var(--ub-text-md);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
  margin-bottom: 8px;
}
.cf-desc {
  margin: 0 0 14px;
  font-size: var(--ub-text-sm);
  color: var(--ub-sub);
  line-height: var(--ub-leading-normal);
}
.cf-hint {
  display: flex;
  gap: 8px;
  margin-bottom: 18px;
  flex-wrap: wrap;
}
.cf-hint .ub-tag.del {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.cf-actions {
  display: flex;
  gap: 10px;
}
.cf-btn {
  flex: 1;
  min-height: var(--ub-btn-h);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 10px 8px;
  border-radius: var(--ub-radius-md);
  border: 1px solid transparent;
  font: inherit;
  font-size: var(--ub-text-body);
  font-weight: var(--ub-weight-semibold);
  cursor: pointer;
  line-height: 1.3;
  transition:
    transform var(--ub-duration-press) var(--ub-ease-press),
    background-color 160ms ease,
    border-color 160ms ease;
}
.cf-btn:active {
  transform: scale(0.98);
}
.cf-btn:focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
.cf-btn small {
  font-size: var(--ub-text-caption);
  font-weight: var(--ub-weight-regular);
  opacity: 0.82;
}
.cf-btn.cloud {
  background: var(--ub-surface);
  border-color: var(--ub-border);
  color: var(--ub-ink);
}
.cf-btn.cloud:hover {
  background: var(--ub-blue-soft);
  border-color: var(--ub-border-strong);
  color: var(--ub-link);
}
.cf-btn.local {
  background: var(--ub-blue);
  color: #fff;
  box-shadow: var(--ub-shadow-primary);
}
@media (prefers-color-scheme: dark) {
  .cf-btn.local {
    background: var(--ub-blue-deep);
  }
}
@media (prefers-reduced-motion: reduce) {
  .cf-card {
    animation: none;
  }
  .cf-btn {
    transition: none;
  }
}
</style>
