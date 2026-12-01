# Wuwa Tappo 国服 1.0.6 恢复与 macOS 适配

2026-12-01 解包，2026-12-02 完成 1.0.5 → 1.0.6 · build 18 本地适配。未推送、未发布。安装包仅作为数据解析，没有运行 Windows 程序或执行其中的指令。

## 样本与全量覆盖

用户提供的 `WuwaTappo-cn_1.0.6_x64-setup.exe` 为 202,095,328 字节，SHA-256 `c6d9897a1ff42b214f6a15b2acd1e918dae4cfbc90cd38b7e6af240ba6da6323`。主程序为 79,194,336 字节，SHA-256 `6bd0f9411dcbe44a54911a708cb2f792a5afa22c1a6f0f86d9ee10555074bd96`；PE 文件及产品版本为 1.0.6.0。恢复的 132 项资源与 [提取清单](manifest.json) 一一对应。

`python3 scripts/compare-upstream-text.py` 对照 1.0.5，按官方预加载图配对，并检查没有遗漏新版文本文件。全部 32 项文本中，13 项逐字节不变，4 项仅导入文件名改变，15 项还有其他字节变化；“其他字节变化”也包含打包符号重命名，不直接等同业务变化。逐项结果及完整 CSS 规则差异见 [TEXT-DIFF.json](TEXT-DIFF.json)。全部 21 个 JS、9 个 CSS、1 个 HTML 和 1 个 TS 均纳入，Mac 构建整体使用新版模块而非逐项回补旧版。

100 项独立图片／字体、96 个唯一内联图片内容与 1.0.5 一致。公开图鉴及 CDN 已由相邻素材库提交 `5b5d914e017e85505a3e7518f01a3ba8f167daca` 全量核对，详见 [素材日志](../../../wuwa-tappo-assets/changelog/cn-1.0.6.md)。

## 功能与 UI 变化

| 范围 | 官方变化与适配 |
| --- | --- |
| 随机穿搭 | `randomCharacter`、`randomAccessory`，每 30 分钟持久化调度；仅选择可用的已拥有物品，保留角色适配和账号切换保护。Mac 继续使用官方状态机、计时器和外观请求。 |
| 输入随机表情 | `randomEmoteProbability` 默认 5%，范围 0–50%；旧禁用布尔值迁移为 0%。保留键盘、鼠标和手柄输入入口以及官方装备列表筛选。 |
| 预设更新 | `updatePreset` 使用 PUT `api/frontend/presets`，保留官方请求体及失败提示；官方已规范化字符串预设 ID，因此删除旧版重复补丁。 |
| 筛选与名称 | 新增 `/app/filter/filter-order.json` 和角色词典名称回退。在线读取官方配置，离线／读取失败使用带来源与 SHA-256 的 [排序快照](config/manifest.json)。 |
| 认证竞争 | 错误处理比较请求 token 与当前 token；旧错误不会清除新会话；退出模块异步加载后再次检查会话。 |
| 续期 | 官方续期改以 Date 写入 token 与到期时间。Mac JS 与 Swift 桥接保留绝对毫秒到期值，避免将 Date 误当成天数、写入被拒绝或队列等待延长会话。 |
| 背包布局 | 保留新版预设区高度、预览下方保存／更新按钮、滚动留白及物品选中投影。 |
| 设置与样式 | 保留随机穿搭组、概率滑条、统一设置分组及多语言按钮排版变化；删除 Mac 暖色主题，全部 9 份官方 CSS 不作修改。 |
| 新素材 | 图鉴 929 项；新增锁暝、莉莉各 6 个外观与 9 个表情。使用用途映射，保留原始画布、头身与配件偏移。 |

初步扫描中的 `api/common/`、`api/frontend/` 是路径前缀，不能算作新增接口；`bags_preset_save_failed` 和 `bags_preset_saved` 是翻译键，不是原生命令。本次没有发现新增路由或插件命令字面量，不能仅据此推断原生实现已完全一致。

## Mac 平台落点

官方 Vue／Pinia／Axios／Socket.IO 继续负责界面、账号及房间业务；Swift 提供 AppKit 窗口、输入、Keychain、原生 WebSocket 与系统游戏模式。迁移桌宠拖动、指针监控、计数字符字体缓存、计数 ACK、房间输入回显、菜单状态和更新检查等旧补丁，构建副本中的修改登记在 adapter-manifest；原档保持不变。

Windows 安装与自更新仍由 Mac 打包和 GitHub Release 检查替代，任务栏映射到 Dock；Windows 网络诊断及外部遥测延续既有停用策略。切屏、窗口位置、穿透和光标通过 Mac 窗口及输入桥接实现。Mac 新增的跟随系统游戏模式使用官方设置行样式，其余业务 UI 与官方 CSS 一致。尚未进行 Windows 与 Mac 同账号并排实时验收，不将静态相同扩大为线上行为全部已实测。

