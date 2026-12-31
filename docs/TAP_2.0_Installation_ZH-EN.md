# TAP 2.0「会师三军」安装说明
# Tank Add-on Pack 2.0 "Three Services United" Installation Guide

> 版本 / Release: **TAP 2.0「会师三军」 / Tank Add-on Pack 2.0 "Three Services United"**  
> 客户端 / Client: **World of Tanks 2.3.1.2**  
> 主包 / Main package: `TankAddonPack_2.0.wotmod`（version `2.0.0`）  
> 发布包 / Package: `TAP_2.0_Complete_Install_2.3.1.2.zip`（812,546,620 字节）  
> SHA-256: `86c050dc9f49d3dd60b84185d036cbc09c9c7dd83380f9b592905f3a2c2df275`  
> 下载 / Download: <https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0>

---

## 中文安装说明

### 1. 版本定位

TAP 2.0「会师三军」把原先分散安装的 TAP 1.x 载具包、武直、歼五、胜利号、KV222、ZBD86A 等资源整合为一个主包。覆盖空中、陆地、两栖和水面四类载具：

- **直升机**：Z10ME（`Ch_Z10ME`）
- **战斗机**：歼五 J-5（`Ch_J5Ground`）
- **两栖坦克**：ZBD86A（`Ch_ZBD86A`）
- **战列舰**：胜利号 HMS Victory（`HMS_Victory`）
- 以及 KV222、99A、ZTZ79、E-100 / Yamato、T-90A、Maus 系、AMX 系等其余已注册附加载具

### 2. 安装前准备

