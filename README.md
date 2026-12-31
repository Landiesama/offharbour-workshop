# WoT Vehicle Workshop

A standalone Windows desktop workshop for creating, customising and packaging vehicles for the WoT offline client. No Blender required.

**Downloads and release notes live in [Releases](https://github.com/Landiesama/offharbour-workshop/releases/latest).**

## What you can do

- **Build vehicles from parts.** Start from components already in the game or import your own 3D models. Keep parts, materials and textures, arrange assemblies, adjust pivots and positions, mirror parts and organise everything in a clear scene hierarchy.
- **Equip and tune weapons.** Set up one or several turrets and guns, muzzles, traverse and elevation limits, reload times and control roles. Preview turret and gun movement, then include multi-gun setups in your export.
- **Shape armour and collision.** Mark armour face by face, work with collision and protection data together, and rebuild the armour of an existing vehicle for supported clients.
- **Tune mobility.** Configure chassis, tracks, wheels and mobility settings, preview the vehicle's movement and prepare the matching game data.
- **Control appearance.** Assign and convert textures for vehicle materials, build track textures and preview them inside the workbench.
- **Register new vehicles.** Create a new vehicle from a host vehicle, generate its definitions, component entries and icons, and keep the original vehicle registry intact.
- **Crew and internal modules.** Place crew members and internal modules and bind them to follow the hull, turret or gun they belong to.
- **Ships and aircraft.** The Ship Workshop covers hulls and mounts, sailing and buoyancy, naval weapons, armour, crew and internal modules, with a live sail deployment preview. The Aircraft Workshop covers helicopters and fixed-wing aircraft, including rotors, flight controls, landing gear and control-surface previews.
- **Package your work.** Save complete projects, review the result with built-in checks and export ready-to-install packages. Simple vehicles can go out as a single mod package; more complex weapon setups can include the supporting files they need.

## A smoother modding workflow

- Save and reopen projects with their settings and textures intact; undo and redo while you work.
- Inspect official packages, browse their contents and unpack only the assets you need.
- Manage installed mods: split combined packages, remove vehicle packages and check for package conflicts.
- Use the built-in checks to catch problems before exporting.
- Choose your own WoT client folder. The Workshop remembers it and checks for the two bundled prerequisite mods automatically, installing them if they are missing.
- Use the whole interface in Simplified Chinese, English, Русский or Français; menus, dialogs, lists and common messages are localised.

## Download and install

1. Open the [latest release](https://github.com/Landiesama/offharbour-workshop/releases/latest).
2. Download `WoT_Workshop_20261230_Tool.zip` and verify it against `SHA256SUMS.txt` if you wish.
3. Extract the ZIP and run `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`.
4. Choose your interface language on first launch.
5. Open the Vehicle tab and select your WoT client folder. Missing prerequisite mods are installed automatically.

## Good to know

- Standalone Windows application — no Blender required.
- It is an assembly and packaging tool, not a 3D sculpting tool. Bring finished models or use existing game parts.
- Exports are written as new packages and do not replace your existing files.
- Always test new vehicles in your own client. The built-in checks are a guide, not a substitute for in-game verification.

## Documentation

- [Tool introduction](docs/Tool_Introduction_EN.md)
- [Release notes](docs/Release_Notes_EN.md)
- [Checksums](docs/SHA256SUMS.txt)

---

*This repository hosts the public releases and documentation for the WoT Vehicle Workshop.*
