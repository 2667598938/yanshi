<script setup>
import { ref } from 'vue'
import { useVisualMotion } from '../composables/useVisualMotion'
const study = ref(null),
  civil = ref(null),
  dialog = ref(null)
const studyMoves = useVisualMotion(study, () => true),
  civilMoves = useVisualMotion(civil, () => true)
</script>
<template>
  <section class="space-redesign" aria-label="学习空间选择">
    <header class="space-top"><router-link class="space-back" to="/">返回首页</router-link></header>
    <h1 class="space-title">选择你的学习空间</h1>
    <section class="space-cards">
      <article ref="study" class="space-option" :class="{ 'motion-on': studyMoves }">
        <div class="space-kicker"><span>GRADUATE</span><span>01</span></div>
        <svg viewBox="0 0 340 240" class="space-art stars" fill="none" aria-hidden="true">
          <defs>
            <radialGradient id="s-core">
              <stop stop-color="#c8eaff" />
              <stop offset=".58" stop-color="#599beb" />
              <stop offset="1" stop-color="#2860b6" />
            </radialGradient>
            <linearGradient id="s-ring">
              <stop stop-color="#dcecff" />
              <stop offset=".6" stop-color="#5795d9" />
              <stop offset="1" stop-color="#bfdcff" />
            </linearGradient>
          </defs>
          <ellipse cx="170" cy="211" rx="96" ry="8" fill="#6e9dd6" opacity=".12" />
          <g class="star-float">
            <g class="orbit" stroke="url(#s-ring)">
              <ellipse cx="170" cy="115" rx="124" ry="48" transform="rotate(-22 170 115)" />
              <ellipse cx="170" cy="115" rx="112" ry="52" transform="rotate(39 170 115)" />
              <ellipse cx="170" cy="115" rx="100" ry="43" transform="rotate(84 170 115)" />
            </g>
            <path
              d="M58 132L109 59 153 83 223 41 271 111 229 169 128 180 58 132M109 59L128 180 271 111 153 83 229 169"
              stroke="#b3cce9"
              stroke-width="1"
            />
            <path
              class="trace"
              d="M58 132L109 59 153 83 223 41 271 111 229 169 128 180 58 132"
              pathLength="100"
              stroke="#3679ce"
              stroke-width="2"
              stroke-dasharray="16 84"
            />
            <circle cx="170" cy="115" r="26" fill="#e7f2ff" />
            <circle cx="170" cy="115" r="17" fill="url(#s-core)" />
            <g fill="#4385d5" stroke="#fff" stroke-width="2">
              <circle class="pulse" cx="58" cy="132" r="6" />
              <circle class="pulse p2" cx="109" cy="59" r="5" />
              <circle class="pulse p3" cx="153" cy="83" r="4" />
              <circle class="pulse" cx="223" cy="41" r="7" />
              <circle class="pulse p2" cx="271" cy="111" r="6" />
              <circle class="pulse p3" cx="229" cy="169" r="5" />
              <circle class="pulse p2" cx="128" cy="180" r="5" />
            </g>
          </g>
        </svg>
        <div class="space-foot">
          <div>
            <h2>考研</h2>
            <p>学习计划 · 专注 · 复习</p>
          </div>
          <router-link class="space-action" to="/">进入空间　→</router-link>
        </div>
      </article>
      <article ref="civil" class="space-option" :class="{ 'motion-on': civilMoves }">
        <div class="space-kicker"><span>CIVIL SERVICE</span><span>02</span></div>
        <svg viewBox="0 0 340 240" class="space-art compass" fill="none" aria-hidden="true">
          <defs>
            <linearGradient id="c-metal" x1="0" y1="0" x2="1" y2="1">
              <stop stop-color="#f8fcff" />
              <stop offset=".4" stop-color="#dbe9f7" />
              <stop offset="1" stop-color="#92b1d7" />
            </linearGradient>
            <linearGradient id="c-needle" x1="0" y1="0" x2="1" y2="1">
              <stop stop-color="#8ec8ff" />
              <stop offset="1" stop-color="#235bb7" />
            </linearGradient>
          </defs>
          <ellipse cx="170" cy="211" rx="92" ry="8" fill="#6e9dd6" opacity=".12" />
          <g class="compass-float">
            <circle cx="170" cy="120" r="80" fill="#b8cde4" />
            <circle cx="170" cy="114" r="80" fill="url(#c-metal)" stroke="#afc5df" />
            <circle cx="170" cy="114" r="68" fill="#fbfdff" stroke="#cfdeee" />
            <circle
              class="dial-ring"
              cx="170"
              cy="114"
              r="56"
              stroke="#7ca9dc"
              stroke-dasharray="2 8"
              stroke-width="3"
            />
            <path
              d="M170 52V65M170 164V176M108 114H121M219 114H232"
              stroke="#5a7fac"
              stroke-width="2"
            />
            <g class="needle">
              <path d="M170 62L183 121 170 115 157 121Z" fill="url(#c-needle)" />
              <path d="M170 166L157 107 170 114 183 107Z" fill="#bdcde0" />
              <circle cx="170" cy="114" r="5" fill="#356cbd" stroke="white" stroke-width="2" />
            </g>
          </g>
          <path
            class="route-base"
            d="M34 176Q70 167 98 188T155 187Q206 164 240 86T306 38"
            stroke="#9db9da"
            stroke-dasharray="3 6"
          />
          <path
            class="route-trace"
            d="M34 176Q70 167 98 188T155 187Q206 164 240 86T306 38"
            pathLength="100"
            stroke="#3983db"
            stroke-dasharray="18 82"
            stroke-width="2"
          />
          <circle cx="34" cy="176" r="4" fill="#6596d1" />
          <circle
            class="pulse"
            cx="306"
            cy="38"
            r="6"
            fill="#4385d5"
            stroke="white"
            stroke-width="2"
          />
        </svg>
        <div class="space-foot">
          <div>
            <h2>考公</h2>
            <p>行测 · 申论 · 职位准备</p>
          </div>
          <button class="space-action secondary" @click="dialog?.showModal()">暂未开放</button>
        </div>
      </article>
    </section>
    <div class="space-state" role="status"></div>
    <dialog ref="dialog">
      <h2>考公空间</h2>
      <p>当前考公业务尚未开放，暂不创建学习记录或切换数据空间。</p>
      <button class="space-action" @click="dialog?.close()">知道了</button>
    </dialog>
  </section>
