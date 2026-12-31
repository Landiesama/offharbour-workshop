# TAP 2.0「会师三军」更新日志
# Tank Add-on Pack 2.0 "Three Services United" Changelog

- **版本名 / Release name**：会师三军 / Three Services United
- **版本号 / Version**：2.0.0
- **发布日期 / Date**：2026-12-15
- **客户端 / Client**：World of Tanks 2.3.1.2

---

## 中文更新日志

### 一句话概括

TAP 1.x 是“坦克为主、其它载具分包追加”的阶段；TAP 2.0「会师三军」把**直升机、战斗机、两栖坦克、战列舰**与原有坦克扩展收进同一个 TAP 主包，由多包拼接升级为一套统一交付。

### 相比 TAP 1.x 的核心区别

| 对比项 | TAP 1.x | TAP 2.0「会师三军」 |
|---|---|---|
| 交付形态 | TAP 基础包与 Z10ME 合并包之外，Victory、J5、KV222、ZBD86 等继续以独立包和 loose 补丁叠加 | **15 个载具/玩法包 + 150 项生效散件整合为一个主包**，共 18,926 项资源 |
| 兵种范围 | 以坦克家族为主，空中、海上、两栖内容分散在不同包，安装顺序和覆盖关系容易遗漏 | 统一纳入**空中（武直/战斗机）、陆地（重坦/多炮塔/实验载具）、两栖（ZBD86A）、水面（胜利号战列舰）** |
| 安装与升级 | 多包并存，旧包忘记移除时会冲突、重复覆盖或漏掉注册表 | 只保留一个 TAP 主包；3 个界面 API 保留原包身份；旧包与散件有完整备份与回滚 |
| 胜利号战列舰 | 作为独立玩家包追加，曾需要单独处理炮声特效和共享表 | 原生注册、106 门炮、齐射调度、专属炮声、无边界与水面跟随全部纳入 TAP 2.0 |
| ZBD86A | 独立车包，若从客户端移除而账户仍有记录，会卡同步个人数据 | 车型定义与水面机制进入主包；`KeyError: 21014` / `invID 16` 同步问题已解决 |
| 兼容性 | 共享 `gun_effects.xml` 等路径存在整包互相忽略的风险 | 炮声表以 loose 增量提供，主包与 `Z10ME_TAP` API 等无路径重叠；原生启动零包冲突 |
| 验收 | 各独立包分别验证 | 18,896 项资源逐字节一致、30 张注册表语义一致、安装后有效资源读回、客户端 `HANGAR READY` |

### 四类主力载具介绍

#### 1. 直升机：Z10ME（直-10ME）——“低空猎手”

`Ch_Z10ME` 是中国十级攻击直升机，整备质量约 12,943 kg，车体生命值 1360，标称前进/倒车速度 70 / 23 km/h。

随包保留的专属机制入口包括 `mod_z10me_flight.pyc` 与 `mod_z10me_rotors.pyc`，分别负责飞行与旋翼行为，使直升机在 TAP 2.0 的车辆体系中保持自己的操控与外观动画，而不是只作为普通坦克模型出现。与 TAP 1.x 的 TAP + Z10ME 合并形态相比，2.0 将它正式作为「会师三军」的空中支点，与歼五战斗机、两栖坦克和战列舰同包交付。

#### 2. 战斗机：歼五 J-5（`Ch_J5Ground`）——“贴地飞行的银翼”

歼五在玩家端被改造成可在地面载具框架中操控的战斗机，注册为十级单位。它不是简单替换车壳，而是保留整套飞控与机体细节：

- 副翼、升降舵、方向舵联动；
- 外盖 15% 跟随减速板、天线 Alpha、汽油尾气、中央 HUD 与飞控；
- 当前 2.0 基线中每发 HE 装甲均伤 50、模块伤害 14、AP/APCR 穿深 200 mm、64 发弹夹、1200 发/分，HE 爆炸半径 3 m（玩家端现有 `he_splash` 倍率 2 后运行时溅射半径 6 m）；
- 保留 HE50、全车辆常亮配置（`BATTLE_SPOTTING=false`）。

实际伤害仍按原有穿透、装甲和随机浮动计算。TAP 2.0 将歼五模型、飞控脚本、文本和音效一并整合，不再依赖单独追加包与环境补丁。

#### 3. 两栖坦克：ZBD86A——“从履带到水线的两栖尖兵”

ZBD86A 是中国七级两栖装甲车辆，车重约 10 吨，生命值 1000，前进/倒车极速 64 / 23 km/h。它在 TAP 2.0 中保留完整的 v1.10 水面动力学：