1. **退出 World of Tanks 客户端**，确认进程已结束。
2. 备份以下内容：
   - `mods\2.3.1.2\`
   - `res_mods\2.3.1.2\`
   - `scripts\client\gui\mods\offhangar2\config.json`
   - `audioww\audio_mods.xml`
3. 从旧版 TAP 1.x / 独立载具包升级时，先移除已被 TAP 2.0 吸收的 15 个旧包，并移出已写入主包的 150 项散件；完整名单见 [载具与整合清单](TAP_2.0_Vehicles_ZH-EN.md) 与 `deployment.json`。不要把旧 `Z10ME_TAP.wotmod`、`Workshop_HMS_Victory_Player_*.wotmod`、`Workshop_KV222_Player_Test.wotmod`、`zz_Workshop_J5_Player_HE50.wotmod`、`Ch_ZBD86A.wotmod` 与新包并排放置。

### 3. 安装步骤

1. 将完整安装 ZIP 中的 `mods\`、`res_mods\` 目录合并到你的 `2.3.1.2` 客户端根目录。
2. 保留 `mods\2.3.1.2\TankAddonPack_2.0.wotmod` 为**唯一 TAP 主包**。
3. 随 ZIP 提供的 3 个界面 API 包保持独立身份，不合并进 TAP 主包：
   - `han_izeberg.modssettingsapi_1.7.0.wotmod`
   - `han_poliroid.modslistapi_1.7.9.wotmod`
   - `han_net.openwg.gameface_1.1.6.wotmod`
4. 完整 ZIP 自带的离线运行库、商店资源和配置文件仅作为兼容交付。若你的客户端已有自己的 `offhangar2\config.json`，**请合并配置键，不要直接覆盖个人设置**。
5. 安装完成后启动客户端，在车库确认：
   - 日志出现 `TankAddonPack_2.0.wotmod` 已加载；
   - 无 `conflicting with` 整包冲突；
   - 最终出现 `HANGAR LOADING STATE: HANGAR READY`；
   - 无 `cannot rebuild descriptor` 或 `KeyError: 21014`。

### 4. 账户、载具获取与保存

安装 ZIP **不包含 `account.dat`、密码或存档数据**，不会覆盖账户。新账户请通过客户端原有商店/载具入口获取车辆。若共享账户中保留了某个当前客户端没有的车型，启动会因 `KeyError` 卡在同步个人数据；此时应安装对应车型定义，不要直接删除账户记录。

### 5. 回滚

安装前请备份 `mods\2.3.1.2\`、`res_mods\2.3.1.2\`、`scripts\client\gui\mods\offhangar2\config.json` 与 `audioww\audio_mods.xml`。回滚时退出客户端，删除 `mods\2.3.1.2\TankAddonPack_2.0.wotmod`，恢复上述备份，并根据需要删除 `data.wgpdc` 后重新启动。完整安装包内的 `deployment.json` 记录了整合前的成员清单，可作为核对依据。回滚不会修改账户。

### 6. 验证范围

已完成：全包成员 CRC、18,926 项有效资源哈希、30 张共享注册表记录与 ID、账户/配置保留、原生客户端主包加载及车库就绪检查。逐车驾驶、武器操作与实战平衡仍需按车型分别体验。

---

## English Installation Guide

### 1. What This Release Is

TAP 2.0 "Three Services United" consolidates the formerly separate TAP 1.x vehicle pack, attack helicopter, J-5 fighter, HMS Victory battleship, KV222, ZBD86A and related modules into one main package. It covers four kinds of vehicles:

- **Helicopter**: Z10ME (`Ch_Z10ME`)
- **Fighter aircraft**: J-5 (`Ch_J5Ground`)
- **Amphibious tank**: ZBD86A (`Ch_ZBD86A`)
- **Battleship**: HMS Victory (`HMS_Victory`)
- Plus KV222, 99A, ZTZ79, E-100 / Yamato, T-90A, Maus-family, AMX-family and other registered add-on vehicles.

### 2. Before You Install

1. **Exit World of Tanks** and make sure the client process has stopped.
2. Back up:
   - `mods\2.3.1.2\`
   - `res_mods\2.3.1.2\`
   - `scripts\client\gui\mods\offhangar2\config.json`
   - `audioww\audio_mods.xml`
3. When upgrading from TAP 1.x or separate vehicle packages, first remove the 15 absorbed legacy packages and the 150 loose overlays now contained in the main pack. See [Vehicle and Integration Inventory](TAP_2.0_Vehicles_ZH-EN.md) and `deployment.json` for the complete list. Do not place old `Z10ME_TAP.wotmod`, `Workshop_HMS_Victory_Player_*.wotmod`, `Workshop_KV222_Player_Test.wotmod`, `zz_Workshop_J5_Player_HE50.wotmod` or `Ch_ZBD86A.wotmod` alongside the new main pack.

### 3. Installation

1. Merge the `mods\` and `res_mods\` directories from the complete installation ZIP into the root of your World of Tanks 2.3.1.2 client.
2. Keep `mods\2.3.1.2\TankAddonPack_2.0.wotmod` as the **only TAP main package**.
3. Keep the three interface API packages supplied with the ZIP separate; they retain their original identities:
   - `han_izeberg.modssettingsapi_1.7.0.wotmod`
   - `han_poliroid.modslistapi_1.7.9.wotmod`
   - `han_net.openwg.gameface_1.1.6.wotmod`
4. The offline runtime, shop resources and configuration bundled in the complete ZIP are supplied for compatibility. If your client already has its own `offhangar2\config.json`, **merge the relevant keys instead of overwriting your personal settings**.
5. Start the client and check the hangar/log:
   - `TankAddonPack_2.0.wotmod` loads successfully;
   - no package-level `conflicting with` entries appear;
   - `HANGAR LOADING STATE: HANGAR READY` is reached;
   - no `cannot rebuild descriptor` or `KeyError: 21014` appears.

### 4. Account, Vehicles and Saves

The installation ZIP **does not contain `account.dat`, passwords or save data** and does not overwrite accounts. New accounts obtain vehicles through the client's existing shop/vehicle entry points. If a shared account references a vehicle definition missing from the current client, startup may stall on personal-data synchronization with a `KeyError`; install the matching vehicle definition instead of deleting the account record.

### 5. Rollback

Before installation, back up `mods\2.3.1.2\`, `res_mods\2.3.1.2\`, `scripts\client\gui\mods\offhangar2\config.json` and `audioww\audio_mods.xml`. To roll back, exit the client, delete `mods\2.3.1.2\TankAddonPack_2.0.wotmod`, restore those backups, and remove `data.wgpdc` if needed before restarting. The `deployment.json` in the complete package records the pre-merge member inventory for checking. Rollback does not modify account data.

### 6. Verification Scope

Verified: archive CRC, 18,926 effective resource hashes, shared registry records and IDs across 30 tables, account/config preservation, and native client loading through `HANGAR READY`. Driving, weapon handling and battle balance still need per-vehicle gameplay testing.
