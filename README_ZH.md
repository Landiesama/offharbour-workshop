# WoT 载具工坊

**WoT 载具工坊的完整开源代码、发布包与技术论文仓库。**

**作者：Landie Starryfly**

这是一个独立的 Windows 桌面工坊，用于制作、修改和打包 World of Tanks **2.3.1.2 离线客户端**的添加式载具，无需 Blender。

- **[下载 Windows x64 打包版应用](https://github.com/Landiesama/offharbour-workshop/releases/latest/download/WoT_Workshop_20261230_Tool.zip)**
- **[工坊发布页](https://github.com/Landiesama/offharbour-workshop/releases/tag/v20261230)**
- **[TAP 2.0 发布页](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0)**
- **[中英文技术手册](docs/manuals/README.md)**
- **[English README](README.md)**

## 玩家下载（打包版应用）

**Windows x64，直接运行，无需安装 Python 或 Blender。**

### ▶ [下载 WoT_Workshop_20261230_Tool.zip](https://github.com/Landiesama/offharbour-workshop/releases/latest/download/WoT_Workshop_20261230_Tool.zip)

- 大小：**133,186,238 字节**
- SHA-256：`ebbf0010c915a2befb05b4897be8a838cfb16c21b1face49c9bafb640b316415`
- [最新发布页](https://github.com/Landiesama/offharbour-workshop/releases/latest)：查看自检、校验和与发布说明
- [下载与安装说明](docs/Download.md)

1. 下载 ZIP 并解压。
2. 运行 `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`。
3. 首次启动选择界面语言。
4. 在“车辆”页选择自己的 WoT 客户端目录；缺少前置模组时会自动安装。

这是可直接使用的预编译玩家包。源码树、TAP 2.0 发布包和技术手册在相关发布页另行下载。

## 发布内容

| 发布 | 内容 |
|---|---|
| [WoT Vehicle Workshop 2026-12-30](https://github.com/Landiesama/offharbour-workshop/releases/tag/v20261230) | Windows x64 工具 ZIP、自检文件，以及中文/英文技术手册 |
| [TAP 2.0.0「会师三军」](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0) | TAP 2.0 完整安装包、文档与校验和 |

项目源码位于 `main` 分支；2026-12-30 工坊的冻结源码快照标签为 [`source-20261230`](https://github.com/Landiesama/offharbour-workshop/tree/source-20261230)。TAP 2.0 标签同时包含归档的发布工程脚本与公开 TAP 文档。

## 工坊功能

- **载具装配**：使用游戏内组件或导入自己的 3D 模型，保留部件、材质与贴图，调整转轴并整理场景层级。
- **武器与炮塔**：配置单炮塔/多炮塔、火炮、炮口、射界、俯仰、装填与控制角色，并预览运动。
- **装甲与碰撞**：逐面标注装甲，处理防护数据，并为支持的客户端重建装甲/碰撞。
- **机动**：配置底盘、履带、行走机构与机动参数，并预览车辆运动。
- **外观**：分配和转换贴图，制作履带贴图，预览材质。
- **车辆注册**：生成独立车辆 ID、车辆定义、组件条目与图标，保留原车注册表。
- **乘员与内部模块**：布置乘员和内部模块，并绑定其跟随车体、炮塔或火炮。
- **飞机与舰船**：舰船工坊与飞机工坊，覆盖船体/挂点、航行/浮力、舰炮、装甲、乘员/模块，以及直升机/固定翼的旋翼、飞控、起落架等。
- **工程与导出**：保存完整工程，使用内置检查，并导出可安装的模组包。

## 源码与构建

仓库包含工坊应用、179 个测试文件、构建/发布工具、内置前置模组，以及 `核心工具与脚本/` 下的源码构建依赖。

```powershell
py -3.11 -m pip install -r tank_workshop/requirements.txt
py -3.11 -m tank_workshop.app
```

也可直接运行 `启动坦克工坊.cmd`。源码结构、测试与完整构建命令见 [docs/Developer_Guide.md](docs/Developer_Guide.md)。

主要目录：

| 路径 | 内容 |
|---|---|
| `tank_workshop/` | 180 个 Python 源文件、界面、导出器与工程说明 |
| `tests/` | 179 个测试文件 |
| `tools/` | 发布构建、翻译、启动器、音频工具 |
| `tap2.0/build/` | TAP 2.0 发布工程脚本归档 |
| `docs/` | 手册、TAP 2.0 文档、发布说明与开发指南 |

## 文档

- [技术手册（中文/英文）](docs/manuals/README.md)，提供 PDF、DOCX 与 Markdown。
- [工具介绍](docs/Tool_Introduction_EN.md)
- [2026-12-30 发布说明](docs/Release_Notes_ZH.md) · [English release notes](docs/Release_Notes_EN.md)
- [TAP 2.0 安装说明](docs/TAP_2.0_Installation_ZH-EN.md)
- [TAP 2.0 更新日志](docs/TAP_2.0_Changelog_ZH-EN.md)
- [TAP 2.0 载具与整合清单](docs/TAP_2.0_Vehicles_ZH-EN.md)
- [TAP 2.0 概览与构建脚本说明](tap2.0/README.md)
- [开发指南](docs/Developer_Guide.md)

## TAP 2.0 发布

TAP 2.0「会师三军」将 15 个旧包和 150 项生效散件整合为一个 `TankAddonPack_2.0.wotmod`，共 18,926 项资源。完整安装包见 [TAP 2.0.0 发布页](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0)：

- `TAP_2.0_Complete_Install_2.3.1.2.zip` — 812,546,620 字节
- SHA-256：`86c050dc9f49d3dd60b84185d036cbc09c9c7dd83380f9b592905f3a2c2df275`

安装包包含主包、3 个界面 API 包、离线运行库及相关资源，不包含 `account.dat`、密码或存档数据。安装前请备份客户端，并阅读 [安装说明](docs/TAP_2.0_Installation_ZH-EN.md)。

## 说明

- 工坊是独立的 Windows 桌面应用，不需要 Blender。
- 它是装配和打包工具，不是 3D 雕刻工具。
- 导出结果写入新包，不替换已有文件。
- 新载具必须在自己的客户端中实际测试；内置检查不能替代游戏内验证。
- TAP 2.0 是第三方添加内容的整合包。MIT 许可覆盖本项目原创的工坊与发布工程源码；第三方组件遵循各自条款，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 许可

原创源码、测试、构建脚本与文档采用 [MIT License](LICENSE)。第三方工具、运行时与添加式内容遵循各自许可，见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