- 实测平均吃水约 1.11 m，使用真实水面采样与浮力积分，不靠直接把模型抬离水面；
- 推进加速度约 0.9 m/s²，低速与静止时转向受限，避免“停在水面原地打转”；
- 前进时船头上仰、倒车时船尾上抬，转弯向内侧横倾，最大目标约 1.5°；
- 保留四点水线、尾部排水、船头水花、尾流与原生水面特效，同时维持原有履带与陆地悬挂逻辑。

在 1.x 时代 ZBD86 是独立车包，容易出现“车包与账户记录分离”的同步故障；2.0 已将其车型、模型、碰撞与水面脚本统一进主包。

#### 4. 战列舰：胜利号 HMS Victory——“移动的侧舷炮台”

HMS Victory 是英国十级战列舰，也是 TAP 2.0 最具代表性的海上载具：

- **火力**：全舰装备 106 门 152 mm 舰炮，左右两舷各 53 门；单舷齐射调度、自动切换就绪甲板、32 秒装填，双击操作窗口为 0.28 秒；
- **炮声**：由真实 SDL/WASAPI 多声部播放录制，近场按可用炮数采用 53 / 40 / 30 / 20 门阶梯，20 门以下保留逐炮原声；远场按 50 / 40 / 30 / 20 档从真实开火炮口均匀采样并保留原生 3D 距离衰减；
- **远场调音**：仅对远场素材使用 180 Hz 低架 +10 dB、3.5 kHz 高架 -6 dB，所有素材共用防削波增益，最终峰值不高于 -1 dBTP；未做离线多轨叠加；
- **专属特效**：补齐 `shot_TW_ad85ee721cfd`，PC/NPC 分别使用 `wpn_large_PC` / `wpn_large_NPC`；同时保留 `tw_victory_salvo023.bnk`、`tw_victory_salvo024.bnk`、`tw_victory_distant024.bnk`；
- **航行与控制**：随包保留浮力水面跟随、船帆、装填 HUD 和炮塔炮口机构；配置为无边界墙 `RB7_ARENA_BOUNDARY_WALLS=false` 与全距离物理 `RB7_FULL_DISTANCE_PHYSICS=true`，避免在边界被卡住或驶出后失去水面支撑；
- **首轮故障修复**：解决 `Native gun effect missing: shot_TW_ad85ee721cfd` 和与其它包共享 `gun_effects.xml` 导致整包被忽略的问题。

#### 5. 其他载具与扩展

除四类主角外，TAP 2.0 还保留 KV222 多炮塔重坦、99A、ZTZ79、E-100 / Yamato、T-90A、Maus 系、AMX 系、Smasher、T28MT、Gustav、Leopard 2A5、Abrams M1 等已注册内容。整合包中共有 26 个实际车辆定义 XML（另含公共炮声表），并保留 42 项额外注册记录，其中包含正式车辆、活动载具与机器人生成变体。

### 升级与修复重点

- 15 个旧载具/玩法包已合并为单一 `TankAddonPack_2.0.wotmod`；
- 150 项 loose 散件（含注册表、模型、材质、音效和脚本）已按实际生效顺序吸收；
- 3 个界面 API（ModsSettings API 1.7.0、ModsList API 1.7.9、Gameface 1.1.6）保留原包；
- `shot_TW_ad85ee721cfd` 原生炮声与三个 Victory 音频银行完整保留；
- 无边界模块、全距离物理和 64 张地图水面目录全部保留；
- 账户、玩家配置和已有 `.disabled` 包不在整合范围，不修改账户存档。

---

## English Changelog

### Summary

TAP 1.x was a stage of a tank-focused package with additional vehicles shipped separately. TAP 2.0 **"Three Services United"** unites the **attack helicopter, fighter aircraft, amphibious tank and battleship** with the existing tank add-ons in one main package.

### Key Differences from TAP 1.x

| Area | TAP 1.x | TAP 2.0 "Three Services United" |
|---|---|---|
| Delivery | Base TAP / Z10ME merged package plus separate Victory, J5, KV222 and ZBD86 packages and loose overlays | **15 vehicle/gameplay packages and 150 active loose overlays merged into one main pack** with 18,926 resources |
| Vehicle domains | Primarily tank families; air, naval and amphibious content spread across separate packages | Unified **air (Z10ME, J-5), land (heavy/multi-barrel/experimental tanks), amphibious (ZBD86A) and naval (HMS Victory)** roster |
| Installation | Multiple packages could conflict or silently override each other | One TAP main package; three APIs retain independent identities; complete backup and rollback |
| HMS Victory | Separate player package requiring individual fixes for gun effects and shared tables | Native registration, 106 guns, broadside scheduler, dedicated gun sounds, no-boundary and water-follow included |
| ZBD86A | Standalone package could cause inventory-descriptor sync failures if removed while the shared account still referenced it | Vehicle definition and water mechanics included; the `KeyError: 21014` / `invID 16` issue is resolved |
| Compatibility | Shared `gun_effects.xml` could cause one package to be ignored | Gun-effects table is a loose overlay; zero package-path conflicts and zero conflicts during native startup |
| Verification | Per-package checks | 18,896 byte-identical resources, 30 semantic registry tables, effective VFS readback and native `HANGAR READY` |

