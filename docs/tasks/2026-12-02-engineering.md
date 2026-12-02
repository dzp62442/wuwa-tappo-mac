# 2026-12-02-engineering：应用架构与开发工具

状态：已完成；分支 main，保留已有未提交变更。

完成条件：
- [x] 增加架构说明，区分原版恢复前端、Swift 宿主、适配层与仍被引用的历史实现。
- [x] 新启动命令进入 scripts/build-and-run.sh，旧命令保留转发。
- [x] 上游同步报告保存公共 v1 JSON，支持无网络重建 Markdown。
- [x] 源码格式、报告契约和渲染测试接入 CI／工作区入口。
- [x] 最终检查通过并记录结果。

取舍：不删除历史目录；不修改 native/、original-adapter/ 和 recovered/；应用版本和构建号不变。报告格式说明及任务接续要求已加入 AGENTS.md。

验证：已完成，实际命令和结果见文末。

后续：远端 CI 待推送；本次无需重跑 GUI 业务验收。

## Final verification (2026-12-02)

`make check-mac`

PASS: 14 Python tests, 8 animation tests, source formatting, 132 recovered hashes and dependency/evidence checks. Offline sync report JSON round-trip, release --dry-run, shell syntax and old/new --help entry points passed. No app rebuild or GUI acceptance needed for these tooling changes.

Remote CI awaits committing and pushing. No commits, worktrees, deployments or releases were created.
