# WoT 载具工坊开发版操作说明

**船舶工坊更新（2026-12-03）**：主页在坦克／飞机后新增船舶工坊，接入船体、航行浮力、舰载武器、装甲、内部模块和检查导出六步；详细操作及离线归档见 [船舶工坊与版本交付](船舶工坊与版本交付.md)。船舶设计 ZIP 与游戏运行模组分开记录。

**先读 [`验收与操作流程.md`](验收与操作流程.md)**：一份从启动到导出的完整手动流程、已验证明细、明确未完成项与反馈要求。

**碰撞制作更新（2026-12-03）**：[碰撞体完整替换与单包流程](碰撞体完整替换与单包流程.md) 已接入 SDK20200200 的受限三分支写出链。工程逐面意图、实际挂点、本地几何哈希、已制作凸体、根图清理与同车单包合并一起核验。ZBD86 当前整合包由用户报告“测试通过”；该证据与新导出包的离线验证分开记录。

## 启动

双击工作区根目录 `启动坦克工坊.cmd`。本机已安装 Python 3.11、PySide6、PyOpenGL、numpy、Pillow。程序在独立桌面窗口运行。

## 界面语言（2026-12-16）

首次启动先弹出语言选择：简体中文、English、Русский、Français。选择优先写入 `%LOCALAPPDATA%\WoTWorkshop\settings.json`，之后启动直接进入所选语言；该位置不可写时依次回退到 `%APPDATA%\WoTWorkshop`、用户目录 `.wotworkshop`、程序目录 `WoTWorkshop_settings` 或系统临时目录，写偏好失败也不会中断启动。工坊首页右上角的“语言”按钮可重新选择；更改在下次启动时生效。

当前已本地化首次启动提示、工坊首页、工坊壳层、工作台栏、窗口标题与首页相关确认提示。旧编辑器内部面板仍为中文，后续模块可按 `tank_workshop/i18n.py` 的字典格式继续补全；`trs('中文原文')` 即可在非中文界面返回对应译文。

首次启动对话框关闭时会临时关闭 Qt 的“最后一个窗口关闭即退出”，选择语言后主窗口可以正常保持打开。

## 前置模组（2026-12-16）

发行包内置两个前置模组：`tank_workshop/prerequisites/nosecrettanks.wotmod` 与 `offline_limiter_remover.wotmod`，启动时校验内置文件哈希。

客户端目录由用户在车辆页通过“选择客户端目录”自行选择（或首次准备车辆时在弹出的目录对话框中选择），程序不预填、不猜测任何本机路径；选择会记住，并在下次启动时用于前置检查。客户端版本从所选目录的 `version.xml` 自动识别。

程序启动时自动检查 `<客户端>/mods/<版本>/`：缺失的前置会从包内复制安装，已存在或存在 `nosecrettanks (1).wotmod` 这类同名变体时保持原样、不重复安装。未选择客户端时状态栏显示“前置模组：未选择客户端”，不会扫描其他路径。状态显示在主窗口状态栏右下角；车辆页提供“检查并自动安装前置模组”手动入口，修改客户端目录或版本后也会自动复核。

## 当前已实现与验证

- OBJ/MTL/ZIP导入，保留对象、材质、UV、法线；支持负索引和凸多边形三角化。凹多边形应在外部工具先三角化。
- 静态WoT `.model/.visual_processed/.primitives_processed` 读取，含PACKED XML解码接口。当前支持 `BPVTxyznuvtb`；蒙皮格式会明确提示尚未支持。
- 原包PKG/wotmod浏览、筛选和所选资源解包。解包资源需保持包内目录结构。
- 组件分组、父子级、保持世界位置重新绑定、Empty、局部变换。
- 红X/绿Y/蓝Z移动轴，世界/局部轴向切换，Ctrl吸附0.01m。
- Empty轴心编辑可保持子物体世界位置；通过视图菜单切换“部件/仅Empty轴心”。
- 材质AM、normal、GMM、AO贴图；RGB/GA法线布局、Y反转、透明裁切与通道统计。
- 法线/粗糙度/AO诊断视图。BRDF和光照为近似，尚未WoT实机校准。
- 显式通道转换输出RGBA8 DDS，无mipmap；工程保存时打包贴图，重开后恢复。
- 静态WoT资源候选、ZIP_STORED wotmod打包；已编译Python2.7 pyc散件的复制与magic检查。

