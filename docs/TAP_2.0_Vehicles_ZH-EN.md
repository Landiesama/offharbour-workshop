# TAP 2.0「会师三军」载具与整合清单
# Tank Add-on Pack 2.0 "Three Services United" Vehicle & Integration Inventory

配套文档：[安装说明 / Installation Guide](TAP_2.0_Installation_ZH-EN.md) · [更新日志 / Changelog](TAP_2.0_Changelog_ZH-EN.md)

本版以当前PLAYER的TAP1.7/Z10ME及追加包实际生效资源为基线，15个旧包归并为TAP2.0主包，3个通用API保留原包身份。

## 吸收的旧包

- Ch_ZBD86A.wotmod
- he_boost.wotmod
- he_splash.wotmod
- mausekonig_gun.wotmod
- nosecrettanks (1).wotmod
- offhangar2-map-commands.wotmod
- offhangar2-skinrestore.wotmod
- offline_limiter_remover.wotmod
- R900_Stats.wotmod
- TankAddonBalance.wotmod
- vehselcmp.wotmod
- Workshop_HMS_Victory_Player_20261215.wotmod
- Workshop_KV222_Player_Test.wotmod
- Z10ME_TAP.wotmod
- zz_Workshop_J5_Player_HE50.wotmod

## 额外注册项

下列42项含正式载具、活动及机器人变体，属于原有注册内容的完整保留，并非宣称42辆全部完成本轮玩法实测。

| 国家 | 注册名 | ID |
|---|---|---:|
| china | ZTZ_79 | 500 |
| china | Ch57_BZT_70_R | 900 |
| china | Cn99A | 21010 |
| china | Ch_Z10ME | 21012 |
| china | Ch_J5Ground | 21013 |
| china | Ch_ZBD86A | 21014 |
| france | F17_AMX_13_90_LS_BOT | 6228 |
| france | F71_AMX_30_prototype_LS_BOT | 6540 |
| france | F73_M4A1_Revalorise_LS_BOT | 6535 |
| france | F74_AMX_M4_1949_LS_BOT | 6536 |
| france | F82_AMX_M4_Mle1949_Ter_LS_BOT | 6541 |
| france | F83_AMX_M4_Mle1949_Bis_LS_BOT | 6537 |
| france | F110_Lynx_6x6_LS_BOT | 6200 |
| france | Char_2C_Champagne | 900 |
| france | AMX_Dracula | 901 |
| france | F134_ARL_Projet_F | 902 |
| germany | E100_Mini | 500 |
| germany | E100_Porsche | 501 |
| germany | Gustav | 502 |
| germany | Leopard_2A5 | 503 |
| germany | Groundtank | 504 |
| germany | G56_E-100_Yamato | 560 |
| uk | HMS_Victory | 6006 |
| usa | T92_Squared | 500 |
| usa | Abrams_M1 | 510 |
| ussr | MS-10 | 502 |
| ussr | R40_T-54_LS_BOT | 6221 |
| ussr | R171_IS_3_II_LS_BOT | 6222 |
| ussr | R77_KV2_Mosquito_LS_BOT | 6000 |
| ussr | R20_T-44_LS_PLAYER | 6223 |
| ussr | R1020_T-44_SM_SCC | 404 |
| ussr | R1115_IS-3_auto_SM_SCC | 405 |
| ussr | R1230_Object_432U_SM_SCC | 406 |
| ussr | R1228_KR_1_SM_SCC | 407 |
| ussr | R1230_Object_432U_enemy_SM_SCC | 408 |
| ussr | R900_Object_279 | 500 |
| ussr | Mausekonig | 501 |
| ussr | T90A | 503 |
| ussr | Smasher | 504 |
| ussr | T28MT | 505 |
| ussr | Custom_MS1Maus | 6228 |
| ussr | KV222 | 6226 |

## 验收

- 18,896项资源整合前后逐字节一致；30张共享注册表记录与ID语义一致。
- 安装后18,926项有效资源哈希一致。
- 完整ZIP共3,873个发布文件，CRC与逐成员哈希通过。
- 原生客户端主包加载、HANGAR READY通过，无包冲突/库存描述符失败。
- 保留Victory炮声专有特效、三个Victory音效bank、J5/Z10音效、无边界与全距离物理配置。
- 本轮没有逐辆进行驾驶、武器、水面及旧车全流程实测。

## 回滚

退出客户端，删除 `mods\2.3.1.2\TankAddonPack_2.0.wotmod`，恢复安装前备份的 `mods`、`res_mods`、`offhangar2\config.json` 与 `audioww\audio_mods.xml`，然后重新启动客户端。完整安装包内的 `deployment.json` 可作为整合前成员清单参考。回滚不会修改账户。

