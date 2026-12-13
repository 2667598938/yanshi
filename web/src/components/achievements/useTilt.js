import { ref, watch } from 'vue'
import { toast } from '../../composables/useToast'

// Only the horizontal slope is needed. The bottom of the profile stays the floor.
export function useTilt(moving, setSlope) {
  const sensor = window.DeviceOrientationEvent
  const supported = !!(
    window.isSecureContext &&
    sensor &&
    window.matchMedia?.('(pointer: coarse)').matches
  )
  const active = ref(false)
  const pending = ref(false)

  async function toggle() {
    if (active.value) {
      active.value = false
      return
    }
    if (pending.value || !supported) return
    pending.value = true
    try {
      if (sensor.requestPermission && (await sensor.requestPermission()) !== 'granted') {
        toast('未开启重力感应，仍可拖动贴纸')
        return
      }
      active.value = true
      toast('左右倾斜手机，让贴纸滚起来')
    } catch {
      toast('当前无法使用重力感应，仍可拖动贴纸')
    } finally {
      pending.value = false
    }
  }

  watch([active, moving], ([enabled, visible], _, cleanup) => {
    if (!enabled || !visible) return
    let slope = 0
    const timeout = window.setTimeout(() => {
      active.value = false
      toast('未检测到方向数据，可以试试晃一晃')
    }, 3000)
    function orient({ gamma, beta }) {
      const angle = window.screen.orientation?.angle ?? window.orientation ?? 0
      const value = angle % 180 ? beta : gamma
      if (!Number.isFinite(value)) return
      clearTimeout(timeout)
      const sign = [90, 180, -180].includes(angle) ? -1 : 1
      const next = sign * Math.max(-1, Math.min(1, value / 36))
      if (Math.abs(next - slope) < 0.06) return
      slope = next
      setSlope(Math.abs(slope) < 0.09 ? 0 : slope)
    }
    window.addEventListener('deviceorientation', orient)
    cleanup(() => {
      clearTimeout(timeout)
      window.removeEventListener('deviceorientation', orient)
      setSlope(0)
    })
  })
  return { supported, active, pending, toggle }
}