## Mark_V操作路径

1. 文件 → 导入Mark_V案例。当前样本导入为103个对象、247289个三角形、8个材质。
2. 在场景树多选零件 → 装配与挂点 → 所选建立组件组。组轴心自动居中，零件保持原位。
3. 将组指定为turret/gun等类型。通过Empty或组件组设置武器轴心，场景树支持父子关系查看。
4. 拖动选中对象的红绿蓝轴调整位置；右侧“变换”可输入精确位置、旋转、缩放。
5. 中键或右键拖动旋转，Shift加中键/右键平移，滚轮缩放，F聚焦。
6. 视图菜单切换车库/战斗光照预设。当前仅代表编辑器预设，不代表游戏内画面已一致。
7. 材质面板选择各贴图，明确选择RGB或GA布局，应用后预览。转换按钮输出WoT GA法线、AO G通道、基础GMM。
8. 保存为 `.wotproj` 工程。工程是含JSON、数组及贴图的容器。
9. 导出与验证 → 导出静态模型资源候选。选择父目录后输入ASCII名称，工具创建新目录，包含staging资源、wotmod及candidate_manifest.json。
10. 将候选资源中的 `.model` 重新导入，可核对导出的静态模型和贴图。

## 重要状态区分

当前候选资源包**未包含完整车辆注册与独立武器运行机制**，请勿把它当作成品添加车安装。原版车辆与既有成品未被修改。

- 武器面板保存射界、装填、控制组等制作参数；对应游戏运行模块尚未接通。
- 履带面板保存UV/physical方案参数；动态履带生成和WoT运行适配尚未接通。
- 装甲OBJ支持逐面标注，并可绑定完整物理输入重建 collision/physics/trigger；形体输入按部件局部网格哈希绑定，详见完整替换流程。任意SDK与任意新非凸网格的自动凸分解仍需独立适配。
- 当前不支持网格建模、顶点编辑、拓扑修改。
- 静态导出烘焙作者设定的装配变换，不烘焙临时动作预览。

## 已执行检查

20项核心/导出/材质/原生读回/车辆注册测试通过。真实Qt/OpenGL检查包括Mark_V导入、选择、移动轴鼠标拖动、撤销、4种材质诊断模式；Windows 125% DPI环境下通过。

完整Mark_V候选导出再导入：103对象、247289三角形、缺失贴图0。测试包仍属静态资源候选，并非游戏加载验收。

## 宿主注册链（已接入）

“车辆”面板可选择客户端目录和版本，设置国家后加载目录。当前真实开发客户端英国系目录合并为147辆。选择宿主并使用“生成宿主克隆注册包”，输出独立车辆清单条目、底盘/炮塔组件ID、物理底盘键同步、保留原有注册表以及8张图标（有来源时）。

此功能只写新输出目录；模型、共享火炮和物理继承宿主，尚未将工作台的外部场景绑定进该车辆。尚无游戏加载验收。若客户端已经装有携带相同注册表路径的TAP包，需要在整合阶段合并包，而非并排安装两个冲突包。

实际生成了GB01_Medium_Mark_I宿主克隆测试资源：5份车辆/注册XML、8张图标、单ZIP_STORED包，未安装到游戏。

## 场景绑定车辆候选（已接入）

车辆面板新增“检查四组件与主炮口”和“导出场景绑定车辆候选”。

1. 分别建立一个chassis、hull、turret、gun主组件；可用Empty或带网格节点，并将其余视觉零件放入对应层级。最近的主组件决定所属部件。
2. 主底盘轴心置于世界原点；通过移动子对象调整底盘几何。车体、主炮塔和主炮轴心分别置于装配原点、偏航中心、炮耳。
3. 在主炮组件下建立一个muzzle Empty并定位到炮口。
4. 使用“检查四组件与主炮口”检查未归属零件、额外炮塔、主炮口以及动态履带状态。
5. 选择同国家宿主，点击“导出场景绑定车辆候选”。工具输出四份多材质模型、挂点、车辆定义、图标和单wotmod；各零件位置转为部件局部坐标。