### Main Vehicles

#### 1. Helicopter — Z10ME (`Ch_Z10ME`)

A Chinese tier-10 attack helicopter with approximately 12,943 kg weight, 1360 hull HP and 70 / 23 km/h forward/reverse speed limits. The package retains the dedicated `mod_z10me_flight.pyc` and `mod_z10me_rotors.pyc` entries for flight and rotor behaviour. In TAP 2.0 it forms the air wing alongside the J-5, ZBD86A and HMS Victory.

#### 2. Fighter — J-5 (`Ch_J5Ground`)

A tier-10 fighter adapted to the player vehicle framework. It retains aileron, elevator and rudder control, 15% outer-cover follow for the airbrake, antenna alpha, petrol exhaust, central HUD and flight-control scripts. In the current 2.0 baseline, each HE round deals 50 average armor damage (14 module damage), with AP/APCR, 200 mm penetration, a 64-round magazine, 1200 rounds/min and a 3 m HE blast radius (6 m at runtime with the existing `he_splash` ×2 multiplier). Existing spotting and HE configurations are preserved.

#### 3. Amphibious Tank — ZBD86A (`Ch_ZBD86A`)

A Chinese tier-7 amphibious armoured vehicle of roughly 10 tonnes with 1000 HP and 64 / 23 km/h forward/reverse limits. It preserves the v1.10 water model: about 1.11 m average draft from real surface sampling, approximately 0.9 m/s² acceleration, low-speed steering gating, about +2.76° forward bow-up / -2.35° reverse tail-up pitch, inward roll up to about 1.5°, four-point waterline sampling, wake, spray and native water effects — while keeping the original land suspension logic.

#### 4. Battleship — HMS Victory

A British tier-10 battleship and the centerpiece of the naval side:

- **Armament**: 106 × 152 mm guns, 53 per side, broadside scheduling, automatic next-ready deck selection, 32 s reload and a 0.28 s double-click window.
- **Gun sounds**: recorded through real SDL/WASAPI multi-voice playback; near tiers use 53 / 40 / 30 / 20 guns according to availability, with individual native shots below 20; distant tiers use 50 / 40 / 30 / 20 evenly sampled real muzzle positions with native 3D attenuation.
- **Distant EQ**: 180 Hz low shelf +10 dB and 3.5 kHz high shelf -6 dB, a shared anti-clipping gain and final true peak below -1 dBTP; no offline multitrack summing.
- **Dedicated effect**: `shot_TW_ad85ee721cfd` with `wpn_large_PC` / `wpn_large_NPC`, plus `tw_victory_salvo023.bnk`, `tw_victory_salvo024.bnk` and `tw_victory_distant024.bnk`.
- **Movement and controls**: hydrostatic water-follow, sails, reload HUD and gun mechanisms; `RB7_ARENA_BOUNDARY_WALLS=false` and `RB7_FULL_DISTANCE_PHYSICS=true` prevent boundary trapping and loss of water support.
- **Fixes**: added the missing `shot_TW_ad85ee721cfd` effect and avoided a package-level `gun_effects.xml` conflict.

#### 5. Other Vehicles and Extensions

KV222 multi-barrel heavy tank, 99A, ZTZ79, E-100 / Yamato, T-90A, Maus family, AMX family, Smasher, T28MT, Gustav, Leopard 2A5, Abrams M1 and other registered add-ons are retained. The pack contains 26 actual vehicle definition XMLs (plus the common gun-effects table) and 42 additional registration entries, including formal vehicles, event vehicles and bot variants.

### Upgrade and Fix Highlights

- 15 old vehicle/gameplay packages merged into one `TankAddonPack_2.0.wotmod`;
- 150 active loose overlays absorbed in effective load order;
- ModsSettings API 1.7.0, ModsList API 1.7.9 and Gameface 1.1.6 retained as separate packages;
- the missing `shot_TW_ad85ee721cfd` effect and Victory audio banks included and verified;
- arena-boundary toggle, full-distance physics and the 64-map water catalog preserved;
- accounts, personal settings and existing `.disabled` packages are outside the merge; no account save data is shipped.

### Verification Boundary

All 18,896 resources and 30 shared registry tables were preserved in the merge; the installed VFS matched every resource hash and the native client reached `HANGAR READY` without package conflicts or descriptor errors. Each vehicle still needs its own driving, weapon and battle-balance playtest.
