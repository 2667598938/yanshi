# R0-06 补充：专注环境、素材与声音
FOCUS-D10 Approved：专注背景、白噪音及其他声音。下列设计为 Proposed 派生合同，测试 not_run。
## 旧实现及保留
web/src/composables/useAmbientSound.js: AMBIENT_PRESETS rain/white/fire，makeNoiseBuffer 本地合成，preset/volume/playing 单一图，start/stop 切换音源，onUnmounted 清理；FocusView.vue:164 与 538–573 在页面内使用。保留本地合成和用户手势，不把已有三个模拟声音宣传为实景采样。页面卸载停止不符合拟议全局播放器；resume 失败仍继续尝试建图并设置 playing，需以实际播放/AudioContext 状态校验，静态风险未实测。
## 产品与交互
- 专注页背景选择抽屉：纯色、渐变、静态图、可选低动态视频；个人上传默认私有；计时数字对比度、减少动效、低流量、失效回退纯色；背景不得遮挡控制及报警。
- 环境音：白/粉红/棕色噪声（本地合成候选）；雨、雷雨、浪、溪流、森林、篝火、咖啡馆、图书馆、列车、风扇、授权纯音乐/用户合法导入。显示实际来源、是否下载、可用性、授权范围；外部素材无授权不发布。用户文件不默认共享或上传。
- 独立音轨与主音量，默认静音待用户主动播放；候选最多4同时音源、默认低音量、防削波/平滑淡入淡出，定时停止、保存混音预设。提示音独立通道，可分别关闭；不作学习效果或安全音量保证。
- 全局媒体服务跨路由存活；媒体状态 stopped/loading/playing/paused/blocked/error，计时独立。切账号释放音源、缓冲和私有配置；手机锁屏、系统音频焦点、蓝牙断开/耳机拔出、来电恢复均尽力处理，默认不突然外放；恢复需尊重用户手势和浏览器策略。离线使用合成/缓存/本地素材；不支持后台播放时提示，不重置计时。
- 默认仅用户主动选中的设备播放，计时镜像不触发其他设备声音；设备接管不自动播放。模考静音为可选预设，不因音频操作自动提交试卷。
## Owner 控制
素材工作室提供分类、搜索、试听、封面、授权证明、有效期、地区、上下架、资源版本、大小、格式、分群、发布回滚；Studio复用正式渲染器，使用合成测试数据。素材撤回立即禁止新访问并清理失效缓存（已下载离线客户端恢复时处理），计时不受影响。上传审查类型/字节/解码时长、限制大小和解压像素、隔离扫描、随机对象键、私有访问控制。无任意代码/远程脚本。基础功能免费候选；增值授权素材归R0-12，严禁后台展示假权益或隐藏计费。普通播放不调用模型、不消耗AI Token。
## 逻辑契约
media_assets(asset_id,version,kind,source,rights_status,availability); environment_presets(owner_id,revision,background_ref,track_refs,gains,master_gain,stop_policy); playback_state(device_id,tab_id,local_state) 不作为计时事实。媒体与专注仅通过 UI context 引用。Owner公共素材发布不覆盖个人预设；缺失素材采用显式回退。凭证/授权不由前端配置决定。
## 验收（全部 not_run）
| ID | 输入/操作 | 预期 |
|---|---|---|
| ENV-T01 | 切换背景、音频 | 会话ID/有效区间不变 |
| ENV-T02 | 无用户手势、浏览器阻拦 | 显示待播放/阻拦，不假报播放 |
| ENV-T03 | 页面跳转 | 全局播放器按偏好保持，不叠音 |
| ENV-T04 | 多标签、双设备镜像 | 仅选择设备/标签播放 |
| ENV-T05 | 锁屏、来电、耳机断开 | 状态诚实，恢复不突然外放 |
| ENV-T06 | 离线合成/未缓存音频 | 合成可用，未缓存提示 |
| ENV-T07 | 混音与总静音 | 上限校验、无削波异常、音量可独立调整 |
| ENV-T08 | 结束提示与环境音静音 | 独立通道，用户偏好生效 |
| ENV-T09 | 音频失败、存储失败 | 不影响计时及记录 |
| ENV-T10 | 账户切换 | 释放私有资源，不串账号 |
| ENV-T11 | Owner撤回素材、回滚 | 仅合规素材可用，明确回退 |
| ENV-T12 | 恶意文件、跨账号资源 | 拒绝，审计不泄露正文 |
| ENV-T13 | 减少动效/暗色/窄屏 | 计时可读，控制可达 |
| ENV-T14 | 普通播放及素材购买入口 | 普通播放不计AI费，权益由商业域核验 |
参考：MDN Autoplay guide https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Autoplay （浏览器限制，非兼容性测试结论）；OWASP File Upload https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html 。


---
