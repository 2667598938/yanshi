<script setup>
import { useAppearanceStore } from '../../features/operations/stores/appearance'

const appearance = useAppearanceStore()
// ICP 备案号与工信部查询地址
const MIIT_URL = 'https://beian.miit.gov.cn/'
const ICP_NUMBER = '豫ICP备2026056816号'

// 公安联网备案：审核通过后把号码填入 MPS_NUMBER（留空则不显示）
const MPS_URL = 'https://beian.mps.gov.cn/'
const MPS_NUMBER = '豫公网安备41162702000343号'
const policeIcon = `${import.meta.env.BASE_URL}police-beian.png`
</script>

<template>
  <footer class="site-footer">
    <p class="footer-brand">
      <strong>{{ appearance.config.brand_name }}</strong>
      <span>{{ appearance.config.footer_text }}</span>
    </p>
    <a class="footer-link" :href="MIIT_URL" target="_blank" rel="noopener noreferrer">
      {{ ICP_NUMBER }}
    </a>
    <a
      v-if="MPS_NUMBER"
      class="footer-link police-link"
      :href="MPS_URL"
      target="_blank"
      rel="noopener noreferrer"
    >
      <img class="police-icon" :src="policeIcon" alt="" />
      {{ MPS_NUMBER }}
    </a>
  </footer>
</template>

<style scoped>
.site-footer {
  padding: 24px 16px 8px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}
.footer-brand {
  margin: 0 0 2px;
  display: flex;
  align-items: baseline;
  gap: 8px;
  color: var(--sub);
  font-size: 12px;
}
.footer-brand strong {
  color: var(--primary);
  font-size: 13px;
}
.footer-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--faint);
  text-decoration: none;
}
.police-icon {
  width: auto;
  height: 14px;
  display: block;
  border-radius: 2px;
}
.footer-link:active {
  opacity: 0.7;
}
</style>
