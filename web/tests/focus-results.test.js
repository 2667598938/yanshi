// @vitest-environment happy-dom
import {mount,flushPromises} from '@vue/test-utils'
import {it,expect,vi} from 'vitest'
import FocusView from '../src/views/FocusView.vue'
import StatsView from '../src/views/StatsView.vue'
import {useAppStore} from '../src/stores/app'
import {useTimerStore} from '../src/stores/timer'
import {useTasksStore} from '../src/stores/tasks'
import {todayKey} from '../src/utils/date'
const mocks=vi.hoisted(()=>({save:vi.fn()}))
vi.mock('../src/stores/profile',()=>({useProfileStore:()=>({save:mocks.save})}))
vi.mock('vue-router',()=>({useRoute:()=>({query:{}}),useRouter:()=>({push:vi.fn()})}))
it('专注页通知开关使用账号资料保存；失败不显示已生效',async()=>{
 vi.stubGlobal('Notification',{permission:'granted'})
 const app=useAppStore();app.notifyEnabled=false
 mocks.save.mockResolvedValueOnce()
 const wrapper=mount(FocusView)
 try{
  await wrapper.get('.notify-btn').trigger('click');await flushPromises()
  expect(mocks.save).toHaveBeenCalledWith({notify_enabled:true});expect(app.notifyEnabled).toBe(true)
  mocks.save.mockRejectedValueOnce(new Error('保存失败'))
  await wrapper.get('.notify-btn').trigger('click');await flushPromises()
  expect(app.notifyEnabled).toBe(true)
 }finally{wrapper.unmount()}
})
it('计时完成只提供成果确认，必须用户点击后才完成关联任务',async()=>{
 const timer=useTimerStore(),tasks=useTasksStore()
 tasks.list=[{id:'task-a',title:'高数十题',done:0,acceptCriteria:'独立做完并订正'}]
 timer.lastFinished={at:Date.now(),session:{taskId:'task-a',actualSec:1500}}
 const toggle=vi.spyOn(tasks,'toggle').mockImplementation(async()=>{tasks.list[0].done=1})
 const wrapper=mount(FocusView)
 try{
  expect(toggle).not.toHaveBeenCalled()
  await wrapper.findAll('button').find(b=>b.text()==='已达到标准，标记任务完成').trigger('click');await flushPromises()
  expect(toggle).toHaveBeenCalledExactlyOnceWith('task-a')
  expect(wrapper.text()).toContain('此任务已完成')
 }finally{wrapper.unmount();timer.lastFinished=null}
})
it('本机未获通知授权时仍可关闭已同步偏好，保存中阻止重复提交',async()=>{
 const requestPermission=vi.fn()
 vi.stubGlobal('Notification',{permission:'denied',requestPermission})
 const app=useAppStore();app.notifyEnabled=true
 let finishSave
 mocks.save.mockImplementationOnce(()=>new Promise(resolve=>{finishSave=resolve}))
 const callsBefore=mocks.save.mock.calls.length
 const wrapper=mount(FocusView)
 try{
  const button=wrapper.get('.notify-btn')
  await button.trigger('click');await button.trigger('click')
  expect(requestPermission).not.toHaveBeenCalled()
  expect(mocks.save.mock.calls.length).toBe(callsBefore+1)
  expect(mocks.save).toHaveBeenLastCalledWith({notify_enabled:false})
  expect(button.attributes('disabled')).toBeDefined()
  expect(app.notifyEnabled).toBe(true)
  finishSave();await flushPromises()
  expect(app.notifyEnabled).toBe(false)
  expect(button.attributes('disabled')).toBeUndefined()
 }finally{wrapper.unmount();vi.unstubAllGlobals()}
})
// 统计饼图回归：不足 1 分钟的专注，中心与图例必须同口径。
// 旧 bug：中心 Math.round(分钟) 写“0 分钟”，图例 toFixed(1) 写“0.1 分钟”。
it('饼图中心与图例用同一口径：6 秒专注两处都写 0.1 分钟，不出现 0 分钟',async()=>{
 const timer=useTimerStore()
 timer.sessions=[{id:'s-short',date:todayKey(),status:'done',actualSec:6,subjectId:'math',learningContent:''}]
 const wrapper=mount(StatsView,{global:{stubs:{Heatmap:true,SubjectIcon:true}}})
 try{
  await flushPromises()
  expect(wrapper.get('.content-pie-center').text()).toContain('0.1 分钟')
  expect(wrapper.get('.content-legend').text()).toContain('0.1 分钟')
  expect(wrapper.text()).not.toContain('0分钟')
 }finally{wrapper.unmount()}
})
