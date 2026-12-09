<script setup>
import { computed, ref, useId } from 'vue'
import { useVisualMotion } from '../composables/useVisualMotion'

const props = defineProps({
  kind: { type: String, required: true },
  time: { type: String, required: true },
  progress: { type: Number, default: 0 },
  elapsed: { type: Number, default: 0 },
  phase: { type: String, default: 'idle' },
  urgent: Boolean,
})
const stage = ref(null)
const id = useId()
const paint = (name) => `url(#${id}-${name})`
const moving = useVisualMotion(stage, () => props.phase !== 'paused')
const fill = computed(() => Math.min(1, Math.max(0, Number(props.progress) || 0)))
const tomato =
  'M210 71C175 49 118 50 84 81C43 118 47 191 80 235C108 274 155 289 209 291C263 290 311 276 340 235C373 190 378 121 336 82C304 51 254 50 210 71Z'
const glass =
  'M140 49H280Q278 114 229 142Q219 150 229 159Q278 186 280 251H140Q142 186 191 159Q201 150 191 142Q142 114 140 49Z'
const grains = Array.from({ length: 17 }, (_, index) => ({
  x: 206 + ((index * 17) % 9),
  r: 1 + (index % 3) * 0.34,
  style: {
    '--travel': `${((index * 23) % 25) - 12}px`,
    '--delay': `${(index / 17) * -1.15}s`,
    '--fall': `${0.95 + (index % 4) * 0.07}s`,
  },
}))
const bubbles = Array.from({ length: 9 }, (_, index) => ({
  cx: 81 + index * 31,
  cy: 282 + ((index * 13) % 26),
  r: 2 + (index % 4) * 1.1,
  style: { '--delay': `${index * -0.68}s`, '--fall': `${3.2 + (index % 4) * 0.55}s` },
}))
const isLong = computed(() => props.time.length > 5)
</script>

