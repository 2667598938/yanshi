<script setup>
import { computed, ref } from 'vue'
import { communityState, resolveCommunityIssue } from '../sync/community'
import { scheduleSync } from '../sync/engine'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
const auth = useAuthStore()
const { toast } = useToast()
const drafts = ref({})
const issues = computed(() =>
  Number(auth.user?.id) === communityState.accountId ? communityState.issues : [],
)
async function choose(item, choice) {
  if (
    choice === 'cloud' &&
    !item.cloud &&
    !(await askConfirm('确认移除这条待同步修改？请先复制需要保留的文字。'))
  )
    return
  try {
    await resolveCommunityIssue(item.id, choice, drafts.value[item.id] ?? item.record.content)
    scheduleSync(0)
  } catch (e) {
    toast(e.message)
  }
}
</script>
<template>
  <aside v-if="issues.length" class="community-issues" aria-label="待处理的社区同步">
    <details v-for="item in issues" :key="item.id" open>
      <summary>{{ item.type === 'favorite' ? '收藏' : '帖子' }}同步需要处理</summary>
      <p>{{ item.error }}</p>
      <p v-if="item.type === 'postDelete'">
        本机准备删除；云端内容：{{ item.cloud?.content || item.record.content }}
      </p>
      <template v-else-if="item.type !== 'favorite'">
        <label>本机内容，可修改后重试</label>
        <textarea
          :value="drafts[item.id] ?? item.record.content"
          maxlength="2000"
          @input="drafts[item.id] = $event.target.value"
        ></textarea>
        <p v-if="item.cloud">云端：{{ item.cloud.content }}</p>
      </template>
      <p v-else>
        本机：{{ item.record.favorited ? '收藏' : '取消收藏' }}；云端：{{
          item.cloud?.favorited ? '收藏' : '取消收藏'
        }}
      </p>
      <button class="ub-btn ub-btn--secondary ub-btn--sm" @click="choose(item, 'cloud')">
        {{ item.cloud ? '采用云端' : '移除待同步修改' }}
      </button>
      <button
        v-if="item.type !== 'favorite' || item.errorStatus !== 404"
        class="ub-btn ub-btn--primary ub-btn--sm"
        @click="choose(item, 'local')"
      >
        {{ item.type === 'postEdit' && item.errorStatus === 404 ? '保存为新帖' : '保留本机并重试' }}
      </button>
    </details>
  </aside>
</template>
<style scoped>
.community-issues {
  position: fixed;
  z-index: 110;
  right: 12px;
  bottom: 76px;
  width: min(360px, calc(100vw - 24px));
  max-height: 65vh;
  overflow: auto;
  background: var(--ub-warning-soft);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
  border-radius: var(--ub-radius-lg);
  padding: 14px;
}
p,
label {
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-normal);
  margin: 8px 0;
  white-space: pre-wrap;
}
textarea {
  width: 100%;
  min-height: 80px;
  margin: 6px 0;
  box-sizing: border-box;
  padding: 10px 12px;
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-md);
  background: var(--ub-field);
  color: var(--ub-ink);
  font: inherit;
  font-size: var(--ub-text-md);
}
textarea:focus {
  border-color: var(--ub-focus);
  box-shadow: var(--ub-focus-ring);
  outline: none;
}
button {
  margin: 4px 4px 0 0;
}
</style>
