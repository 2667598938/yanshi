// 书桌环境音：用 WebAudio API 真生成噪声播放，不用任何外链音频文件。
// AudioContext 必须由用户手势（点击播放）触发创建，符合浏览器自动播放策略。
import { ref, computed, onUnmounted } from 'vue'

export const AMBIENT_PRESETS = [
  { id: 'rain', name: '图书馆微雨', desc: '细密雨声，适合长时间阅读' },
  { id: 'white', name: '白噪音', desc: '均匀底噪，盖住环境杂音' },
  { id: 'fire', name: '篝火', desc: '低沉噼啪声，适合夜里赶工' },
]

function makeNoiseBuffer(ctx, seconds = 2) {
  const length = Math.max(1, Math.floor(ctx.sampleRate * seconds))
  const buffer = ctx.createBuffer(1, length, ctx.sampleRate)
  const data = buffer.getChannelData(0)
  for (let i = 0; i < length; i++) data[i] = Math.random() * 2 - 1
  return buffer
}

function defaultCreateContext() {
  const Ctx = window.AudioContext || window.webkitAudioContext
  return Ctx ? new Ctx() : null
}

export function useAmbientSound({ createContext = defaultCreateContext } = {}) {
  const preset = ref('rain')
  const volume = ref(0.5)
  const playing = ref(false)
  const supported = ref(true)
  const statusLabel = computed(() => {
    if (!supported.value) return '当前浏览器不支持环境音'
    if (!playing.value) return '已停止'
    return `正在播放：${AMBIENT_PRESETS.find((p) => p.id === preset.value)?.name || ''}`
  })

  let ctx = null
  let masterGain = null
  let nodes = [] // 本次播放建的音源节点，停止时逐个停掉
  let crackleTimer = null

  function clearCrackle() {
    if (crackleTimer !== null) {
      clearTimeout(crackleTimer)
      if (typeof crackleTimer.unref === 'function') crackleTimer.unref()
      crackleTimer = null
    }
  }

  function stopNodes() {
    clearCrackle()
    for (const node of nodes) {
      try {
        node.stop?.()
      } catch {
        /* 已停的节点再停会抛错，忽略 */
      }
      try {
        node.disconnect?.()
      } catch {
        /* 已断开，忽略 */
      }
    }
    nodes = []
    if (masterGain) {
      try {
        masterGain.disconnect()
      } catch {
        /* 已断开，忽略 */
      }
      masterGain = null
    }
  }

  function buildGraph(id) {
    const noise = makeNoiseBuffer(ctx)
    const source = ctx.createBufferSource()
    source.buffer = noise
    source.loop = true
    let head = source

    if (id === 'rain') {
      // 雨声：白噪过低通（去掉刺耳高频）+ 极慢 LFO 让雨势轻微起伏
      const lowpass = ctx.createBiquadFilter()
      lowpass.type = 'lowpass'
      lowpass.frequency.value = 1400
      head.connect(lowpass)
      head = lowpass
      const lfo = ctx.createOscillator()
      lfo.frequency.value = 0.07
      const lfoGain = ctx.createGain()
      lfoGain.gain.value = 0.08
      lfo.connect(lfoGain)
      lfoGain.connect(masterGain.gain)
      lfo.start()
      nodes.push(lfo)
    } else if (id === 'fire') {
      // 篝火：低通到底只剩低频轰鸣，噼啪声由定时短脉冲单独补
      const lowpass = ctx.createBiquadFilter()
      lowpass.type = 'lowpass'
      lowpass.frequency.value = 320
      head.connect(lowpass)
      head = lowpass
      const crackle = () => {
        if (!playing.value || !ctx) return
        const burst = ctx.createBufferSource()
        burst.buffer = noise
        const band = ctx.createBiquadFilter()
        band.type = 'bandpass'
        band.frequency.value = 1200 + Math.random() * 2400
        const burstGain = ctx.createGain()
        const now = ctx.currentTime
        burstGain.gain.setValueAtTime(0.0001, now)
        burstGain.gain.exponentialRampToValueAtTime(0.08 + Math.random() * 0.22, now + 0.012)
        burstGain.gain.exponentialRampToValueAtTime(0.0001, now + 0.09 + Math.random() * 0.12)
        burst.connect(band)
        band.connect(burstGain)
        burstGain.connect(masterGain)
        burst.start(now, Math.random() * 1.5, 0.25)
        burst.stop(now + 0.3)
        crackleTimer = setTimeout(crackle, 90 + Math.random() * 420)
        if (typeof crackleTimer.unref === 'function') crackleTimer.unref()
      }
      crackleTimer = setTimeout(crackle, 200)
      if (typeof crackleTimer.unref === 'function') crackleTimer.unref()
    }
    // 白噪音：不过滤，直接输出

    head.connect(masterGain)
    source.start()
    nodes.push(source)
  }

  async function start(id = preset.value) {
    const target = AMBIENT_PRESETS.some((p) => p.id === id) ? id : 'rain'
    if (!ctx) {
      ctx = createContext()
      if (!ctx) {
        supported.value = false
        return false
      }
    }
    try {
      if (ctx.state === 'suspended') await ctx.resume()
    } catch {
      /* 恢复失败时仍尝试建图播放 */
    }
    if (playing.value && target === preset.value) return true
    stopNodes()
    preset.value = target
    masterGain = ctx.createGain()
    masterGain.gain.value = volume.value
    masterGain.connect(ctx.destination)
    buildGraph(target)
    playing.value = true
    return true
  }

  async function stop() {
    stopNodes()
    playing.value = false
    if (ctx && ctx.state === 'running') {
      try {
        await ctx.suspend()
      } catch {
        /* 挂起失败不影响停止状态 */
      }
    }
  }

  async function toggle(id) {
    if (playing.value && (!id || id === preset.value)) return stop()
    return start(id)
  }

  function setVolume(v) {
    const next = Math.min(1, Math.max(0, Number(v) || 0))
    volume.value = next
    if (masterGain) {
      if (typeof masterGain.gain.setTargetAtTime === 'function') {
        masterGain.gain.setTargetAtTime(next, ctx?.currentTime || 0, 0.03)
      } else {
        masterGain.gain.value = next
      }
    }
  }

  onUnmounted(() => {
    stopNodes()
    playing.value = false
  })

  return {
    presets: AMBIENT_PRESETS,
    preset,
    volume,
    playing,
    supported,
    statusLabel,
    start,
    stop,
    toggle,
    setVolume,
  }
}