<template>
  <div
    ref="stage"
    role="timer"
    :aria-label="time"
    class="focus-object"
    :data-object="kind"
    :data-phase="phase"
    :class="{ moving, urgent }"
  >
    <svg class="object-art" viewBox="0 0 420 318" aria-hidden="true" fill="none">
      <defs>
        <radialGradient :id="`${id}-fruit`" cx=".36" cy=".25" r=".78">
          <stop stop-color="#f76552" />
          <stop offset=".43" stop-color="#e24534" />
          <stop offset=".82" stop-color="#b82423" />
          <stop offset="1" stop-color="#761d29" />
        </radialGradient>
        <linearGradient :id="`${id}-warm`" x1="0" y1="0" x2=".8" y2="1">
          <stop stop-color="#ffb092" />
          <stop offset=".38" stop-color="#de5447" />
          <stop offset="1" stop-color="#75242d" />
        </linearGradient>
        <linearGradient :id="`${id}-metal`" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="#ffddc4" />
          <stop offset=".22" stop-color="#d77c6a" />
          <stop offset=".47" stop-color="#fcb39a" />
          <stop offset=".79" stop-color="#913c45" />
          <stop offset="1" stop-color="#54242e" />
        </linearGradient>
        <linearGradient :id="`${id}-leaf`" x2=".9" y2="1">
          <stop stop-color="#acd47b" />
          <stop offset=".5" stop-color="#557d43" />
          <stop offset="1" stop-color="#294d36" />
        </linearGradient>
        <linearGradient :id="`${id}-glass`" x2="1" y2="0">
          <stop stop-color="#985360" stop-opacity=".26" />
          <stop offset=".24" stop-color="#fff" stop-opacity=".57" />
          <stop offset=".65" stop-color="#fff5e9" stop-opacity=".1" />
          <stop offset="1" stop-color="#a35f62" stop-opacity=".31" />
        </linearGradient>
        <linearGradient :id="`${id}-sand`" x2="0" y2="1">
          <stop stop-color="#ffd68d" />
          <stop offset="1" stop-color="#c8814e" />
        </linearGradient>
        <linearGradient :id="`${id}-wax`" x2="1" y2=".3">
          <stop stop-color="#ef8c76" />
          <stop offset=".39" stop-color="#ffae93" />
          <stop offset="1" stop-color="#b33238" />
        </linearGradient>
        <radialGradient :id="`${id}-halo`">
          <stop stop-color="#ffc476" stop-opacity=".6" />
          <stop offset="1" stop-color="#ffc476" stop-opacity="0" />
        </radialGradient>
        <radialGradient :id="`${id}-shadow`">
          <stop stop-color="#471829" stop-opacity=".32" />
          <stop offset="1" stop-color="#471829" stop-opacity="0" />
        </radialGradient>
        <clipPath :id="`${id}-fruit-clip`"><path :d="tomato" /></clipPath>
        <clipPath :id="`${id}-glass-clip`"><path :d="glass" /></clipPath>
        <clipPath :id="`${id}-liquid-clip`">
          <rect x="0" :y="291 - fill * 229" width="420" height="240" />
        </clipPath>
      </defs>

      <ellipse cx="210" cy="296" rx="174" ry="20" :fill="paint('shadow')" />
      <g v-if="kind === 'tomato'" class="fruit-float">
        <path :d="tomato" :fill="paint('fruit')" stroke="#971e28" stroke-width="1.3" />
        <g :clip-path="paint('fruit-clip')">
          <g class="liquid-height" :transform="`translate(0 ${291 - fill * 229})`">
            <path
              class="wave wave-back"
              d="M-360 2Q-305 -17 -250 2T-140 2T-30 2T80 2T190 2T300 2T410 2T520 2V245H-360Z"
              fill="#ffb291"
              fill-opacity=".62"
            />
            <path
              class="wave wave-front"
              d="M-400 9Q-340 28 -280 9T-160 9T-40 9T80 9T200 9T320 9T440 9T560 9V247H-400Z"
              fill="#d75246"
              fill-opacity=".64"
            />
          </g>
          <g
            v-if="fill > 0"
            :opacity="Math.min(1, fill * 3)"
            class="fruit-bubbles"
            :clip-path="paint('liquid-clip')"
          >
            <circle v-for="bubble in bubbles" :key="bubble.cx" v-bind="bubble" fill="#ffe2c4" />
          </g>
          <path
            class="fruit-shine"
            d="M86 123C100 90 138 72 171 82C131 89 105 107 87 145Q82 144 86 123Z"
            fill="#ffd2b2"
            fill-opacity=".41"
          />
          <path
            d="M86 220Q145 300 264 277Q320 266 345 214"
            stroke="#ff987e"
            stroke-opacity=".28"
            stroke-width="3"
          />
        </g>
        <g class="leaf">
          <path d="M209 78Q208 47 221 32Q231 27 232 36Q220 56 221 73" fill="#538548" />
          <path
            d="M214 70Q181 50 155 66Q173 74 189 80Q164 87 158 98Q188 99 211 86Q231 105 261 102Q250 88 238 79Q276 75 284 62Q247 55 222 72Z"
            :fill="paint('leaf')"
            stroke="#38583d"
            stroke-width="1.4"
          />
          <path
            d="M175 69Q197 70 217 80Q239 70 267 66M219 78L247 95"
            stroke="#e5edac"
            stroke-opacity=".55"
            stroke-width="1.1"
          />
        </g>
        <text x="210" y="190" class="clock tnum tomato-time" :class="{ 'long-time': isLong }">
          {{ time }}
        </text>
      </g>

      <g v-else-if="kind === 'hourglass'" class="hourglass">
        <rect x="123" y="32" width="174" height="18" rx="8" :fill="paint('metal')" />
        <rect x="121" y="249" width="178" height="19" rx="8" :fill="paint('metal')" />
        <path
          d="M133 46V252M287 46V252"
          :stroke="paint('warm')"
          stroke-width="8"
          stroke-linecap="round"
        />
        <path :d="glass" :fill="paint('glass')" stroke="#a37078" stroke-width="2" />
        <g :clip-path="paint('glass-clip')">
          <path
            class="sand-volume"
            :d="`M136 ${58 + fill * 89}Q175 ${67 + fill * 88} 210 ${62 + fill * 89}T284 ${58 + fill * 89}V151H136Z`"
            :fill="paint('sand')"
            :opacity="fill === 1 ? 0 : 0.9"
          />
          <path
            class="sand-volume"
            :d="`M140 250Q174 ${250 - fill * 18} 188 ${247 - fill * 29}Q211 ${246 - fill * 79} 229 ${247 - fill * 33}Q247 ${250 - fill * 18} 280 250Z`"
            :fill="paint('sand')"
          />
          <g v-if="phase !== 'idle' && fill < 1" class="grains" fill="#d38f4f">
            <circle
              v-for="(grain, index) in grains"
              :key="index"
              :cx="grain.x"
              :r="grain.r"
              cy="151"
              :style="grain.style"
            />
          </g>
          <path
            d="M149 57Q153 115 196 140M220 159Q259 182 269 237"
            stroke="#fff9ed"
            stroke-width="4"
            stroke-opacity=".78"
            stroke-linecap="round"
          />
        </g>
        <circle
          v-if="phase === 'settling' && fill === 1"
          class="last-grain"
          cx="210"
          cy="153"
          r="1.8"
          fill="#de9c62"
        />
        <text x="210" y="304" class="clock tnum object-time">{{ time }}</text>
      </g>

      <g v-else-if="kind === 'stopwatch'">
        <rect x="192" y="27" width="36" height="30" rx="7" :fill="paint('metal')" />
        <path
          d="M265 64L280 46"
          :stroke="paint('metal')"
          stroke-width="12"
          stroke-linecap="round"
        />
        <circle cx="210" cy="155" r="104" :fill="paint('metal')" />
        <circle cx="210" cy="155" r="92" fill="#3b2333" stroke="#803d48" stroke-width="3" />
        <circle cx="210" cy="155" r="84" fill="#fff0e6" stroke="#a45147" stroke-width="2" />
        <path
          v-for="tick in 60"
          :key="tick"
          :d="tick % 5 ? 'M210 77V83' : 'M210 75V88'"
          :transform="`rotate(${tick * 6} 210 155)`"
          :stroke="tick % 5 ? '#98716b' : '#692a37'"
          :stroke-width="tick % 5 ? 1 : 2.5"
        />
        <circle cx="210" cy="112" r="22" fill="#f2d2c4" stroke="#ac7170" />
        <path
          d="M210 115V96"
          stroke="#773039"
          stroke-width="2.5"
          stroke-linecap="round"
          :transform="`rotate(${elapsed / 10} 210 112)`"
        />
        <path
          class="second-hand"
          d="M210 170V88"
          stroke="#be353b"
          stroke-width="3.5"
          stroke-linecap="round"
          :style="{ transform: `rotate(${elapsed * 6}deg)` }"
        />
        <circle cx="210" cy="155" r="6" fill="#713240" />
        <text x="210" y="304" class="clock tnum object-time">{{ time }}</text>
      </g>

      <g v-else-if="kind === 'micro'">
        <ellipse cx="210" cy="270" rx="103" ry="23" :fill="paint('metal')" />
        <ellipse cx="210" cy="266" rx="81" ry="15" fill="#f8b8a0" fill-opacity=".55" />
        <g :transform="`translate(0 ${fill * 73})`" class="wick-travel">
          <circle
            v-if="phase === 'focusing' || phase === 'paused'"
            class="candle-halo"
            cx="210"
            cy="92"
            r="70"
            :fill="paint('halo')"
          />
          <path
            d="M211 129Q208 117 213 108"
            stroke="#552634"
            stroke-width="3"
            stroke-linecap="round"
          />
          <g v-if="phase === 'focusing' || phase === 'paused'" class="flame">
            <path
              d="M211 68C213 87 232 90 225 107Q219 122 206 112C191 103 204 88 211 68Z"
              fill="#ffa84f"
            />
            <path d="M212 90Q226 110 212 114Q202 111 212 90Z" fill="#fff0b8" />
          </g>
        </g>
        <path
          :d="`M156 ${130 + fill * 73}Q210 ${110 + fill * 73} 264 ${130 + fill * 73}V254Q264 271 210 271Q156 270 156 254Z`"
          :fill="paint('wax')"
        />
        <ellipse cx="210" :cy="130 + fill * 73" rx="54" ry="12" fill="#ffc0a7" />
        <path
          :d="`M167 ${133 + fill * 73}Q167 ${169 + fill * 65} 177 ${166 + fill * 65}Q184 ${165 + fill * 64} 183 ${139 + fill * 70}`"
          stroke="#ffd4b6"
          stroke-width="4"
          stroke-opacity=".58"
        />
        <path
          v-if="phase === 'settling'"
          class="candle-smoke"
          :transform="`translate(0 ${fill * 73})`"
          d="M213 112Q221 102 211 92T215 69"
          stroke="#9e7780"
          stroke-width="2"
          stroke-linecap="round"
        />
        <text x="210" y="307" class="clock tnum object-time">{{ time }}</text>
      </g>

      <g v-else-if="kind === 'mock'" class="exam-clock">
        <ellipse cx="210" cy="260" rx="149" ry="29" :fill="paint('shadow')" />
        <path
          d="M81 112Q86 83 111 70H310Q335 81 340 112V222Q340 246 316 252H104Q80 249 80 222Z"
          :fill="paint('metal')"
        />
        <rect
          x="61"
          y="84"
          width="298"
          height="153"
          rx="24"
          :fill="paint('fruit')"
          stroke="#8c2831"
          stroke-width="2"
        />
        <rect
          x="78"
          y="102"
          width="264"
          height="103"
          rx="13"
          fill="#2b1927"
          stroke="#ffb299"
          stroke-opacity=".64"
        />
        <path
          d="M87 116L323 113"
          stroke="#f6c2ad"
          stroke-opacity=".43"
          stroke-width="2"
          stroke-linecap="round"
        />
        <text x="210" y="175" class="clock tnum exam-time" :class="{ 'long-time': isLong }">
          {{ time }}
        </text>
        <rect x="105" y="216" width="210" height="6" rx="3" fill="#5e2932" />
        <rect x="105" y="216" :width="210 * fill" height="6" rx="3" fill="#ffd0a1" />
      </g>

      <g v-else-if="kind === 'rest'">
        <g class="steam" stroke="#b78074" stroke-width="3.6" stroke-linecap="round">
          <path d="M175 112Q159 99 173 87T175 59" />
          <path d="M209 109Q192 94 209 77T211 40" />
          <path d="M242 110Q226 98 240 84T243 61" />
        </g>
        <ellipse cx="212" cy="265" rx="149" ry="29" :fill="paint('metal')" />
        <ellipse cx="211" cy="257" rx="110" ry="15" fill="#f7b6a0" fill-opacity=".53" />
        <path
          d="M294 152C361 133 367 217 285 225L283 208C334 203 340 160 293 168Z"
          :fill="paint('warm')"
        />
        <path
          d="M104 133H309Q299 257 208 258Q120 257 104 133Z"
          :fill="paint('warm')"
          stroke="#a34047"
          stroke-width="1.4"
        />
        <ellipse cx="207" cy="134" rx="103" ry="27" fill="#ffd7bb" />
        <ellipse cx="207" cy="138" rx="91" ry="20" fill="#6d3540" />
        <ellipse cx="207" cy="140" :rx="83 - fill * 12" ry="15" fill="#a66a57" />
        <path
          d="M145 138Q169 130 200 136T264 136"
          stroke="#f0bb90"
          stroke-opacity=".72"
          stroke-width="2.6"
          stroke-linecap="round"
        />
        <path
          d="M124 166Q132 216 170 231"
          stroke="#ffc9a9"
          stroke-opacity=".55"
          stroke-width="6"
          stroke-linecap="round"
        />
        <text x="207" y="205" class="clock tnum rest-time">{{ time }}</text>
      </g>
    </svg>
  </div>
