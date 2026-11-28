# 二期候选版构建与回归

本目录基于 T07 含公网双人的单文件试玩包构建二期版本。角色、存档和关卡沿用原稳定 ID。运行时源码的变更见 `patches/phase2.patch`，新增体验记录模块见 `modules/playtest-log.mjs`。每次构建从原包提取基线，应用补丁，再以内容哈希生成可显示的构建号。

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

冻结版的构建号为 `0.2.0-rc.1+8cd3728b4104`；HTML 的 SHA-256 为 `372b2d9c472a5ff83d3f6c509dca4924ff9d6ea19d3ac831120ea782991aa8f3`。可比较生成的 `manifest.json` 与 `retained-manifest.json`。对照版沿用用户单独提供的历史素材，面向内部验收。

## 原创表现候选版

```bash
python3 rebuild.py --base "/path/to/T07-电脑试玩版-含公网双人.html" --profile original --out "/path/to/dist-original"
python3 pack.py --verify "/path/to/dist-original"
python3 qa.py "/path/to/dist-original/index.html"
```

原创候选的预期构建号为 `0.2.0-rc.1+19690ad1147a`，完整文件摘要见 `original-manifest.json`。原创生成器与五首固定编码曲目见 `original/`。可运行 `python3 original/verify.py "/path/to/dist-original/index.html"` 核对成品角色资产、图片、音频与缺失资源。

两种表现使用各自的构建号。房主与客人须使用同一候选；游戏会拒绝不同构建联机。发布网页和下载文件时应使用同一次构建的产物，并记录构建号。

## 复测范围

`qa.py` 直接读取待测 HTML 的模块和配置，执行闯关与存档、镜头与战斗、五首场景音频解码、两端房间行为回归。自动角色操作通过战斗输入接口跑完三关。实体键盘并发、跨真实网络、外放效果及真人重赛意愿另记试玩结果。

在可以访问项目房间服务的环境中，下列命令可选地验证两席入房、准备、输入和结算。线上服务地址是否可达取决于测试网络。

```bash
node tests/room-regression.mjs "/path/to/dist-original/index.html" --live
```

## 受邀外网试玩

封装脚本与部署说明见 [invite/README.md](invite/README.md)。封装器每次创建新的房主卡和加密包；房主卡应保留在 Git 工作树和公开站点以外。
