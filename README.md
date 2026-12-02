<div align="center">
  <img src="docs/images/app-icon.png" alt="Wuwa Tappo" width="96" height="96">
  <h1>Wuwa Tappo · macOS</h1>
  <p>把鸣潮桌宠带到 Mac 桌面</p>
  <p><strong>1.0.6 · build 20</strong> · Apple Silicon · macOS 13+</p>
  <p><a href="https://github.com/lliooly/wuwa-tappo-mac/releases/latest">下载安装包</a> · <a href="#使用说明">使用说明</a> · <a href="CHANGELOG.md">更新记录</a></p>
</div>

Wuwa Tappo macOS 是鸣潮桌宠的社区移植版。用键盘、鼠标或手柄让共鸣者在桌面上拍桌子，边玩边积累点击，开宝箱收集角色外观、配件和表情。界面沿用国服素材与布局，输入监听、菜单栏、窗口和会话存储接入 macOS。

## 1.0.6 更新

- 沿用 Windows 官方 1.0.6 的界面、布局和全部样式，更新预设区、选中高亮和设置分组。
- 支持每 30 分钟随机更换角色／配件，以及设置输入随机表情的触发概率。
- 支持直接更新已有预设，并同步官方筛选排序和登录会话修复。
- 内置离线图鉴更新至 929 项，加入锁暝、莉莉的外观和表情。
- 续期到期时间接入钥匙串，释放取消监听后的回调和停止运行后的 WebView 引用。

标准版与全解锁离线版同页发布，分别维护独立存档。测试步骤见 [1.0.6 测试表](docs/国服1.0.6测试表.md)，核对依据见 [原版恢复分析](recovered/wuwa-tappo-cn-1.0.6/ANALYSIS.md)。

<p align="center">
  <img src="docs/images/backpack.png" alt="Wuwa Tappo macOS 1.0.6 的背包界面" width="900">
</p>

## 安装

需要 **Apple Silicon Mac 和 macOS 13 或更新版本**。

在 [GitHub Releases · v1.0.6](https://github.com/lliooly/wuwa-tappo-mac/releases/tag/v1.0.6) 选择安装包：

| 版本 | 下载与用途 |
| --- | --- |
| 标准联网版 | [Wuwa-Tappo-mac-1.0.6-arm64.zip](https://github.com/lliooly/wuwa-tappo-mac/releases/download/v1.0.6/Wuwa-Tappo-mac-1.0.6-arm64.zip)，使用官方账号、真实背包及联机 |
| 全解锁离线版 | [Wuwa-Tappo-mac-1.0.6-offline-full-atlas-arm64.zip](https://github.com/lliooly/wuwa-tappo-mac/releases/download/v1.0.6/Wuwa-Tappo-mac-1.0.6-offline-full-atlas-arm64.zip)，在本机自由使用归档的 929 项素材 |

解压后将 `Wuwa Tappo.app` 或 `Wuwa Tappo Offline.app` 拖进「应用程序」。两版可共存；离线版不连接官方账号，不改变线上解锁状态。[离线版说明](docs/离线全解锁版.md)。

同页提供两包独立 `.sha256`、汇总 `SHA256SUMS.txt` 和记录源码／素材提交的 `RELEASE-MANIFEST.json`。

安装包使用 ad-hoc 签名。若 macOS 拦截启动，先尝试打开一次，再到「系统设置 → 隐私与安全性」选择「仍要打开」。

## 使用说明

- **启动并计数**。在菜单栏桌宠图标中选择「授权输入监控…」，在「系统设置 → 隐私与安全性 → 输入监控」启用 Wuwa Tappo，回到应用选择「重试监听」。输入监控用于桌宠动作与点击计数。
- **登录和收集**。支持国服通行证及游戏 UID 登录。可以查看账号背包和图鉴，换装、收藏、保存预设、合成、兑换及联机。登录会话保存在系统钥匙串。
- **跟随系统游戏模式**。在「设置 → 游戏模式设置」打开「跟随 macOS 游戏模式」。该功能默认关闭，需要 macOS 14 或更新版本。开启后，桌宠跟随系统状态，桌宠自身的全屏自动切换暂时停用。
- **检查更新**。打开「设置 → 检查更新」，发现新版后可前往 GitHub Release。

<p align="center">
  <img src="docs/images/settings.png" alt="Wuwa Tappo macOS 1.0.6 的游戏模式设置" width="900">
</p>

## 从源码构建

需要 Xcode Command Line Tools、Python 3.9+ 和 Git。将应用和素材仓库放在同一个父目录。

```sh
git clone https://github.com/lliooly/wuwa-tappo-assets.git
git clone https://github.com/lliooly/wuwa-tappo-mac.git
cd wuwa-tappo-mac
git -C ../wuwa-tappo-assets checkout "$(python3 scripts/dependencies.py --field assets.commit)"
python3 scripts/build-macos.py
# 可选：构建全解锁离线版
python3 scripts/build-macos.py --offline-full-atlas
open 'dist/Wuwa Tappo.app'
```

构建会生成 `dist/Wuwa Tappo.app` 和 `dist/Wuwa-Tappo-mac-arm64.zip`。测试需要 Node.js 22+，可直接运行 `npm test`。构建、签名和测试入口见 [开发指南](docs/开发指南.md)，参与项目见 [贡献指南](CONTRIBUTING.md)。

当前运行链路、共享逻辑和历史实现边界见 [架构说明](docs/架构.md)。开发启动统一使用 `scripts/build-and-run.sh`，旧路径继续兼容。

## 致谢与许可

感谢 [Wuwa Tappo 国服](https://download-mc-wuwatappo.kurogames-global.com/download/) 的桌宠、角色美术及界面，感谢 [wuwa-tappo-assets](https://github.com/lliooly/wuwa-tappo-assets) 的素材整理与校验。

本项目是社区维护的非官方移植。原创适配代码和文档采用 [MIT](LICENSE)，原作素材、字体及商标保留各自权利。参见 [第三方说明](THIRD_PARTY_NOTICES.md) 和 [非官方声明](DISCLAIMER.md)。
