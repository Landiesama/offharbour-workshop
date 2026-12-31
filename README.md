# WoT Vehicle Workshop

**Open-source source code, release packages, and technical manuals for the WoT Vehicle Workshop.**

**Author:** Landie Starryfly

A standalone Windows desktop workshop for creating, customizing, and packaging add-on vehicles for the World of Tanks **2.3.1.2 offline** client. No Blender required.

- **[Download the app for Windows x64](https://github.com/Landiesama/offharbour-workshop/releases/latest/download/WoT_Workshop_20261230_Tool.zip)**
- **[Workshop releases](https://github.com/Landiesama/offharbour-workshop/releases/tag/v20261230)**
- **[TAP 2.0 release](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0)**
- **[Bilingual technical manuals](docs/manuals/README.md)**
- **[Chinese README](README_ZH.md)**

## Download the app (players)

**Windows x64 — no Python or Blender installation required.**

### ▶ [Download WoT_Workshop_20261230_Tool.zip](https://github.com/Landiesama/offharbour-workshop/releases/latest/download/WoT_Workshop_20261230_Tool.zip)

- Size: **133,186,238 bytes**
- SHA-256: `ebbf0010c915a2befb05b4897be8a838cfb16c21b1face49c9bafb640b316415`
- [Latest release page](https://github.com/Landiesama/offharbour-workshop/releases/latest) — release checks, checksums and dates
- [Detailed download and installation notes](docs/Download.md)

1. Download the ZIP and extract it.
2. Run `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`.
3. Choose the interface language on first launch.
4. Open the Vehicles page and select your WoT client folder. The bundled prerequisite mods are installed automatically when missing.

This is the prebuilt, ready-to-run player package. The source tree, TAP 2.0 package and technical manuals are additional downloads on the release pages.

## Releases

| Release | Contents |
|---|---|
| [WoT Vehicle Workshop 2026-12-30](https://github.com/Landiesama/offharbour-workshop/releases/tag/v20261230) | Tool ZIP for Windows x64, checkpoint/self-check files, and the Chinese/English technical manuals |
| [TAP 2.0.0 "Three Services United"](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0) | Consolidated TAP 2.0 complete installation package, documentation and checksums |

The source for the project is on the `main` branch. A frozen source snapshot for the 2026-12-30 Workshop is tagged [`source-20261230`](https://github.com/Landiesama/offharbour-workshop/tree/source-20261230). The TAP 2.0 tag also carries the archived TAP release-engineering scripts and public TAP documentation.

## What the Workshop does

- **Build vehicles from parts.** Start from existing game components or import your own 3D models; keep parts, materials and textures, arrange assemblies, adjust pivots and organize the scene hierarchy.
- **Equip and tune weapons.** Set up one or several turrets and guns, muzzles, traverse/elevation limits, reload times and control roles; preview motion and include multi-gun configurations in exports.
- **Shape armor and collision.** Mark armor face by face, work with protection data, and rebuild armor for supported clients.
- **Tune mobility.** Configure chassis, tracks, wheels and mobility parameters and preview movement.
- **Control appearance.** Assign and convert vehicle textures, build track textures and preview materials.
- **Register new vehicles.** Create independent vehicle IDs, definitions, component entries and icons while keeping the original vehicle registry intact.
- **Crew and internal modules.** Place crew and internal modules and bind them to follow their hull, turret or gun.
- **Ships and aircraft.** Ship Workshop (hull/mounts, sailing/buoyancy, naval weapons, armor, crew/modules) and Aircraft Workshop (helicopters, fixed-wing aircraft, rotors, flight controls, landing gear).
- **Package your work.** Save complete projects, review them with built-in checks and export installable packages.

## Source and build

The repository includes the application, the 179-file test suite, the release/builder tooling, bundled prerequisite mods, and the source-build dependencies under `核心工具与脚本/`.

```powershell
py -3.11 -m pip install -r tank_workshop/requirements.txt
py -3.11 -m tank_workshop.app
```

Or run `启动坦克工坊.cmd`. The detailed source layout, test and build commands are in [docs/Developer_Guide.md](docs/Developer_Guide.md).

Key paths:

| Path | Contents |
|---|---|
| `tank_workshop/` | 180 Python source files, UI, exporters, tests helpers and engineering notes |
| `tests/` | 179 test files |
| `tools/` | Release builder, translator, launcher, audio helpers |
| `tap2.0/build/` | Archival TAP 2.0 release-engineering scripts |
| `docs/` | Manuals, TAP 2.0 documentation, release notes and guides |

## Documentation

- [Technical manuals — Chinese and English](docs/manuals/README.md) (PDF, DOCX and Markdown).
- [Tool introduction](docs/Tool_Introduction_EN.md)
- [Release notes 2026-12-30](docs/Release_Notes_EN.md) · [中文发布说明](docs/Release_Notes_ZH.md)
- [TAP 2.0 installation guide](docs/TAP_2.0_Installation_ZH-EN.md)
- [TAP 2.0 changelog](docs/TAP_2.0_Changelog_ZH-EN.md)
- [TAP 2.0 vehicle inventory](docs/TAP_2.0_Vehicles_ZH-EN.md)
- [TAP 2.0 overview and build-script notes](tap2.0/README.md)
- [Developer guide](docs/Developer_Guide.md)

## TAP 2.0 release

TAP 2.0 "Three Services United" consolidates 15 legacy packages and 150 active loose overlays into one `TankAddonPack_2.0.wotmod` with 18,926 resources. The complete installation package is available from the [TAP 2.0.0 release](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0):

- `TAP_2.0_Complete_Install_2.3.1.2.zip` — 812,546,620 bytes
- SHA-256: `86c050dc9f49d3dd60b84185d036cbc09c9c7dd83380f9b592905f3a2c2df275`

The package contains the main mod, the three interface API packages, the offline runtime and related resources. It contains no `account.dat`, passwords or save data. See the [installation guide](docs/TAP_2.0_Installation_ZH-EN.md) before installing and back up the client first.

## Good to know

- Standalone Windows application; no Blender required.
- It is an assembly and packaging tool, not a 3D sculpting tool.
- Exports are written as new packages and do not replace existing files.
- Always test new vehicles in your own client; built-in checks are a guide, not a substitute for in-game verification.
- TAP 2.0 is an aggregate of third-party add-on content. The MIT license covers original Workshop and release-engineering source; third-party components keep their own terms. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

Original source code, tests, build scripts and documentation are released under the [MIT License](LICENSE). Third-party tools, runtimes and add-on content remain subject to their respective licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