### 原生命令边界复核

补充使用 JavaScript AST 识别 entry 的 `invoke` 和各模块导入别名，并与 1.0.5 对照。新版包含 175 个不同的字面量命令（含 Tauri 库未被业务调用的方法声明），未新增或移除命令；动态包装调用单独保留，未混入翻译键。调用字面量存在不代表业务可达，也不等于运行验收。

| 命令／范围 | Mac 落点与边界 |
| --- | --- |
| 业务窗口、登录窗口大小、跨屏位置、输入命中区域及光标 | `OriginalFrontend.swift` 使用 AppKit 窗口、屏幕坐标及输入事件；隔离运行验证菜单、监视器查询、窗口层级和计数去重。 |
| `plugin:event` 的监听、取消、发送及定向发送 | JS 管理回调，Swift 分发窗口消息；监听与回调同时释放。 |
| 计数、会话、`reset_local_data` | 点击存储／Keychain 及异步重置处理，不将没有 switch case 误判为不支持；重置清理 WebKit 数据并保留计数归档。 |
| `set_main_swallow_mouse`、`set_main_force_cursor_ignore`、`set_main_window_content_bounds` | 不直接运行 Windows 原生输入标志；AppKit 由 `set_main_hit_region`、指针定时器及 `ignoresMouseEvents` 控制。原调用保留为兼容通知。 |
| `sync_main_window_to_current_monitor`、`finish_main_window_monitor_switch` | 保留为兼容通知；屏幕窗口实际调整由 `set_main_window_monitor_bounds`／`set_main_window_fullscreen_shell` 的 AppKit 分支完成。 |
| 自启动及 `set_elevated_autostart` | macOS 使用 SMAppService；查询 Windows 提权自启返回 false，提权分支不执行。真实登录项启用操作留待用户实测。 |
| Windows `open_update_window`／`close_update_window`、updater 下载／安装 | 原 Windows 自更新入口被禁用；设置按钮改走 `check_mac_release` 和 Mac 发布页，不能安装 Windows 包。 |
| `run_network_diagnostics` | Windows 诊断入口及监听器延续既有停用策略；网络状态仍由原监控与 NWPathMonitor 提供。 |
| installer／uninstaller 页面及 dialog、image、webview 的通用 Tauri 库声明 | 原始恢复文件全部保留用于核对；Mac 安装及卸载使用 app bundle 流程，不在应用内运行 Windows 安装器；未将未使用的库声明当作 Mac 业务功能。 |

## 内存与生命周期

修复 Tauri 事件取消监听后仍被回调 Map 保留的问题；原生停止流程解除 WKUserContentController 对宿主的强引用并释放窗口／视图，清理定时器和输入监控；JS 错误历史限制为 200 条、每条 1,500 字符，原生错误历史也限制为 200 条。

2,000 次监听／取消后回调及监听记录均归零；实际隔离应用切页 60 次，12 轮均为 8 个回调／8 个监听；5 次 WebView 宿主创建与停止后弱引用均释放。官方随机换装定时器具备禁用／卸载取消和代次保护，回归覆盖睡眠跨期后只触发一次并保持一个后续定时器；原版预载 Promise 缓存上限为 128。

额外启动最终隔离副本运行 35 秒，系统 `leaks` 返回 0 leaks／0 total leaked bytes；6 次宿主 RSS 采样为 120,480、113,360、113,472、113,536、113,552、113,520 KiB（约 118 → 111 MiB）。此采样仅含 macOS 宿主，不含 WebKit 子进程。结果与产物校验值保存于 [本地验收证据](../../docs/验收/cn-1.0.6-build18.json)。

这证明所检查的保留路径已释放，不代表长期真实账号、多个房间成员或系统 WebKit 进程绝无内存增长。

## 验收与后续

40 项 JS 回归、Swift 点击／钥匙串／游戏模式／资源定位检查、原档／CSS 完整性、arm64 构建、签名／ZIP 和仓库外隔离运行通过。运行验收覆盖背包、图鉴、合成、联机、设置、登录选择、分层、表情和原生输入／菜单桥接，未发现未实现命令或脚本异常。

完整人工测试步骤见 [1.0.6 测试表](../../docs/国服1.0.6测试表.md)。真实账号续期、预设服务端更新、30 分钟换装、双端联机和长期内存留待用户确认后再推送及发布。

## build 19：连续更新预设

用户实测发现首次更新后再次增删表情时按钮始终禁用。原版成功分支调用 `$e()`，将 `j.value`（当前预设 ID）置空；后续 `canSavePreset` 因没有选中预设而始终为 false。本版仅在构建副本移除成功后的自动取消选中，保留原档及官方 UI；内容相同时仍禁用，修改后恢复可用。新增三项回归直接执行包内比较函数、可保存判定及异步更新函数，覆盖连续三次保存、重复点击／失败重试，以及换号时旧请求完成。43 项回归通过。
