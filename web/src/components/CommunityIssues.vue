<script setup>
import { computed, ref, watch } from 'vue'
import { localAccountScope } from '../db'
import { communityState, isDeletedEdit, resolveCommunityIssue } from '../sync/community'
import { scheduleSync } from '../sync/engine'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
const auth = useAuthStore()
const { toast } = useToast()
const drafts = ref({})
const busy = ref(new Set())
const issues = computed(() =>
  Number(auth.user?.id) === communityState.accountId ? communityState.issues : [],
)
watch(issues, (items) => {
  const versions = new Set(items.map((item) => item.version))
  for (const key of Object.keys(drafts.value)) if (!versions.has(key)) delete drafts.value[key]
})
async function choose(item, choice) {
  if (busy.value.has(item.version)) return
  const scope = localAccountScope()
  busy.value.add(item.version)
  try {
    if (
      choice === 'cloud' &&
      (!item.cloud || isDeletedEdit(item)) &&
      !(await askConfirm('确认移除这条待同步修改？请先复制需要保留的文字。'))
    )
      return
    scope.assertCurrent()
    const resolved = await resolveCommunityIssue(
      item.id,
      choice,
      drafts.value[item.version] ?? item.record.content,
      item.version,
    )
    if (!resolved) return toast('这条修改已更新，请查看最新状态')
    scheduleSync(0)
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value.delete(item.version)
  }
}
</script>
<template>
  <aside v-if="issues.length" class="community-issues" aria-label="待处理的社区同步">
    <details v-for="item in issues" :key="item.version" open>
      <summary>{{ item.type === 'favorite' ? '收藏' : '帖子' }}同步需要处理</summary>
      <p>{{ item.error }}</p>
      <p v-if="item.type === 'postDelete'">
        本机准备删除；云端内容：{{ item.cloud?.content || item.record.content }}
      </p>
      <template v-else-if="item.type !== 'favorite'">
        <label>本机内容，可修改后重试</label>
        <textarea
          :value="drafts[item.version] ?? item.record.content"
          :disabled="busy.has(item.version)"
          maxlength="2000"
          @input="drafts[item.version] = $event.target.value"
        ></textarea>
        <p v-if="isDeletedEdit(item)">原帖已删除。保存为新帖会重新发布上面的文字。</p>
        <p v-else-if="item.cloud">云端内容为「{{ item.cloud.content }}」</p>
      </template>
      <p v-else>
        本机：{{ item.record.favorited ? '收藏' : '取消收藏' }}；云端：{{
          item.cloud?.favorited ? '收藏' : '取消收藏'
        }}
      </p>
      <button
        class="btn btn-outline btn-sm"
        :disabled="busy.has(item.version)"
        @click="choose(item, 'cloud')"
      >
        {{ item.cloud && !isDeletedEdit(item) ? '采用云端' : '移除待同步修改' }}
      </button>
      <button
        v-if="item.type !== 'favorite' || item.errorStatus !== 404"
        class="btn btn-primary btn-sm"
        :disabled="busy.has(item.version)"
        @click="choose(item, 'local')"
      >
        {{ isDeletedEdit(item) ? '保存为新帖' : '保留本机并重试' }}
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
  box-shadow: var(--shadow);
  border-radius: 12px;
  background: #fff8e9;
  padding: 12px;
}
p,
label {
  font-size: 14px;
  margin: 8px 0;
  white-space: pre-wrap;
}
textarea {
  width: 100%;
  min-height: 80px;
  margin: 6px 0;
}
button {
  margin: 4px 4px 0 0;
}
</style>
