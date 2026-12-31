# Download and install the WoT Vehicle Workshop

## Direct player download (Windows x64)

### ▶ [Download WoT_Workshop_20261230_Tool.zip](https://github.com/Landiesama/offharbour-workshop/releases/latest/download/WoT_Workshop_20261230_Tool.zip)

**Ready-to-run packaged application — no Python, no Blender.**

| Item | Value |
|---|---|
| Platform | Windows 10/11 x64 |
| File | `WoT_Workshop_20261230_Tool.zip` |
| Size | 133,186,238 bytes |
| SHA-256 | `ebbf0010c915a2befb05b4897be8a838cfb16c21b1face49c9bafb640b316415` |
| Release page | <https://github.com/Landiesama/offharbour-workshop/releases/latest> |
| Release notes | [Release_Notes_EN.md](Release_Notes_EN.md) · [中文发布说明](Release_Notes_ZH.md) |

The direct link above uses GitHub's `releases/latest/download/` path for the current Workshop release. The [release page](https://github.com/Landiesama/offharbour-workshop/releases/latest) remains the authoritative source for release notes, checksums, dates and additional assets.

## Install

1. Download `WoT_Workshop_20261230_Tool.zip`.
2. Extract the entire ZIP. Keep the `WoT_Workshop_20261230` folder complete; do not move the `.exe` out on its own.
3. Run `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`.
4. Select the interface language on first launch (Simplified Chinese, English, Русский or Français).
5. Open the **Vehicles** page and choose your own World of Tanks 2.3.1.2 client folder.
6. The tool checks the two bundled prerequisite mods (`nosecrettanks.wotmod`, `offline_limiter_remover.wotmod`) and installs them into `<client>\mods\<version>` when they are missing.

Verify the download in PowerShell if desired:

```powershell
Get-FileHash .\WoT_Workshop_20261230_Tool.zip -Algorithm SHA256
```

The result should be:

```text
ebbf0010c915a2befb05b4897be8a838cfb16c21b1face49c9bafb640b316415
```

## Notes

- This is the **tool-only**, prebuilt application package. It contains no sample projects or user data; only the two prerequisite mods are bundled.
- The built-in 43-item frozen self-check covers packaging, GUI/use paths and localisation. It does not replace testing a vehicle in your own game client.
- The Workshop exports new packages and does not overwrite existing files. Back up the client before testing modified vehicles.
- The optional **TAP 2.0** add-on package is a separate release: [TAP 2.0.0](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0).
- Technical manuals (86-page Chinese edition and 93-page English edition) are available from [docs/manuals](manuals/README.md) and as assets on the workshop release page.

## 中文速览

### ▶ [下载 WoT_Workshop_20261230_Tool.zip](https://github.com/Landiesama/offharbour-workshop/releases/latest/download/WoT_Workshop_20261230_Tool.zip)

- 这是**预编译的玩家工具包**，Windows x64，无需 Python 或 Blender。
- 解压后运行 `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`。
- 选择语言，然后在“车辆”页选择自己的 WoT 2.3.1.2 客户端目录；缺失的前置模组会自动安装。
- 发布页与校验和：<https://github.com/Landiesama/offharbour-workshop/releases/latest>
- TAP 2.0 是独立的可选载具整合包：[TAP 2.0.0](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0)。
- 中英文技术手册见 [docs/manuals](manuals/README.md)。
