<div align="center">
  <img src="docs/images/app-icon.png" alt="Wuwa Tappo" width="96" height="96">
  <h1>Wuwa Tappo · macOS</h1>
  <p>把鸣潮桌宠带到 Mac 桌面</p>
  <p><strong>1.0.7 · build 23</strong> · Apple Silicon · macOS 13+</p>
  <p><a href="https://github.com/dzp62442/wuwa-tappo-mac/releases/latest">下载安装包</a> · <a href="#使用说明">使用说明</a> · <a href="CHANGELOG.md">更新记录</a></p>
</div>

Wuwa Tappo macOS 是鸣潮桌宠的社区移植版。用键盘、鼠标或手柄让共鸣者在桌面上拍桌子，边玩边积累点击，开宝箱收集角色外观、配件和表情。界面沿用国服素材与布局，输入监听、菜单栏、窗口和会话存储接入 macOS。

## 1.0.7 更新

- 同步国服设备列表、登录上限提示和激活入口。Mac 使用应用专属随机标识，睡眠状态随会话保存，睡眠期间暂停拍桌和计数。
- 公开图鉴增至 940 项，新增安娜、露希尔各 5 套外观和绯雪「月沉霜」，更新 4 套已有外观。
- 简体中文继续使用系统苹方字体，保留空快捷键保护、多显示器回退、联网恢复和开箱等待修复。

详见 [1.0.7 测试表](docs/国服1.0.7测试表.md) 和 [原版恢复分析](recovered/wuwa-tappo-cn-1.0.7/ANALYSIS.md)。

<p align="center">
  <img src="docs/images/backpack.png" alt="Wuwa Tappo macOS 1.0.6 的背包界面" width="900">
</p>

## 安装

需要 **Apple Silicon Mac 和 macOS 13 或更新版本**。

从 [1.0.7 发布页](https://github.com/dzp62442/wuwa-tappo-mac/releases/tag/v1.0.7) 下载标准版 `Wuwa-Tappo-mac-1.0.7-arm64.zip`。退出旧版，解压后将 `Wuwa Tappo.app` 拖入「应用程序」并替换原版。把同页的 `SHA256SUMS.txt` 和 ZIP 放在同一目录，可用 `shasum -a 256 -c SHA256SUMS.txt` 核对下载。

从此前公开发布的 1.0.4 build 14 升级，首次迁移到新签名时需重新授权一次。如果「输入监控」已开启但桌宠仍未计数，可按[开发指南](docs/开发指南.md#更新后验证输入监控)恢复授权。

安装包未经 Apple 公证。若 macOS 拦截启动，先尝试打开一次，再到「系统设置 → 隐私与安全性」选择「仍要打开」。

## 使用说明

- **启动并计数**。在菜单栏桌宠图标中选择「授权输入监控…」，在「系统设置 → 隐私与安全性 → 输入监控」启用 Wuwa Tappo，回到应用选择「重试监听」。输入监控用于桌宠动作与点击计数。
- **登录和收集**。支持国服通行证及游戏 UID 登录。可以查看账号背包和图鉴，换装、收藏、保存预设、合成、兑换及联机。登录会话保存在系统钥匙串。
- **跟随系统游戏模式**。在「设置 → 游戏模式设置」打开「跟随 macOS 游戏模式」。该功能默认关闭，需要 macOS 14 或更新版本。开启后，桌宠跟随系统状态，桌宠自身的全屏自动切换暂时停用。
- **登录设备**。从旧版升级后，标准版会尝试为缺少设备登记的旧会话补登记本机。首次失败可在「设置 → 查看设备」重试。
- **检查更新**。标准版从本 fork 1.0.7 build 23 起可在「设置 → 检查更新」选择「下载并安装」。下载期间可取消，校验通过后会保存当前状态、替换应用并重启。选择「稍后」后可点「立即更新」重新进入。旧版首次升级需要手动安装。离线版不联网检查更新。

<p align="center">
  <img src="docs/images/settings.png" alt="Wuwa Tappo macOS 1.0.6 的游戏模式设置" width="900">
</p>

## 从源码构建

需要 Xcode Command Line Tools、Python 3.9+ 和 Git。素材以 Git 子模块放在 `vendor/wuwa-tappo-assets/`。递归克隆会一并检出项目锁定的素材版本。首次本地构建前请按[开发指南](docs/开发指南.md#版本与签名)配置签名身份。

```sh
git clone --recurse-submodules https://github.com/dzp62442/wuwa-tappo-mac.git
cd wuwa-tappo-mac
python3 scripts/build-macos.py
open 'dist/Wuwa Tappo.app'
```

已有工作副本在普通克隆后，或拉取了更新素材版本的提交后，可在项目根目录运行 `git submodule update --init --recursive`，再执行上面的构建命令。

所需素材已打入应用包，日常运行无需保留源码或子模块。产物为 `dist/Wuwa Tappo.app` 和 `dist/Wuwa-Tappo-mac-arm64.zip`。运行测试另需 Node.js 22+，无需 `npm install`。

当前运行链路、共享逻辑和历史实现边界见 [架构说明](docs/架构.md)。开发启动统一使用 `scripts/build-and-run.sh`，旧路径继续兼容。

## 致谢与许可

感谢 [Wuwa Tappo 国服](https://download-mc-wuwatappo.kurogames-global.com/download/) 的桌宠、角色美术及界面，感谢 [wuwa-tappo-assets](https://github.com/lliooly/wuwa-tappo-assets) 的素材整理与校验。

本项目是社区维护的非官方移植。原创适配代码和文档采用 [MIT](LICENSE)，原作素材、字体及商标保留各自权利。参见 [第三方说明](THIRD_PARTY_NOTICES.md) 和 [非官方声明](DISCLAIMER.md)。
