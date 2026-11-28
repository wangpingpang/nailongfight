# 二期候选版构建与回归

本目录基于 T07 含公网双人的单文件试玩包构建二期版本。角色、存档和关卡沿用原稳定 ID。运行时源码的变更见 `patches/phase2.patch`，满能提示样式位于 `front/`，新增体验记录模块见 `modules/playtest-log.mjs`。每次构建从原包提取基线，应用补丁，再以内容哈希生成可显示的构建号。

本版沿用原有出招窗口，补齐动作结束边界的按键缓存。满能提示显示本机玩家的实际按键，联机结算后双方可留在同一房间发起下一局。

若需重建 rc.1，可检出 `7562cec8e6256628913366669212664321688c75` 并使用该次提交中的构建命令和清单。

## 输入与环境

| 项目 | 要求 |
|---|---|
| 基线 | 项目已有的 `T07-电脑试玩版-含公网双人.html`，21,957,121 字节，SHA-256 为 `e3baced22fab7fa90989c507c212ee5f56da2986056444df3e154febc3957d16` |
| 构建 | Python 3.10+、Git |
| 成品回归 | Node.js 24、FFmpeg 与 ffprobe；测试命令使用本地模拟的房间服务 |
| 可选联网复测 | 房间集成测试支持 `--live`。单独执行时会创建临时房间，测试结束释放席位 |

使用未经编辑的输入文件；文件需另行取得。输出为可直接用桌面浏览器打开的 `index.html` 及 `manifest.json`。基线若经过聊天软件或编辑器重编码，构建器会显示哈希不匹配。以下在本目录中运行。

## 保留原表现的内部对照版

```bash
python3 rebuild.py --base "/path/to/T07-电脑试玩版-含公网双人.html" --profile retained --out "/path/to/dist-retained"
python3 pack.py --verify "/path/to/dist-retained"
python3 qa.py "/path/to/dist-retained/index.html"
```

冻结版的构建号为 `0.2.0-rc.2+734ec2074a55`；HTML 的 SHA-256 为 `c693400932b9c81dfa5cb1ce25cbbf2a4497fc0be378b2710c81a06ce3ead774`。可比较生成的 `manifest.json` 与 `retained-manifest.json`。对照版沿用用户单独提供的历史素材，面向内部验收。

## 原创表现候选版

```bash
python3 rebuild.py --base "/path/to/T07-电脑试玩版-含公网双人.html" --profile original --out "/path/to/dist-original"
python3 pack.py --verify "/path/to/dist-original"
python3 qa.py "/path/to/dist-original/index.html"
```

原创候选的预期构建号为 `0.2.0-rc.2+c4ae93d8a391`，完整文件摘要见 `original-manifest.json`。原创生成器与五首固定编码曲目见 `original/`。可运行 `python3 original/verify.py "/path/to/dist-original/index.html"` 核对成品角色资产、图片、音频与缺失资源。

两种表现使用各自的构建号。房主与客人须使用同一候选；游戏会拒绝不同构建联机。发布网页和下载文件时应使用同一次构建的产物，并记录构建号。

## 复测范围

`qa.py` 直接读取待测 HTML 的模块和配置，执行闯关与存档、镜头与战斗、动作末帧输入、五首场景音频解码、两端房间状态及同房再战回归。自动角色操作通过战斗输入接口跑完三关。实体键盘并发、跨真实网络、外放效果及真人重赛意愿另记试玩结果。

另可用 Playwright 和 Chromium 对成品的奥义就绪提示进行浏览器专项复测。训练模式通过键盘积攒和消耗能量，房主、客人及同机键位通过可控的 HUD 场景验证。

```bash
python3 tests/ultimate-ready-browser.py "/path/to/dist-original/index.html" --chromium "/path/to/chromium" --samples "/path/to/qa-output"
```

在可以访问项目房间服务的环境中，下列命令可选地验证两席入房、准备、输入和结算。线上服务地址是否可达取决于测试网络。

```bash
node tests/room-regression.mjs "/path/to/dist-original/index.html" --live
```

## 受邀外网试玩

封装脚本与部署说明见 [invite/README.md](invite/README.md)。封装器每次创建新的房主卡和加密包；房主卡应保留在 Git 工作树和公开站点以外。
