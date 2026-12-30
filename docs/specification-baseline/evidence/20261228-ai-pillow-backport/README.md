# AI-GW-15 · Pillow 13.0.0 回补候选

父提交 72ac5ca9e1e9fde38ce339e6d4e12bcf6260640c（#263，任务快照 1944 成功，未见项目审查或整套 CI）。规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。原工作区仅见 #244 的历史隔离工作树，未见网关未推送修改。

## 来源和可重复构建

GitHub 官方 [f1d7ae17](https://github.com/python-pillow/Pillow/commit/f1d7ae17507a9131ee5f7599dd045a6ef4d40e08) API 返回完整 SHA，签名 verified=true。补丁只修改整数除法、取余相关宏和对应测试。在 PyPI 13.0.0 源码上零模糊应用，逐个核查两文件，使用锁定 Zig 0.13.0 和 CPython 3.12 头文件重编单个扩展。基于同版 Linux x86_64 官方 wheel 保留其余扩展、编解码器、许可和上游 SBOM，更新 WHEEL、RECORD。构建编号 1yanshi，包版本保持 13.0.0。输入 URL、校验值与产物锁见 [脚本](../../../../server/scripts/pillow_backport.py)。其他架构不回退到未修复 wheel。

在 server 目录安装 requirements.lock 后执行，需 Python 3.12、patch、可用系统根证书和临时空间。离线构建额外给 build 传入 --offline 及目录，内含脚本 INPUTS 的四个文件。产物写入仓库外。

```sh
python -I scripts/pillow_backport.py build --out "$HOME/yanshi-wheels"
python -I scripts/pillow_backport.py install --out "$HOME/yanshi-wheels"
python -I scripts/pillow_backport.py verify
python -m pip check
python -m pytest -q app/tests/test_pillow_backport.py app/tests/test_ai_multimodal.py app/tests/test_attachment.py app/tests/test_deployment_compatibility.py
```

联网、离线两个空目录独立构建，wheel 均为 a15d707931fb2ee0c9fd74dd4a72bd67f27d846612a4782d92cc3ad1b6156a38。原版 native 5bf62104 开头，验证以 1 退出，在执行边界前拒绝。新解释器实际加载的 _imagingmath 为 d426f562f957a9749c98a16ba69f812e7663b2b418139377a8199124d4c4a0ae。除法和取余边界、PNG/JPEG/WebP 编解码、pip check 均通过。补丁后上游 Tests/test_imagemath_lambda_eval.py 用 pytest --noconftest 执行 26 通过，项目图片、附件和兼容 23 通过，负向校验 3 通过。Ruff 及格式检查通过。

[严格扫描摘要](audit.json) 保留全部发现。CI 在运行测试后仍执行完整锁文件审计并留存机器报告，发布流原审计保持，未忽略或伪造修复版本。仅执行 pip install 仍会得到原版。发布阻塞待正式修复版本、更新锁和安装链、复验并撤销临时构建。不得回退到原扩展后声称已修复。

本机原 Dockerfile 首轮在线构建因代理根证书不受信任失败。复测在仓库外仅为两个联网 RUN 通过 BuildKit secret 临时挂载系统 CA bundle，TLS 校验保持开启，容器内独立编译结果与前述 wheel 一致，安装、native 校验及 pip check 通过。未写入宿主证书到镜像。复核指出的 systemd 备选流程已加同等安装步骤，本地 Windows 入口注明不覆盖。仅有此范围的有限审查。
