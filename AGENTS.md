# 本项目的素材使用规则

使用或实现 Wuwa Tappo 素材前，必须先阅读独立素材仓库的 [素材使用与维护规则](vendor/wuwa-tappo-assets/AGENTS.md) 和 [使用指南](vendor/wuwa-tappo-assets/docs/使用指南.md)。它们规定了图鉴、角色分层、配件、表情、界面和默认素材分别应使用的文件。

素材子模块尚未初始化时，使用 [远端素材规则](https://github.com/lliooly/wuwa-tappo-assets/blob/main/AGENTS.md) 和 [远端使用指南](https://github.com/lliooly/wuwa-tappo-assets/blob/main/docs/使用指南.md)。以素材条目的实际路径和用途为准，不能仅凭同名文件互换素材；发现规则不明确时先核实再使用。

不要使用视觉伴侣。对于用户自己的个人仓库，除非用户强制要求，否则不要创建 worktree；如需使用 dev 分支，先提醒用户。

## 跨仓库版本同步

- 接到 [更新监控](https://github.com/lliooly/wuwa-scripts/blob/main/wuwa-tappo-update/README.md) 的国服新版或同版本安装包变更后，核对版本、样本来源和 SHA-256，并与上一版对照素材。
- 每次都要在 [素材仓库更新日志](https://github.com/lliooly/wuwa-tappo-assets/blob/main/changelog/README.md) 留下该版本的核对记录，即使没有新增素材。写明核对日期、样本、范围和结果，区分内置资源与公开图鉴、CDN 的核对情况。
- 有素材变动时，按素材仓库的规则同步维护文件及索引。已核对且一致时记录沿用的快照，尚未核对的范围也要写明。完成 macOS 版本更新前，确认素材日志及其索引已经同步。

## 版本号与发布

- macOS 应用版本号始终与当前最新的 Wuwa Tappo Windows 版本对齐，以经核实的官方版本为准。Mac 专属功能、修复和重复构建只递增 `package.json` 的 `macosBuild`，不单独提升应用版本号。
- 无论同一 Windows 版本下构建多少次，均沿用对应版本的 GitHub Release，更新构建号、发布说明、安装包和校验清单。发布说明记录该构建对应的源码提交。
- 版本号按此规则直接执行，无需再次询问用户选择版本编号。

## 每次修改的维护清单

- 官方样本与素材依赖唯一配置为 `dependencies.lock.json`，维护流程见 [依赖维护](docs/依赖维护.md)。CI 和构建说明从清单读取素材提交；保留历史验收和来源链接中的旧 SHA。
- 每次新版或同版本换包，先在素材仓库完成核对日志、索引和提交，再更新清单中的样本来源、两种 SHA-256、证据路径和素材完整提交。不能用检测结果代替素材核对，也不能伪称本地样本已与官方重下载包核实一致。
- 应用功能、修复和构建行为改变时维护 `macosBuild`、`CHANGELOG.md`、`docs/releases/<version>.md` 和受影响的测试表；版本仍跟随经核实的 Windows 版本。文档／CI 检查调整未改变交付应用时不递增构建号。
- 提交前执行 `python3 scripts/check-repository.py`、`python3 -m unittest discover -s tests -p 'test_*.py'` 及受影响测试。工作区可运行 `make check-mac`；跨仓库运行 `make check`；本 fork 安装与发布标准联网版，离线版仅用于测试。发布前完整构建标准版并完成人工验收，不能把快速检查当作发布验收。
- 修改依赖格式、检查入口或 CI，必须同步维护开发指南并验证错误版本、错误素材提交、错误样本哈希等拒绝场景。交付说明已执行与未执行的检查及原因。

## 开发约定与任务接续

- 新增维护源码遵循 `.editorconfig` 和 `.stylecheck.json`，提交前运行 `python3 scripts/check-style.py`；格式化不得改写恢复前端、原始素材或历史证据。脚本仓库另运行根目录 `npm run check:types`，类型工具只用于开发。
- 新更新报告使用 `schemaVersion: 1` 和公共样本／核对范围字段，Markdown 从已校验的 JSON 生成；规则见 `docs/更新报告格式.md`。历史无版本报告兼容读取并保留原样，未知版本必须拒绝。
- 不得把跳过或失败的核对写成无变动；公开图鉴与 URL 对比不能标记 CDN 内容已经校验。新样本日志追加独立记录，不覆盖历史报告。
- 多步骤或跨仓库任务在 `docs/tasks/<日期-任务名>.md` 记录目标、完成条件、关键取舍、实际检查结果及后续事项；跨仓库使用相同任务 ID。开始先读取相关未完成记录，结束同步状态，未执行检查如实说明。
