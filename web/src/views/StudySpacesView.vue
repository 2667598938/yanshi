<script setup>
import { ref } from 'vue'
import { ArrowLeft, ArrowUpRight } from 'lucide-vue-next'
import { useVisualMotion } from '../composables/useVisualMotion'

const knowledge = ref(null)
const compass = ref(null)
const knowledgeMoves = useVisualMotion(knowledge, () => true)
const compassMoves = useVisualMotion(compass, () => true)
const stars = [
  [77, 150],
  [101, 83],
  [159, 108],
  [205, 53],
  [238, 99],
  [311, 80],
  [288, 155],
  [242, 183],
  [167, 181],
  [116, 217],
]
</script>

<template>
  <div class="page space-picker">
    <header class="space-header">
      <router-link to="/" class="space-back"><ArrowLeft :size="18" />返回首页</router-link>
      <h1>学习空间</h1>
    </header>
    <div class="space-grid">
      <router-link to="/" class="space-panel study-panel">
        <svg
          ref="knowledge"
          viewBox="0 0 380 250"
          class="space-art knowledge-art"
          :class="{ 'allow-motion': knowledgeMoves }"
          fill="none"
          aria-hidden="true"
        >
          <defs>
            <radialGradient id="core-glow">
              <stop stop-color="#bed2ff" stop-opacity=".9" />
              <stop offset="1" stop-color="#536bd4" stop-opacity="0" />
            </radialGradient>
            <linearGradient id="star-link">
              <stop stop-color="#78a9fb" stop-opacity=".25" />
              <stop offset=".65" stop-color="#b3bdff" />
              <stop offset="1" stop-color="#a193fa" stop-opacity=".4" />
            </linearGradient>
          </defs>
          <circle cx="194" cy="121" r="94" fill="url(#core-glow)" opacity=".23" />
          <g class="orbits" stroke="#8aa4f4" stroke-opacity=".33">
            <ellipse cx="190" cy="124" rx="144" ry="52" transform="rotate(-17 190 124)" />
            <ellipse cx="190" cy="124" rx="111" ry="76" transform="rotate(36 190 124)" />
            <ellipse cx="190" cy="124" rx="140" ry="47" transform="rotate(66 190 124)" />
            <circle cx="194" cy="121" r="57" stroke-dasharray="2 6" />
          </g>
          <path
            class="star-path"
            d="M77 150L101 83 159 108 205 53 238 99 311 80 288 155 242 183 167 181 116 217 77 150M159 108L167 181 238 99 242 183M159 108L242 183M238 99L288 155"
            stroke="url(#star-link)"
            pathLength="100"
          />
          <g
            v-for="([x, y], index) in stars"
            :key="x"
            class="star-node"
            :style="{ '--star-delay': `${index * -411}ms` }"
          >
            <circle :cx="x" :cy="y" r="9" fill="#9cb8ff" opacity=".14" />
            <circle :cx="x" :cy="y" :r="index % 3 ? 2.4 : 4" fill="#e5eaff" />
          </g>
          <circle cx="194" cy="121" r="13" fill="url(#core-glow)" />
          <circle cx="194" cy="121" r="3" fill="#eef4ff" />
        </svg>
        <div class="space-content">
          <div>
            <h2>考研</h2>
            <p>备考计划、专注计时与复习。</p>
          </div>
          <span class="space-enter" aria-hidden="true"><ArrowUpRight :size="22" /></span>
        </div>
      </router-link>
      <section class="space-panel civil-panel" aria-labelledby="civil-space">
        <svg
          ref="compass"
          viewBox="0 0 380 250"
          class="space-art compass-art"
          :class="{ 'allow-motion': compassMoves }"
          fill="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="compass-metal" x1="0" x2="1" y1="0" y2="1">
              <stop stop-color="#c3f2f0" />
              <stop offset="1" stop-color="#488e97" />
            </linearGradient>
          </defs>
          <path
            d="M32 125H348M191 12V237M70 63H313M70 187H313"
            stroke="#85babc"
            stroke-opacity=".24"
            stroke-dasharray="2 8"
          />
          <circle cx="191" cy="125" r="97" stroke="#82bbc2" stroke-opacity=".44" />
          <circle cx="191" cy="125" r="80" stroke="#91cbd0" stroke-opacity=".5" />
          <circle
            cx="191"
            cy="125"
            r="54"
            stroke="#e3faf9"
            stroke-opacity=".25"
            stroke-dasharray="2 5"
          />
          <path
            v-for="tick in 24"
            :key="tick"
            :d="tick % 6 ? 'M191 38V45' : 'M191 35V48'"
            :transform="`rotate(${tick * 15} 191 125)`"
            stroke="#9dd4d3"
            :stroke-width="tick % 6 ? 1 : 2.2"
          />
          <path
            class="civil-trail"
            d="M38 176L96 175 121 143 147 143 171 115 213 106 240 82 280 85 330 59"
            stroke="#81d4d0"
            stroke-width="1.4"
            stroke-dasharray="4 6"
          />
          <circle cx="38" cy="176" r="3" fill="#87d1cf" />
          <circle cx="330" cy="59" r="5" stroke="#a1e9e2" />
          <g class="compass-needle">
            <path d="M191 61L207 132 191 128 176 132Z" fill="url(#compass-metal)" />
            <path d="M191 187L207 121 191 125 176 121Z" fill="#5a939f" />
            <circle cx="191" cy="125" r="5" fill="#defffb" />
          </g>
        </svg>
        <div class="space-content">
          <div>
            <h2 id="civil-space">考公</h2>
            <p>暂未开放</p>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.space-picker {
  width: min(100%, 1120px);
  margin-inline: auto;
  padding: clamp(20px, 4vw, 52px);
}
.space-header h1 {
  margin: 8px 0 24px;
  font-size: clamp(28px, 4vw, 44px);
  line-height: 1.2;
}
.space-back {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 44px;
  color: var(--primary);
  text-decoration: none;
  font-weight: 650;
}
.space-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.space-panel {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-width: 0;
  border: 1px solid #7292c94c;
  border-radius: 23px;
  color: #eef5ff;
  text-decoration: none;
  overflow: hidden;
}
.study-panel {
  background: radial-gradient(ellipse at 43% 29%, #28396d, transparent 71%), #151e38;
}
.civil-panel {
  background: radial-gradient(ellipse at 55% 34%, #1f4858, transparent 74%), #112934;
}
.space-art {
  display: block;
  width: 100%;
  height: auto;
}
.space-panel > .space-content {
  min-height: 98px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 18px 22px;
  border-top: 1px solid #e4efff29;
}
.space-content h2 {
  margin: 0;
  font-size: 25px;
}
.space-content p {
  margin: 4px 0 0;
  color: #c2d2eb;
  font-size: 14px;
}
.space-enter {
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  flex-shrink: 0;
  border: 1px solid #e5eeff47;
  border-radius: 13px;
  background: #e7edff17;
}
.study-panel:focus-visible,
.space-back:focus-visible {
  outline: 2px solid #6585ff;
  outline-offset: 4px;
}
.star-node {
  transform-box: fill-box;
  transform-origin: center;
}
.orbits {
  transform-origin: 190px 124px;
}
.compass-needle {
  transform-origin: 191px 125px;
  transform: rotate(36deg);
}
@media (prefers-reduced-motion: no-preference) {
  .allow-motion .orbits {
    animation: turn-orbits 38s linear infinite;
  }
  .allow-motion .star-node {
    animation: star-focus 4.7s var(--star-delay) ease-in-out infinite;
  }
  .allow-motion .compass-needle {
    animation: compass-seek 10s ease-in-out infinite;
  }
  .study-panel .star-path {
    transition: stroke-width 200ms ease;
  }
  .study-panel:is(:focus-visible, :hover) .star-path {
    stroke-width: 2;
  }
  .study-panel .space-enter svg {
    transition: transform 180ms var(--ease-out);
  }
  .study-panel:is(:focus-visible, :hover) .space-enter svg {
    transform: translate(2px, -2px);
  }
}
@keyframes turn-orbits {
  to {
    transform: rotate(360deg);
  }
}
@keyframes star-focus {
  50% {
    opacity: 0.53;
    transform: scale(0.77);
  }
}
@keyframes compass-seek {
  0%,
  100% {
    transform: rotate(36deg);
  }
  21% {
    transform: rotate(63deg);
  }
  42% {
    transform: rotate(29deg);
  }
  59%,
  85% {
    transform: rotate(46deg);
  }
}
@media (max-width: 690px) {
  .space-grid {
    grid-template-columns: 1fr;
  }
  .space-panel > .space-content {
    min-height: 80px;
    padding: 12px 17px;
  }
}
</style>