</template>

<style scoped>
.focus-object {
  width: min(100%, 530px);
  min-width: 0;
  margin-inline: auto;
}
.object-art {
  display: block;
  width: 100%;
  overflow: visible;
}
.clock {
  dominant-baseline: middle;
  text-anchor: middle;
  font-weight: 750;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.065em;
}
.tomato-time {
  font-size: 91px;
  fill: #fff;
  paint-order: stroke;
  stroke: #7e292b99;
  stroke-width: 2px;
}
.tomato-time.long-time {
  font-size: 71px;
}
.object-time {
  fill: var(--focus-ink);
  font-size: 33px;
  letter-spacing: -0.035em;
}
.exam-time {
  fill: #ffdfba;
  font-size: 71px;
}
.exam-time.long-time {
  font-size: 56px;
}
.rest-time {
  fill: #fff2e6;
  font-size: 51px;
}
.urgent .exam-time {
  fill: #ff9a8a;
}
.second-hand {
  transform-origin: 210px 155px;
}
@media (prefers-reduced-motion: no-preference) {
  .fruit-float {
    animation: fruit-float 4.8s ease-in-out infinite;
  }
  .leaf {
    transform-origin: 210px 75px;
    animation: leaf-sway 3.7s ease-in-out infinite;
  }
  .fruit-shine {
    animation: skin-light 5s ease-in-out infinite;
  }
  .wave {
    animation: wave-drift 3s linear infinite;
  }
  .wave-front {
    animation: wave-drift-front 4.5s linear infinite reverse;
  }
  .fruit-bubbles circle {
    animation: bubble-rise var(--fall) var(--delay) ease-out infinite;
  }
  .grains circle {
    animation: sand-fall var(--fall) var(--delay) cubic-bezier(0.56, 0.06, 0.93, 0.62) infinite;
  }
  .flame {
    transform-origin: 212px 110px;
    animation: wick-flicker 1.2s ease-in-out infinite alternate;
  }
  .candle-halo {
    animation: skin-light 2.4s ease-in-out infinite;
  }
  .steam path {
    animation: steam-lift 3s ease-out infinite;
  }
  .steam path:nth-child(2) {
    animation-delay: -0.9s;
  }
  .steam path:nth-child(3) {
    animation-delay: -1.8s;
  }
  [data-phase='settling'] .fruit-float {
    animation: harvest 720ms var(--ease-out, ease-out) both;
  }
  [data-phase='settling'] .hourglass {
    transform-origin: 210px 247px;
    animation: glass-settle 680ms var(--ease-out, ease-out) both;
  }
  [data-phase='settling'] .last-grain {
    animation: last-fall 450ms cubic-bezier(0.5, 0.15, 0.9, 0.5) both;
  }
  [data-phase='settling'] .second-hand {
    animation: needle-lock 440ms ease-out both;
  }
  [data-phase='settling'] .candle-smoke {
    animation: smoke-reveal 720ms ease-out both;
  }
  [data-phase='settling'] .exam-clock .exam-time {
    animation: display-lock 480ms steps(1, end) both;
  }
  [data-phase='restReady'] .steam path {
    animation: none;
  }
  [data-phase='restReady'] .steam {
    animation: steam-release 520ms ease-out both;
  }
  .focus-object:not(.moving)
    :is(
      .fruit-float,
      .leaf,
      .fruit-shine,
      .wave,
      .fruit-bubbles circle,
      .grains circle,
      .flame,
      .candle-halo,
      .steam,
      .steam path,
      .hourglass,
      .last-grain,
      .second-hand,
      .candle-smoke,
      .exam-time
    ) {
    animation-play-state: paused;
  }
  .moving .second-hand {
    transition: transform 0.35s linear;
  }
}
@keyframes fruit-float {
  50% {
    transform: translateY(-5px);
  }
}
@keyframes leaf-sway {
  50% {
    transform: rotate(-3deg) translateY(1px);
  }
}
@keyframes skin-light {
  50% {
    opacity: 0.55;
  }
}
@keyframes wave-drift {
  to {
    transform: translateX(110px);
  }
}
@keyframes wave-drift-front {
  to {
    transform: translateX(120px);
  }
}
@keyframes bubble-rise {
  0% {
    opacity: 0;
    transform: translate(0, 0) scale(0.55);
    transform-box: fill-box;
    transform-origin: center;
  }
  24% {
    opacity: 0.38;
  }
  100% {
    opacity: 0;
    transform: translate(6px, -136px) scale(1.35);
    transform-box: fill-box;
    transform-origin: center;
  }
}
@keyframes sand-fall {
  0% {
    transform: translate(0, 0);
    opacity: 0;
  }
  19% {
    opacity: 1;
  }
  89% {
    opacity: 1;
  }
  100% {
    transform: translate(var(--travel), 85px);
    opacity: 0;
  }
}
@keyframes wick-flicker {
  35% {
    transform: rotate(-8deg) scale(0.88, 1.1);
  }
  100% {
    transform: rotate(5deg) scale(1.08, 0.91);
  }
}
@keyframes steam-lift {
  0% {
    transform: translate(0, 5px);
    opacity: 0;
  }
  35% {
    opacity: 0.65;
  }
  100% {
    transform: translate(10px, -27px);
    opacity: 0;
  }
}
@keyframes harvest {
  34% {
    transform: translateY(-19px);
  }
  72% {
    transform: translateY(4px);
  }
}
@keyframes glass-settle {
  20% {
    transform: rotate(2deg);
  }
  48% {
    transform: rotate(-1.6deg);
  }
}
@keyframes last-fall {
  80% {
    opacity: 1;
  }
  100% {
    opacity: 0;
    transform: translateY(48px);
  }
}
@keyframes needle-lock {
  30% {
    stroke-width: 5.2;
  }
}
@keyframes smoke-reveal {
  0% {
    opacity: 0;
    stroke-dasharray: 0 90;
  }
  50% {
    opacity: 0.9;
    stroke-dasharray: 42 90;
  }
  100% {
    opacity: 0;
    stroke-dasharray: 90 90;
  }
}
@keyframes display-lock {
  30% {
    opacity: 0.18;
  }
  70% {
    opacity: 1;
  }
}
@keyframes steam-release {
  0% {
    opacity: 0.75;
  }
  100% {
    opacity: 0;
    transform: translateY(-16px);
  }
}
@media (prefers-reduced-motion: reduce) {
  .grains,
  .last-grain,
  .candle-smoke,
  [data-phase='restReady'] .steam path {
    animation: none;
  }
  [data-phase='restReady'] .steam {
    display: none;
  }
}
</style>