此入口仅支持一个主炮塔和一门主炮，原样保留材质分组。碰撞与物理仍继承宿主；底盘是静态视觉；毁坏/爆炸复用完整视觉；尚无游戏加载验收。Mark_V的两侧炮和机枪需要后续多武器机制适配，当前不应简化其最终结构来伪装完成。

22项自动化测试通过；四组件资源读回验证几何、炮口与挂点，真实GUI烟测通过。

## TAP 导出（已接入）

车辆面板“TAP 导出（数据 wotmod + 机制 pyc）”按场景自动选模式：

1. 单炮塔、单炮、静态履带 → 只出单个 wotmod（`mode=wotmod_only`）。
2. 多炮塔、多炮、非main控制方式或动态履带 → wotmod 加 `res_mods/<版本>/scripts/client/gui/mods/mod_<车名>_workshop.pyc`（`mode=wotmod_with_mechanisms`）。
3. pyc 由嵌入式 Python 2.7 实编译，校验 `03 f3 0d 0a` 魔数，并在 2.7 解释器里导入核对炮塔/火炮数量与装配配置一致。
4. 输出 `tap_manifest.json` 记录模式、机制原因、pyc 哈希与自检结果。

机制模块目前只携带描述数据，`RUNTIME_ADAPTER='none'`，没有游戏内运行适配。

## 多武器格式（按归档 T28MT 路线）

场景绑定导出不再限制单炮塔。装配规则：

1. 底盘、车体各一个；炮塔可多个，炮塔下挂火炮，每门一个 muzzle。
2. 序号 0 为**主炮塔 + 主炮**，由引擎驱动，出 `Turret_01.model`、`Gun_01.model`。
3. 其余炮位并入 `Hull.model` 视觉，关节命名为 `HP_gunJoint_2…`，炮口为 `HP_gunFire_2…`；主炮塔关节仍是 `HP_turretJoint`。
4. 炮塔段写 `<multiGun>`，每管一条 `<gun><gunNode/><gunFire/><position/></gun>`，`position` 为炮口在**主炮塔局部**坐标（炮口世界坐标减炮塔轴心），与归档 `_port_multigun3.py` 一致。
5. 火炮段写 `<multiGunEffects>`，条目数必须等于 `<multiGun>` 条目数；主炮默认 `shot_medium`，副炮默认 `shot_small_auto`，可在武器面板按炮覆写。
6. `turretPositions/turret`、`gunPosition`、`hullPosition` 由各组实际轴心计算写入。
7. 校验：`multiGun` 条数、`multiGunEffects` 条数、炮口归属，任一不符即拒绝导出。

额外炮位的旋转仍由机制模块驱动，`RUNTIME_ADAPTER='none'`；TAP 导出会因此走 `wotmod_with_mechanisms` 并生成 py2.7 pyc。

## Mark_V 快速装配（已实测）

文件 → “Mark_V 快速装配（名称规则）”：按 `bone_turret_NN` / `bone_gun_NN` / `gun_barrel_NN` / `track_*` / `wheel_*` / `bone_mg_v_*` 建层级。当前样本结果：2 个炮塔站、底盘 62 件、车体 25 件（含机枪与舱盖）、8 个机枪件。

- 炮塔 Empty 置于炮塔件包围盒中心；炮耳置于 `bone_gun` 中心；炮口置于炮管沿 +Z 最远端。
- 序号最小者为 `main`，其余 `independent`；默认射界 ±30°、俯仰 −8…+20°、装填 8 s，可在武器面板改。
- 装配后可用“检查全车武器装配”复核；不满足父子级或炮口要求会列出原因。

真实样本端到端结果（客户端 `H:\WOT_DEV`，宿主 `GB01_Medium_Mark_I`）：

- `multiGun`：`HP_gunJoint/HP_gunFire` 位置 `0.034 0.092 1.687`，`HP_gunJoint_2/HP_gunFire_2` 位置 `-2.960 0.092 1.642`（主炮塔局部）。
- `multiGunEffects`：`shot_medium shot_small_auto`，条目数与炮管数一致。
- 四件模型读回：底盘 62 件/51716 三角形，车体 37 件/190968，炮塔 1/1720，主炮 3/2885，合计 **247289**，与源模型一致。
- 输出 366 文件单个 wotmod；碰撞与物理仍继承宿主，尚无游戏加载验收。

