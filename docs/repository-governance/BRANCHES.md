# 远端分支盘点（2026-12-06）

固定比较基线 `09e48c99d36a0751942c2e17d1e9bcd209fa4572`。本表比较 Git 文件路径及 blob SHA，不是合并/开发完成证明。缺少路径是相对 main 的快照差异，并不表示该分支删除了文件。所有分支保留；本整理分支不纳入原28个分支统计。

| 分支与固定提交 | 文件 | 新路径 | 同路径不同 blob | 相对 main 缺路径 | 暂定处置 |
|---|---:|---:|---:|---:|---|
| [audit/continuous](https://github.com/2667598938/yanshi/tree/0bf9ccbbc4ec8799be87e394a2e57d8ca284238c) | 1182 | 69 | 0 | 0 | 审计证据专线 |
| [audit/personal-ai-governance-20261205](https://github.com/2667598938/yanshi/tree/4e243d10deac4d4c8afc57e4bfbcbdbe1abe9769) | 1121 | 8 | 15 | 0 | Personal AI 治理成果，优先独立验收 |
| [dev](https://github.com/2667598938/yanshi/tree/0cba3b48ce2f21dc10acdb94790eb444354931ce) | 477 | 1 | 183 | 637 | 落后93提交；不作为新整理父基线 |
| [feat/allow-public-ai-providers](https://github.com/2667598938/yanshi/tree/654837d9e822258240af93ef7428015d166fd855) | 1113 | 0 | 2 | 0 | 历史/待核对 |
| [feat/full-feature-completion](https://github.com/2667598938/yanshi/tree/7a04452f90074870cb49c23c2a941569751765cc) | 473 | 3 | 210 | 643 | 历史/待核对 |
| [feat/learning-experience-53-61](https://github.com/2667598938/yanshi/tree/c73e642e82cc5e2762de2bb59b285b9342ad69a1) | 502 | 1 | 152 | 612 | 历史/待核对 |
| [fix/deployed-online-loop](https://github.com/2667598938/yanshi/tree/09fa13742db762226745e3e728edad98cfb5c9fb) | 1242 | 129 | 71 | 0 | 领先41提交；优先功能整合候选 |
| [fix/engineering-review-2026-11-12](https://github.com/2667598938/yanshi/tree/70af06747cae7d8d3467ae1148a24c2b9feee55c) | 513 | 7 | 262 | 607 | 历史/待核对 |
| [fix/first-login-subject-conflicts](https://github.com/2667598938/yanshi/tree/a918116a71d3e7372c9db3c5a29b6b9b4bd89111) | 474 | 3 | 203 | 642 | 历史/待核对 |
| [fix/friend-room-sharing](https://github.com/2667598938/yanshi/tree/596b24e054eb42f6a76bca690204ba0658fe412a) | 477 | 1 | 185 | 637 | 历史/待核对 |
| [fix/live-room-time-node](https://github.com/2667598938/yanshi/tree/f231999c07dacd57e6d8ab1e94afe3a5b5ea125c) | 513 | 1 | 133 | 601 | 历史/待核对 |
| [fix/phase0-data-and-room-safety](https://github.com/2667598938/yanshi/tree/a263d5a7561800435c4e11c77756c9e5ef9e0295) | 215 | 1 | 151 | 899 | 历史/待核对 |
| [glm-c5](https://github.com/2667598938/yanshi/tree/ff39e8f5e89a2403062ce524349df6b458480a8a) | 3557 | 3555 | 2 | 1111 | StudyWeave README；与 main 无共同祖先；隔离，不合并 |
| [main](https://github.com/2667598938/yanshi/tree/09e48c99d36a0751942c2e17d1e9bcd209fa4572) | 1113 | 0 | 0 | 0 | 固定整理基线 |
| [preview-onboarding-fix](https://github.com/2667598938/yanshi/tree/3e201e956d674198f9647282b29fef161991c2ae) | 537 | 1 | 109 | 577 | 历史/待核对 |
| [rebuild/r1-00-foundation](https://github.com/2667598938/yanshi/tree/b0d6890084e7aafdd37fdee7c362078150bdc97a) | 1076 | 75 | 12 | 112 | 隔离基础工程；ahead12/behind31；原门禁保持 |
| [redesign/product-v1](https://github.com/2667598938/yanshi/tree/df00980ab54239f2fc63e5201eef07057462a69d) | 552 | 1 | 55 | 562 | 历史设计/待核对 |
| [redesign/product-v2](https://github.com/2667598938/yanshi/tree/066baa945324b7c8a3482adf703d056d1cfb9633) | 576 | 0 | 35 | 537 | 历史设计/待核对 |
| [redesign/ui-latest](https://github.com/2667598938/yanshi/tree/4f9d1a59bd0befd932988def0c9dc178b145ee6c) | 577 | 0 | 12 | 536 | 历史设计/待核对 |
| [redesign-ui-all](https://github.com/2667598938/yanshi/tree/4ef8493785a216a340a9d9bf179857a8ad603178) | 535 | 2 | 117 | 580 | 历史设计/待核对 |
| [trae/agent-2IkBbv](https://github.com/2667598938/yanshi/tree/6da7d2559445247756f903561b4911e2d8145e4f) | 1113 | 0 | 0 | 0 | 文件树相同；提交祖先与PR待核对 |
| [trae/agent-8jRqqO](https://github.com/2667598938/yanshi/tree/3a1271d5c44e06abd941732afcf079d651c2fe87) | 1114 | 1 | 0 | 0 | 工具产物候选；待核对 |
| [trae/agent-BtBnM5](https://github.com/2667598938/yanshi/tree/0fac0c046ccaf1de4b0b1653abaaf39eed0a9dbd) | 197 | 1 | 142 | 917 | 历史代理/待核对 |
| [trae/agent-IJaHCl](https://github.com/2667598938/yanshi/tree/13017a84835be9fd2bf9148758278804a46145b8) | 1113 | 0 | 0 | 0 | 文件树相同；提交祖先与PR待核对 |
| [trae/agent-gwL3aE](https://github.com/2667598938/yanshi/tree/bdbe57f21c549b5c6b905f407e7cb7aa2b352a2e) | 1113 | 0 | 0 | 0 | 文件树相同；提交祖先与PR待核对 |
| [trae/agent-l9Eniv](https://github.com/2667598938/yanshi/tree/f21ba1809209865fab7cf0d6ac7c5d77d1fb1df6) | 1114 | 1 | 0 | 0 | 工具产物候选；待核对 |
| [trae/agent-mddbiO](https://github.com/2667598938/yanshi/tree/3024f130b61f592738ea6ec4b97732fccc65dca6) | 1114 | 1 | 12 | 0 | 代理成果待核对 |
| [ui-stats-crud](https://github.com/2667598938/yanshi/tree/63abb62460031e04b10badd0015e72d1d55d6baf) | 540 | 1 | 94 | 574 | 历史/待核对 |

## 处置规则
- 当前在线修复与 Personal AI 治理先做提交祖先、交叉差异、迁移、权限、测试审查；不以较多文件或较新名称直接覆盖 main。
- `audit/continuous` 在已核对快照中仅增加69个文件；保留审计证据专线。
- `glm-c5` README 自述研序 StudyWeave，GitHub compare 返回 no common ancestor；禁止合并，不擅自迁往其他仓库或删除。
- `rebuild/r1-00-foundation` 的隔离合同仍按工程规范约束，不因归类而扩权。
- `dev` 落后93个提交，旧 README 的日常开发入口需要由 Owner 与开发双方在合并计划中同步更新，不在本轮改动其 ref。
- 所有历史分支删除前必须核验 PR、提交祖先、唯一内容、发布依赖及远端引用。文件树相同不代表历史相同。
