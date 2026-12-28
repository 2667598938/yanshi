<script setup>
import { Crown, Sparkles } from 'lucide-vue-next'
defineProps({ p: { type: Object, required: true } })
function benefit(p) {
  return p.kind === 'token'
    ? `${p.token_units} 点 AI 额度 · 有效期 ${p.token_valid_days} 天`
    : `有效期 ${p.days} 天 · 到期不自动续费`
}
</script>
<template>
  <div class="benefit-row">
    <span class="benefit-ic"
      ><Sparkles v-if="p.kind === 'token'" :size="18" /><Crown v-else :size="18"
    /></span>
    <div class="benefit-main">
      <div class="benefit-title">
        {{ p.title }} · ¥{{ p.price_cny }}
        <em v-if="p.badge || p.featured" class="plan-badge">{{ p.badge || '推荐' }}</em>
      </div>
      <div class="benefit-sub">
        {{ benefit(p) }}
        <template v-if="p.original_price_cny"> · 原价 ¥{{ p.original_price_cny }}</template>
        <template v-if="p.purchase_limit_per_user">
          · 每人限购 {{ p.purchase_limit_per_user }} 次</template
        >
        <template v-if="p.audience === 'new_user'"> · 仅限新用户</template>
        <template v-if="p.audience === 'existing_user'"> · 仅限老用户</template>
      </div>
      <div
        v-if="p.description && p.description !== '有效期 ' + p.days + ' 天，到期不自动续费。'"
        class="benefit-sub"
      >
        {{ p.description }}
      </div>
      <div v-if="p.perks?.length" class="plan-perks">
        <span v-for="(perk, index) in p.perks" :key="index">{{ perk }}</span>
      </div>
    </div>

    <slot />
  </div>
</template>
<style scoped>
.benefit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
}
.benefit-ic {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 38px;
  height: 38px;
  color: var(--accent-deep);
  border-radius: 11px;
  background: #fff3df;
}
.benefit-main {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.benefit-title {
  font-size: 14px;
  font-weight: 700;
  line-height: 1.6;
}
.benefit-sub {
  font-size: 12px;
  margin-top: 2px;
  color: var(--sub);
  line-height: 1.7;
  white-space: pre-line;
}
.plan-badge {
  font-style: normal;
  font-size: 11px;
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 999px;
  color: var(--accent, #7c3aed);
  background: color-mix(in srgb, var(--accent, #7c3aed) 12%, transparent);
}
.plan-perks {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 5px;
}
.plan-perks span {
  font-size: 11px;
  color: var(--muted, #6b7280);
  border: 1px solid var(--line, #e5e7eb);
  border-radius: 999px;
  padding: 1px 6px;
}
@media (max-width: 380px) {
  .benefit-ic {
    display: none;
  }
}
</style>