</template>
<style scoped>
.space-redesign {
  --ink: #15263d;
  --sub: #64748b;
  --line: #dce5ef;
  --surface: #fff;
  --base: #f8fafc;
  --blue: #2866ce;
  background: var(--base);
  color: var(--ink);
  padding: clamp(22px, 5vw, 64px);
  width: 100%;
  max-width: 1160px;
  margin: auto;
  box-sizing: border-box;
}
.space-redesign * {
  box-sizing: border-box;
}
.space-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 36px;
}
.space-brand {
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 19px;
  font-weight: 650;
  letter-spacing: -0.04em;
}
.space-brand b {
  font-size: 36px;
  color: var(--blue);
  line-height: 1;
}
.space-back {
  font-size: 13px;
  color: var(--sub);
  text-decoration: none;
  padding: 12px 0;
}
.space-title {
  margin: 0 0 10px;
  font-size: clamp(27px, 4vw, 40px);
  letter-spacing: -0.04em;
  font-weight: 650;
}
.space-sub {
  margin: 0 0 30px;
  color: var(--sub);
  font-size: 15px;
}
.space-cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 20px;
}
.space-option {
  display: flex;
  flex-direction: column;
  position: relative;
  min-width: 0;
  overflow: hidden;
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: 24px;
  padding: 20px;
  box-shadow: 0 8px 24px #2a507108;
  transition:
    transform 0.25s,
    border-color 0.25s,
    box-shadow 0.25s;
  animation: space-in 0.65s cubic-bezier(0.16, 1, 0.3, 1) both;
}
.space-option:nth-child(2) {
  animation-delay: 0.12s;
}
.space-option:focus-within,
.space-option:hover {
  border-color: #8fb4e8;
  box-shadow: 0 12px 32px #285ca414;
  transform: translateY(-3px);
}
.space-kicker {
  font-size: 11px;
  letter-spacing: 0.14em;
  color: var(--sub);
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.space-art {
  width: 100%;
  display: block;
  max-height: 255px;
  margin: 10px auto;
  overflow: visible;
}
.space-foot {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
}
.space-foot h2 {
  font-size: 25px;
  margin: 0 0 6px;
}
.space-foot p {
  font-size: 13px;
  color: var(--sub);
  margin: 0;
  line-height: 1.6;
}
.space-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 46px;
  flex-shrink: 0;
  padding: 0 15px;
  border-radius: 12px;
  border: 0;
  background: var(--blue);
  color: white;
  text-decoration: none;
  font-size: 13px;
  font-weight: 600;
  transition: transform 0.18s;
}
.space-action:active {
  transform: scale(0.96);
}
.space-action.secondary {
  color: var(--sub);
  background: var(--base);
  border: 1px solid var(--line);
}
.space-action:focus-visible,
.space-back:focus-visible {
  outline: 3px solid #82b5ff;
  outline-offset: 3px;
}
.space-state {
  margin-top: 18px;
  min-height: 24px;
  font-size: 13px;
  color: var(--sub);
}
.orbit {
  transform-origin: 170px 115px;
  animation: orbit 18s linear infinite;
}
.trace,
.route-trace {
  animation: trace 3s linear infinite;
}
.pulse {
  transform-box: fill-box;
  transform-origin: center;
  animation: pulse 2.4s ease-in-out infinite;
}
.p2 {
  animation-delay: -0.8s;
}
.p3 {
  animation-delay: -1.6s;
}
.star-float,
.compass-float {
  animation: float 5s ease-in-out infinite;
}
.compass-float {
  animation-delay: -1.4s;
}
.needle {
  transform-origin: 170px 114px;
  animation: seek 5s cubic-bezier(0.25, 0.75, 0.25, 1) infinite;
}
.dial-ring {
  transform-origin: 170px 114px;
  animation: orbit 22s linear infinite;
}
.space-option:not(.motion-on)
  :is(.orbit, .trace, .route-trace, .pulse, .star-float, .compass-float, .needle, .dial-ring) {
  animation-play-state: paused;
}
.space-redesign dialog {
  background: var(--surface);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: 20px;
  padding: 24px;
  max-width: min(380px, 90%);
}
.space-redesign dialog::backdrop {
  background: #132e5044;
  backdrop-filter: blur(5px);
}
.space-redesign dialog[open] {
  animation: space-in 0.25s ease-out;
}
.space-redesign dialog p {
  color: var(--sub);
  line-height: 1.7;
}
.space-redesign dialog h2 {
  margin: 0;
  font-size: 21px;
}
@keyframes orbit {
  to {
    transform: rotate(360deg);
  }
}
@keyframes trace {
  to {
    stroke-dashoffset: -100;
  }
}
@keyframes pulse {
  50% {
    transform: scale(1.35);
    opacity: 0.65;
  }
}
@keyframes float {
  50% {
    transform: translateY(-8px);
  }
}
@keyframes seek {
  0%,
  100% {
    transform: rotate(-30deg);
  }
  35% {
    transform: rotate(62deg);
  }
  60%,
  85% {
    transform: rotate(28deg);
  }
}
@keyframes space-in {
  from {
    opacity: 0;
    transform: translateY(14px) scale(0.98);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@media (max-width: 680px) {
  .space-cards {
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .space-redesign {
    padding: 20px 16px;
  }
  .space-art {
    max-height: 190px;
  }
  .space-top {
    margin-bottom: 24px;
  }
  .space-option {
    padding: 16px;
  }
  .space-foot h2 {
    font-size: 23px;
  }
}
@media (prefers-color-scheme: dark) {
  .space-redesign {
    --ink: #ecf3ff;
    --sub: #a8b9ce;
    --line: #36475e;
    --surface: #19263a;
    --base: #101b2a;
    --blue: #3478d9;
  }
}
@media (prefers-reduced-motion: reduce) {
  .space-redesign * {
    animation: none !important;
    transition: none !important;
  }
}

.campus .space-redesign {
  background: transparent;
  color: var(--ink);
  --ink: #16342c;
  --sub: #546961;
  --line: #dbe5dd;
  padding: clamp(21px, 3vw, 40px) var(--gutter);
  min-height: auto;
  max-width: 1240px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 20px;
  align-items: center;
}
.space-redesign .space-top {
  grid-column: 2;
  grid-row: 1;
  margin: 0;
  padding: 0;
}
.space-redesign .space-title {
  grid-row: 1;
  grid-column: 1;
  text-align: left;
  font-size: clamp(21px, 2.8vw, 34px);
  margin: 0;
}
.space-redesign .space-cards {
  grid-column: 1/-1;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
  margin: 0;
  width: 100%;
}
.space-redesign .space-option {
  background: var(--mint);
  border: 0;
  box-shadow: none;
  padding: clamp(17px, 3vw, 34px);
  min-width: 0;
  min-height: auto;
}
.space-redesign .space-option + .space-option {
  background: #fff1d1;
}
.space-redesign .space-art {
  width: min(100%, 365px);
  height: auto;
  max-height: 290px;
  margin: auto;
  display: block;
}
.space-redesign .space-kicker {
  color: var(--sub);
}
.space-redesign .space-action {
  background: var(--pine);
  color: white;
  border: 0;
  box-shadow: none;
}
.space-redesign .space-action.secondary {
  background: #fff9e9;
  color: #795421;
}
@media (min-width: 780px) {
  .space-redesign .space-cards {
    grid-template-columns: 1.1fr 1fr;
    gap: 24px;
  }
}
@media (max-width: 779px) {
  .space-redesign .space-option {
    display: grid;
    grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
    grid-template-rows: auto auto;
    gap: 15px;
  }
  .space-redesign .space-art {
    grid-column: 2;
    grid-row: 1/3;
    max-height: 155px;
  }
  .space-redesign .space-kicker {
    grid-column: 1;
    grid-row: 1;
  }
  .space-redesign .space-foot {
    grid-column: 1;
    grid-row: 2;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 12px;
    text-align: left;
    margin: 0;
  }
  .space-redesign .space-action {
    padding: 9px 12px;
  }
  .space-redesign .space-foot p {
    font-size: 12px;
  }
}
</style>
