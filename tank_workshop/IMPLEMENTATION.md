# 坦克工坊实施状态

目标：独立桌面 GUI，精简装配工作台，无网格建模。首个综合验收样本为用户指定 Mark_V.zip。

## 固定需求

- 原版 PKG/wotmod 资源浏览、解包；OBJ/MTL/ZIP 导入，保留零件。
- 父子级、逻辑组件、Empty、变换、保持世界位置重绑、修改枢轴。
- WoT x横/y上/z纵坐标；导入轴向由用户明确设置，不按文件扩展名猜测。
- 战斗与车库预览，逐步校准 WoT 材质、装配、蒙皮、动作；基础光照不冒充等效渲染。
- 多武器座、炮塔、火炮和炮口配置；生成与实际运行机制对应的资源和脚本。
- 以99A最终已验收版本为依据，避免继承历史已撤回推断。
- 履带、轮组、蒙皮、材质转换；受击/physics/trigger分别显示。
- OBJ到Havok为正式待实现功能；采用真实TAG0 writer及独立读回，禁止伪文件。
- 无特殊机制单wotmod；需脚本时配套res_mods/<version>，pyc匹配游戏版本。
- 工程保存、检查、候选与实机验收状态明确区分。

## 当前碰撞链路（2026-12-03）

`collision_workflow.py` 将工程逐面意图、实际XML挂点、本地网格哈希、已制作完整固体输入、三分支写出与根图清理串联；`collision_package.py` 对同车原包精确更新，保留其他原成员，审计跨包与loose冲突。GUI在“碰撞”页与最终检查页接入。操作见[碰撞体完整替换与单包流程](碰撞体完整替换与单包流程.md)。

本次支持SDK20200200已核验布局及显式prepared convex输入；任意新非凸网格的自动分解与任意SDK编码不由此声明覆盖。ZBD86现役整合包的实机通过来自用户报告，新导出结果独立验收。下文较早阶段的Havok待办保留为历史状态，以本节为当前状态。

## 当前阶段

独立PySide6/OpenGL应用已建立并交付手动验收。core.py场景与OBJ，exporter.py静态候选/TAP打包，native.py静态WoT读回，materials.py与shaders.py材质通道与近似预览，vehicles.py注册，assembly_export.py四组件与multiGun/tracks，weapons.py多武器检查与预览，tracks.py按99A通道的履带材质，havok.py只读容器检查，tap.py双模式导出，presets.py Mark_V快速装配。

已交付：42项测试、真实GUI烟测（含鼠标移动轴/撤销/4诊断模式/125%DPI）、Mark_V四件读回247289三角形、TAP单包57文件+py2.7 pyc自检、tracks段与track_mat_L/R_skinned、Havok只读检查22样本。未做并在文档标注：游戏加载验收、物理履带、额外炮位运行时适配、OBJ→Havok写出、视口与游戏BRDF一致。手动流程见 验收与操作流程.md。

## 验收顺序

1. Mark_V实际导入、贴图、对象树、选择和视口截图。
2. 多选分组、重绑、Empty轴心修改、动作层级测试。
3. 工程保存再打开，OBJ往返与资源候选导出读回。
4. 原生模型与注册链、TAP包结构与pyc配套。
5. WoT材质与动态履带/武器、Havok读写和游戏对照。

原始资源和已有成品保持不变，所有新代码位于tank_workshop，运行入口为工作区根目录的启动坦克工坊.cmd。