## TAP 实测（真实样本）

车辆面板“TAP 导出”现在优先走场景绑定：`provider=scene_bound`，模型、材质、`multiGun` 与车辆注册一起进单包；场景不满足四组件规则时自动退回宿主克隆并记录原因。

Mark_V 实测（`H:\WOT_DEV`，宿主 `GB01_Medium_Mark_I`）：

- `mode=wotmod_with_mechanisms`，原因 `multi_turret:2 / multi_gun:2 / turret_control / gun_control`。
- 单包 **57 个文件**，模型只有 `Chassis / Hull / Turret_01 / Gun_01` 四件。
- 四件读回 62/51716 + 37/190968 + 1/1720 + 3/2885 = **247289** 三角形，与源模型一致。
- `res_mods/2.3.1.2/scripts/client/gui/mods/mod_mark_v_tap_workshop.pyc`，3232 字节，Python 2.7 实编译，导入自检 `turrets=2, guns=2`。
- 修掉一个真 bug：`export_scene_candidate` 内部把局部变量 `geometry` 复用到 XML 元素上，导致 `geometry=False` 失效、包内多出 103 套 `Part_*` 模型（366→57）。

## Havok 面板（只读）

“Havok与装甲”页新增“检查 Havok 文件（只读容器）”。按归档 `tag0_item_resize_study` 的结构读 `TAG0 / SDKV / DATA / TYPE / INDX(ITEM)`：报 SDK 版本、段列表、ITEM 条目数与非零条目、类型号分布、DATA 字节数、SHA256。

本机 22 个真实样本实测：`sdk_version=20200200`，如某车身件 160 条目/159 非零、23 种类型、DATA 246800 字节。

只读容器检查仍返回自身的 `geometry_decoded=false`、`writer_available=false`，该入口不作制作验收。独立的 [完整碰撞流程](碰撞体完整替换与单包流程.md) 提供三分支几何写出、逐面读回和单包合并；以该流程报告判断制作结果。

原因记录：SDK 编辑器内嵌的 `Havok2020CollisionReader` 是 Python 3 高阶字节码，本机 3.11 与 2.7 都无法 unmarshal（`bad marshal data`），所以没有假装接通。

## 履带（按99A/UML已核实通道）

“履带”页两个入口：

1. **应用履带材质名**：把 `track_left/track_right` 组件标成 `track_mat_L_skinned` / `track_mat_R_skinned`。归档记录 WG 不认带编号的 `track_mat_L0_skinned`（紫屏）。
2. **按99A规则转换履带贴图**：输入颜色 `_c`、法线 `_n_n`、遮罩 `_c_a`、AO `_ao_ao`，输出 AM/ANM/AO/GMM。

通道映射（与 `履带材质与滚动/06_UML绿通道翻转与候选决策.md` 一致）：

```
ANM: R = 遮罩, G = 255 - 源法线G, B = 0, A = 源法线R
AM : RGB = 颜色, A = 255
AO : G = AO, R/B = 0, A = 255
GMM: 常量 R=96(G gloss) G=128(metallic) B=0 A=255   ← 调试初值，不是最终高光
```

导出时履带节点单独出 renderSet，标识为 `track_mat_L/R_skinned`，fx 换成 `PBS_tank_uvtransform_skinned.fx`，并写 `alphaTestEnable=true`、`alphaReference=64`、`doubleSided=true`、`g_useNormalPackDXT1=false`。车辆 XML 增加：

```
<tracks><lodDist>MEDIUM_TRACK</lodDist><trackPair><trackPairIdx>0</trackPairIdx>
<leftMaterial>track_mat_L_skinned</leftMaterial><rightMaterial>track_mat_R_skinned</rightMaterial>
<textureScale>1.35</textureScale></trackPair></tracks>
```

Mark_V 实测已写入该段。物理履带（`trackDebris`）不生成；`mode=physical` 仍拒绝导出并说明原因。

## 下一阶段

多武器控制与配置导出；原生蒙皮读取和导出；动态履带；Havok模板受控写回与独立解码验证；WoT车库与战斗对照校准。
