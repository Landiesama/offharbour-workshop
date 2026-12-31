# Developer guide

This repository contains the source code for the WoT Vehicle Workshop, the build/release tools, the test suite, bundled runtime dependencies, and the public release documentation. The Workshop is a standalone Windows desktop application for assembling, reviewing and exporting add-on vehicles for the World of Tanks **2.3.1.2 offline** client. It does not require Blender.

## Requirements

- Windows 10/11 x64.
- Python **3.11** for the Workshop application.
- A source checkout plus the dependencies listed in `tank_workshop/requirements.txt`.
- For source builds: PyInstaller, listed in `requirements-dev.txt`.
- A local, legally obtained World of Tanks 2.3.1.2 client for using the Workshop; the client is not part of this repository.

The source build uses two bundled upstream components:

- `核心工具与脚本/02_核心工具/python27_embed/` — embedded Python 2.7 runtime used for legacy package/bytecode work.
- `tools/audio/` — wwiser and vgmstream command-line tools for audio inspection/conversion.

## Run from source

```powershell
py -3.11 -m pip install -r tank_workshop/requirements.txt
py -3.11 -m tank_workshop.app
```

Alternatively, run `启动坦克工坊.cmd` from the repository root. On first launch, choose the interface language; then select your WoT client folder on the Vehicles page. The two bundled prerequisite mods under `tank_workshop/prerequisites/` are checked and installed into `<client>\mods\<version>` when missing.

The waterline annotation helper can be started with `启动吃水线标注.cmd`:

```powershell
py -3.11 -m tank_workshop.waterline_marker
```

## Tests

The test suite uses `unittest`. From the repository root:

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
py -3.11 -B -m unittest discover -s tests -p 'test_workshop_*.py'
```

There are additional aircraft/audio/flight tests that do not start with `test_workshop_`; run a more general discovery if needed:

```powershell
py -3.11 -B -m unittest discover -s tests -p 'test_*.py'
```

Some research-era tests depend on local fixtures, the WoT client, or historical packages. The 2026-12-30 manual, section 10.3, records two pre-existing test-hygiene issues (`test_workshop_victory_oh2` and `test_workshop_delivery`). The frozen release self-check is a separate 43-item check.

## Build the workshop release

```powershell
py -3.11 -m pip install -r requirements-dev.txt
py -3.11 -B tools/build_workshop_release.py --build
```

The build script creates a dated release tree under `artifacts/workshop_release_20261230/` (ignored by Git) and outputs the onedir package `WoT_Workshop_20261230/`. It collects:

- all files under `tank_workshop/` (excluding caches and `.pyc` files);
- `核心工具与脚本/02_核心工具/python27_embed/` and `bw_pack5.py`;
- `tools/audio/`;
- the launcher and Frozen dependencies declared by the build contract.

The release self-check can be run from the built executable:

```powershell
WoT_Workshop_20261230/WoT_Workshop_20261230.exe --release-check REPORT.json
```

The build script and its generated `build_report.json` / `release_check.json` are the authoritative build evidence for a specific output. Do not assume an old report applies to a new build.

## Source layout

| Path | Contents |
|---|---|
| `tank_workshop/` | Workshop application: 180 Python source files, UI, scene/editor modules, exporters, translation catalogue, bundled prerequisite mods, collision inputs, and detailed Chinese engineering notes |
| `tests/` | 179 test files covering UI, vehicle setup, export, collision, ships, aircraft, localisation and regression checks |
| `tools/` | Release builder, translator, launcher, audio helpers, and the Havok-armor editor launcher |
| `核心工具与脚本/02_核心工具/` | `bw_pack5.py` and the trimmed Python 2.7 embedded runtime required by the source build |
| `tap2.0/build/` | Archival TAP 2.0 release-engineering scripts |
| `docs/` | Tool introduction, release notes, TAP 2.0 documentation, bilingual technical manuals and this guide |

More detailed engineering notes are in `tank_workshop/README.md`, `tank_workshop/IMPLEMENTATION.md`, and the related Markdown files in `tank_workshop/` (in Chinese).

## TAP 2.0

The prebuilt TAP 2.0 complete installation package is published as a GitHub Release asset, not committed to Git (the package is about 812 MB). See [`tap2.0/README.md`](../tap2.0/README.md) for the asset name, checksum and public documentation.

The scripts under `tap2.0/build/` are preserved for audit. They are not a clean-checkout, one-command build: they expect the original workspace layout (for example `H:/WOT_PLAYER`), local input mods, Bandizip for some split archives, and generated audit artifacts. Adapt those paths before running them elsewhere.

## Validation scope and known limits

- The application is a data/assembly tool. Its built-in and release checks do not replace in-game testing.
- The 2026-12-30 tool release reports 43/43 frozen self-check items. The manuals distinguish frozen/desktop validation from game loading and in-battle/test-flight evidence.
- Some legacy code retains development-path defaults. The current user-facing Workshop takes the client folder from the user's selection; historical scripts may still default to old paths.
- Third-party tools, game content and add-on assets remain under their own terms. See [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).

## Manuals

The full Chinese and English technical manuals are in [`docs/manuals/`](manuals/README.md), with PDF, DOCX and Markdown editions.
