# TAP 2.0 "Three Services United"

**Release:** 2.0.0  
**Client:** World of Tanks 2.3.1.2  
**Release date:** 2026-12-15

TAP 2.0 consolidates the former TAP 1.x add-on tank pack and the separately delivered Z10ME helicopter, J-5 aircraft, HMS Victory battleship, KV222, ZBD86A and other add-on content into a single main package. It brings 15 legacy packages and 150 active loose overlays into one `TankAddonPack_2.0.wotmod` with 18,926 resources. Three interface API packages keep their original identities.

## Download

The complete installation package is attached to the [TAP 2.0.0 release](https://github.com/Landiesama/offharbour-workshop/releases/tag/tap-2.0.0):

- `TAP_2.0_Complete_Install_2.3.1.2.zip` — 812,546,620 bytes  
  SHA-256: `86c050dc9f49d3dd60b84185d036cbc09c9c7dd83380f9b592905f3a2c2df275`

The complete package contains the main `.wotmod`, the three API packages, the offline runtime and related resources. It contains no `account.dat`, passwords, or save data.

The release also carries:

- `TAP_2.0_Docs_ZH-EN.zip` — public bilingual documentation bundle
- `TAP_2.0_SHA256SUMS.txt` — checksums for the installation package and documentation bundle

Public documentation:

- [Installation guide (ZH/EN)](../docs/TAP_2.0_Installation_ZH-EN.md)
- [Changelog (ZH/EN)](../docs/TAP_2.0_Changelog_ZH-EN.md)
- [Vehicle and integration inventory (ZH/EN)](../docs/TAP_2.0_Vehicles_ZH-EN.md)

## Build scripts

`tap2.0/build/` preserves the release-engineering scripts used to assemble, verify, package and deploy TAP 2.0. They are provided for audit and reproducibility work, not as a one-command clean-checkout build: they expect the original workspace layout (including a local World of Tanks client at `H:/WOT_PLAYER`), local mod inputs, Bandizip on some packaging paths, and the generated audit artifacts. Adapt those paths before running them elsewhere.

The main package identity and resource counts come from the source scripts: `build.py`, `build_bundle.py`, `build_discord.py`, `build_discord_20mb.py`, `verify_*.py`, and related files.

## Third-party content

TAP 2.0 is an aggregate add-on package. It includes third-party API packages, offline-runtime components, add-on vehicles, textures, audio content and other resources that remain the responsibility of their original authors. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md). The MIT license in this repository covers original Workshop and release-engineering source, not those third-party components.

## Verification scope

The release documentation records full-package CRC checks, 18,926 effective resource hashes, registry identity/ID checks, client loading and `HANGAR READY`. Driving, weapons, water behavior and battle balance still need per-vehicle testing; the package does not claim a complete live-battle certification.
