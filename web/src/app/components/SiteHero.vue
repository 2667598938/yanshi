<script setup>
import { computed } from 'vue'
import { ArrowRight, Sparkles } from 'lucide-vue-next'
import { useAppearanceStore } from '../../features/operations/stores/appearance'

const appearance = useAppearanceStore()
const config = computed(() => appearance.config)
const hasCta = computed(() => config.value.hero_cta_label && config.value.hero_cta_path)
</script>

<template>
  <section class="site-hero" aria-label="站点主题介绍">
    <div class="site-hero-copy">
      <span class="site-hero-kicker"><Sparkles :size="14" /> {{ config.nav_subtitle }}</span>
      <h2>{{ config.hero_title || config.tagline }}</h2>
      <p v-if="config.hero_subtitle">{{ config.hero_subtitle }}</p>
      <router-link v-if="hasCta" class="site-hero-cta" :to="config.hero_cta_path">
        {{ config.hero_cta_label }} <ArrowRight :size="16" />
      </router-link>
    </div>
    <div v-if="config.hero_image_url" class="site-hero-art">
      <img :src="config.hero_image_url" alt="" loading="lazy" />
    </div>
    <div v-else class="site-hero-orbit" aria-hidden="true">
      <span></span><span></span><span></span>
    </div>
  </section>
</template>

<style scoped>
.site-hero {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 28px;
  overflow: hidden;
  margin: 0 0 18px;
  padding: clamp(24px, 4vw, 42px);
  border: 1px solid color-mix(in srgb, var(--brand-primary, #4f46e5) 14%, transparent);
  border-radius: calc(var(--radius, 20px) + 6px);
  background:
    radial-gradient(circle at 100% 0%, var(--brand-wash, #e0e7ff), transparent 46%),
    linear-gradient(135deg, #fff 0%, var(--brand-background, #f2f5ff) 100%);
  box-shadow: 0 24px 60px -40px color-mix(in srgb, var(--brand-primary, #4f46e5) 55%, transparent);
}
.site-hero::after {
  content: '';
  position: absolute;
  inset: auto 8% -45% auto;
  width: 240px;
  height: 240px;
  border-radius: 50%;
  background: var(--brand-primary, #4f46e5);
  filter: blur(70px);
  opacity: 0.18;
  pointer-events: none;
}
.site-hero-copy {
  position: relative;
  z-index: 1;
  max-width: 640px;
}
.site-hero-kicker {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--brand-primary, #4f46e5);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.site-hero h2 {
  margin: 12px 0 8px;
  color: var(--ink, #111827);
  font-family: var(--display-font, inherit);
  font-size: clamp(24px, 3.6vw, 42px);
  line-height: 1.18;
  letter-spacing: -0.02em;
}
.site-hero p {
  max-width: 560px;
  margin: 0;
  color: var(--sub, #4b5563);
  font-size: 15px;
  line-height: 1.75;
}
.site-hero-cta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-top: 20px;
  padding: 11px 18px;
  border-radius: 999px;
  background: var(--primary-grad, linear-gradient(135deg, #4f46e5, #8b5cf6));
  color: #fff;
  font-size: 14px;
  font-weight: 700;
  text-decoration: none;
  box-shadow: 0 12px 30px -16px var(--brand-primary, #4f46e5);
}
.site-hero-cta:hover {
  transform: translateY(-1px);
}
.site-hero-orbit {
  position: relative;
  width: 190px;
  height: 190px;
  flex: none;
  border: 1px dashed color-mix(in srgb, var(--brand-primary, #4f46e5) 32%, transparent);
  border-radius: 50%;
}
.site-hero-orbit span {
  position: absolute;
  border-radius: 50%;
  background: var(--brand-primary, #4f46e5);
  box-shadow: 0 0 0 10px color-mix(in srgb, var(--brand-primary, #4f46e5) 8%, transparent);
}
.site-hero-orbit span:nth-child(1) {
  inset: 26px auto auto 28px;
  width: 18px;
  height: 18px;
}
.site-hero-orbit span:nth-child(2) {
  inset: auto 34px 26px auto;
  width: 34px;
  height: 34px;
  background: var(--brand-accent, #8b5cf6);
}
.site-hero-orbit span:nth-child(3) {
  inset: 56% auto auto 62%;
  width: 8px;
  height: 8px;
  background: var(--brand-accent, #8b5cf6);
}
.site-hero-art {
  position: relative;
  z-index: 1;
  width: min(34%, 300px);
  flex: none;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  border-radius: 22px;
  box-shadow: 0 24px 42px -26px rgba(30, 27, 75, 0.45);
}
.site-hero-art img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
@media (max-width: 720px) {
  .site-hero {
    align-items: flex-start;
    padding: 24px 20px;
  }
  .site-hero-orbit,
  .site-hero-art {
    display: none;
  }
  .site-hero h2 {
    font-size: 26px;
  }
}
</style>
