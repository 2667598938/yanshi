// @vitest-environment happy-dom
import {mount,flushPromises} from '@vue/test-utils'
import {it,expect,vi} from 'vitest'
import FocusView from '../src/views/FocusView.vue'
import {useAppStore} from '../src/stores/app'
import {useTimerStore} from '../src/stores/timer'
import {useTasksStore} from '../src/stores/tasks'
const mocks=vi.hoisted(()=>({save:vi.fn(),toast:vi.fn()}))
vi.mock('../src/stores/profile',()=>({useProfileStore:()=>({save:mocks.save})}))
vi.mock('../src/composables/useToast',()=>({useToast:()=>({toast:mocks.toast})}))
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

function activeTimer() {
 const timer=useTimerStore()
 timer.current={id:'pending-focus',subjectId:'math',mode:'timer',plannedMin:25,startedAt:Date.now()-2000,pauseAccum:0,paused:false}
 return timer
}

it('记录尚未落库时，连点或改点放弃都不会提前显示成功',async()=>{
 const timer=activeTimer()
 let resolve
 const finish=vi.spyOn(timer,'finish').mockImplementationOnce(()=>new Promise(done=>{resolve=done})).mockResolvedValue(undefined)
 const abort=vi.spyOn(timer,'abort').mockResolvedValue(null)
 const wrapper=mount(FocusView)
 try{
  await wrapper.get('.ctl-end').trigger('click')
  const record=wrapper.get('.sheet .btn-tomato'),giveup=wrapper.get('.sheet .btn-danger')
  await record.trigger('click');await record.trigger('click');await giveup.trigger('click');await flushPromises()
  expect(finish).toHaveBeenCalledTimes(1);expect(abort).not.toHaveBeenCalled()
  expect(wrapper.find('.done-ic').exists()).toBe(false)
  expect(record.attributes('disabled')).toBeDefined()
  resolve({id:'pending-focus',actualSec:2});await flushPromises()
  expect(wrapper.find('.done-ic').exists()).toBe(true)
 }finally{resolve?.({id:'pending-focus',actualSec:2});wrapper.unmount();timer.current=null;timer.stopTicker()}
})

it.each(['record','giveup'])('%s 保存失败保留备注与结束确认，显示错误且允许重试',async action=>{
 const timer=activeTimer(),handler=vi.fn()
 const operation=vi.spyOn(timer,action==='record'?'finish':'abort')
  .mockRejectedValueOnce(new Error('本机存储空间不足'))
  .mockResolvedValueOnce({id:'pending-focus',actualSec:2})
 const wrapper=mount(FocusView,{global:{config:{errorHandler:handler}}})
 const selector=action==='record'?'.sheet .btn-tomato':'.sheet .btn-danger'
 try{
  await wrapper.get('.ctl-end').trigger('click')
  await wrapper.get('.note-input').setValue('第三章已做到第十题')
  await wrapper.get(selector).trigger('click');await flushPromises()
  expect(handler).not.toHaveBeenCalled()
  expect(wrapper.get('[role="alert"]').text()).toContain('本机存储空间不足')
  expect(wrapper.get('.note-input').element.value).toBe('第三章已做到第十题')
  expect(wrapper.find('.done-ic').exists()).toBe(false)
  expect(mocks.toast).not.toHaveBeenCalledWith('已记录这次专注')
  await wrapper.get(selector).trigger('click');await flushPromises()
  expect(operation).toHaveBeenCalledTimes(2)
  if(action==='record')expect(wrapper.find('.done-ic').exists()).toBe(true)
  else expect(wrapper.find('.sheet').exists()).toBe(false)
 }finally{wrapper.unmount();timer.current=null;timer.stopTicker()}
})

it('计时已被自动结算时，不把空返回值当作又保存了一次',async()=>{
 const timer=activeTimer();vi.spyOn(timer,'finish').mockResolvedValue(undefined)
 const wrapper=mount(FocusView)
 try{
  await wrapper.get('.ctl-end').trigger('click')
  await wrapper.get('.sheet .btn-tomato').trigger('click');await flushPromises()
  expect(wrapper.find('.done-ic').exists()).toBe(false)
  expect(mocks.toast).not.toHaveBeenCalledWith('已记录这次专注')
 }finally{wrapper.unmount();timer.current=null;timer.stopTicker()}
})
