<!-- COVER -->
# WoT Vehicle Workshop Technical Manual

## The Complete Workflow from Part Assembly and Cross-Game Model Transfer to Collision and Flight Adaptation

**Version**: 2026-12-30  
**Baseline**: WoT 2.3.1.2 / offhangar2; WoT_Workshop_20261230 release  
**Author**: Landie Starryfly  
**Compiled by**: WoT Vehicle Workshop Documentation Group (workspace archive curation)  
**Document ID**: WOT-WS-TM-20261230-EN  

<!-- BODY -->
<!-- PAGEBREAK -->

**Abstract**

This manual takes the WoT 2.3.1.2 offline environment and offhangar2 as its baseline and consolidates the workspace's source code, tests, release checks, technical archives, and research records into a complete technical documentation set for implementers. It is organized around seven main lines — add-on vehicles, external model import, multi-turret/multi-gun vehicles, cross-game model transfer, armor and Havok collision, ships and multiple main guns, and helicopters and fixed-wing aircraft — and for each line describes the input conditions, production steps, data contracts, exports, validation levels, and known boundaries. The material basis includes the 180 Python source files and 179 test files of `tank_workshop`, 393 technical archive documents, 1,731 session archive records, and the 43 frozen self-check records of the 2026-12-30 release build; the 2026-12-30 frozen build reports 43/43 automated checks, and the catalogue used for localization contains 2,714 strings and 177 templates. The manual emphasizes that five classes of evidence — candidate output, offline validation, frozen-build self-check, game loading, and in-battle runtime — must be recorded separately, and it distinguishes candidate artifacts, offline file-level validation, frozen-build self-checks, hangar loading, and in-battle runtime evidence. For multi-turret configurations, the three-branch Havok data, cross-game import, ship operation, and flight-control adaptation, it delineates the boundary between the current implementation state and further runtime adaptation. The main conclusion is that the add-on tank data chain, the conversion of external models into WoT static parts, the restricted Havok writeback chain, ship design engineering, and the helicopter/fixed-wing editing interfaces have formed operable workflows, while the complete in-game runtime semantics of multi-turret and flight behavior still depend on independent offline runtime modules, and descriptive data or preview effects must not be equated with in-game behavior.

**Keywords:** WoT 2.3.1.2; offhangar2; add-on vehicle; OBJ/ZIP import; World of Warships; War Thunder; Havok; multi-turret; multi-gun; multi-barrel; ship; helicopter; fixed-wing

<!-- PAGEBREAK -->

**Contents**

<!-- TOC -->
- **Chapter 1 Introduction**
  - 1.1 Background and Problem
  - 1.2 Document Scope and Baseline
  - 1.3 Sources and Method
  - 1.4 Terminology and Abbreviations
  - 1.5 Reading Paths for the Manual
- **Chapter 2 System Architecture and Data Model**
  - 2.1 Layered Structure of the Workshop
  - 2.2 Scene, Project, and Coordinate Conventions
  - 2.3 Four-Level Vehicle Mounting Chain and Paired Equalities
  - 2.4 File Formats and Hard Constraints
  - 2.5 Input and Output Chains
- **Chapter 3 Add-on Tank Creation Workflow**
  - 3.1 Definition and Routes of Add-on Vehicles
  - 3.2 Environment and Prerequisites
  - 3.3 Step 1: Determine Vehicle Identity and Host Base
  - 3.4 Step 2: Choose the Model Source
  - 3.5 Step 3: Assembly, Hierarchy, and Pivots
  - 3.6 Step 4: Vehicle Registration, Scene Binding, and TAP Export
  - 3.7 Step 5: Deployment and Acceptance
  - 3.8 Typical Failures and Troubleshooting
  - 3.9 Case: Minimal Axis UV Test
  - 3.10 Current Capability Matrix
- **Chapter 4 Custom Model Import and Tank Creation Workflow**
  - 4.1 Import Objects and Capability Boundaries
  - 4.2 Direct Import Steps Inside the Workshop
  - 4.3 Scale, Pivot, and Rigid Assembly Rules
  - 4.4 Blitz / Third-Party Three-Part Import Route
  - 4.5 Material, UV, and Normal Import Specification
  - 4.6 Animation and Blender FBX Extension Route
  - 4.7 Case: Mark_V End-to-End
  - 4.8 Import Quality Checklist
- **Chapter 5 Multi-Turret and Multi-Barrel Tank Creation Workflow**
  - 5.1 The "Multi-Turret" Boundary in the WoT Data Model
  - 5.2 Current Multi-Turret Assembly and Export in the Workshop
  - 5.3 Multiple Barrels in One Turret: Data Package + Offhangar2 5.24 Independent Runtime
  - 5.4 Extra Turrets: The T28MT-Style Offline Runtime Route
  - 5.5 Multi-Turret Scene Checklist
  - 5.6 Multi-Turret/Multi-Barrel Capability Matrix
- **Chapter 6 World of Warships and War Thunder Tank Import Workflow**
  - 6.1 Shared Principles and Delivery Forms
  - 6.2 World of Warships (WoWS) Import into WoT Workflow
  - 6.3 War Thunder Tank Import into WoT Workflow
  - 6.4 Common Acceptance Checklist for Cross-Game Import
- **Chapter 7 Armor and Havok Collision Workflow**
  - 7.1 Shared-Source Relationship of Armor, Hit Geometry, and Silhouette
  - 7.2 Armor Annotation and Geometry Preparation
  - 7.3 Binding the Physics Input Recipe
  - 7.4 Three-Branch Havok Export and Root Graph Cleanup
  - 7.5 Same-Vehicle Single-Package Merge and Conflict Conventions
  - 7.6 Verification, Deployment, and Evidence
  - 7.7 Common Problems
  - 7.8 Armor and Havok Production Checklist
- **Chapter 8 Ships and Multi-Main-Gun Workflows**
  - 8.1 The Ship Workshop's Six-Step Design Chain
  - 8.2 Ship Data Model and Configuration Fields
  - 8.3 Instance: HMS Victory Project
  - 8.4 Multi-Main-Gun and Salvo Runtime Mechanisms
  - 8.5 Ship Multi-Main-Gun Production Workflow
  - 8.6 Ship/Multi-Main-Gun Capability Matrix
  - 8.7 Ship Production Checklist
- **Chapter 9 Helicopter and Fixed-Wing Aircraft Workflows**
  - 9.1 Current Scope of the Aircraft Workshop
  - 9.2 Helicopter Production Workflow
  - 9.3 Fixed-Wing Workflow
  - 9.4 Aircraft Workflow Capability Matrix
  - 9.5 Aircraft Checklist
- **Chapter 10 Validation, Release, and Engineering Boundaries**
  - 10.1 Five-Level Evidence Model
  - 10.2 Release Build Chain
  - 10.3 Testing and Regression
  - 10.4 Localization Architecture and Current UI Languages
  - 10.5 Current Technical Debt and Boundaries
  - 10.6 Archive Governance Recommendations
- **Chapter 11 Conclusion**
- **References**
- **Appendix A Key Commands and Entry-Point Index**
- **Appendix B Scenario Checklists (Summary)**
  - B.1 Add-on Tanks
  - B.2 External Model Import
  - B.3 Multi-turret/Multi-barrel
  - B.4 Cross-game Import (WoWS/WT)
  - B.5 Armor and Havok
  - B.6 Ships/Multiple Main Guns
  - B.7 Helicopters/Fixed-Wing
- **Appendix C Workspace Archive Map**
<!-- /TOC -->

<!-- PAGEBREAK -->

# Chapter 1 Introduction

## 1.1 Background and Problem

A WoT vehicle is not a single indivisible mesh file; it is a multi-level rigid assembly composed of data sections such as `chassis`, `hull`, `turrets`, and `guns`. Vehicle definitions are stored in `item_defs/vehicles/<nation>/<vehicle>.xml`, visual resources in `vehicles/<nation>/<vehicle>/normal/lod0/`, and collision and hit resources are associated through `collision(_client)/*.havok` and `.model`. Each part's world position is jointly determined by `hullPosition`, `turretPositions[0]`, and `gunPosition` in the XML and by rigid mount points internal to the model such as `HP_turretJoint`, `HP_gunJoint`, and `HP_gunFire`. [R1][R8]

This data model determines the basic form of the "Workshop": the user does not directly edit a complete vehicle shell, but organizes replaceable geometric parts within a scene, sets their part identity, parent-child hierarchy, pivot, materials, and mount points, and then generates the model, visual files, registration data, and optional collision/mechanism files that WoT can read. The workspace initially centered on the idea of rapid assembly verification with Mark_V, and subsequently expanded to the client parts library, external OBJ/ZIP import, TAP add-on vehicles, armor and Havok collision, the six-step ship design, and helicopter and fixed-wing model engineering. [R1][R2][R3][R7]

In practical use, the Workshop simultaneously undertakes three kinds of work of different natures. The first is assembling existing game parts into new add-on vehicles; the second is converting external models (OBJ, ZIP, Blitz, WoWS, War Thunder, and other sources) into WoT static parts and bringing them into the existing parts chain; the third is authoring design data, mount points, collisions, or runtime adaptation for vehicles, ships, and aircraft. The acceptance conditions of the three kinds of work are not the same, so the manual provides not only "where to click" steps but also the format, hash, geometry mapping, and evidence level that should be checked at each stage.

## 1.2 Document Scope and Baseline

This manual takes the following environments and archives as its baseline.

| Item | Baseline |
|---|---|
| Game and offline framework | WoT 2.3.1.2; offhangar2 (the versions involved in historical research include 5.19.2, 5.21.x, and 5.24) |
| Workshop version | `WoT_Workshop_20261230`, frozen-build self-check 43/43 passed |
| Source scope | 180 Python files under `tank_workshop/`; 179 test files under `tests/` |
| Main archives | 393 Markdown documents in `技术归档与研究/`; 20 Markdown documents in `模型制作/`; 1,731 session records in `会话归档/` |
| Workspace notes | `00_README_总览.md`, `00_模组类别总览与整合软件输入.md`, `01_造车工坊_可行性分析.md`, `02_源码与研发归档_通读笔记_20261103.md` |
| Release archive | `artifacts/workshop_release_20261230/`, containing the ZIP, 7 7z volumes, `release_check.json`, and release notes |

This manual does not treat online servers, multiplayer adversarial play, anti-cheat environments, or closed-source server sides as within its scope. The paths `H:\WOT_DEV`, `H:/WOT_PLAYER`, and `D:\Games\World_of_Tanks_EU` appearing in the archives are historical development environments; the 2026-12-30 version of the Workshop requires the user to select the client folder on the "Vehicles" page, and the prerequisite-mod check applies only to the selected folder. [R1][R37]

Figure 1-1 is a screenshot of the home page of the 2026-12-30 frozen build in a desktop environment, in which the three Workshop entries and their step descriptions are visible.

![Figure 1-1 Workshop home page (2026-12-30 frozen-build release screenshot)](assets/release_home.png)

**Figure 1-1** WoT Vehicle Workshop home page: Tank Workshop, Aircraft Workshop, and Ship Workshop.

## 1.3 Sources and Method

The compilation adopts the method of "source first, archive cross-checking, and release checks as the final backstop". The workspace overview and source reading notes are given in [R10][R11].

1. **Source first**: Judgments about interface flows, export states, and runtime adaptation are based on the current source code of `tank_workshop`. In particular, fields such as TAP export, `runtime_mechanisms`, `RUNTIME_ADAPTER`, and `barrel_runtime` directly reflect the current tool's boundaries.
2. **Archive cross-checking**: For historical research (multi-turret, WoWS, War Thunder, 99A, Havok, HMS Victory, J-5 flight control), the corresponding technical archives and acceptance reports are used; where the archives contain earlier descriptions, the current code or later finalized documents take precedence, and the text marks whether a statement belongs to the "research/archive stage" or the "current tool stage".
3. **Evidence layering**: All conclusions are divided into five levels: design data, offline file validation, frozen-build self-check, game loading/hangar validation, and in-battle runtime validation; different levels do not substitute for one another. The 43 self-checks of the 2026-12-30 frozen build include GUI import, translation, release structure, resource readback, and desktop screenshots, but do not cover in-game runtime or actual OpenGL rendering. [R37][R38]
4. **Verifiable citations**: Key steps, hard constraints, and numeric values are annotated with the corresponding archive or source; paths, field names, file names, check items, and example commands retain their original spelling wherever possible, so that they can be checked in the workspace.

## 1.4 Terminology and Abbreviations

| Term | Meaning |
|---|---|
| Add-on vehicle / Addon Tank | An independent vehicle added to the game through a new vehicle ID, new resources, and the `secret` visibility tag; it does not replace an original vehicle |
| TAP | The Workshop's add-on vehicle export route; the current actual output of `tap.py` is a pure-data `wotmod` |
| Four components | The four component files `Chassis`, `Hull`, `Turret_01`, `Gun_01` and their definitions |
| Main turret / main gun | Components identified by `weapon.control='main'` and driven by the engine's native turret/gun slots |
| Extra gun position / extra barrel | Additional gun positions described by `HP_gunJoint_N`, `HP_gunFire_N`, or `multiGun`; whether a runtime module is required depends on their motion requirements |
| `multiGun` | List of multi-barrel mounting positions in turret/gun data; each entry typically contains `gunNode`, `gunFire`, and `position` |
| `twinGun` / `dualGun` | A rate/charge mechanism provided by the client for "one gun, multiple barrels"; not a multi-turret mechanism |
| Havok three-branch | The `collision`, `physics`, and `trigger` data sets of the same part's private collision resource |
| `recipe` | The input manifest of the full Havok collision workflow, recording the local geometry hash, solid bodies built, and the `source_havok` summary |
| Candidate package / Candidate | Output that can be loaded or viewed but has not reached acceptance as an independent vehicle product; reports usually state `game_tested=false` |
| Design ZIP | The editable design handoff package exported by the Ship Workshop; not a `.wotmod` that can be installed directly |

## 1.5 Reading Paths for the Manual

- To build an add-on tank from scratch: first read the data model in Chapter 2, then Chapter 3, and finally consult the release and validation in Chapter 10.
- If you already have an OBJ/ZIP or Blitz/WoWS/War Thunder model: read Chapters 2, 4, and 6, then complete vehicle registration and export according to Chapter 3.
- If the target is a multi-turret vehicle or multiple barrels in one turret: read Chapter 5 and also refer to the salvo runtime in Chapter 8; pay particular attention to the difference between the current tool and historical complete runtime modules.
- If the target is armor, hit geometry, or Havok: read Chapter 7; if the model comes from War Thunder, also read the collision boundaries in Chapter 6.
- If the target is a ship, a hundred-gun ship, or an aircraft: read Chapters 8 and 9 respectively; these two kinds of engineering often exist in the form of "design engineering/model engineering", and the existence of a design must not be directly equated with in-game runtime capability.
- To reproduce or continue maintaining the archive: read the archive map in Appendix C and the evidence grading in Chapter 10.

<!-- PAGEBREAK -->

# Chapter 2 System Architecture and Data Model

## 2.1 Layered Structure of the Workshop

The Workshop is a standalone PySide6 + PyOpenGL desktop application that does not depend on Blender. It completes "input—scene—assembly—export—validation" through several module groups with clearly defined responsibilities. [R1][R7]

| Layer | Main modules | Responsibility |
|---|---|---|
| Desktop shell | `app.py`, `workbench.py`, `viewport.py`, `qt_i18n.py`, `i18n.py` | The three Workshops on the home page, workbench steps, 3D viewport, menus/dock panels, logging, language and Qt translation boundary |
| Scene and project | `core.py`, `app_settings.py`, `vehicle_setup.py` | Scene nodes, materials, parent-child hierarchy, world matrices, `.wotproj` project read/write, client folder and version memory |
| Import and packaging | `packages.py`, `native.py`, `exporter.py`, `component_library.py` | PKG/wotmod reading, static WoT model parsing, OBJ/ZIP import, component library extraction, candidate resource packaging |
| Tank assembly and export | `startup_wizard.py`, `part_wizard.py`, `assembly_export.py`, `vehicles.py`, `tap.py`, `delivery.py` | New vehicle identity, part assembly, four-component binding, host clone/scene binding, TAP package, compatibility and delivery |
| Weapons and multi-gun | `weapons.py`, `gun_performance.py`, `barrel_runtime.py`, `offhangar_multibarrel.py`, `offhangar_salvo.py`, `offhangar_package.py` | Traverse limits, reload, muzzle, per-gun parameters, multi-barrel runtime generation (offline candidate) |
| Armor and Havok | `armor_editor.py`, `design_workflow.py`, `collision_geometry/`, `collision_workflow.py`, `collision_package.py`, `armor_native_export.py` | Per-face armor annotation, local mesh, full three-branch Havok, single-package merge and conflict audit |
| Ships | `ship_workflow.py`, `ship_editor.py`, `sail_cloth.py`, `sail_preview_dialog.py` | Hull and mount points, sailing/buoyancy, naval weapons, armor, crew and modules, design ZIP |
| Aircraft | `helicopter_editor.py`, `helicopter_config.py`, `helicopter_review.py`, `fixed_wing.py`, `fixed_wing_roll_editor.py`, `landing_gear_editor.py`, `j5_*.py` | Helicopter rotor/flight control/downwash, fixed-wing model, landing gear, roll and airbrake preview, J-5 runtime adaptation |
| Internal modules and attachments | `internal_modules_dialog.py`, `internal_modules.py`, `battle_mount.py` | Crew, internal modules, follow mount points, hangar/battle coordinates |
| Verification | `tests/`, `workshop_launcher.py`, each `*_audit.py` | Unit tests, real Qt routing, frozen-build self-checks, release screenshots, resource readback |

## 2.2 Scene, Project, and Coordinate Conventions

The scene is managed by `Scene`. Each `Node` stores a name, role, mesh, local position/rotation/scale, parent-child relationship, material, mount points, and authoring parameters. World position is obtained by multiplying the local transform along the parent chain. The Workshop's geometric operations always keep "**world position unchanged**" as the default semantics: rebinding parent-child relationships, replacing pivots, and switching crew/module following all require deriving local coordinates without changing current world coordinates. [R5][R3]

The Workshop uses the WoT world convention: **X is lateral, Y is up, and Z is longitudinal (the vehicle's forward direction)**. In model and registration data:

- Turret yaw is about the **Y axis**, gun elevation is about the **X axis**, and the muzzle faces the gun's local **+Z**.
- The world position of the main turret Empty is written to `HP_turretJoint` of the Hull visual and to `turretPositions` in the XML.
- The world position of the main gun Empty is written to `HP_gunJoint` of the Turret visual and to `gunPosition` in the XML.
- The muzzle marker becomes Gun/`HP_gunFire`; when writing `multiGun`, the position must be converted into the main turret's local coordinates.

According to archive measurements, the storage order of `primitives` differs from runtime coordinates between `(x, z, y)` and `(x, y, z)`; the War Thunder and Blitz import chapters will again emphasize that axis order and normals must be converted together. [R8][R16][R19]

The editor also provides authoring semantics for `HP_` mount points: `HP_turretJoint`/`HP_gunJoint` are both visual nodes and read/write points for the engine/mechanisms; `HP_gunFire` is the default node for muzzle effects and the projectile trajectory origin. Extra gun positions, naval multi-guns, or mechanism-specific custom muzzles may extend the naming, but they must be registered in the data contract and runtime mapping at the same time. [R1][R20][R24]

## 2.3 Four-Level Vehicle Mounting Chain and Paired Equalities

WoT's vehicle definition approximates a rigid four-level mounting chain: [R8]

```text
chassis.hullPosition            → position of the hull relative to the chassis (suspension)
hull.turretPositions[0]         → position of the main turret ring on the hull
turret.gunPosition              → position of the gun trunnion/elevation pivot on the turret
gun model and shot data         → gun geometry, muzzle, and trajectory
```

The Workshop turns this chain into checkable paired equalities:

```text
Hull.visual HP_turretJoint  <row3>  ==  item_defs hull.turretPositions[0]
Turret.visual HP_gunJoint   <row3>  ==  item_defs turret.gunPosition
```

Example code and acceptance records show that if only one side is changed while the other is left unchanged, the visual barrel and the firing line/turret ring become misaligned; historical samples such as the T-28, AMX CDC, and Abrams all exhibited cases of a turret sinking into the hull caused by changing only one side. [R8] The Workshop's mapping report `pivot_mapping` writes bindings such as `Hull → V`, `Turret → HP_turretJoint`, `Gun → HP_gunJoint`, and `muzzle → Gun/HP_gunFire` into the export manifest; when a pivot is replaced, the entire child hierarchy is migrated and world positions are preserved. [R5]

## 2.4 File Formats and Hard Constraints

### 2.4.1 Models and Visual Files

- `.model` is plain-text XML and uses `<root>` instead of the legacy part-root tag; `<nodefullVisual>` points to the vehicle's visual resource, and `<visibilityBox>` is the visibility bounding box. When a model is repacked into the opaque legacy format, some fields are silently ignored or fall back. [R9]
- `.visual_processed` can be plain-text XML or PACKED XML (magic `0x62A14E45`). Archive experience is that plain-text visuals are not repacked with `pack_full`; if the source is PACKED, unpack it to plain text before editing; visuals of Lesta origin need to follow the workflow validated in the archives. [R9][R16]
- `.primitives_processed` has magic `0x42A14E65` and uses a section table and vertex/index streams. The Workshop's static export rebuilds vertices, indices, TBN, material groups, and multiple renderSets, and checks the triangle count and bounding box on readback.
- `.vt` is an additional transform file for skinned parts; the current Workshop uses a simplified path for static four-component export, and skinned/physical tracks are handled mainly in historical research, native preview, or the J-5 runtime.
- Vertex normals are encoded as **4×int8 / 127**, with the 4th byte equal to 0; `BPVTxyznuvtb` and the other 68-byte-header `xyznuvtb` are not the same envelope. Applying one format's conventions to another produces a model that is "self-consistent but wrongly lit". [R8]
- Static four-component exports usually use `list32` (u32 indices) to accommodate the vertex counts of War Thunder or large external models; in the archives, the `list32` of the three WT vehicles in the TAP has been accepted by the client. [R16]

### 2.4.2 Textures and Materials

Vehicle PBS materials use ambient/diffuse (AM), normal (ANM), occlusion (AO), metal/gloss (GMM), and an optional ID map. The main constraints in the archives are:

- DDS headers are exactly 128 bytes; AO is usually pure white `255,255,255` (unless the design explicitly needs occlusion information).
- The shader read capability of WoT 2.3.1 is concentrated in DXT1/DXT5; DX10 formats such as BC7/BC5 need to be converted first. War Thunder and WoWS import especially require attention to the reordering of normal/RMA channels.
- Boolean values in plain-text visual must be written `true`/`false`; the `1`/`0` of PACKED XML must not be copied over directly. [R8]
- Texture reference case must match the file on disk; large new-style textures, `colorIdMap`, and missing or mistakenly deleted `detail` properties may cause the whole vehicle to become reflective, lose its paint, or turn black.

The Workshop material panel supports AM/normal/GMM/AO texture selection, RGB or WoT GA normal layout, Y flip, alpha cutting, channel diagnostics, and DDS conversion output. The BRDF and light sources in the current viewport are an approximate preview and do not replace comparison against the in-game shader. [R1][R7]

### 2.4.3 Registration and Packaging

- Vehicle IDs are unique **within a nation**; component IDs are `≤ 65535`, usually using the new 65000+ range.
- Each entry of the vehicle definition `list.xml` is written only once; keep the necessary tags and append `secret`, and make it visible through `nosecrettanks.wotmod`; do not hide it with `notInShop`, otherwise it cannot be purchased normally after the prerequisite display. [R2][R44]
- After modifying `item_defs`/models/textures, the `data.wgpdc` (vehicle definition cache) at the root of the game directory must be deleted.
- `.wotmod` must use ZIP_STORED; files inside the ZIP are located under `res/`, with `meta.xml` at the root; the same resource path can be provided by only one package, otherwise one package will be abandoned entirely. [R9]
- Original/active packages and newly created packages must not supply XML for the same path side by side; they need to be re-merged and only one package kept. The Workshop's `compatibility_check` and `delivery` modules check paths, conflicts, ZIP structure, and preview resources before export/delivery. [R1][R46]

## 2.5 Input and Output Chains

| Input | Intermediate representation | Typical output |
|---|---|---|
| Game client parts (Chassis/Hull/Turret/Gun) | Scene nodes, component instances, native preview/static extraction | Four-component candidates, host-clone TAP, scene-bound TAP |
| OBJ/MTL/ZIP | Scene meshes, materials, UVs, normals, object hierarchy | Static model candidates, vehicle-bound candidates, TAP |
| Static WoT model `.model/.visual_processed/.primitives_processed` | Native read and scene preview | Re-exported static resources, binding checks |
| Armor/collision OBJ | Per-face armor surface, local mesh, Havok recipe | Havok three-branch and same-vehicle single-package patch |
| Hull/naval gun OBJ + design parameters | Ship project `ship` settings, bindings, waterline | Editable project, design ZIP, inspection report |
| Helicopter/fixed-wing model + configuration | Rotor, flight, downwash, airframe project | Model project; Z10/fixed-wing runtime candidates are handled by dedicated builders or research modules |
| Translation source strings/templates | `translations.json` + Qt boundary patch | Four-language interface |

The current Workshop's `WoT_Workshop_20261230` frozen package has 43 self-checks, including GUI module import, minimal hull import/save/reopen/design export, TAP and resource readback, desktop home-page screenshots, and translation catalogue/runtime/Qt boundary checks. [R37][R38] These checks constitute the release gate, but still do not cover in-game runtime or actual OpenGL rendering.

<!-- PAGEBREAK -->

# Chapter 3 Add-on Tank Creation Workflow

## 3.1 Definition and Routes of Add-on Vehicles

An "add-on vehicle" (Addon Tank) is defined in contrast to a "replacement mod". A replacement mod replaces an existing vehicle with new assets or new values; an add-on vehicle creates a new vehicle internal name, vehicle ID, component table, list entry, and independent assets, while the original vehicle is retained. The Workshop summarizes add-on vehicle production into three routes: [R2][R9]

| Route | Model/value source | Main use | Current status |
|---|---|---|---|
| Host clone `host_clone` | Copies the host vehicle's chassis, hull, turret, gun, and physics/collision references | Get independent registration working first; model and physics inherit from the host | Integrated; produces a new vehicle definition and an independent ID |
| Scene-bound `scene_bound` | The user assembles the four components in the Workshop scene, binding model, mount points, materials, and `multiGun` | Independent appearance, mount points, weapon data | Integrated; collision and physics still inherit from the host unless the Havok route is taken separately |
| Native gun swap `native_source` | Keeps the same vehicle's chassis, hull, and turret; replaces only the main gun | Change guns on the same vehicle, avoiding reassembly | Single turret only, and requires all four parts to come from the same vehicle/same nation |

The actual behavior of TAP export in the 2026-12-30 source is a **data-only package**: `mode='wotmod_only'`, `pyc=[]`, `res_mods=None`. `needs_mechanisms()` checks multi-turret, multi-gun, non-`main` control modes, and dynamic tracks, and writes the reasons into `unsupported_mechanisms`; the report marks `runtime_mechanisms=False` and notes that "these extra script mechanisms are not implemented". The `wotmod_with_mechanisms` and auto-compiled mechanism pyc mentioned in early READMEs and archives are historical research/old implementation descriptions and are not a capability commitment for the current version. [R1][R44] Chapter 5 describes the runtime adaptation routes for multi-turret/multi-gun in detail.

## 3.2 Environment and Prerequisites

### 3.2.1 Launching

Double-click `启动坦克工坊.cmd` in the workspace root, or run:

```powershell
py -3.11 -m tank_workshop.app
```

The frozen build is `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`; the entire `WoT_Workshop_20261230` directory must remain intact — moving only the exe does not work. The program is a standalone PySide6/OpenGL desktop application and does not depend on Blender or an external Python environment. [R1][R37]

### 3.2.2 Client Folder and Prerequisites

Go to the "Vehicles" page and click "Select WoT client folder" to choose the user's own client root. The tool does not prefill or guess historical paths such as `H:\WOT_DEV`; once selected, it reads the version from `version.xml` (or `res/version.xml`). Creating a new vehicle also requires:

1. A readable `scripts/item_defs/vehicles/` directory, plus XML for host vehicles of the same nation, tier, and type.
2. Readable `res/packages/*.pkg`, used for on-demand extraction by the parts library and host asset checks.
3. Two prerequisite mods:
   - `nosecrettanks.wotmod`: displays hidden vehicles carrying the `secret` tag;
   - `offline_limiter_remover.wotmod`: removes the offline battle participation limit.
4. The tool bundles these two `.wotmod` files, verifies their bundled hashes at startup, and checks for them in the selected client's `mods/<version>/`; when missing, it installs them automatically. Existing files of the same name, or same-name variants such as `nosecrettanks (1).wotmod`, are not overwritten. [R1]

The prerequisite mods are "display/battle-participation limit" prerequisites; they do not supply runtime mechanisms for the vehicle. Multi-turret, independent multi-gun, extra track mechanisms, and the like still require their own runtime modules.

### 3.2.3 Tool-Side Preparation

- Use `启动坦克工坊.cmd` in the workspace root or the release package exe.
- Close the game before export, or at least ensure that the export does not write into the client folder; TAP and scene-bound output directories should be new directories outside `mods`/`res_mods`, to avoid "export equals install".
- Save the project before a time-consuming ARMOR/Havok or TAP export; if export fails, keep the project file and the original package.

## 3.3 Step 1: Determine Vehicle Identity and Host Base

After "Start a new tank" enters the wizard, the vehicle identity is filled in first. The wizard fields and validation come from `startup_wizard.py` and `vehicle_setup.py`: [R41]

| Field | Description | Constraints/notes |
|---|---|---|
| Display name | Vehicle name seen by players | Must be non-empty text; used as an independent `shortUserString` and must not reuse the host name |
| Tier | 1–11 | 1–10 are regular tiers; the display and mechanics of tier 11 in the current client need separate verification |
| Nation | `uk`, `ussr`, `germany`, etc. | Determines the host, registration directory, and component table ownership |
| Type | `lightTank`, `mediumTank`, `heavyTank`, `AT-SPG`, `SPG` | Determines host filtering and type tags |
| Internal resource name | Generated automatically or filled in later on the Vehicles page | Must be ASCII, must match `[A-Za-z][A-Za-z0-9_]{0,63}`, and must not conflict with an existing vehicle |

The wizard searches for a base template by "same nation + same tier + same type". If there is no exact match, it offers the nearest available base; tier-11 vehicles and the target client's actual display/mechanics must be accepted separately. [R2] The host is not "just any vehicle copied": there are bindings among the vehicle definition, component table, engine/radio/chassis/turret/gun/ammo sets, and account inventory references. In the archive, changing the host module template once caused missing account-save references and startup errors; the fix was to keep the module set of the first template and borrow tags only from same-tier same-type bases. Therefore, once the identity is fixed, the host and module set should not be changed casually before export. [R2]

## 3.4 Step 2: Choose the Model Source

After the vehicle identity is determined, the model source page opens. There are two paths, corresponding to "Combine in-game components" and "Import external model" on the workspace home page:

1. **Combine in-game components**: select chassis, hull, turret, and gun directly from the client parts library.  
2. **Import your own model (OBJ)**: select a user-supplied OBJ/ZIP model, then bind parts and pivots in the Workshop.

Either way, the next step is to choose "single turret" or "multi-turret". This choice affects the scene preset: the single-turret stage creates one main turret/gun/muzzle hierarchy; the multi-turret stage creates two independent assembly groups, to which more can be added later in the scene. The archive records show that the multi-turret choice only means the assembly structure has been created; an ordinary data package does not automatically make the second turret rotate — the runtime needs the adaptation of Chapter 5. [R2][R50]

### 3.4.1 Selecting from the Parts Library

The parts library (`component_library.py`) workflow is as follows: [R2][R42]

1. Select the client folder in the wizard. The tool reads the nation's vehicle list, with search and nation filtering.
2. Select a vehicle and browse its turret, barrel, tracks/chassis, hull, and other parts; different parts may come from different source vehicles.
3. Add parts to the combination list; the list supports deduplication and removal across vehicles.
4. Following the reference chain `model → visual → primitives → Texture`, the tool extracts on demand from the correct `pkg` into the workspace cache; it does not fully unpack the client and does not modify the client.
5. After selection, the 3D editor opens. The wizard pre-creates the chassis, hull, turret Y-axis, gun X-axis, and muzzle markers; for multi-turret, Empties are created in two groups and the user can add more.

The parts library option "keep same-vehicle parts, replace only the main gun with one from the same nation" corresponds to the `native_source` route: it requires selecting the chassis, hull, turret, and one main gun of the same vehicle, with a consistent nation; only a single turret is supported at present. The native gun swap route suits "only change the gun" cases and avoids rebinding the geometry of the whole vehicle. [R41][R42]

### 3.4.2 Importing from an External Model

After confirmation in the wizard, the external model route opens a file dialog that accepts `.obj` or `.zip`. OBJ/MTL import preserves objects, materials, UVs, and normals; it supports negative indices and convex-polygon triangulation, while concave polygons should be triangulated beforehand in an external tool; a ZIP may contain multiple OBJs, which the tool merges into a collection of objects/parts. An import failure rolls back and leaves no partial geometry. [R1][R3][R7] Chapter 4 covers external part filtering, axis conversion, and Blitz import in detail.

## 3.5 Step 3: Assembly, Hierarchy, and Pivots

### 3.5.1 Establishing the Four Component Roles

After entering the 3D editor, geometry in the scene must be assigned to four roles: `chassis`, `hull`, `turret`, `gun`. The Workshop's component groups and main-component checks support the following semantics:

- A role may contain multiple geometry nodes but should have a clear main component; the nearest main component determines which part owns the piece. [R1]
- Child objects can be moved, rotated, and scaled, or precise transforms set for selected objects; reparenting and pivot replacement preserve world position by default.
- The minimum requirement for four-component export is that chassis and hull have geometry; the turret and gun main components still need a pivot and muzzle (one muzzle for a single gun).
- For very small models, the two triangles on the bottom face of the hull can be assigned separately to the chassis and the rest to the hull; no triangles are added or duplicated. [R2]

### 3.5.2 Setting the Main Turret, Main Gun, and Muzzle

Typical steps:

1. Select the turret geometry and assign it to the turret role; place the main-turret pivot Empty at the center of the turret ring, with Y-axis yaw. [R5]
2. Select the gun geometry and assign it to the gun role; place the main-gun pitch Empty at the trunnion center, with X-axis pitch.
3. Create a muzzle Empty under the gun and place it at the muzzle position.
4. Run "Check four components and main muzzle" to check unassigned parts, extra turrets, the main muzzle, and dynamic track status; missing items are listed with reasons. [R1]

The pivot mapping is written into the export manifest by `pivots.py` and `assembly_export.py`: turret Empty world position → Hull `HP_turretJoint` + XML `turretPositions`; gun Empty world position → Turret `HP_gunJoint` + XML `gunPosition`; barrel geometry is recalculated relative to the new trunnion; the muzzle is written as Gun/`HP_gunFire`. [R5]

### 3.5.3 Rotation, Scale, and Coordinates

- The world coordinate convention is X lateral, Y up, Z forward.  
- Current four-component export accepts only control Empties with standard world axes, unit scale, and no rotation in the base matrix; mesh children may be rotated/scaled and baked into the geometry. If a control Empty carries its own rotation/scale or has custom axes bound, the export check blocks it, to avoid separation between the authoring viewport and the in-game motion axes. [R5]
- External models using Blitz/Blender Z-up or X-forward need "source axis and unit conversion" after import, or placement of the root object into a conversion group; the tool offers four axis conversions (keep current, X as vehicle length with ±90° around Y, Z up with −90° around X, etc.). [R3][R36]
- The import tool does not guess the axis of external models automatically; the user must confirm axis/units. This constraint comes from the vertex and normal layout of WoT primitives; changing vertices without changing normals leads to backlit/black faces. [R8][R16]

### 3.5.4 Materials and Tracks

The Materials page can assign AM, normal, GMM, AO, and other textures to selected objects, choose the RGB or WoT GA normal layout, and preview alpha clipping and channels. The Tracks page offers two functions: [R1]

- Apply track material names: mark `track_left`/`track_right` as `track_mat_L_skinned`/`track_mat_R_skinned`; do not use numbered names such as `track_mat_L0_skinned`.
- Convert track textures per the 99A rule: input color `_c`, normal `_n_n`, mask `_c_a`, AO `_ao_ao`; output AM/ANM/AO/GMM. The current export writes the track renderSet and `<tracks>` section; physical track `trackDebris`/dynamic tracks are still not part of generic single-package export.

Material textures follow the project's embedded assets or visual reference paths; confirm that the textures exist before export. Normal/alpha/texture-layout problems can produce display anomalies that "look like model problems" but are actually channel or reference problems.

## 3.6 Step 4: Vehicle Registration, Scene Binding, and TAP Export

### 3.6.1 Filling In and Checking the Vehicles Page

On the "Vehicles" page, fill in or confirm: [R1][R3]

- `Internal resource name` (ASCII, unique);
- `Nation`, `Tier`, `Type`;
- `Host` (an original vehicle of the same nation);
- Client folder and detected version;
- Export normal rule (defaults to the already-accepted N-only conversion; native meshes keep game normals).

Available buttons include:

| Button/entry | Function |
|---|---|
| Check four components and main muzzle | Check geometry roles, extra turrets, main muzzle, dynamic track status |
| Generate host-clone registration package | Copy the host registration chain; generate an independent vehicle ID, component IDs, and list entries (model/physics inherit from the host) |
| Export scene-bound vehicle candidate | Generate a new vehicle package from scene geometry, mount points, materials, and weapon data |
| TAP export | Choose `host_clone` or `scene_bound`; generate a data-only `wotmod` |
| Compatibility scan / Check installed mods | Check existing client packages, asset path conflicts, ID conflicts, and loose overrides |
| Prerequisite mod check/install | Check the two prerequisite `.wotmod` files for the selected client |

`compatibility_check.preflight_export` and `verify_delivery_compatibility` check package structure, asset paths, conflicts, and installability after export; `delivery` converges intermediate files and the final delivery directory into the specified structure. An export result usually corresponds to a new output directory containing `data/` or staging, `debug/*_manifest.json`, and the final `.wotmod`. [R46]

### 3.6.2 TAP Mode and the "Data-Only" Boundary

The `export_tap` flow in the current `tap.py` can be summarized as:

1. Check that the vehicle internal name is ASCII, the version directory format is valid, and the output directory is new.
2. Run the compatibility preflight.
3. If this is a native gun swap (`native_parts`), go through `native_assembly.export_native_vehicle` and perform compatible delivery and checks.
4. Otherwise call `inspect_rig` to check for weapon assembly errors; decide the `provider` from the scene:
   - `host_clone`: host clone; model/physics inherit from the host;
   - `scene_bound`: four-component scene binding; output independent model, materials, `multiGun`, track sections, and registration.
5. Write the reasons from `needs_mechanisms()` (multi-turret, multi-gun, non-main control, dynamic tracks, etc.) into `unsupported_mechanisms`, and mark `runtime_mechanisms=False`.
6. Package the data-only `.wotmod`; write the TAP manifest, compatibility check, and delivery directory.

Therefore, the current TAP report should focus on the following fields: [R44]

| Field | Current meaning |
|---|---|
| `mode` | Currently `wotmod_only` |
| `provider` | `host_clone`, `scene_bound`, or `native_source` |
| `pyc` | Currently usually an empty list; independently compiled runtime mechanisms are not in the TAP data package |
| `res_mods` | Currently usually `None` |
| `unsupported_mechanisms` | Reasons why the current data package cannot run certain mechanisms automatically |
| `runtime_mechanisms` | Currently usually `False` (when unimplemented mechanisms exist) |
| `barrel_runtime` | If one main turret has multiple barrels, the report records the per-barrel configuration and the required Offhangar2 5.24 runtime; that runtime is an independent candidate package |
| `game_tested` | Kept as `False` by the exporter; it must be evidenced separately by actual testing |

If the scene data violates the four-component rules, `bind=True` raises an error instead of silently falling back to host clone; host-clone mode (`bind=False`) does not carry imported collision geometry or part performance configuration, except for native gun swap. This "fail loudly" policy is an important difference between the current source and early archive behavior. [R44]

The "Export compiled mechanism sidecar to res_mods" entry in the old editor menu is an `export_sidecar`-type tool that copies/verifies existing Python 2.7 bytecode; it is not runtime adaptation generated automatically by TAP, and it does not support a claim that multi-turret/special weapons are already runnable; the runtime semantics of multi-turret, multi-gun, and dynamic tracks are still handled per Chapter 5 and the corresponding independent packages. [R3][R44]

### 3.6.3 What the Export Contains

Typical scene-bound TAP output includes:

- `Chassis.model`, `Hull.model`, `Turret_01.model`, `Gun_01.model` and their `.visual_processed`/`.primitives_processed`;
- Textures, materials, and normal/occlusion/metallic maps required by the visuals;
- `scripts/item_defs/vehicles/<nation>/<name>.xml`;
- Component table, `list.xml`, icons (when a source exists);
- `multiGun`/`multiGunEffects` (for multi-gun), `tracks` sections, barrel runtime configuration (for multiple barrels in one turret), etc.;
- `meta.xml` and the ZIP_STORED `.wotmod`;
- `data/*.json` manifests, `debug/tap_manifest.json`, compatibility checks, and the delivery summary.

Note: if no separate Havok flow is taken, collision and physics still inherit from the host; the chassis is usually static visuals without track skeletal driving; damage/explosion visuals reuse the intact visuals. These boundaries are stated explicitly in the warnings of `bound_vehicle_manifest`. [R1][R43]

## 3.7 Step 5: Deployment and Acceptance

### 3.7.1 Before Deployment

1. Check `tap_manifest.json`, `compatibility_check.json`, `bound_vehicle_manifest.json`, and the `game_tested`/warnings in the TAP manifest in the output directory.
2. Place the output package in the client `mods/<version>/`; do not place old packages/sidecar packages that provide the same XML path at the same time.
3. Back up the client's existing packages and `data.wgpdc`.
4. Exit the game, then replace/add packages, delete `data.wgpdc`, and restart.

The `data.wgpdc` often mentioned in public sources is the vehicle definition cache; after `item_defs`, models, or `list.xml` are changed, it must be deleted, otherwise ResMgr continues to use the old cache. [R34]

### 3.7.2 Account Layer and Visibility

"Add-on" has two historical conventions:

- **Current recommended route**: append the `secret` tag in the list and show the vehicle via `nosecrettanks.wotmod`; the vehicle can be purchased in the shop/tech tree, and the purchase flow creates the vehicle record in the account. Account files need not be edited directly.
- **Early route**: `account.dat` (Python 2.7 pickle protocol 2) stores account vehicle records; it must be read and written in Python 2.7, with a backup taken first; new `invID`s usually use 65100+ or a range that does not conflict with existing IDs. `compDescr` should be generated through the in-game API rather than hand-assembled bytes. [R34]

If there is "no error but the vehicle does not appear in the garage", troubleshoot in this order: account layer (is the vehicle in `account.dat`) → cache layer (`data.wgpdc`) → asset layer (can ResMgr open `list.xml`/the vehicle XML) → log layer (`HANGAR READY`, `re-applied u'车名'`, vehicle XML errors). [R34] For the current `secret + purchase` route, check first the `secret` tag, whether the prerequisite packages are loaded, the shop/tech-tree filters, and the selected client version.

### 3.7.3 Acceptance Criteria and Rollback

- The log shows `HANGAR LOADING STATE: HANGAR READY` and a `re-applied` record for the new vehicle; the existence of assets does not mean the account already owns the vehicle, and appearing in the garage does not mean combat-ready.
- Search the new display name in the shop/comparison, purchase and select it in the garage; check hull/turret/barrel orientation, textures, hull height, turret rotation axis, gun elevation, and the absence of explosion/drift/white model/purple model.
- Set `game_tested` to true only after actually selecting the vehicle, entering battle, firing, and exiting with everything still normal.
- Rollback: exit the game, delete the new package's `wotmod`, restore the backup, and delete `data.wgpdc`; if the new package replaced the original vehicle/original path, restore the original package rather than merely disabling the mod. The old `deploy_new_probe` tool provided a hash-verified install/rollback example in the archive; the current flow should likewise follow "handle only packages added by this change and retain audit evidence". [R2][R34]

## 3.8 Typical Failures and Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| No error but not shown in the garage | No account record (old route); cache not deleted; vehicle missing from `list.xml`; vehicle XML unparsable | Check account/cache/ResMgr/log; for the current route check `secret` and shop visibility |
| New vehicle appears but the name is still the host's | `shortUserString` not independent | Use an independent display name; do not reuse the host user string |
| Startup/purchase failure after changing tier | Missing part tags for the matching tier, or changed module template | Use a same-nation same-tier same-type base, keep the original module set, and borrow only tags |
| Crash on first install/mod does not load | Package structure, paths, ZIP compression, asset conflict, invalid pyc | Check ZIP_STORED, path uniqueness, the package compatibility check, pyc magic `03 f3 0d 0a` |
| Wrong hull height/muzzle position | Changed only XML mount points or only vertices; control Empty has rotation/scale | Keep the paired equalities, re-bake geometry, recalculate mount points; check control Empty axes |
| Lighting/backlight/black patches | Normal axes not converted, wrong normal encoding, wrong texture channels, degenerate TBN, missing T texture | Check item by item against the admission validation in Chapters 4/6 |
| Multi-turret/multi-gun does not rotate or fire | Data only, missing runtime module, or visual multi-gun mistaken for an independent turret | Chapter 5; install the corresponding independent runtime; do not treat descriptive pyc as a runtime implementation |
| Wrong collision/underground rectangle after entering battle | Only collision replaced; physics/trigger still from the host | Full three-branch Havok flow (Chapter 7) |

## 3.9 Case: Minimal Axis UV Test

The archive `artifacts/new_vehicle_gui_20261113_192430/acceptance.json` records a complete flow from creation and OBJ import through pivot setup and saving to TAP export. [R2]

- Display name Axis UV Test; internal name `Workshop_AxisProbe_20261113_192430`; UK, tier V, medium; vehicle ID 402.
- The OBJ contains only three objects, body, turrent, gun, with 36 triangles in total; the source material/textures were not supplied with the attachment, so restoration of the original material textures is not claimed.
- Four-component split: chassis 2, hull 10, turret 12, gun 12 triangles; export read-back totals 36, missing textures 0; source world coordinates are identical before and after setting the pivots.
- Using a different-vehicle template of the same nation/tier/type, compatibility issues such as display-name inheritance, missing tier part tags, and changed module references were found; after the fix, the legacy registration and independent package were kept. This case shows: **importing geometry is only the first step; host/tier/module-set compatibility is also part of an add-on vehicle.**
- Collision, physics, or combat behavior of this case is not counted as complete at present; collision/mass/tracks/physics still inherit the UK read-only template.

## 3.10 Current Capability Matrix

| Capability | Current status | Notes |
|---|---|---|
| New identity, host clone, independent vehicle ID | Integrated | Requires a same-nation same-tier same-type host; keep the module set |
| Cross-vehicle combination from the game parts library | Integrated | Extracted from pkg on demand; does not modify the client |
| OBJ/ZIP/static WoT model import | Integrated | Static geometry; skinning/animation has a separate research route |
| Four-component binding, turret Y/gun X/muzzle | Integrated | World position preserved; export checks block invalid axes |
| Materials/textures and track materials | Integrated | Preview is approximate; physical track driving is not default output |
| TAP data-only export | Integrated | Currently `mode=wotmod_only`; does not automatically generate independent runtime mechanisms |
| Independent runtime mechanisms (multi-turret/multi-gun/special weapons/physical tracks) | Data markers, some independent candidate packages | See Chapters 5 and 8; not completed automatically within the TAP data package |
| Own collision/Havok | Separate flow | Chapter 7; scene-bound TAP does not generate it automatically |
| In-game loading and combat acceptance | Per-case evidence | Offline export or frozen self-check does not substitute for it |

<!-- PAGEBREAK -->

# Chapter 4 Custom Model Import and Tank Creation Workflow

## 4.1 Import Objects and Capability Boundaries

"Custom import" has three meanings in different contexts, handled separately by the Workshop and the archive:

1. **Load a user model directly into the Workshop**: OBJ/MTL/ZIP or static WoT `.model`/`.visual_processed`/`.primitives_processed`; the Workshop preserves objects, materials, UVs, and normals in the scene, and the user then binds the four components.  
2. **Cross-game part import**: models from Blitz (DAVA), WoWS, War Thunder, and other sources are first extracted/converted to WoT static geometry, then enter the Workshop or the WoT add-on flow.  
3. **Animated/skinned/custom-rig models**: Blender FBX animation (e.g., hexapod or aircraft structures) has a specification in the archive, but it is not a general import entry in the current Workshop.

The Workshop currently does not support mesh modeling, vertex editing, or topology modification; there is no Blender-style sculpting or armature editing. It performs "organize/align/bind/export after import". [R1][R7] Cross-game handling also does not move whole game hulls, tracks, and collisions: for Blitz/WT-type sources, the archive's hard boundary is "take only the three major parts hull/turret/gun, and reuse the host for chassis/tracks", because running gear and collision porting have been shown to be costly and risky. [R8][R16]

## 4.2 Direct Import Steps Inside the Workshop

### 4.2.1 Preparing the Source Model

- The OBJ must contain recognizable object groups (`o`/`g`) and materials/UVs; the tool buckets by object and material and preserves parts; it supports negative indices and convex-polygon triangulation, while concave polygons should be preprocessed externally. [R1][R7]
- A ZIP may contain multiple OBJs; the tool scans all `.obj` files in the ZIP and merges the imports, which suits a quick entry for "multiple part packages".
- Source files are recommended to be Y-up, Z-forward, 1 unit = 1 meter; if not, use axis/unit conversion after import. The axis conversion menu options include: keep current axes, X as vehicle length with ±90° around Y, Z up with −90° around X, etc. [R3]
- Static WoT models (`.model`/`.visual_processed`/`.primitives_processed`) can be read via "Import OBJ / ZIP / static WoT model"; the `BPVTxyznuvtb` static format is supported at present, and skinned formats are explicitly reported as not yet supported. [R1]

### 4.2.2 Import and Scene Organization

1. Create a new vehicle (identity/tier/nation/type), choose "Import your own model (OBJ)" as the source, and choose "single turret" or "multi-turret".  
2. In the file dialog, select `.obj` or `.zip`; the tool creates the four-component hierarchy and preset Empties, then imports geometry.  
3. Organize by part role in the scene tree: assign hull, chassis, turret, and barrel meshes to the `chassis`, `hull`, `turret`, and `gun` component groups respectively; "Create component group from selection" can be used.  
4. Handle global axes with "Source axis and unit conversion"; use move/rotate/scale handles or the numeric panel for part-level positioning.  
5. Move the turret/gun Empties to the turret ring and trunnion; place the muzzle Empty at the muzzle.  
6. Set materials, tracks, and vehicle registration per Chapter 3, save `.wotproj`, check the four components, and export.

After import, the default geometry may not yet be bound to the four components; the automatic structure only provides the hierarchy and Empties and does not decide for the user "which mesh is the turret/barrel". If model object names are nonstandard, manual grouping is required; the four-component check lists unassigned parts and missing main components. [R1][R2]

### 4.2.3 Common Issues with External Models

| Problem | Cause | Action |
|---|---|---|
| Model lies on its side/nose points up | Source model axes are not Y-up/Z-forward | Use axis conversion; adjust normals/units if necessary |
| Wrong chassis/hull height | Source model origin/scale is not at the turret ring or ground line | Establish pivots and reference height first, then move as a whole |
| Wrong hull/turret split | Not regrouped after import | Assign to the four components by object/material/component role; split in external Blender first if necessary |
| Model appears black/reflections abnormal | Normal orientation, normal-map channels, or TBN problems | Check that vertex normals point outward, 4×int8/127, TBN; check the GA/RGB layout on the Materials page |
| Missing geometry/broken faces | Concave polygons/degenerate faces/negative indices | Triangulate externally, remove degenerate faces, fix indices |
| Export fails after import | Incomplete four components, nonstandard control Empty transforms, missing normals/materials | Check the four-component check and `bound_vehicle_manifest` warnings; add geometry, reset Empties |

## 4.3 Scale, Pivot, and Rigid Assembly Rules

Models from different sources must not be assembled directly by raw coordinates. The archive gives four normalizations for cross-vehicle assembly: [R8]

1. **Axis reordering**: model coordinates and normals/tangents are converted together. Changing vertices without changing normals causes some faces to be backlit or back-face culled.  
2. **Pivot origin normalization**: for the turret, move the "turret ring center" to the origin; for the barrel, move the gun-shield center (pitch axis) to the origin.  
3. **Scale normalization**: perform isotropic scaling anchored at the bottom center of the hull; the scale is calibrated against the host vehicle's track-width/vehicle-length ratio and must not be guessed.  
4. **Mount point writing**: after normalization, write the turret ring pivot into the host `turretPositions`, write the trunnion into the turret's `gunPosition`, and ensure that visual mount points are pairwise equal.

Two key numerical rules also exist in the archive:

- `Hull.visual`'s `HP_turretJoint` must equal `hull.turretPositions[0]` in `item_defs`; `Turret.visual`'s `HP_gunJoint` must equal `turret.gunPosition`. [R8]
- `geometrySize = vertex count × stride + index count × 2` (for static 32-byte vertices and u16 indices); for example, official samples verify 10775×40 + 32856×2, etc. The Workshop export should self-check with this kind of formula rather than counting the container header into the geometry payload. [R8][R2]

## 4.4 Blitz / Third-Party Three-Part Import Route

When the source model comes from Blitz, Lesta, or a third-party replacement mod, the archive has distilled a general six-stage pipeline: [R8]

| Stage | Input → output | Notes |
|---|---|---|
| 1 Blitz extraction | `.dvpl` → `.scg/.sc2` | `dvpl_unpack.py` and similar; samples exist in the archive |
| 2 Export generic format | `.scg/.sc2` → `.obj` + `parts.json` | Tools such as `dava2obj.js` |
| 3 OBJ purification | 78 parts → 28 parts | Keeps the `_nc` detail layer; removes `object_*` remnants, `crash`, `HP_*`, etc. |
| 4 WoT format conversion | OBJ → `.primitives_processed`, `.visual_processed`, `.model` | Requires per-part parameters, pivots, materials, and envelopes |
| 5 Deployment and registration | Four parts/three-piece set + `item_defs` registration | Deployment scripts and registry merger |
| 6 Repair and acceptance | Four categories of fixes: textures/coordinates/rendering/combat | Highest manual cost; judged by logs, screenshots, and in-game results |

### 4.4.1 Hard Boundary of Taking Only the Three Major Parts

- **Take only hull / turret / gun; always use the host's original chassis/tracks**: Blitz running gear differs from WoT tracks/wheel systems, and static geometry cannot be driven by nodes; cases such as Groundtank ultimately used static tracks, and later AMX Dracula/ARL skipped tracks entirely and reused the official WoT chassis. [R8]
- **Static geometry such as fenders, gun shields, barrels, and turrets** can be imported; when tracks/wheels/suspension are not ported as a whole, the chassis node tree, skeleton, collision, and physics must be provided by the host or a separate flow.
- **The barrel can keep the host's original**: the Smasher recipe shows that replacing only the hull and turret while using the original barrel is feasible; this further lowers import cost. [R8]

### 4.4.2 Two Archive Recipes

| Project | Source | Parts taken | Host/chassis | Scale | Notes |
|---|---|---|---|---|---|
| AMX Dracula | Blitz | Hull + turret + barrel | AMX CDC | ×1.16 | Requires barrel pivot origin normalization; do not generate `HP_gunFire` from scratch |
| Smasher | Blitz `Oth16_KV_TG` | Hull + turret (may include `_nc` overlay) | KV-2(R) `R152_KV2_W` | ×1.05 | Barrel uses the host; taking only `_nc` loses the base shell — both sets must be merged into the same primitives with multiple renderSets |

These parameters are not general: every "host chassis + source model" combination must be re-measured; an offset table must not be copied verbatim. [R8]

### 4.4.3 Import Acceptance

- Both original and new parts are readable back by `ModelReader`/the Workshop; triangle count and bbox match the source.  
- World coordinates/size match the host vehicle's garage annotations (archive standard error < 5 cm); turret ring and trunnion positions are correct.  
- Texture references exist, material channels are correct, and lighting is normal; before export check `geometrySize`, `alphaTest`, `doubleSided`, `treatAsWorldSpaceObject`, etc.
- Static import is not "the whole vehicle works": road driving/steering, track scrolling, collision, camera, and damage still require the host or separate mechanisms to verify.

## 4.5 Material, UV, and Normal Import Specification

| Data | Rule |
|---|---|
| Normals | WoT 4×int8 / 127, fourth byte 0; normals point outward; do not use the 11/11/10 of another envelope |
| Hard edges | Split smoothing groups by part threshold (archive experience: turret about 10°, barrel about 35°); if source GLB normals are unreliable, recalculate from geometry |
| TBN | `B = cross(N, T) × w`; tangent and binormal must not be copies of one another; paired with the reversed-index and outward-facing conventions |
| Indices | Static parts use u16 or list32; triangle winding matches outward normals; index reversal `(a,b,c)→(c,b,a)` is a common convention |
| UV | Preserve original UVs/seams; reuse loop corner data when triangulating; non-planar quads have errors that are mathematically impossible to fully recover |
| Textures | DDS 128B header; AM DXT1, ANM DXT5, AO pure white (by design), GMM metallic/gloss; convert BC7 and similar first |
| Material booleans | Use `true/false` in plaintext XML, do not copy `1/0`; keep complete material slots and reference paths |

## 4.6 Animation and Blender FBX Extension Route

The archive's [R33] gives a research specification for "Blender quad faces + node animation → FBX (with all actions) → engine model", mainly for hexapods, aircraft, and custom animated models. It is a different route from the current Workshop's OBJ/ZIP static import:

- Only four actions: `idle`, `forward`, `turn`, `fire`; `forward`/`turn` are in-place animations; left and right turns share `turn` (forward/backward playback); loop animations have equal first and last frames. [R33]
- The converter converts quad faces to triangles and must preserve UVs, per-corner normals, material indices, and object origin/pivot; BEAUTY algorithm; non-planar quads have unavoidable approximation. [R33]
- FBX export: Animation Mode = Actions, Bake Animation, fixed 30 fps; each Action starts at frame 1.
- The pipeline still depends on verification of engine animation capabilities (cross-fade, negative-speed reverse playback, dissolve, take-name mapping); the current Workshop does not expose it as a general button.

Therefore, if the user model is a tank/hexapod/aircraft with skeletal animation, it is recommended to accept "static body/turret/barrel import" and "runtime animation conversion" separately; do not use static Workshop import as a substitute for animation/skeleton adaptation.

## 4.7 Case: Mark_V End-to-End

Mark_V is the Workshop's earliest and most frequently used comprehensive sample: [R1][R3]

- Imports 103 objects, 247,289 triangles, 8 materials.
- "Mark_V quick assembly (name rules)" creates 2 turret stations, 62 chassis pieces, 25 hull pieces (including machine guns/hatches), and 8 machine-gun pieces according to `bone_turret_NN`, `bone_gun_NN`, `gun_barrel_NN`, `track_*`, `wheel_*`, `bone_mg_v_*`; turret Empties are placed at the turret bounding-box center, the trunnion at the `bone_gun` center, and the muzzle at the far +Z end of the barrel.
- Four-component read-back totals 247,289 triangles, missing textures 0; the TAP scene-bound output was once a 57-file single package, with the model containing only the four pieces; pyc self-check `turrets=2, guns=2` (historical implementation), while the current version's TAP has switched to data-only output.
- Mark_V's side guns/machine guns are multi-weapon data and should not be delivered as "single turret, single gun"; the final multi-gun runtime semantics are in Chapter 5.

## 4.8 Import Quality Checklist

- Objects/materials/UVs/normals/indices read back consistently, with no accidental merging or loss.  
- Axes, scale, origin, and host annotations match; turret ring and trunnion positions lie in the correct planes.  
- Four-component geometry is complete; the main component is unique; control Empties have standard axes and no rotation/scale.  
- Textures exist and AM/ANM/GMM/AO channels are correct; DDS headers and compression formats are correct.  
- `geometrySize`, bbox, triangle count, and normal statistics pass self-check.  
- After export there is a manifest; in-game, only `HANGAR READY` and actual vehicle selection/combat results count.

<!-- PAGEBREAK -->

# Chapter 5 Multi-Turret and Multi-Barrel Tank Creation Workflow

## 5.1 The "Multi-Turret" Boundary in the WoT Data Model

The vehicle descriptor in WoT 2.3.1.2 still uses "single turret + single gun" semantics for turret/gun slots. The archive's scan of 1500+ vehicle XMLs concluded: [R22]

- No vehicle in the entire library equips two turrets at once; `Turret_1_xxx` and `Turret_2_xxx` are usually stock/top turrets as alternatives, not simultaneously installed.
- The logic layer's `descr.turret` and `descr.gun` are singular references; firing, reload, turret rotation, aiming, and UI mostly provide only one main turret/main gun.
- Historically, the second turret of the T-28 and Char 2C was decorative geometry baked into the model mesh; there was no independent definition, mount point, traverse limits, reload, or ammunition.
- The client's native "multi-gun" capabilities are `multiGun` (mount positions for multiple barrels in the same turret) and `twinGun`/`dualGun` (fire cadence/charge mechanisms); the upper bound is still "one gun, multiple barrels".

Therefore, the Workshop must distinguish three levels:

| Level | Structure | Independent rotation/aiming/firing | Implementation |
|---|---|---|---|
| Visual multi-turret | Additional turret geometry baked into the turret/hull mesh | No | Modeling only, to satisfy appearance needs |
| Multiple barrels in one turret | Multiple barrels under one real turret, `multiGun` | Shared turret yaw; per-barrel pitch/damage possible (requires runtime module) | Workshop data + independent multi-barrel runtime |
| Runtime multi-turret | The extra turret is an independent node/submodel in the Hull visual | Independent yaw/firing (offline side) | Custom mod writing node matrices per frame + `vehicle_shoot` hook |
| Engine-level multi-turret | Native client multi-turret slots | Theoretically feasible | The current client has no such general slots |

## 5.2 Current Multi-Turret Assembly and Export in the Workshop

### 5.2.1 Assembly Structure

After choosing "multi-turret" in the new-vehicle wizard, `create_workflow_structure` creates two sets of turret/gun/muzzle hierarchies; index 0 is `main` and the rest are `independent`. Turret role nodes get default traverse limits of ±30°, elevation −8…+20°, and reload 8 seconds, editable in the weapons panel. [R1][R41]

Scene constraints for multi-turret are basically the same as for single turret: one chassis and one hull each; multiple turrets allowed; each turret has a gun; each gun has one muzzle. At export, the main turret/main gun is selected by `weapon.control=main`, not by creation order. [R5]

### 5.2.2 Data Format

The current scene-bound export handles multi-gun in `assembly_export.py`: [R43]

1. The main turret/main gun are output as `Turret_01`, `Gun_01`, and the main turret joint is `HP_turretJoint`.  
2. Extra gun positions are merged into the `Hull.model` visual, with joints named `HP_gunJoint_2…` and muzzles `HP_gunFire_2…`.  
3. The turret section writes `<multiGun>`, each record containing:
   ```xml
   <gun>
     <gunNode>...</gunNode>
     <gunFire>...</gunFire>
     <position>x y z</position>
   </gun>
   ```
   `position` is the muzzle coordinate in the main turret's local coordinate system (muzzle world coordinate minus turret pivot).  
4. The gun section writes `<multiGunEffects>`; the entry count must equal the `<multiGun>` entry count; the main gun defaults to `shot_medium`, secondary guns default to `shot_small_auto`, overridable per gun.  
5. `turretPositions`, `gunPosition`, and `hullPosition` are computed and written from the actual pivots.  
6. Validate the `multiGun` entry count, `multiGunEffects` entry count, and muzzle ownership; any mismatch rejects the export.

Rotation of extra gun positions is currently driven by the mechanism module, while the current `tap.py` does not generate runtime mechanisms. The project export report writes:
- `runtime_mechanisms_exported=False` (except for a few independent runtime products such as J-5/roll);
- `barrel_runtime` reports `visual_pitch`, `independent_pitch=False`, `independent_damage=False` for multiple barrels in one turret, and notes that the Offhangar2 5.24 independent runtime is required;
- Warning: "only the main turret/main gun is rotated by the engine; extra weapon mounts are named joints that require a mechanism module to drive, and the current adaptation is not connected". [R43]

### 5.2.3 Main Turret vs. "Extra Turret"

- **Multiple barrels in one turret**: all barrels belong to the main turret and share yaw; the data format supports per-barrel parameters and an independent runtime. In single-turret mode, if a turret has multiple gun instances, the Workshop creates barrel groups via `multibarrel.create_barrel_groups`; the exported configuration package's `tank_workshop/multibarrel/<nation>/<name>.json` records each barrel's elevation, damage, pivot, and muzzle.  
- **Extra turret**: extra turret geometry is merged into the Hull visual as `HP_gunJoint_N`/`HP_gunFire_N`; in data it is still not a WoT "second turret slot". If it only needs to fire together with the main gun, it can approximate multi-gun; independent rotation/aiming requires the runtime route in Section 5.3.

## 5.3 Multiple Barrels in One Turret: Data Package + Offhangar2 5.24 Independent Runtime

### 5.3.1 Runtime Structure and Usage Flow

The current source provides `barrel_runtime.py`, `offhangar_multibarrel.py`, and `offhangar_salvo.py`, and uses `offhangar_package.py` to generate an independent Python 2.7 candidate package. The flow is as follows: [R43][R31][R47]

1. Add multiple barrels in a single-turret Workshop project: for example, duplicate a barrel with Shift+D and spread them laterally; set elevation, reload, damage, etc. for each barrel in the weapons panel.  
2. Set different elevation ranges and direct-hit damage for the main gun and secondary guns 2/3 respectively; confirm that yaw is shared within the same turret.  
3. Export the data package; the report includes:
   - 3 muzzles/barrels;
   - `barrel_runtime.config` points to `tank_workshop/multibarrel/<nation>/<name>.json`;
   - `visual_pitch='shared'`, `independent_pitch=False`, `independent_damage=False`;
   - Offhangar2 5.24 is required, and the multi-barrel runtime candidate package must be installed separately.
4. Build the runtime package:
   ```powershell
   py -3.11 -m tank_workshop.offhangar_package PATH\TW_Multibarrel_Runtime.wotmod
   ```
   The package contains Python 2.7 bytecode for `barrel_runtime`, `offhangar_salvo`, and `offhangar_multibarrel` and one entry `mod_zzzzzzzzzzzz_tw_multibarrel.pyc`.  
5. Put both the data package and the runtime package into the test client's `mods/<version>/`, restart the offline test client, and check load logs, asset conflicts, and module versions.  
6. Enter an offline battle, aim the main gun at +25°/−9°, and check the actual angles of the three barrels; with dispersion off, check that the three barrels fire in sequence at 0/0.2/0.4 s, each deducting one round, and that reload begins after the third shot. [R28]

The runtime entry reads the vehicle type tag, looks up `tank_workshop/multibarrel/<nation>/<name>.json`, and writes an independent X-axis elevation matrix for each secondary gun in `turret.publishServerGunAngles`; `SalvoBridge` takes over `vehicle_shoot` and submits projectiles, damage, and muzzles independently for each gun. This runtime is an **Offhangar2 5.24-specific offline candidate**, not a cross-version general engine mechanism. [R47]

### 5.3.2 Current Limitations

- `barrel_runtime` configuration is generated only for multiple barrels under the same main turret (`all(b['turret']==plan['main_turret'])`); extra turret groups do not automatically get this runtime package.  
- The current data package shares the main gun's elevation by default; per-gun elevation/direct-hit damage must be paired with the 5.24 runtime and has not been verified in-game in this release (the archive has separate live acceptance records).  
- The `multiGunEffects` entry count must equal that of `multiGun`; on the custom salvo mechanism route, the route decides whether to write `multiGunEffects`, and two effect paths must not be stacked on the same vehicle without a plan.  
- With all three barrels firing, ammo/damage/reload are balance parameters; the `多炮管实机验收` record settles each of the three shots once, so reload and ammo count must be designed as intended.

## 5.4 Extra Turrets: The T28MT-Style Offline Runtime Route

The archive `多炮塔机制可行性研究` developed from pure analysis on 2026-09-13 into a six-step implementation for T28MT; it is the reference route for "secondary turrets that can move and shoot". [R22][R23][R24]

### 5.4.1 Route Selection

- Visual only: bake secondary turret geometry into the turret/hull model (simplest).
- Pseudo multi-turret: register the secondary turret's barrel as an extra barrel of `multiGun`; the secondary turret follows the main turret and shares reload/traverse limits; only "the secondary turret fires along with the main gun" is achieved.
- Runtime multi-turret: make the secondary turret an independent node/submodel in the Hull visual, with the mod writing node matrices each frame and separate fire control. This is the T28MT route.
- Engine-level multi-turret: requires native client turret arrays, independent rotators, independent reticles, and protocol; outside the scope of the current client/live server.

### 5.4.2 T28MT Six Steps and Their Engineering Meaning

| Step | Key actions | Archive points |
|---|---|---|
| 1 Separate the model | Cut the main turret, secondary turret, and barrel from the official/custom model; place secondary turrets as separate nodes under the Hull node | Do not add a second turret component; WoT recognizes only one turret; secondary turrets use "node + mod" |
| 2 Library import/rename/registration | New vehicle ID, component names, `list.xml`, `secret` tag, independent `components` table | Avoid overwriting official vehicles; delete the cache; avoid ID/component ID conflicts |
| 3 Replace the hull with self-built parts | Create own Hull, Turret, Gun, Chassis assets and keep the necessary skeleton | A self-built hull is the dividing line between "true porting" and "reskinning" |
| 4 Independent submodels and client driving | Write secondary turret/gun nodes as independent submodels; the mod drives node matrices every frame | Requires a custom runtime; the data package alone is not sufficient |
| 5 Dual-barrel firing effects and salvo | `multiGun`, effects, main/secondary gun timing, `vehicle_shoot` takeover | Balance visuals, ammo, reload; avoid conflict with native `twinGun`/`dualGun` mechanisms |
| 6 WoWS-style one-click salvo | Independent muzzle, shotID, and damage per gun; aiming/traverse gating | Only fire guns that can aim; do not fire unaimed; prevent two sets of effects/reload |

The final firing sequence of T28MT's main gun and two secondary turrets was once designed with the main gun firing first and the small turrets following 0.5 s later; however, the current research also records problems such as "secondary gun node matrices are written but the picture does not move" and "texture misalignment" (KV222 live record). [R32] This shows: **writing node matrices is only a necessary condition; the model, materials, parent matrices, palette, and node order must ultimately be verified**.

### 5.4.3 Node and Matrix Conventions for Extra Turrets

- Extra turret nodes must have real nodes in the Hull visual addressable by `compoundModel.node(name)`; joint naming is recommended to follow `HP_gunJoint_N`/`HP_gunFire_N`, or the T28MT convention `HP_gunJoint`/`HP_gunFire`, `HP_gunFire_L/R`.  
- Node matrix updates should be computed each frame from the current turret/aim direction, and must ensure that children (muzzles, attached guns) move with them; if only the turret node moves and the children are not in the same hierarchy, the muzzle drifts.  
- For skinning/binding, node indices are bound to weight indices; new HP nodes should be placed after the used weighted bones to avoid rewriting existing weight indices. [R25]
- If using independent submodels in the hull visual, mind `treatAsWorldSpaceObject`, `nodefullVisual`, `renderSet node`, material numbering, and index order; KV222's texture misalignment and the secondary gun having no elevation belong to this class of problems.

### 5.4.4 Fire Control and Known Pitfalls

- The offline side has no server confirmation; projectile origin/velocity/dispersion/hit resolution are handled by client Python, with the `vehicle_shoot` hook as the main entry. [R24][R15]
- Each gun has its own muzzle `HP_gunFire*` and local direction; aiming gating (e.g., horizontal deviation ≤ 5°) should compare the world orientation of the muzzle node with the aim direction at the moment the trigger is pulled.  
- `twinGun`/`dualGun` are single-gun multi-barrel engine mechanisms; if the custom multi-turret route takes over `vehicle_shoot`, it must avoid duplicate triggering with these native state machines (e.g., the T28MT route disables charged salvo, clears `isDualGun`, and then uses normal reload).  
- Python 2.7 bytecode merging must not arbitrarily change function signatures/defaults; defaults reside in the outer code object, and with more than two defaults there is no replaceable constant slot. T28MT passes salvo data through a function attribute (`_fireShell.volley`), keeping the signature unchanged. [R24]
- Each shot has its own `shotID`, damage/ammo deduction, and reload timer; replaying the same projectile cannot disguise multiple shots, otherwise damage/ammo/reload will not match.  
- Cancel callbacks when exiting battle/changing vehicle/dying/entering menus; pausing operations on the same vehicle preserves per-gun reload, while changing vehicle/battle clears it. [R26]

## 5.5 Multi-Turret Scene Checklist

1. Are the main turret and main gun uniquely determined by `weapon.control=main`?  
2. Is there one chassis and one hull; at least one turret; and is each turret's gun and muzzle complete?  
3. Do `multiGun` and `multiGunEffects` have equal entry counts; are camera/effects/sound compatible?  
4. Do extra gun positions have real nodes, correct parents, and muzzles; is the muzzle local position converted to main turret coordinates?  
5. Is the required independent runtime installed (5.24 multi-barrel candidate for multiple barrels in one turret; T28MT-type runtime module for extra turrets)?  
6. Does that runtime match only the target vehicle and not affect other vehicles?  
7. After exiting battle, changing vehicles, and restarting, are callbacks, node matrices, and reload states cleared?  
8. Does the game log contain `Workshop multibarrel`/mechanism initialization logs; are there warnings about missing pivots, missing muzzles, or asset conflicts?  
9. Has the new export package undergone its own live acceptance, rather than reusing the test conclusion of the previous package?

## 5.6 Multi-Turret/Multi-Barrel Capability Matrix

| Capability | Current Workshop output | Independent runtime/archive route | Acceptance status |
|---|---|---|---|
| Multiple barrels in one turret (count, per-barrel elevation/damage configuration) | Yes, data package + `barrel_runtime` configuration | Offhangar2 5.24 multi-barrel runtime candidate | Archive live acceptance; current package needs per-package testing |
| Multiple barrels in one turret salvo/ammo/reload | Data package declaration | `offhangar_multibarrel`/`offhangar_salvo` | Archive has live tests; current needs version adaptation |
| Extra turret independent rotation | Nodes/data (merged into Hull visual) | T28MT/T28MT-type custom module | Research/partial prototype; current tool does not generate runtime packages automatically |
| Extra turret independent firing | Data (`multiGun`/named joints) | `vehicle_shoot` takeover + independent muzzle scheduling | Research/prototype; the data package alone is not sufficient |
| Live multiplayer | Not supported | Not applicable (server authority/anti-cheat) | Offline environment only |

<!-- PAGEBREAK -->

# Chapter 6 World of Warships and War Thunder Tank Import Workflow

## 6.1 Shared Principles and Delivery Forms

When models from WoWS (a BigWorld-generation engine) and War Thunder (Dagor engine) enter WoT, the commonalities are more fundamental than the differences: both must ultimately be converted into WoT's "four-piece" part files and placed into the vehicle registration, armor/collision, weapon, and mount systems. The original files from either side are not `model/primitives/visual` that WoT can load directly; conversion products must pass organization and read-back acceptance through the Workshop/historical scripts. [R8][R12][R16]

### 6.1.1 Three Delivery Boundaries

1. **Model sources**: take only the three kinds of static geometry from `hull`, `turret`, and `gun`; the chassis, tracks, running gear, and collision continue to reuse the host in the vast majority of projects (or follow an independent physical-track/Havok route).  
2. **Delivery forms**: can be either a replacement-style UML appearance package or an add-on vehicle; the two differ in registration, icons, values, and collision requirements. In the archive, TAP's Abrams, Leopard 2A5, and T-90A are cases of reskinning/shared host collision, not the criterion for a complete port. [R17][R20]  
3. **Acceptance levels**: the model entering the garage, rendering correctly, and showing textures normally ≠ combat-ready; firing, damage, turret/barrel motion, self-collision, and account ownership must all be tested item by item.

### 6.1.2 Key Differences Between the Two Sides

| Dimension | WoWS | War Thunder |
|---|---|---|
| Engine and container | BigWorld family; plaintext `.geometry` + `ENCD` meshopt; `.visual`, external `.mfm`, `assets.bin` | Dagor; `.dag` node scene tree; vromfs/vromfs.bin, blk, dxp/ddsx, `GameParams`, etc. |
| Model format and LOD | `.geometry` without `.primitives`; LOD inside `.visual` | `.dag` contains `lod00..lod03`; take by `lod00` |
| Geometry/vertices | `set3/xyznuviiiwwtbpc`, stride 36; needs repackaging into WoT `BPVTxyznuvtb` (32B) or skinned header (40B) | Usually exported as standard OBJ (X width/Y up/Z length); vertices/normals handled per WoT axes |
| Materials/textures | `TL2_SHIPMAT_PBS_*` etc.; normals often R/G, must be rearranged to X→G, Y→A | `_c`/`_n`/AO/rough/metal etc.; DDS standard header, BC7 must be converted to DXT1/5 |
| Initial extraction tools | `wowsunpack.exe` v0.45.0; export GLB; `--parse-visual` | CDK + Blender Dagor plugin; or `wt_ext_cli`/`wt-tools`/`WtFileUtils` |
| Typical difficulties | vertex record encoding, normal orientation/hard edges, normal-map channels, BC7 encoder, turret/gun split | missing content packages for some vehicles, `.dag` splitting/axes, list32, Crash/parent hierarchy, physical tracks and Havok |

## 6.2 World of Warships (WoWS) Import into WoT Workflow

### 6.2.1 Capabilities Proven to Work

Archive conclusion: WoWS models can be turned directly into WoT parts; the E-100 chassis + Yamato 460 mm triple turret has entered the garage and rendered correctly, and has been confirmed on the user's live client as "completely normal". But "getting the geometry on screen" and "complete combat parts" are two different levels; the early M3 joint/elevation tests and the new exports still require item-by-item acceptance. [R8][R12][R13]

WoWS-side measurements:

- `wowsunpack.exe`: full VFS table about 553,229 entries; `game-params --id EU` → 229,676,736 B JSON / 23,585 entries; `export-ship "Yamato"` about 11.2 seconds, output 81,203,368 B GLB (324 nodes, 317 meshes, 79 materials, 1580 accessors).
- The Yamato 460 mm triple turret (`JGM178_460mm_45_Type94`) `.visual` node tree has 16 nodes, including `Rotate_Y`, `Rotate_X`, `HP_gunFire1..3`, `HP_JGA_1/2`; these correspond to WoT's `HP_turretJoint`, `HP_gunJoint`, `HP_gunFire`. [R8]
- `.geometry` and WoT `.primitives_processed` are of the same family but different formats: WoWS uses 36B-stride `xyznuviiiwwtbpc`, while WoT needs 32B `BPVTxyznuvtb`/40B skinning; normals, indices, TBN, and the section table must all be rewritten.
- The WoWS hull LOD0 `TurretShape` extent 6.0 can provide a basis for LOD selection during extraction; the turret and gun split can be done with the geometric boundary constant `SPLIT_FRAC` along the forward axis and the elevation pivot constant `PIVOT_FRAC`, without relying on skin-weight splitting. [R8]

### 6.2.2 Extraction and Conversion Pipeline

The archived 5-script pipeline can be productized as a whole: [R8]

| Script/Step | Responsibility |
|---|---|
| `_wows_to_wot_part.py` | Core converter: GLB → WoT `.primitives_processed`; 136B BVT envelope, normals 4×int8, hard-edge smoothing split, TBN, index reversal |
| `_repack_normal_wot.py` | Normal-map channel rearrangement (WoT's G/A convention), with its own BC3/DXT5 encoder and mip chain |
| `_repack_gmm_wot.py` | Metallic/gloss map horizontal alignment (official statistical means such as R95/G70), reusing the BC3 encoder |
| `_gen_neutral_ao_*` / `_gen_white_ao_*` | Generate AO placeholder images (including 128B header assertion and decode self-check) |
| `_build_e100_yamato.py` | Build vehicle: read host XML → change internal name/ID → take official material → swap textures → generate visual/model → write registry and list.xml |

The pipeline order can be summarized as: unpack/list the full table → take GameParams/export GLB or `.geometry` → identify LOD0 → split turret/gun (or group by part name) → normalize coordinates/scale → write WoT static primitives/visual/model → texture conversion → host XML/registration → read back/enter the game.

### 6.2.3 Scale, Axes, and Pivots

- From the Yamato's length of 17.896 WoWS units corresponding to 263 m and beam of 2.728 corresponding to 38.9 m, the true ratio is derived as approximately **1 unit ≈ 14.5 m**; this is a starting point at true scale, not a fixed value adapted to any host. [R8]
- The E-100 + Yamato turret demonstration actually used **SCALE=3.0**, because a factor of 14.5 would make the turret larger than the E-100; therefore "the scale factor is a product parameter, not a physical constant." [R8]
- Turret/barrel may be a merged mesh in WoWS; the measured approach uses `SPLIT_FRAC` and `PIVOT_FRAC` along the forward axis for splitting, rather than a skin-weight approach.  
- Pivots/muzzles must be realigned per WoT semantics: `HP_turretJoint`/`HP_gunJoint`/`HP_gunFire`; visual mount points and XML positions are written in pairs.  
- For a cross-scale combination such as "Yamato turret mounted on an E-100," the true ship ratio cannot be carried over; visual adaptation and combat-parameter validation must be done against the host's armor/hull size.

### 6.2.4 Materials and Textures

- WoWS normal-map channels are R/G; WoT needs X→G, Y→A, then Z reconstructed. Without rearrangement, tangent-space normals fail (similar to "all flat/all black").  
- Normals in the source GLB may be invalid (the angle to the geometric average is close to 90°), and are often shared smoothed vertices; normals must be recomputed from geometry and hard edges split by part threshold (turret about 10°, barrel about 35°).  
- When textures are BC7, the WoT 2.3.1 shader does not consume them directly; textures that involve channel/value modification must be lowered to DXT5 (the archive's own BC3 encoder); albedo that is merely copied can retain its original format (but target client capability still needs confirmation).  
- The per-channel semantics of GMM remain inconclusive in the archive (the R/G mean alignment method works, but is not a strict semantic restoration); visual and live-client comparison should be made before use.

### 6.2.5 Eight Admission Checks

The archive solidified the hard constraints of WoWS conversion into 8 checks; any external model should pass these checks first: [R8]

1. Normal encoding = 4×int8/127, with the 4th byte equal to 0.  
2. Normals face outward (proportion opposite to the stored winding face normals > 85%).  
3. Normal-map channels X→G, Y→A, Z reconstructed.  
4. Source normal trustworthiness: angle to the geometric average < 40°; otherwise recompute from geometry.  
5. Hard edges split by part threshold (turret/barrel differ).  
6. TBN: `B = cross(N,T)·w`; tangent and binormal must not be identical.  
7. Materials read back item by item, texture properties pointing to this vehicle's files; `<Bool>` uses `true/false`.  
8. The geometry ownership boundary and the elevation pivot must be two separate constants and must not be conflated.

### 6.2.6 Integration with the Workshop

The current Workshop has no "one-click WoWS import" button; WoWS conversion takes the converters/scripts in `技术归档与研究/WOWS转WOT技术路线` as upstream. The converted static model can:

- be imported into the Workshop as an OBJ/ZIP/static WoT model, then bound/registered as four components;  
- or be written directly into `item_defs`, models, and textures following the archive's "add vehicle" packaging route;  
- if it is to enter a host such as the E-100, use the add-on route for the same nation/vehicle type rather than overwriting the original vehicle; multi-barrel/multi-gun runtime mechanisms are handled as independent runtimes per Chapter 5 and Chapter 8.

## 6.3 War Thunder Tank Import into WoT Workflow

### 6.3.1 Extraction Routes

The archive lists three extraction routes, ordered by cost: [R16]

- **A (recommended) CDK + Blender Dagor plugin**: after installing the CDK, install `WarThunderCDK\dagor_cdk\pluginsBlender` in Blender; `File > Import/Export` shows `Dagor Engine (.dag)`; `.dag` can be imported directly. Original assets are on the CDK side; tanks are usually `<车辆名>_lod00.dag` + `_c`/`_n` textures.
- **B Game package unpacking**: `wt_ext_cli` unpacks vromfs/blk; `vromfs_unpacker`, `dxp_unpack`, `ddsx_unpack`, and `blk_unpack` from `wt-tools` handle the rest; WtFileUtils can be used for Python batch processing.  
- **C Custom parser**: with DagorEngine as the format authority, write a `.dag` reader; not recommended unless a batch tool is needed.  

Local measurements in the archive once found a "half-installed" War Thunder client: the `content` directory was missing, there were no `.dag` and `.pkg` files, and only the `content.hq` texture/cockpit packages were visible. Therefore, before extraction, the client content packages/CDK must be confirmed available; the presence of the exe alone is not enough. [R16]

### 6.3.2 Part Splitting and Axes

- A WT vehicle is multiple nodes in one `.dag`; WoT needs four parts (Hull, Turret_01, Gun_01, Chassis).  
- Archive recommendation: Hull takes hull + side skirts + add-on armor; Turret_01 takes turret + gun shield; Gun_01 takes barrel + breech; Chassis is usually borrowed from a WoT host (WT wheels are not interchangeable).  
- Origins: Hull at horizontal center/track ground contact; Turret at the turret ring center and the turret-bottom sealing plane; Gun at the trunnion center; Chassis uses the host `hullPosition`.  
- Use only `lod00`; discard nodes such as `_crash`/`_dead`/`_nc` to avoid "an extra vehicle beside the vehicle" or dead-mesh interference.  
- Axes/units must be confirmed by measurement. Differences between the WoT primitives storage order and the WT Dagor coordinate family cause the model to flip; coordinates and normals must be handled together.  
- Large models use `list32` directly (u32 indices); TAP's Abrams/Leopard 2A5/T-90A have proven that the client accepts it, so there is no need to reduce faces for u16. [R16]

### 6.3.3 Finalized Pipeline for Cn99A

The archive's 2026-10-31 finalization gives directly reusable steps for standard WT models. The input is `ZTZ99A.obj` (245,912 faces, 275,524 vertices, `vn=0`, 199 named objects): [R18]

1. Group by object name:  
   - `Chassis` = names containing `wheel|track|suspension` (50 objects, 51,494 faces);  
   - `Gun` = `gun_barrel|gun_mask` (2 objects, 11,962 faces);  
   - `Turret` = `turret` (58 objects, 46,149 faces);  
   - `Hull` = the rest (89 objects, 136,307 faces).  
2. `merge_parts.py ... --keep-all`; deduplication by face position is prohibited (it once lost 24% of the faces and produced red/white fragments).  
3. `weld_and_smooth.py <part>.obj <part>_sm.obj 35`: weld vertices and smooth at 35°, supplying vn.  
4. `obj2wot.py` converts to WoT, with parameters `--axes-wot`, `--pivot`, `--uv neg`, etc.; **normals from standard WT export are already in game axes, so `--axes-wot` must not swap normals again**.  
5. `post_visual.py` hooks up real textures (AM/ANM/AO + detail) and removes the `colorIdMap` pointing to generic images.  
6. `fix_transform_rows.py` writes `<transform>` as `<row0>..<row3>`; do not write a single row of 12 numbers, otherwise `HP_gunJoint`/node translation is ignored and the barrel drops to the ground.  
7. `shift_primitives.py Hull/Turret --y ...` adjusts height; the document also records the specific scenarios where "XML position fields have no effect on rendering"; the measured result is final.  
8. Node/parameter pairs: Hull `HP_turretJoint <row3> = 0 0 0`; Turret `HP_gunJoint = 0 0.79 1.17`; XML `gunPosition = 0 0.79 1.17`, `turretPositions = 0 0 0`; Gun visual renderSet node = `Gun`.  
9. `doubleSided`: Hull/Turret_01/Gun_01 = `true`; Chassis = `false`; do not disable it for thin-sheet decorations.  
10. Delete `data.wgpdc` and start the test.

### 6.3.4 Chassis, Tracks, and Physical Tracks

WT tracks/running gear cannot be moved directly into WoT. The Workshop/archive has the following levels of handling:

- **Host chassis reuse**: simplest; suitable when only replacing hull/turret/gun, or as a UML reskin; physics/collision/tracks are inherited from the host.  
- **Own chassis exported from Blender**: the archive's Cn99A case uses `WoT-Blender-Toolkit`, imports `.visual_processed` into Blender, builds an ARMATURE, rigidly binds by bone names `Track_*`/`WD_*`/`W_*`, and exports 4 skinned renderSets; this requires extensive patching (Y inversion, nodefullVisual/visibilityBox, texture routing, deleting GMM/ID) and stepwise acceptance. [R19]  
- **Physical tracks**: archive document `05` gives the five-piece scheme: `.track` polyline + `segment` track links + `physicalTracks` + `splineDesc` + `Track_*` bone chain/skin strip; the WT side provides wheel centers, radii, pitch, and track lateral centerlines, and the generator produces `.track` and track links. This route is closer to "tracks that can truly deform," but it had not yet been delivered as a one-click feature in the 2026-12-30 Workshop. [R21]  
- The joint indices, radii, and lateral offsets of `physicalTracks` and `trackDebris` must not be copied across vehicles; track width/wheel diameter must be recalculated for the given vehicle. Left and right track materials must not be shared; if `trackNodes` is to be written, 14 nodes must be aligned.  
- The three WT TAP reskin vehicles (Abrams/Leopard/T-90A) serve only as a reference for "ported parts that work"; only the T-90A additionally has a partial physicalTracks. They are not complete evidence for a full 99A port. [R17][R20]

### 6.3.5 Battle Data and Crash Layer

Archive document `38` compares Cn99A with two playable WT ported vehicles and summarizes the differences in three layers: [R20]

1. XML: playable vehicles have only `tracks + trackNodes + wheels`; Cn99A also attaches `splineDesc`, `physicalTracks`, etc.; battle may hard-crash due to missing nodes/paths.  
2. Model: requires the `crash/lod0` three-piece set; `Chassis.model` should not carry a cross-vehicle `<parent>`, otherwise it references another vehicle's nodes; missing crash/parent errors crash in battle.  
3. Skinning: multi-bone vs single-bone tracks affect track deformation, not "whether battle can be entered"; the archive's multi-bone rebinding remains a follow-up item.  

The corresponding automated check `battle_check.py` has 34 items, and the patch `apply_fixes.py` provides `fix_parent`/`fix_crash`/`fix_spline` and rollback; in the sandbox `FAIL 0 / WARN 0 / OK 34`, while real deployment at that time still had `FAIL 3 / WARN 1 / OK 32`. This shows that from "the model is in the garage" to "battle can run" there is still independent XML/hierarchy/skeleton verification. [R20]

### 6.3.6 Armor, Collision, and Havok

Collision/collision geometry (CollisionGeom) inside WT's `.dag` cannot be used directly by WoT; the archive's route is: the WT model provides appearance, while the WoT side separately builds Havok hit geometry, or first borrows the host Havok and then reshapes it step by step. [R17]

- `hitTester` → `collision(_client)/<Part>.model` → `.havok`; armor inspection, foliage-penetration silhouette, enemy aim box, and hit geometry share the same source.  
- If there is no own `.havok` and `collisionModelClient` points to its own `.model`, the silhouette disappears; this verifies that the silhouette is not an independent model. [R17]  
- The complete Havok workflow requires all four components to have actual geometry, actual XML mounts, and a built solid recipe; see Chapter 7 for details.  
- The Gustav project falls back to the host hit geometry when lacking its own Havok, which proves that without its own Havok there is no own armor/silhouette; see [R35] for related evidence. TAP's Abrams/Leopard/T-90A share the host collision when "reskinning" and cannot serve as a sample of a "complete port with its own collision." [R17]

### 6.3.7 Delivery Forms: UML Reskin and Add-On Vehicles

- **UML model-swap package**: changes only the appearance of the vehicle the player is currently driving (friendly/enemy vehicles unchanged); install the UML and then the vehicle package; F5 to load, verify via logs/notifications. Suitable for quick effect/skin preview; does not solve collision or independent values.  
- **Add-on vehicle**: requires a new ID, registration/component tables, icons, thresholds, collision, etc.; models and values are independent, and complexity is higher. The archive's three WT TAP vehicles are essentially reskins/shared host collision; the true add-on 99A research is still ongoing at the track/physics/Havok levels.  
- The current Workshop's OBJ/ZIP import and four-component TAP can be used as the second half of the "add-on" path: first convert/group/calibrate the WT model, then import it into the Workshop and complete registration per Chapter 3. When a pure UML reskin is needed, it can be made independently following the archive's UML route, without Workshop add-on registration.

## 6.4 Common Acceptance Checklist for Cross-Game Import

- [ ] Source content packages/CDK are complete, `lod00` and textures are available; `_crash`/`_dead`/`_nc` are not mixed into the appearance.  
- [ ] Axes, scale, ground contact line, turret ring, trunnion, and muzzle positions are correct; XML/visual mount points are written in pairs.  
- [ ] Normal encoding/orientation, hard edges, TBN, index order, and geometry envelope are correct.  
- [ ] Texture format/channels/booleans/reference paths are correct; BC7 is not dumped directly into the 2.3.1 shader.  
- [ ] Vertices/indices use list32; `geometrySize`, bbox, and triangle count read back consistently.  
- [ ] If add-on: registration/ID/component tables/account path are correct, cache deleted, `HANGAR READY`.  
- [ ] If a complete port: own Havok, crash/parent/battle data, turret/barrel/firing, account/purchase, and exit-reenter are each accepted separately.  
- [ ] New output packages have a manifest for this package, hashes, and `game_tested` status; live-client conclusions from old packages are not reused.

<!-- PAGEBREAK -->

# Chapter 7 Armor and Havok Collision Workflow

## 7.1 Shared-Source Relationship of Armor, Hit Geometry, and Silhouette

WoT armor is not an independent "thickness mesh"; it consists of two major parts: [R4][R17]

1. The armor slices and values in the vehicle XML under `item_defs` (`armor_1…armor_N`, main armor/spaced/module classification, thickness, durability, etc.);  
2. The `.model` + `.havok` hit geometry pointed to by the client's `hitTester`, and the index/zone semantics of armor materials.

The archive's empirical conclusion is: **armor inspection, foliage-penetration silhouette, and enemy aim box all use the same client Havok**; there is no independent "silhouette model" resource. Therefore "making armor" and "making a silhouette" are the same deliverable in WoT: `collision(_client)/*.havok` + the XML `armor_N` values. [R17]

For the four components, four private Havok files are needed (Hull, Chassis, Turret_01, Gun_01); for the Workshop implementation see [R53]; client and server forms exist in `collision_client/` and `collision/` respectively (historical projects' server references may be retained). `.model` is BigWorld's plaintext/packed shell, and `.havok` is a supported Havok 2020 package. [R4][R17]

## 7.2 Armor Annotation and Geometry Preparation

### 7.2.1 Normal Production Steps

The archive's standard workflow is as follows: [R4]

1. Open an existing vehicle project in the Workshop, import and confirm the collision surfaces of the four components—hull (Hull), chassis (Chassis), turret (Turret), and gun (Gun); confirm thickness, main armor/spaced armor/external module classification, and module identity face by face. All four components require actual geometry.  
2. Select the original `.wotmod` for the same vehicle. Read the `hullPosition`, `turretPosition`, and `gunPosition` of the actual vehicle XML inside, and convert the project surfaces' world-space geometry into local meshes for the corresponding components.  
3. Prepare a complete physics recipe for the current local mesh; on the GUI's "Armor & Collision" page click "Bind complete three-branch physics input", then click "Export collision patch (merge into existing vehicle package)"; the "Review & Export" page also provides the same export. Binding and export are two separate actions; export itself does not save/rewrite the project.  
4. The recipe must contain all four components; each entry records `input_geometry_sha256`, the completed `source_havok`, that file's `sha256`, and `shape_item`; the schema is `workshop.complete_collision_geometry.v1`.  
5. After a position or topology change, the corresponding component's convex decomposition and recipe should be rebuilt; for thickness edits where geometry is unchanged, the solid input can be reused.  
6. The exporter generates a private Havok for each of the four components; each fully contains the `collision`, `physics`, and `trigger` branches and arranges a compact root structure `root compact`.  
7. Merge one vehicle XML and four private Havok files into the original package by explicit resource keys; the original `meta.xml` keeps its original bytes, and the original water scripts, render models, textures, and other scripts are preserved item by item.  
8. Check the `collision.json` review report: input hashes, `changed_existing_files`, `added_files`, original-member preservation records, three-branch build records, and `installation.ready`.  
9. Installation, deactivating the old package, and restoring caches are independent deployment steps; Workshop export does not directly modify the client.

### 7.2.2 Measured Sample

Real ZBD86 project replay: 356 hit surfaces, 80 physics convex blocks (45/2/31/2), 94 external module surfaces (84 explicit identities + 10 derived from the unique candidate of the native gun's zero-hull-damage device); original 50/80/200 mm, normal armor factor 1, and native module semantics were verified face by face. The 10 derived surfaces retain their original null source and are not written back to the project. [R4]

### 7.2.3 GUI and CLI Entry Points

The GUI provides, on the "Armor & Collision" page:

- Import armor OBJ;
- Per-face thickness/classification/module identity editing;
- "Bind complete three-branch physics input";
- "Export collision patch (merge into existing vehicle package)".

CLI example (paths are placeholders; use your own output directory and client directory in practice): [R4]

```powershell
py -3.11 -m tank_workshop.collision_workflow `
  --project "PATH/VEHICLE.wotproj" `
  --base-package "PATH_OR_CLIENT/mods/2.3.1.2/VEHICLE.wotmod" `
  --output "PATH/NEW_OUTPUT.wotmod" `
  --client-root "PATH/CLIENT" `
  --version "2.3.1.2" `
  --geometry-recipe "PATH/geometry_recipe.json"
```

A package with multiple vehicle definitions requires additionally specifying `--vehicle-xml`; when the original package contains multiple vehicle definitions, omitting it is ambiguous.

## 7.3 Binding the Physics Input Recipe

### 7.3.1 Registering Built Inputs

If convex/compound inputs with the same geometry already exist, the "registering built physics inputs" path can be used:

```powershell
py -3.11 -m tank_workshop.collision_workflow `
  --project "PATH/VEHICLE.wotproj" `
  --base-package "PATH/VEHICLE.wotmod" `
  --client-root "PATH/CLIENT" `
  --output "PATH/NEW_INPUT/geometry_recipe.json" `
  --capture-from "hull=PATH/Hull.havok" `
  --capture-from "chassis=PATH/Chassis.havok" `
  --capture-from "turret=PATH/Turret_01.havok" `
  --capture-from "gun=PATH/Gun_01.havok"
```

This entry point checks the actual three branches, root closure, component geometry, identity bodies, and caches, then copies the four inputs into the `geometry_inputs` directory adjacent to the manifest; the manifest is created only after all checks pass. If the four components share the same resource path within the same owner directory, production is aborted to avoid a later-written component silently overwriting an earlier one. [R4]

### 7.3.2 Hashes and Geometry Binding

The complete workflow has two independent hashes:

1. **Project geometry hash**: local mesh content → `input_geometry_sha256`;  
2. **Physics input hash**: `source_havok` file digest;  

Production proceeds only when both match. Manually editing the recipe digest does not equal rebuilding the solid; if input validation fails, rebuild the input first and do not bypass geometry binding. [R4] Input review includes closed, positively oriented source shells; source vertices/edge midpoints/face centers covered by convex bodies; and convex surface/interior probes falling within the union of source shells. It can intercept the negative case where "the identity transform and cache are self-consistent but the shape is still the host's."

## 7.4 Three-Branch Havok Export and Root Graph Cleanup

### 7.4.1 Why Three Branches Are Required

The archive's 99A underground-rectangle problem shows that replacing only `collision` while retaining the host `physics/trigger` produces incorrect physics behavior; the bbox is an input to another consumer, and changing the bbox alone cannot complete the three-branch replacement. Therefore the complete workflow must cover all of: [R4][R17]

- `collision`: hit/armor inspection/silhouette;  
- `physics`: physical shapes and motion contact;  
- `trigger`: trigger zones and related mechanisms;  
- root graph closure / root compact;  
- component local coordinates consistent with actual XML mounts.

### 7.4.2 Output and Read-Back

- One private Havok per part, with all three branches complete; produced for all four components.  
- root compact: remove unrelated/host-residual nodes while keeping the root structure closed.  
- Independent read-back: not only write the files, but also read them back from the new package to verify entries, types, geometry, and references; the report distinguishes `sampled_coverage=true` from `source_solid_equivalence_exact=false`, and bidirectional sampling is not treated as proof of an exact boolean union.  
- The original `HitTesterManager`/reference paths, material indices, and armor zones must be synchronized; the N in `armor_N` corresponds to the material index, and when modifying shapes and zones you must not change only the values. [R17]

### 7.4.3 Supported Boundaries

The current Workshop supports the verified layout of SDK20200200 and explicit prepared convex inputs; automatic convex decomposition of arbitrary new non-convex meshes and authoring for arbitrary Havok SDKs are outside the current entry point's commitment. The Workshop can read, validate, and connect bound physics solids into the three-branch build chain, but it is not a general Havok modeler. [R4][R7]

## 7.5 Same-Vehicle Single-Package Merge and Conflict Conventions

### 7.5.1 Explicit Updates Only

The single-package patcher only performs explicit-key replacement/new file: it does not absorb other mods and does not generate extra sidecars; the root `meta.xml` keeps its original bytes; all old files are retained except for explicit updates. Its review report includes: [R4][R46]

- input hashes and product read-back;  
- `changed_existing_files`, `added_files`;  
- original-member preservation records;  
- three-branch build records for the four components;  
- `installation.ready`.

### 7.5.2 Conflict and Rejection Conditions

The following conditions cause the build/merge to fail or `installation.ready=False`: [R4]

- member path traversal, symlinks, casefold duplicate names, file/directory conflicts, ZIP64 output;  
- a package in `sources.mods` other than base providing the same XML or other identical resource paths (even if byte-identical, it is a real load conflict);  
- any loose file in `sources.loose` that overrides a resource to be delivered (identical bytes also count as an override);  
- the four components sharing a resource path within the same owner directory;  
- input hash mismatch, no complete physics input binding, or an attempt to auto-"guess" when there is no common solid input;  
- the root meta / existing water scripts / render models / other scripts being unexpectedly rewritten.

Do not treat filename sorting or prefixing as a conflict resolution: side-by-side sidecars with duplicate XML trigger load conflicts; re-merge into a single package or keep only one provider. [R4]

## 7.6 Verification, Deployment, and Evidence

- Offline: 200 regression items pass (0 failed/errors/skipped); covers three-branch geometry, host-entity-residual negative cases, armor semantics, same-vehicle single package, native vehicles, TAP, and delivery regression. [R4]  
- Real ZBD86 project replay and GUI route smoke testing; the GUI's "binding dirty state, cancel has no side effects" has independent records.  
- A user report of "test passed" can only be recorded verbatim as "the current integrated package was tested by the user", and must not be split into each sub-item passing.  
- Client installation, deactivating the old package, clearing `data.wgpdc`, and rollback are independent operations; back up the original package before deployment and verify the product/backup hashes before restoration. [R4]  
- `game_tested` and `installation.ready` are different concepts: the former is live game testing, the latter is the package's installation-readiness state.

## 7.7 Common Problems

| Symptom | Cause | Resolution |
|---|---|---|
| Collision reshaped but host shape remains | Only collision updated or wrong key overwritten; host physics/trigger residual | Check all three branches of all four components, root closure, references, and materials |
| Underground rectangle/ground penetration in battle | physics/trigger branch not replaced, or bbox inconsistent with geometry | Full three-branch export; recheck root and component coordinate systems |
| Armor inspection/silhouette disappears | `hitTester`/collisionModel points to a `model` with no havok, or silhouette resources were mistakenly deleted | Keep the correct `.havok` and `hitTester` reference |
| Package conflict/whole package abandoned | Same-path XML/resource duplicated across packages, or loose override | Merge into a single package or keep one provider; check the review report |
| Error after input geometry changes | recipe digest/convex input not rebuilt | Rebuild local geometry, convex decomposition, and recipe |
| Output `installation.ready=False` | Resource conflict/loose/path issue | Resolve item by item per the report; do not manually edit digests to bypass |
| Complex non-convex shapes fail | Arbitrary automatic convex decomposition currently unsupported | Externally produce convex/compound input in a supported layout, then register it |

## 7.8 Armor and Havok Production Checklist

- [ ] All four components have actual collision surfaces; per-face thickness/classification/module identity confirmed.  
- [ ] Use the same-vehicle XML's actual `hullPosition/turretPosition/gunPosition` for localization.  
- [ ] recipe schema, geometry hash, source_havok hash, and shape_item are complete.  
- [ ] All four private Havok files contain collision/physics/trigger, and root compact and independent read-back pass.  
- [ ] Explicit-key updates; untouched original members are preserved byte for byte.  
- [ ] Conflict/loose/path/casefold/ZIP64 checks pass.  
- [ ] The review report and `installation.ready` status are explicit; deployment and rollback are executed separately.  
- [ ] New outputs have live-client evidence for this package; old-package test conclusions are not used to override it.

<!-- PAGEBREAK -->

# Chapter 8 Ships and Multi-Main-Gun Workflows

## 8.1 The Ship Workshop's Six-Step Design Chain

The 2026-12-03 edition of the Workshop added "Ship Workshop" to the home page and retained it in the 2026-12-30 edition. The Ship Workshop is currently an **offline design project**, with six steps: [R6][R25]

1. **Hull & Mounts (hull & mounts)**: Import an OBJ/ZIP hull, preserving parts and materials; establish explicit mounts for the hull, turrets/naval guns, rudder, propeller, etc.; edit transforms, previews, and parameters.
2. **Sailing & Buoyancy (sailing & buoyancy)**: Edit water-surface parameters such as draft, surface speed, acceleration, damping, steering, and probes; reuse the existing water-surface configuration validation.
3. **Naval Weapons (naval weapons)**: Edit the shipboard weapon hierarchy, pivots, and production parameters; preserve geometric world positions; provide data for per-gun runtime configuration.
4. **Armor & Collision (armor & collision)**: Reuse the armor editor; can start from a local collision OBJ without automatically prompting for the tank client template; the full Havok three-branch still requires bound geometry recipes.
5. **Crew & Modules (crew & modules)**: Place crew, ammunition, power, fuel, and other modules; configure them explicitly to follow mounts.
6. **Review & Export (review & export)**: Perform a read-back check, save `.wotproj`, or export a ship design ZIP (containing the project, water-surface configuration, check report, and optional OBJ). A design ZIP is a production handoff package and cannot be installed directly as a `.wotmod`.

Each editor's "Finish/Apply" only commits to the current in-memory project; the toolbar "Save" or `Ctrl+S` writes it to the project. Canceling an edit preserves the original data. Reopening the project still returns to the ship six-step flow, avoiding inheriting tank identity or hidden vehicle fields. [R6]

## 8.2 Ship Data Model and Configuration Fields

`ship_workflow.py` divides ship design into "role mounts + sailing/buoyancy + weapon defaults + armor + crew + internal modules". [R45]

### 8.2.1 Mount Roles

| Role | Default axis | Description |
|---|---|---|
| `hull` | Y | Hull root mount; modules/crew follow hull by default |
| `turret` | Y | Turret/gun carriage yaw axis |
| `gun` | X | Naval gun pitch axis (barrel/trunnion) |
| `rudder` | Y | Rudder yaw axis |
| `propeller` | Z | Propeller rotation axis |

A mount must provide an explicit `pivot_world_m` (world pivot); it must not be guessed from the mesh origin. `bindings` is a list; each entry has a unique `id`, `role`, `node_ids`, `pivot_world_m`, optional `pose_sign` (±1), optional `parent_id`, `axis`, etc.; node binding must produce at least valid geometry; mounts form a parent-child hierarchy to avoid the same mesh being occupied by multiple unrelated mounts. Mount parent-child relationships must not contain cycles. [R45]

### 8.2.2 Weapon Default Parameters

`WEAPON_DEFAULTS` in `ship_workflow.py`:

| Parameter | Default value | Validation range |
|---|---:|---|
| Caliber `caliber_mm` | 76 | 1–2000 |
| Reload `reload_s` | 6 | 0.01–3600 |
| Ammo load `ammo_count` | 60 | 0–100000 integer |
| Yaw range `yaw_min_deg`/`yaw_max_deg` | −180…180 | min ≤ max |
| Pitch range `pitch_min_deg`/`pitch_max_deg` | −10…30 | min ≤ max |
| Yaw speed `yaw_speed_deg_s` | 20 | 0.01–360 |
| Pitch speed `pitch_speed_deg_s` | 10 | 0.01–360 |

These are "design parameters", not a per-gun runtime mechanism automatically generated by the current engine. Actual firing of multiple guns still requires the runtime adaptation of Section 8.4 or the historical complete mechanism modules.

### 8.2.3 Water Surface and Buoyancy

- `water` reuses `water_config`; the current validation corresponds to WoT small amphibious vehicles: draft 0.05–1.40 m, must be below the 1.5 m drowning threshold, front/rear probe distances each ≤ 8 m, half-width ≤ 3 m. [R6][R45]
- `waterline_y_m` is the offline waterline, stored separately from `water.draft_m`. HMS Victory's waterline is as specified by the user, not automatically measured from a thin plane in the source model; large ships are offline designs only, and real displacement, stability, mast/sail collision, and full-scale buoyancy have not been runtime-validated.
- When the hull model extent exceeds the coverage scale of the small probes, `validate_ship` emits a warning; the warning does not block saving, but requires the designer to make clear that it is not runtime acceptance.

### 8.2.4 Armor and Internal Modules

- `armor` is driven by the armor editor/collision OBJ; default thickness fields exist, but the design package does not automatically generate Havok.
- Internal modules may retain WoT's `ammoBay`, `engine`, and `fuelTank` fields with durability/position; sailing ships do not map real diesel-engine/fuel-tank semantics onto the ship — these fields are production abstractions. [R25]
- Crew roles are commander/gunner/driver/loader/radioman; `modules.attachments` binds module/crew tags to hull or ship mounts; positions and follow behavior are project previews only and do not automatically generate in-game internal hit boxes. [R45]
- `validate_ship` checks for zero triangles, invalid meshes/transforms, missing textures, missing mounts, weapon bindings, whether the waterline passes through the bounding box, invalid collision surfaces, etc., and outputs a report with `offline_editable=True`, `game_runtime_validated=False`.

## 8.3 Instance: HMS Victory Project

The archive `模型制作/HMS_Victory_英国十级HT_20261203` used the user-supplied Victory model to run through the ship six-step design flow and recorded the design data and boundaries. [R25]

### 8.3.1 Design Data

| Field | Setting |
|---|---|
| Ship name / internal name | HMS Victory / HMS_Victory |
| Nation / tier / vehicle type | UK `uk` / 10 / `heavyTank` (user-specified) |
| HP / price | 3200 / 6,100,000 (design draft) |
| Gun stations | 106 unique spatial barrel positions, 53 per side; four tiers divided by barrel-center Y into 32/30/30/14 |
| Caliber | Lower deck 162.8 mm, middle deck 146.7 mm, upper and open decks 117.3 mm (design caliber, not historical ordnance calibration) |
| Reload / ammo | 32 s / 60 rounds per gun, 6,360 rounds total |
| Single-broadside damage budget | 53 guns total 1400 / 32 s (draft allocated by squared caliber, not 1400 per gun) |
| Propulsion | Sail; no propeller added |
| Crew | Captain 1, helmsman 1, gunner 2, loader 2, signalman 1, 7 total (game production abstraction) |

### 8.3.2 Geometry and Gun Station Deduplication

- The source model has 107 mesh nodes; export cut out 168 derived barrel nodes, finally yielding 106 unique gun stations, 1 hull parent mount, and 1 stern rudder mount, 108 mounts in total. [R25]
- The source model's two `cnn_in` interior objects contain identical position/UV/winding, each with 62 barrels; they are overlapping duplicate copies, not opposite shell faces. The tool keeps both geometries and assigns co-located barrels to the same GunID, so it is 168 derived meshes and 106 logical gun stations, not 168 guns.
- All 246,921 original triangles are preserved; position, normals, UV, materials, and winding were verified as a triangle multiset; no duplicate shells, gun carriages, or rigging were deleted.
- Barrels pitch individually, while carriages do not tilt; port and starboard use opposite `pose_sign`; broadside guns use Z as the main rotation axis, and near-longitudinal oblique guns choose X (a coordinate-axis design approximation; real trunnions/local mount axes were not measured).
- Original coordinates are not rotated or rescaled, with Y up and +Z the bow; OBJ has no unit declaration, treated as 1 unit = 1 m; main hull bbox approx. 18.17 × 20.45 × 69.62, whole model (including yards/bowsprit) approx. 34.03 × 68.42 × 102.41. [R25]

### 8.3.3 Design Validation and Runtime Boundaries

- Completed project save/reopen, design ZIP export and CRC check; actual Windows main Workshop loading, six tab switching, valid OpenGL context and framebuffer validation, and save/reopen after apply. [R25]
- Design collision: an independent low-poly closed hull proxy with 6 surfaces and 36 triangles (sides 200, bow 120, stern 80, deck 60, bottom 50 mm); this is a game steel-equivalent thickness draft, not a native Havok collision reproduction, and contains no mast/rigging/gun-carriage hit geometry.
- Large ship runtime boundary: the current water configuration still uses small amphibious vehicle adaptation parameters, while HMS Victory stores separate large-ship size/waterline/sailing-ship design data; `legacy_water_runtime_enabled=false`; full-scale buoyancy, drowning, stability, mast/sail collision, and hundred-gun firing integration have not been validated in the game. [R25]
- This project is a design project and updated Workshop delivery, not an installed, combat-tested hundred-gun ship game mod; the hashes of the original package, the user's ZBD86 project, and the live package remain unchanged.

## 8.4 Multi-Main-Gun and Salvo Runtime Mechanisms

### 8.4.1 Three Multi-Gun/Salvo Routes

| Route | Native capability | Custom runtime | Current use |
|---|---|---|---|
| Engine `multiGun` | Multiple barrel mount points in one turret; native `showTracer` takes the muzzle by `gunIndex` | Usually combined with `twinGun`/`dualGun` or per-vehicle mechanisms | Single-turret multi-barrel; same-turret multi-barrel data packages |
| Custom `vehicle_shoot` takeover | `multiGun` provides muzzle nodes; the `vehicle_shoot` hook takes over each shot | Independent muzzle/shotID/tracer/damage/reload per barrel | T28MT, E-100 Yamato, HMS Victory hundred-gun |
| Visual fire/multiple muzzles only | Multiple muzzle models/effects | No independent settlement | Appearance display, not a complete runtime |

The three-barrel validation of the E-100 Yamato shows that the engine's `showTracer` takes the tracer origin from `multiGun[gunIndex].gunFire`; the `position` in `multiGun` is in turret-local coordinates; main/secondary gun ordering is semantically meaningful. To avoid interrupting the native single-shot effects path, experiments on this route once wrote only `multiGun` and not `multiGunEffects`; when the custom `_fireShell` converges, one must not wholesale replace `_onVehicleShoot` without proving byte-for-byte equivalence. [R15]

### 8.4.2 E-100 Yamato Three-Barrel Case

The archive records a study of multi-barrel mechanisms for an "E-100 chassis + Yamato 460 mm triple turret": [R8][R14][R15]

- The three muzzle nodes of the Yamato turret are `HP_gunFire1..3`; they are mapped to `multiGun` positions according to WoT's `HP_gunFire`/`HP_gunFire_L/R` convention.
- The 3 barrels fire in sequence at about 0, 0.2, 0.4 s; each shot has an independent `shotID`, tracer, damage, ammo deduction, and one reload; HE splash radius, etc., are balanced separately.
- Convergence issue: giving all three barrels the same direction causes a parallel offset of the side barrels; the fix projects each barrel's origin onto the ray that passes through the main gun muzzle along the current shot direction, making the three shots collinear; the uninitialized `markerInfo[0]` must not be used (it may be the world origin offline).
- High risk of mechanism fusion: function defaults in Python 2.7 pyc, zero signature changes, `co_code` byte-for-byte fidelity, `isDualGun` reload locking, etc.; errors manifest as "not all three barrels firing/not reloading/self-firing". The current Workshop's TAP explicitly does not automatically generate such runtime mechanisms; historical scripts/candidate packages exist as independent research assets.

### 8.4.3 HMS Victory Broadside Salvo

The HMS Victory salvo mechanism package uses a custom step-by-step scheduler, designed as follows: [R26]

- Target: 106 gun stations, 53 per side; 32 s reload per gun, 60 rounds of ammo; single-broadside damage budget 1400/32 s (draft).
- Controls: a left-click fires one deck; a double-click fires all available guns on the currently aimed side.
  - A single click first waits for a **0.28 s** double-click window before confirming deck fire; a second press within the window immediately escalates to a full broadside.
  - **0.2 s** interval between guns; 53 guns take about **10.4 s** from the first to the last.
  - Default priority starts from the lower gun deck; **F6** changes the priority deck; decks 0/1/2/3 correspond to the lower/middle/upper/open decks.
  - Number keys are reserved for original shell types.
- Checks: each gun independently checks horizontal/elevation traverse limits, ballistic solution, own-hull occlusion, ammo, and reload; guns that cannot reach do not fire, do not consume ammo, and do not distribute their damage to other guns.
- Ordering: from bow +Z toward stern −Z at 0.25 m longitudinal stations; the same station is ordered by deck from bottom up, then by height and GunID in a stable order; this is a longitudinal column-by-column matrix order, not completing one whole deck before switching decks.
- After excluding unloaded/ammo-less guns, the actually participating guns are renumbered as schedule slots 0..N−1; native muzzle indices keep the 0–105 source mapping; slots that become temporarily invalid after the sequence starts are skipped directly without filling.
- Each gun has an independent 32 s reload; loaded guns on other decks or the other side are not locked by a whole-vehicle shared reload lock; overlapping sequences are only mutually exclusive.
- Esc, GUI, death, vehicle change, or leaving battle invalidates the remaining callbacks; after recovery, release and click again; pausing operations on the same ship preserves per-gun reload, while vehicle change/battle change clears it.
- Only AP/APCR are enabled; in the current OH2, HE splash is not scaled by the direct damage multiplier, and HE is blocked in this version; each shot deducts one round of the current shell type, and the original inventory is managed by the game UI.
- Native node contract: the first muzzle is `HP_gunFire`, and the rest are `HP_Victory_Gun_002`–`_106`; independent pivots are `HP_Victory_Pivot_001`–`_106`; the added HP nodes are ordered after the existing weighted bones. The original model does not include these nodes; they must be created during the native build.
- The mechanism package supports only OH2 5.24 and is restricted exactly to `uk:HMS_Victory` + `Gun_HMS_Victory_Broadside`; it does not automatically make Victory appear in the garage; the native vehicle must have 106 `multiGun` descriptors with fully consistent order and mapping, and provide all pivot/muzzle nodes and valid self-collision. Missing any one item only disables this vehicle's mechanism and does not affect other vehicles.

### 8.4.4 Separation of the Ship Native Builder and the Mechanism Package

The current workspace also has a dedicated `tank_workshop/victory_native_build.py` used to generate native candidates from HMS Victory's specific project/mechanism configuration: it reads the project and profile, uses the dedicated `HMS Victory` / `Gun_HMS_Victory_Broadside` configuration, binds 106 independent barrel renderSets, reuses a British tier 10 heavy tank host (such as `GB91_Super_Conqueror`, `GB13_FV215b`), and outputs `HMS_Victory_Native_*.wotmod` and a report; it retains the host collision/physics, `runtime_verified=False`, and states that the runtime mechanism package is integrated separately and externally. [R49]

This shows that ships/multiple main guns are currently split into three mutually independent products that must be accepted separately:

1. **Design project** (`.wotproj` / design ZIP): editable, containing design data, mounts, weapons, armor, crew, and modules; it does not automatically become a game vehicle.
2. **Native candidate vehicle** (dedicated builder or future general builder): converts design geometry into WoT native models/registration; currently there is an HMS Victory dedicated builder, not a general one-click build for all ships.
3. **Runtime mechanism package** (such as `HMS_Victory_Broadside_20261203.wotmod`): provides per-gun/salvo behavior; depends on a specific OH2 version, the native vehicle, and the node contract.

If any layer is missing, neither the "design project" nor the "mechanism package" alone can be regarded as a complete hundred-gun ship.

## 8.5 Ship Multi-Main-Gun Production Workflow

### 8.5.1 Design Phase

1. Import the hull in the Ship Workshop, preserving nodes/materials; set the ship name, internal name, nation, tier, vehicle type, and HP/price.
2. Create hull/turret/gun/rudder/propeller mounts on the Hull & Mounts page; each gun station must provide an explicit world pivot and muzzle; port/starboard `pose_sign` must be explicit.
3. Record each gun station's deck/side/caliber/budget; if the source model has overlapping shells or duplicate nodes, merge logical gun stations by GunID; do not count visual copies as independent guns.
4. Fill in waterline, draft, speed, damping, steering, probes, etc., on the Sailing & Buoyancy page; small amphibious parameter ranges and large-ship design must be recorded separately.
5. Refine hierarchy/pivots/parameters on the Naval Weapons page; before saving, confirm that weapon design does not change geometric world positions.
6. The armor page can import a collision OBJ and build an independent low-poly proxy; for native Havok, produce the recipe separately per Chapter 7.
7. The crew/module page places seat/module markers and follow behavior; these are design previews and are not equivalent to in-game internal module collision.
8. Step 6 performs the read-back check, saves the project, and exports the design ZIP.

### 8.5.2 Native Build Phase (Optional)

- If the goal is to bring the designed ship into the game, design geometry, mounts, weapon naming, registration data, host collision/physics, and runtime mechanisms must be built step by step.
- The current Workshop UI is still centered on design projects; HMS Victory provides a dedicated `victory_native_build` CLI, and its default paths and host selection apply only to that project's configuration. Other ships need to reuse the method or create their own native builder; Victory's pivot/node constants must not be applied directly to other ships.
- After the native build, validate XML/ID/component table, hard points, topology, texture closure, and hashes; the build report still marks `runtime_verified=False` and requires separate deployment and in-game validation.

### 8.5.3 Mechanism Phase (Multiple Main Guns)

- A runtime mechanism needs a fixed node contract (muzzle/pivot), the number of `multiGun` entries, shell type/damage/reload, aiming and occlusion gating, and scheduling and cleanup rules.
- For a hundred-gun ship, handling must be per-gun independent or batched by side/deck; do not add all gun damage to a single shot; use the ship's world muzzles and local bore axes.
- The +Z assumption of a normal tank main gun must not be applied directly to broadside guns; the rotation axes/orientation of broadside guns must be designed according to hull coordinates.
- Each new mechanism package must be accepted item by item against the native vehicle's `multiGun` order and node table; the 106 mappings in the package, the 106 native multiGun entries, and the 106 visual muzzles must match.

## 8.6 Ship/Multi-Main-Gun Capability Matrix

| Capability | Current Workshop/Archive | Acceptance status |
|---|---|---|
| Hull import and six-step design | Integrated | GUI six steps, save/reopen/design ZIP validated |
| Hull/gun station/rudder/propeller mounts | Integrated | Explicit pivots required; large ships need custom setup |
| Sailing/buoyancy design | Waterline and parameters editable | Small amphibious range validation; large ships offline design only |
| Naval gun data and multiple gun stations | Integrated design data | Does not automatically generate runtime mechanisms |
| Armor/collision design | Reuses armor editor/collision OBJ | Native Havok goes through Chapter 7 separately |
| Crew/module markers | Integrated design data | Not internal hit boxes |
| Native ship build | Currently an HMS Victory dedicated CLI | Needs separate validation, not a universal one-click build |
| Hundred-gun salvo mechanism | HMS Victory dedicated 5.24 candidate package | Mechanism implemented and offline-simulated; not fully validated in-game |
| Large-ship real buoyancy/stability/mast-sail collision | No runtime adaptation implemented | Design/reference only |

## 8.7 Ship Production Checklist

- [ ] Hull, materials, mounts, waterline, units/axes are consistent; ship name/internal name/nation/tier/vehicle type/HP are explicit.
- [ ] Each gun station's `id` is unique; role/pivot/side/deck/caliber/budget are explicit; port/starboard `pose_sign` are opposite.
- [ ] Duplicate copies are deduplicated by GunID; visual copies are not treated as additional guns.
- [ ] Waterline, draft, probe range, and the small/large ship runtime boundaries are recorded separately.
- [ ] Design collision and native Havok are separated; if producing a native ship, complete Havok and client/server references component by component.
- [ ] Native vehicle multiGun count matches the mechanism node contract; mechanism package version/vehicle tags match; other vehicles are unaffected.
- [ ] Design ZIP, native package, and mechanism package each have separate reports and in-game evidence.

<!-- PAGEBREAK -->

# Chapter 9 Helicopter and Fixed-Wing Aircraft Workflows

## 9.1 Current Scope of the Aircraft Workshop

The "Aircraft Workshop" on the home page is divided into helicopter and fixed-wing categories. [R1][R39]

- Helicopter: enters the seven steps "Airframe & Mounts → Main Rotor & Tail Rotor → Flight Control → Downwash → Onboard Weapons → Armor & Collision → Review & Export". The Workshop provides rotor binding, flight parameters, downwash configuration, and Z10-specific candidate export.
- Fixed-wing: the current card explicitly states "import an OBJ/ZIP airframe model, preserve parts and materials, and save the fixed-wing model project"; the workbench is "Airframe Model → Landing Gear Retraction → Roll Origin & Preview". The export button shows "Game export (pending integration)" and is disabled.

The current positioning of the aircraft tools is **model/configuration design**, not a general flight-game runtime. Real flight physics and flight control are another research/adaptation line in the archive; their results exist as `j5_*`, `z10me_*`, `VOUSCA/Pears`, and other modules and candidate packages, which require per-version, per-model acceptance.

## 9.2 Helicopter Production Workflow

### 9.2.1 From New to Model

1. Enter the "Aircraft Workshop" from the home page and choose "Helicopter".
2. Enter the helicopter name; choose an external OBJ/ZIP model. The current `start_helicopter_external` creates vehicle settings (defaults include China, light tank, tier 10, etc., for the Z10 route; other models need to be modified to their actual identity) and imports the model.
3. Model nodes are recorded as the airframe/mount basis, preserving materials and hierarchy; subsequent rotor/weapon/armor steps can continue editing.

### 9.2.2 Seven-Step Workbench

1. **Airframe & Mounts**: Organize airframe, weapon, landing gear, and rotor mounts; name them with Empties or component groups, preserving world positions.
2. **Main Rotor & Tail Rotor**: Bind the main rotor and tail rotor pivots separately to their descendant mesh nodes; set axis, speed, spin-up duration, and start delay; verify that world positions are preserved.
3. **Flight Control**: Set yaw/pitch/roll angular rates and limits, transition times, forward/lateral speeds, and climb/descent speeds.
4. **Downwash**: Set the downwash particle toggle, AGL height, radius, particle count, and fade-in/fade-out times.
5. **Onboard Weapons**: Reuse the tank/general weapon editor to configure weapon hierarchy, muzzles, traverse limits, and control mode; when helicopter rotors and the airframe coexist, independent validation is still required.
6. **Armor & Collision**: Reuse the armor editor; airframe/rotor/weapon collision surfaces and hit semantics must be confirmed per helicopter model.
7. **Review & Export**: `helicopter_review` displays rotors, flight parameters, and save status; "Export Z10 flight candidate package" is enabled only when the vehicle name is `Ch_Z10ME`. Export requires the client root folder to read Z10 base assets; other vehicles can still save projects, but the export button is not enabled.

### 9.2.3 Configuration Parameters and Constraints

Defaults and validation constraints in `helicopter_config.py`: [R48]

| Category | Field | Default/range |
|---|---|---:|
| Main rotor | `axis` / `speed_rps` | Y / 3.6 rps; speed range −1000…1000 |
| Tail rotor | `axis` / `speed_rps` | X / −7.4 rps |
| Spin-up | `spinup_s` / `start_delay_s` | 4 s / 5 s; spinup ≥ 0.01, delay ≥ 0 |
| Flight control | `yaw_rate_deg_s` / `pitch_rate_deg_s` / `roll_rate_deg_s` | 30 / 15 / 5 °/s |
| Flight limits | `pitch_limit_deg` / `roll_limit_deg` | 30 / 10°; upper limit 89° |
| Transition | `yaw/pitch/roll_transition_s` | 2 s; 0.01–120 |
| Speed | `forward_kmh` / `side_kmh` | 200 / 50 km/h; upper limit 2000 |
| Vertical speed | `climb_m_s` / `descent_m_s` | 30 / 35 m/s; upper limit 500 |
| Downwash | `enabled` / `agl_m` / `radius_m` / `particle_count` | True / 20 m / 30 m / 160; AGL 0.1–500, radius 1–200, particles 1–2000; fade-in 2.5 s, fade-out 2.0 s |

Constraints and semantics:

- Main/tail rotor pivots must be Empty groups; main/tail pivots must not be the same; their member lists must not overlap; members must not be ancestors of a pivot; member lists are optional explicit mesh/group lists. [R48]
- `apply_config` rebinds members in a staging scene and requires all node world matrices to remain unchanged; main/tail rotor pivots must not be nested; on success it writes back atomically, and failure leaves the original scene intact.
- `rotor_bindings` export requires both pivots to be bound and each pivot to have at least one mesh descendant; main/tail pivots must not be nested.
- Rotor axes are pivot-local Y/X (the axis index convention of BigWorld `setRotateYPR`); parameter units are degrees/meters/seconds.
- These values are written only into Z10-specific runtime scripts/candidates; general flight control for other models requires an additional builder.

### 9.2.4 Research-Grade Flight Control: VOUSCA and Pears

The archive `飞机/飞机与飞控_实现研究.md` provides a reverse-engineering analysis of two historical samples: [R27]

- The WoT client has no general flight physics; what is called an aircraft computes its own position/attitude each frame and writes it to the model or entity via `Math.Matrix`.
- Two routes:
  - **VOUSCA Cobra**: does not register a vehicle; pure client `BigWorld.Model` + `Servo`; manages position/attitude and damage/explosion itself; plaintext pyc (XOR+zlib self-decryption).
  - **Pears Apache**: registered as a real vehicle (`item_defs` + `list` + components/roster), takes over the `drive` step, and uses the engine hit/health bar/collision body; Cython `heli_core.pyd` + PjOrion pyc.
- Typical flight-control formulas (VOUSCA plaintext):

  ```text
  Auto: acc = (target - pos)*1.5 - vel*2.3, |acc| limited to 11 m/s²
  Manual: want = fwd*(W-S)*PILOT_FWD_SPEED + right*(D-A)*PILOT_SIDE_SPEED + up*(SPACE-CTRL)*PILOT_VERT_SPEED
         acc = (want - vel)*2.2
         wantPitch = clamp(acc·fwd*0.035 + vel·fwd*0.005, -0.30, 0.30)
         wantRoll  = clamp(acc·right*0.05 + yawRate*0.12, -0.50, 0.50)
         k = 1 - exp(-dt*3)
         pitch += (wantPitch*PITCH_SIGN - pitch)*k
         roll  += (wantRoll*ROLL_SIGN - roll)*k
  ```
- Attitude application: `setRotateYPR` + `translation=pos`; main rotor axis Y at about 4.8 rps, tail rotor X at about 22 rps; coaxial counter-rotation, attachment matrix `offset.postMultiply(bodyMat)`.
- Ground/ceiling: `wg_collideSegment` probes the ground downward from y+200; at `gy+0.05` it sticks to the ground and clears negative vertical speed and applies horizontal damping; the ceiling is about gy+400; when a helipad/deck has no collision body, `_floorY` is used as a fallback.
- Input/camera: takes over `handleKeyEvent/handleMouseEvent`, `FreeCamera + invViewProvider`, restored on exit; mouse yaw/pitch sensitivity and FOV zoom.
- Weapons/guidance/hits: `explodeProjectile` firing and effects; Hydra ballistics, Hellfire turn-rate limits, lock cone angle/range/time, flare probability; hits use `wg_collideSegment`, dynamic collision, and ray-sphere; damage goes through client `applyDamage`.
- Apache extra three steps: registration/roster/price/`ACCOUNT_GRANT_VEHICLES`; replace the drive step; `HP_rotor`/`HP_tailrotor` mount binding and garage appearance hooks.
- Minimal reproduction steps: mod init callback → player vehicle/entity → model + Servo + matrix → per-frame control/integration/ground contact/attitude → FreeCamera/input takeover → weapons/hits → package `wotmod`.
- Note: do not install in online mode (both packages have an `isClientOnly` prerequisite); custom helipads/decks may lack collision and need a fallback or added collision; any misalignment in registration index/category/tier causes a startup crash or index misalignment. [R27][R28]

### 9.2.5 Helicopter Acceptance Boundaries

- Current Workshop path: before exporting the Z10 candidate, bind the main/tail rotor pivots, configure flight parameters, and save the project; the exported package contains the configured rotors and flight runtime scripts.
- `helicopter_review` explicitly states: project saving includes rotor bindings, pivots, and flight control parameters; the Z10 candidate package contains runtime scripts, but in-game behavior still requires testing; the exporter uses Z10's vehicle registration and runtime identification, and other vehicles need their own builder. [R48]
- In the archive, Pears Apache's registration/drive replacement/attachments and VOUSCA's client model/damage/camera/missiles are all research samples, not current general Workshop deliverables; the behavior of one helicopter cannot be generalized directly to other models.

## 9.3 Fixed-Wing Workflow

### 9.3.1 Current Workbench

The three steps of the current fixed-wing workbench: [R1][R39]

1. **Airframe Model**: Import an OBJ/ZIP airframe model, preserving parts and materials; save as a fixed-wing model project.
2. **Landing Gear Retraction**: Landing gear test dialog, supporting synchronized/mirrored retraction preview of front and rear landing gear; reuses the host or target model's 13 landing gear animation tracks.
3. **Roll Origin & Preview**: Roll pivot/direction, roll and airbrake preview; bindings can be saved/applied.

The current `fixed_wing_external` workbench disables "Game export (pending integration)" and hides the next button; this indicates that fixed-wing **model projects** are usable, while **game export/flight-control runtime** has not yet been delivered as a general Workshop button. [R39][R50] The archived `J5` series is a dedicated sample of fixed-wing flight-control runtime adaptation and is not within the current general export button.

### 9.3.2 J-5 Flight Runtime Research

The archived J-5 fixed-wing runtime sample designed and validated Python 2.7 modules for aerodynamics/flight limits. It is not the current Workshop's fixed-wing export button, but a runtime candidate already deployed/flight-tested in research; see [R51] for the fixed-wing editor / J-5 implementation modules. [R29][R30]

#### Version 43: Speed Envelope, Airbrake, and 50 m Landing Gear

- After actual liftoff, the normal flight airspeed lower limit is **110 km/h**; takeoff roll, ground taxi, and reversing retain the original ground physics; ground/obstacle collision is handled by the original contact handling.
- The 110–150 km/h range (inclusive) enters low-speed sink with vertical speed fixed at **−2 m/s**; horizontal speed is filled up to the total airspeed; above 150 km/h, flight returns to the original airframe heading.
- In the air, Ctrl lowers the throttle by 10 percentage points per second to 0; releasing and holding again engages AIR BRAKE; releasing Ctrl, pressing Space, or entering UI controls releases it; left/right Ctrl are the same input; ground negative-throttle reversing is retained.
- Instantaneous braking deceleration is proportional to the amount by which speed exceeds 110 km/h:
  `dv/dt = -0.35 × (v - 110)` (v in km/h, time in seconds; integrated exponentially, frame-rate independent, approaching 110 without crossing the lower limit).
- Below 50 m AGL with airspeed below 250 km/h, raised/retracting landing gear automatically lowers; above 50 m triggers retraction; exactly 50 m does not trigger a new action; first complete an already-started lowering, then process the retraction condition.
- Retains the original 13 landing gear animation tracks and the 6.268275691 s original clock; the package modifies only the throttle/HUD, flight, and landing gear 3 Python2 modules, and the other 3,615 members are byte-identical to version 42.
- HUD adds AIR BRAKE and LOW SPD states; retains actual Pitch/Roll, rotating horizon line, black outline, speed/altitude scroll bands, roll that follows speed, 75% pitch radius, lock/sighted flight, 5 km range, and original sound effects.

#### Version 45: Central HUD, Sighted Pitch+Yaw, Soft Airbrake, Progressive Throttle

- Central HUD shows throttle percentage, Pitch/Roll, vertical speed, AGL, status, and short hints; retains the 8-segment throttle bar, speed/altitude bands, and true rotating horizon line.
- Sighted auto-steering uses world pitch and Yaw, with automatic Roll=0, preserving the actual bank angle when entering control; continuous aiming does not accumulate additional inverted roll; manual A/D takes priority; native locked targets in sighted mode also use Pitch+Yaw; non-sighted mode keeps the original lock flight.
- Airbrake deceleration is limited to 9 m/s² (close to the 8 m/s² maximum acceleration); it weakens gradually near 110 km/h, maintaining the lower limit.
- Space/Ctrl throttle starts at 5 percentage points/s; a continued hold accelerates at 20 percentage points/s², reaching 35 percentage points/s in 1.5 s; 0→100 in about 3.5 s; release, direction change, both keys pressed simultaneously, or UI focus loss resets the slow start.
- Takeoff priority: during a ground takeoff before the first liftoff above 150 km/h, low-speed sink is not taken over; once complete, 110–150 km/h descends at −2 m/s; landing and taking off again resets.
- Landing gear still lowers at <50 m and <250 km/h and retracts at >50 m; exactly 50 m does not trigger. HUD/weapons/sound/helicopter coexistence/other resources are preserved; version 45 modifies only the throttle/HUD, flight control, and aiming 3 package members, and the other 3,615 members are byte-identical.

### 9.3.3 Fixed-Wing Workshop and Runtime Boundaries

- The Workshop currently does not support automatically converting all fixed-wing aircraft into game vehicles; `fixed_wing_external` is a model project, and the export button is disabled.
- J-5 versions 43/45 implement flight control by modifying 3 Python 2 modules and one wotmod package; they are bound to a specific airframe/host/weapon and game version and require per-package acceptance.
- A fixed-wing airframe model, landing gear/roll preview, and flight runtime scripts can reuse the same project, but "model saved successfully" must not be taken as "flight control usable".
- The J-5 records also show that many behaviors — flight envelope, landing gear, HUD, etc. — were tuned step by step in test flights and logs; new models must redo the closed loop for envelope, attitude, landing gear, weapons/aiming.

## 9.4 Aircraft Workflow Capability Matrix

| Capability | Current Workshop | Research/Standalone Runtime | Notes |
|---|---|---|---|
| Helicopter airframe import/project save | Integrated | - | OBJ/ZIP, nodes preserved |
| Main/tail rotor binding and parameters | Integrated | Z10 candidate runtime | Requires Empty pivot + mesh descendants, preserves world matrices |
| Downwash/flight parameters | Integrated | Z10 candidate runtime | Complete configuration validation |
| Onboard weapons/armor editing | Reuses general editor | Requires acceptance against helicopter geometry | Armor/collision/crew independent |
| Z10 candidate export | Only Ch_Z10ME | Z10-specific build | Requires client resources, not verified in-game |
| Fixed-wing model project | Integrated | J-5 dedicated runtime | Export button disabled; currently save/preview only |
| Landing gear/roll/airbrake preview | Integrated | J-5 runtime package | Preview is not game physics |
| General flight physics engine | Not integrated | VOUSCA/Pears/J5 research | Per-frame matrix/input/weapon self-takeover |
| In-game flight acceptance | Per package | Some historical packages installed/loaded; test flights pending per package | `runtime_verified` must be listed separately |

## 9.5 Aircraft Checklist

- [ ] Airframe/rotor/tail rotor pivots are all explicit Empty groups, with no nesting, overlapping members, or cycles.
- [ ] After binding, all node world positions are unchanged; rotor meshes are descendants of their pivots.
- [ ] Flight parameters are within the allowed ranges; units, axes, speeds, and limits match the target model.
- [ ] Downwash particles/AGL/radius/fade-in and fade-out match the airframe scale.
- [ ] Landing gear tracks/clock, roll axis, and airbrake input match the original/target version; trigger condition boundaries (50 m, 110/150 km/h) have been tested.
- [ ] For specific models, the mechanism script's vehicle tags/weapons/nodes/balance/ammo/sound effects and host compatibility are verified item by item.
- [ ] In-game acceptance uses only actual takeoff, hover/landing, firing, and leaving/re-entering battle; offline configuration/preview does not count.

<!-- PAGEBREAK -->

# Chapter 10 Validation, Release, and Engineering Boundaries

## 10.1 Five-Level Evidence Model

The greatest engineering risk the Workshop faces is conflating "the file was generated successfully", "it opens in the Workshop", "it can enter the garage", "it can enter battle", and "it deals the correct damage". This manual recommends the following five levels of evidence, recorded separately for each export:

| Level | Evidence | Representative checks | Can prove | Cannot prove |
|---|---|---|---|---|
| E0 Design/data | Project can be saved, configuration can be validated, assets exist | `validate_ship_config`, `inspect_rig`, schema validation | Input data is self-consistent | The engine can load it |
| E1 Offline files | File parsing, geometry readback, hashes, topology checks | Python tests, `collision.json`, readback, `ModelReader`/Workshop readback | Files/format/geometry are consistent | In-game behavior is correct |
| E2 Frozen/desktop | PyInstaller package, self-check, real desktop screenshots, GUI routes | `release_check.json` 43 items, GUI smoke tests | Release package integrity, main GUI paths | In-game operation, actual OpenGL rendering |
| E3 Game load/garage | `HANGAR READY`, `re-applied`, store/garage display | Client startup logs, screenshots | Vehicle/assets are read by the engine | Battle behavior, numerical balance |
| E4 Battle/runtime | Actual battle, firing, damage, collision, flight/sailing | Live gameplay recordings, logs, item-by-item acceptance | Behavior in the corresponding scenario | Other maps / other vehicle types / other versions |

The Workshop's `game_tested` defaults to `False`; passing `release_check.json` also cannot substitute for E3/E4. The archive repeatedly records cases of "file readback succeeded but the game crashed" and "the user reported the test passed, but it was not broken down into individual sub-items"; this layered approach is part of the project's experience. [R4][R38][R50]

## 10.2 Release Build Chain

The 2026-12-30 release build is centered on `tools/build_workshop_release.py`, and the flow can be summarized as: [R37][R38]

1. **Resource inventory**: scan `tank_workshop` resources (including built-in prerequisite `.wotmod` files, translation catalogs, and tool resources) and generate `resource_manifest.json`.
2. **Freeze preparation**: generate the PyInstaller `.spec`, collect `tank_workshop` submodules, PySide6/OpenGL dependencies, the Python 2.7 embedded interpreter, and wwiser-related modules; write `source_manifest.json`, `hiddenimports.json`, and `build_contract.json`.
3. **Build**: `--build` runs PyInstaller onedir, producing `dist/WoT_Workshop_20261230/` with an `_internal` support tree.
4. **Frozen self-check**: run `WoT_Workshop_20261230.exe --release-check release_check.json`; checks GUI imports, minimal ship hull import/save/reopen/design export, language/prerequisites/client folder, translation catalog and runtime, module packaging, and more — 43 items in total.
5. **Audio/screenshots**: verify the embedded `wwiser.pyz --help` and a real desktop home-page screenshot (captured in desktop mode).
6. **Manifests/hashes**: write `dist_manifest.json` and `build_report.json`, recording source/resource hash changes and final exe and package information.
7. **Release packaging**: generate the full ZIP, 7z volumes, `SHA256SUMS.txt`, English release text, and download manifest; in the current project release, the GitHub Release and the documentation repository are updated at the same time.

### 10.2.1 2026-12-30 Release Results

| Item | Value |
|---|---|
| Build name | `WoT_Workshop_20261230` |
| Frozen build self-check | 43/43 passed, `frozen=true`; `release_check.json` includes translation checks |
| Executable | `WoT_Workshop_20261230.exe`, 9,758,964 bytes; SHA-256 `438ec20e…ab12687` |
| Full ZIP | `WoT_Workshop_20261230_Tool.zip`, 133,186,238 bytes; SHA-256 `ebbf0010…b316415` |
| Discord volumes | 7 volumes, each ≤ 19,000,000 bytes; 132,209,194 bytes in total |
| Release form | GitHub Release `v20261230`; assets are the ZIP, `SHA256SUMS.txt`, and `release_check.json` |
| Uncovered acceptance | In-game operation, actual OpenGL rendering, battle/multiplayer/online services |

The newly added `translations` check in `release_check.json` includes: translation catalog existence, English/Russian/French samples, runtime templates, Qt boundary translation, and Qt standard translation loading; historical checks such as `language_choice`/`prerequisites`/`client_selection` are retained. [R38]

### 10.2.2 Release Commands

```powershell
py -3.11 -B tools/build_workshop_release.py --build
```

The self-check can be replayed independently:

```powershell
WoT_Workshop_20261230.exe --release-check REPORT.json
```

The full ZIP and the seven 7z volumes of the build artifacts serve two distribution scenarios: GitHub for whole-package download, Discord for volumes; the volume package contains the ZIP file itself — first extract `.001` to obtain the ZIP, then extract the ZIP and run the exe. `SHA256SUMS.txt` and `release_check.json` are also included.

## 10.3 Testing and Regression

There are 179 `test_*.py` files under `tests/` in the workspace; the tests associated with the main lines cover language/translation, add-on vehicles, parts library, four components, pivots, TAP, native models, armor, the three-branch collision, Havok transforms, internal modules, ship workflow, sail cloth animation, helicopter configuration/editing, fixed-wing import/roll/landing gear, J5 export, and more. [R52]

Checks related to this release include:

- `test_workshop_translation_runtime.py` 5 items passed: catalog completeness, Qt boundary, template runtime, phrase fallback, and no Chinese in the main window in all three languages.  
- Related regressions passed: language dialog, prerequisite mods, client folder, unified workbench, ship navigation, armor editing, parts library, turret/elevation, TAP/delivery (except for the pre-existing test-stub issues below), and more.  
- The 2026-12-30 source release check passed 43 items; the frozen build passed 43 items.  
- In this round, UI traversal of the main window in English/Russian/French found no residual Chinese; the translation catalog has 2,714 strings/177 templates, with 0 target Chinese characters and 0 template failures.  

**Known test hygiene issues** (not directly causally related to the above feature work, but they should be handled separately during a full regression):

- `test_workshop_victory_oh2.py`: currently 3 failures + 1 error out of 26 items; pre-existing failures involving the Victory/OH2 bridge effects, not part of the main line of this translation/release change.  
- `test_workshop_delivery.py`: 1 error out of 33 items; the test stub `SimpleNamespace` lacks `workbench_category`, triggering an attribute error in `export_tap`; this is a desynchronization between the test stub and the current function interface.  

These two items should not be masked by "43/43 self-check passed"; the full test results need to be rerun before merging. Test files and run commands are given in [R52].

## 10.4 Localization Architecture and Current UI Languages

The 2026-12-30 edition expands UI localization from "covering only the shell" to "full catalog extraction from source + Qt boundary translation". [R40]

### 10.4.1 Catalog Generation

- `tools/build_translations.py` extracts Chinese strings and templates from 180 Python source files; the current catalog contains 2,714 strings and 177 templates, supporting English, Russian, and French.  
- Glossary: 183 entries; manual overrides: 91 entries; 5 manual template overrides (range prompt, multi-barrel prompt, position prompt, landing gear progress, sail cloth title); in `translations.json`, residual Chinese characters in all non-Chinese targets are 0, and template failures are 0.  
- All manual override keys exist in the catalog and take effect; source strings and templates have complete target text.

### 10.4.2 Runtime Mechanism

- `tank_workshop/i18n.py` chooses among exact lookup, `f-string`/`.format`/`%` template matching, and controlled phrase fallback; manual overrides take priority.
- `tank_workshop/qt_i18n.py` intercepts text settings at the Qt boundary for QLabel, QAbstractButton, QFormLayout, menus/actions, tabs, dock panels, QComboBox, QListWidget/QTreeWidget/QTableWidget, QMessageBox, QFileDialog, QInputDialog, QDialogButtonBox, QAbstractSpinBox, QPlainTextEdit, QStatusBar, and others; phrase fallback is not enabled for Chinese window titles, to avoid rewriting user project names.
- Qt standard buttons are localized by loading `PySide6`'s `qtbase_<locale>.qm`; in the frozen check, `qt_standard_translations=true`.
- Language preference still falls back through multiple levels; the historical fixes for first-run language selection and for keeping startup open are retained.

### 10.4.3 Quality Notes

High-priority menus, window titles, frequently used panels, terminology, and templates have been manually corrected; long Russian/French descriptions still show traces of machine translation. Translation "coverage" and "language quality" should be evaluated separately: current coverage can be checked, while language quality requires manual review. After the UI language is switched, the change takes effect on the next launch according to the existing mechanism.

## 10.5 Current Technical Debt and Boundaries

| Item | Current state/risk | Recommendation |
|---|---|---|
| TAP runtime mechanism | The current `tap.py` exports pure-data `wotmod`, marking `runtime_mechanisms=False` for multi-turret / multiple guns / non-main control / dynamic tracks; early READMEs still describe `wotmod_with_mechanisms` | Use `tap.py` and the current manifest as the source of truth; to enable runtime mechanisms, maintain a separate versioned runtime package and validate per vehicle |
| Multi-turret | The Workshop can assemble/export data; extra turrets require a T28MT-class runtime module; multiple barrels in one turret covers only the same main turret and requires the Offhangar2 5.24 independent runtime | Chapter 5 route; test multiple barrels in one turret and extra turrets separately |
| Fixed-wing game export | The current workbench export button is disabled; model projects are usable | Use the J-5 research package as reference; where necessary, build a separate runtime builder for specific models; do not promise generic one-click flight control |
| Ship native/hundred-gun | The design chain is mature; the native builder is currently an HMS Victory-specific CLI; the mechanism package is independent and version-specific | Accept design, native build, and runtime mechanism as three separate layers; other ships need re-testing of nodes/scale/balance |
| Havok generality | Supported SDK20200200 has verified layout and explicit prepared convex input; arbitrary non-convex automatic decomposition and arbitrary SDKs are uncovered | Upstream should prepare supported solid input; on failure, rebuild the input rather than modifying hashes to bypass |
| In-game/OpenGL | Release self-check only reaches the frozen/desktop level; in-game operation and actual OpenGL rendering verification have not been done | Fill in E3/E4 evidence for each new package; distinguish user reports from independent tests |
| Historical script paths | Some research scripts/builders still use the `H:/WOT_DEV` default; the current release UI already uses the user-selected client folder | Pass `--client-root` explicitly when running historical CLIs, or correct the constant; do not write development-side paths back into the release |
| Documentation drift | Old READMEs/archives may describe TAP mechanisms, multi-turret "installed", fixed-wing runtime, etc. later or earlier than the current code | Use current source, manifests, and the 2026-12-30 release report as the final basis; mark "current status" at the top of archived docs and link the new reports |
| Translation quality | Major UI has been manually revised; long sentences and some terms may still be machine-translated | Establish a corpus review table; add terms and sections based on user feedback |

## 10.6 Archive Governance Recommendations

- **Versioning**: for each release, retain `build_report.json`, `release_check.json`, `resource_manifest.json`, `source_manifest.json`, `dist_manifest.json`, and hashes; archive the release text/manifest together with the ZIP.  
- **Distinguish current from historical**: mark the archive header with the date and "current tool/historical research"; for easily conflicting conclusions such as multi-turret, runtime mechanisms, and TAP modes, prefer the latest source and latest verification report.  
- **Path placeholders**: `PATH`, `<client>`, and `CLIENT_ROOT` in documents/scripts are uniformly interpreted as the user-selected folder; absolute paths in historical examples are background only.  
- **Separate evidence from conclusions**: record "user report", "GUI route smoke test", "offline file readback", "game load", and "battle/test flight" separately; do not copy old package test results to a new export.  
- **Reproducibility**: tests should preferably use `py -3.11 -B -m unittest discover -s tests -p '...'`; builds use `tools/build_workshop_release.py`; export/check results go into a new output directory without overwriting original resources.

<!-- PAGEBREAK -->

# Chapter 11 Conclusion

This manual organizes the workspace archive of the WoT vehicle Workshop into seven main lines and provides actionable workflows and acceptance boundaries:

1. **Add-on tanks** have formed a closed loop of "identity/host + part composition/external model + four components and pivots + pure-data TAP + release verification"; the current TAP does not automatically provide multiple-gun/special-weapon runtime mechanisms inside the package.  
2. **Custom model import** now supports OBJ/ZIP/static WoT models, which can enter four-component assembly together with the parts library and axis conversion; cross-game import relies on the engineering method of "take the three big pieces, reuse the host for the chassis, validate formats strictly".  
3. The key to **multi-turret/multi-barrel** is not "how many turrets are on the model" but "which nodes can be read by the runtime, which gun has independent traverse limits/reload/damage, and who takes over `vehicle_shoot`". The current Workshop can handle data and part of the same-turret multi-barrel runtime; independent behavior of extra turrets requires a T28MT-class module.  
4. **WoWS/War Thunder import** has both run key model paths through in the archive; the WoWS success is exemplified by the E-100 Yamato, and WT by the 99A/standardized model pipeline. A complete port still requires handling textures, normals, physics tracks, Havok, crash/parent, and runtime data; putting a model on screen must not be treated as completed delivery.  
5. **Armor and Havok** is a problem of "one hit geometry + one set of numerical semantics"; the complete three-branch, real mount points, geometry hash, recipe binding, and single-package conflict audit form a reviewable production chain; generic automatic decomposition of arbitrary non-convex meshes remains a boundary.  
6. **Ships and multiple main guns** have formed a six-step design chain and the HMS Victory hundred-gun case; design projects, native vehicle candidates, and runtime mechanism packages must be accepted separately; real buoyancy/stability/hit geometry of large ships still require runtime adaptation.  
7. **Helicopters and fixed-wing aircraft** are currently model/configuration/preview focused in the Workshop; the Z10 helicopter has a dedicated candidate export, while fixed-wing export is not yet integrated; historical VOUSCA/Pears/J-5 research provides a reproduction route for flight physics, input takeover, weapons, landing gear, HUD, and envelope control.

From engineering practice, the WoT data layer is highly modular, allowing the Workshop to recompose parts, generate models, and register them without rewriting the client; what is truly difficult is "runtime semantics" — independent axes of multiple turrets, per-gun damage, fire scheduling, physics tracks, Havok, flight control, and cross-version compatibility. All new work should follow the same order: **first ensure data and formats can be read back, then verify the vehicle can load, and only then verify battle/flight behavior**; use a new output directory and the current package's evidence at each stage rather than carrying over old conclusions. The workspace retains 393 technical archives and 1,731 session records; this manual provides an executable roadmap, and while continuing to develop new features, the roadmap should be updated with the latest source, tests, and release reports.

<!-- PAGEBREAK -->

# References

[R1] `tank_workshop/README.md`, development-edition operating instructions and update log for the WoT vehicle Workshop.  
[R2] `tank_workshop/新建车辆与TAP单包流程.md`, creating new vehicles, TAP output conventions, Axis UV Test, and rollback.  
[R3] `tank_workshop/验收与操作流程.md`, manual acceptance flow from launch to export, collision/internal modules, and unfinished items.  
[R4] `tank_workshop/碰撞体完整替换与单包流程.md`, SDK20200200 three-branch writing, recipes, single-package patching, and conflict conventions.  
[R5] `tank_workshop/转轴与WoT映射验收.md`, Empty pivots, WoT mapping, and current export boundaries.  
[R6] `tank_workshop/船舶工坊与版本交付.md`, ship six steps, project archiving, and release verification.  
[R7] `tank_workshop/IMPLEMENTATION.md`, Workshop layering, current collision chain, and acceptance order.  
[R8] `01_造车工坊_可行性分析.md`, four modules, mounting chain, cross-vehicle normalization, Blitz/WoWS routes, and multi-turret limitations.  
[R9] `00_模组类别总览与整合软件输入.md`, six mod categories, standard production pipeline, iron rules, and registration/packaging/account rules.  
[R10] `00_README_总览.md`, workspace resource archive index and core lessons.  
[R11] `02_源码与研发归档_通读笔记_20261103.md`, reading notes on offhangar2 and multi-turret/WoWS/WT development archives.  
[R12] `技术归档与研究/WOWS转WOT技术路线/00_总览_从WoWS解包到成品车.md`, WoWS route overview.  
[R13] `技术归档与研究/WoWS导入WoT_首次跑通测试_E100-Yamato.md`, first live run record of the E-100 Yamato.  
[R14] `技术归档与研究/E100-Yamato_三联装460mm导入_20260921/00_归档索引与结论_E100-Yamato_20260921.md`, Yamato import archive index.  
[R15] `技术归档与研究/WOWS转WOT技术路线/07_机制_三管齐射与火光.md`, triple-gun salvo, shell types, convergence, and muzzle flash mechanisms.  
[R16] `技术归档与研究/WT移植研究_20261030/00_WT转WOT_技术路线_20261030.md`, War Thunder asset extraction, formats, and delivery route.  
[R17] `技术归档与研究/WT移植研究_20261030/16_装甲与剪影同源_Havok_20261030.md`, conclusions on armor/silhouette/Havok sharing a common source.  
[R18] `技术归档与研究/WT移植研究_20261030/28_定稿_直接用WT标准模型_管线与坑_20261031.md`, finalized WT standard model pipeline.  
[R19] `技术归档与研究/WT移植研究_20261030/34_履带底盘_Blender导出与重导入_全流程_20261031.md`, track/chassis Blender export and re-import case.  
[R20] `技术归档与研究/WT移植研究_20261030/38_坦克机制研究_结论与验收_20261031.md`, three-layer differences in battle data between Cn99A and the WT ported vehicle.  
[R21] `技术归档与研究/WT移植研究_20261030/05_WT履带到WoT物理履带_完整方案_20261030.md`, physical track five-piece set and WT wheel systems.  
[R22] `技术归档与研究/多炮塔机制可行性研究/00_多炮塔机制可行性分析_20260913.md`, WoT multi-turret data/logic/presentation boundaries.  
[R23] `技术归档与研究/多炮塔机制可行性研究/08_实施路线图_添加车M3多炮塔测试车_20260913.md`, multi-turret add-on vehicle implementation roadmap.  
[R24] `技术归档与研究/多炮塔机制可行性研究/18_T28MT第六步_WoWS式一键齐发各自绑定_20260915.md`, T28MT salvo/per-gun binding implementation.  
[R25] `模型制作/HMS_Victory_英国十级HT_20261203/HMS_Victory_流程与设计说明.md`, HMS Victory six-step design, gun positions, and verification.  
[R26] `模型制作/HMS_Victory_齐射机制_20261203/使用说明.md`, HMS Victory broadside salvo, scheduling, and node contract.  
[R27] `飞机/飞机与飞控_实现研究.md`, VOUSCA/Pears flight control, input, weapons, and reproduction steps.  
[R28] `飞机/Pears_添加式飞机专项.md`, Pears Apache add-on aircraft-specific research and acceptance order.  
[R29] `artifacts/J5_flight_envelope_43/飞行限制与50米起落架说明.md`, J-5 version 43 envelope, airbrake, landing gear, and HUD.  
[R30] `artifacts/J5_central_hud_45/中央HUD与45版飞控说明.md`, J-5 version 45 central HUD, sight, throttle, and airbrake.  
[R31] `artifacts/多炮管实机验收.md`, live acceptance steps and expectations for three barrels in one turret.  
[R32] `artifacts/KV222_炮塔直挂实战记录.md`, record of practical problems with the two secondary guns of the KV222.  
[R33] `技术归档与研究/Blender车辆模型与动画_导入管线规格_20261005.md`, Blender animation import and triangulation specifications.  
[R34] `技术归档与研究/WoT添加载具-无报错车库不显示排查手册.md`, account/cache/resource-layer troubleshooting.  
[R35] `技术归档与研究/AddonTanks_添加车包_Gustav炮管修复_20260922/00_古斯塔夫炮管不动_根因与拆件方案_20260922.md`, Gustav gun barrel and host Havok/silhouette evidence.  
[R36] `技术归档与研究/01_技术文档/第三方替换式模组转添加式新车-完整操作手册.md`, complete manual for converting third-party replacement mods to add-on new vehicles.  
[R37] `artifacts/workshop_release_20261230/发布说明_20261230.md`, 2026-12-30 localization edition release notes.  
[R38] `artifacts/workshop_release_20261230/release_build/release_check.json`, frozen build 43-item self-check report.  
[R39] `tank_workshop/workbench.py`, step and title definitions for the tank/aircraft/ship workbenches.  
[R40] `tank_workshop/translations.json`, `tank_workshop/qt_i18n.py`, `tools/build_translations.py`, translation catalog and Qt translation boundary.  
[R41] `tank_workshop/startup_wizard.py`, `tank_workshop/vehicle_setup.py`, new-vehicle identity/source/turret pages and vehicle setup validation.  
[R42] `tank_workshop/part_wizard.py`, `tank_workshop/component_library.py`, parts library, part assembly wizard, and import.  
[R43] `tank_workshop/assembly_export.py`, four components, `multiGun`, track, scene binding, and reports.  
[R44] `tank_workshop/tap.py`, current pure-data TAP, mechanism determination, and runtime adaptation boundaries.  
[R45] `tank_workshop/ship_workflow.py`, `tank_workshop/ship_editor.py`, ship mount points, configuration validation, design export.  
[R46] `tank_workshop/vehicles.py`, `tank_workshop/delivery.py`, `tank_workshop/compatibility_check.py`, registration, delivery, compatibility, and conflict checks.  
[R47] `tank_workshop/barrel_runtime.py`, `offhangar_multibarrel.py`, `offhangar_salvo.py`, `offhangar_package.py`, same-turret multi-barrel runtime package.  
[R48] `tank_workshop/helicopter_config.py`, `helicopter_editor.py`, `helicopter_review.py`, helicopter rotor/flight control/candidate export.  
[R49] `tank_workshop/victory_native_build.py`, HMS Victory-specific native build and report.  
[R50] `tank_workshop/app.py`, Workshop entry, three-workbench flow, TAP/collision/multi-gun/aircraft branches.  
[R51] `tank_workshop/fixed_wing.py`, `fixed_wing_roll_editor.py`, `landing_gear.py`, `landing_gear_editor.py`, `j5_*.py`, fixed-wing model/landing gear/roll/flight control implementation.  
[R52] `tests/`, 179 test files, focusing on `test_workshop_translation_runtime.py`, `test_workshop_tap.py`, `test_workshop_collision_workflow.py`, `test_workshop_collision_package.py`, `test_workshop_ship_workflow.py`, `test_workshop_helicopter_*.py`, `test_workshop_fixed_wing*.py`, and `test_workshop_j5_*.py`.  
[R53] `tank_workshop/collision_workflow.py`, `collision_package.py`, `armor_editor.py`, `design_workflow.py`, `collision_geometry/`, armor and Havok three-branch production source.  

<!-- PAGEBREAK -->

# Appendix A Key Commands and Entry-Point Index

| Purpose | Entry point/command |
|---|---|
| Start Workshop (source) | `py -3.11 -m tank_workshop.app` or `启动坦克工坊.cmd` |
| Start Workshop (release) | `WoT_Workshop_20261230/WoT_Workshop_20261230.exe` |
| Frozen self-check | `WoT_Workshop_20261230.exe --release-check REPORT.json` |
| Build release | `py -3.11 -B tools/build_workshop_release.py --build` |
| Translation catalog generation | `py -3.11 -B tools/build_translations.py` |
| Multi-barrel runtime package | `py -3.11 -m tank_workshop.offhangar_package PATH\TW_Multibarrel_Runtime.wotmod` |
| Collision three-branch | `py -3.11 -m tank_workshop.collision_workflow --project ... --base-package ... --output ... --client-root ... --geometry-recipe ...` |
| HMS Victory native candidate | `py -3.11 -m tank_workshop.victory_native_build --client-root PATH\CLIENT` (dedicated configuration) |
| Targeted tests | `py -3.11 -B -m unittest discover -s tests -p 'test_workshop_*.py'` |
| Frozen build release text | `artifacts/workshop_release_20261230/discord_20mb/Release_Text_EN.md` |

If historical scripts carry defaults such as `H:/WOT_DEV` and `H:/WOT_PLAYER`, they should be treated as path examples from the development environment; pass the user-selected `<client>` path explicitly when operating on the current client.

# Appendix B Scenario Checklists (Summary)

## B.1 Add-on Tanks

- [ ] Identity: display name/tier/nation/vehicle type/internal ASCII name unique; host nation/tier/vehicle type match.  
- [ ] Model: four-component geometry complete; turret Y, gun X, muzzle +Z; world position and paired mount points.  
- [ ] Materials: AM/ANM/GMM/AO, DDS header/compression, normal layout, alpha cutout, and texture paths.  
- [ ] Export: four-component check, scene binding/host clone, TAP manifest, `runtime_mechanisms`, `game_tested`.  
- [ ] Deployment: prerequisite mods, `secret`, delete `data.wgpdc`, no same-path package conflicts, backup and rollback.  
- [ ] Live: HANGAR READY, purchase/vehicle selection, appearance/turret/gun, enter battle, exit and re-enter.

## B.2 External Model Import

- [ ] Source files: OBJ/ZIP/static WoT model readable; concave polygon triangulation, normals/UVs/indices.  
- [ ] Axes: source axes and units confirmed; normals/tangents synchronized.  
- [ ] Geometry: dimensions/origin/turret ring/trunnion; control Empty on standard axes; geometrySize correct.  
- [ ] Materials: channels/booleans/references; BC7 → DXT1/5; no darkening or abnormal reflections.  
- [ ] Assignment: part roles and main component unique; no unassigned parts.  
- [ ] Export: read back triangle count/bbox/textures; manifest and warnings.

## B.3 Multi-turret/Multi-barrel

- [ ] Same-turret multi-barrel: same main turret; `multiGun`/`multiGunEffects` counts consistent; per-barrel parameters complete.  
- [ ] Runtime package: Offhangar2 5.24 runtime, vehicle type configuration, resource paths, version verification.  
- [ ] Extra turrets: real nodes/parents/muzzles; T28MT-class module; independent traverse limits/reload/damage; do not duplicate engine mechanisms.  
- [ ] Cleanup: exit/switch vehicle/death/reopen callbacks and node restoration.  
- [ ] Compatibility: single-gun vehicles/other multi-barrel vehicles unaffected; resource paths do not conflict.

## B.4 Cross-game Import (WoWS/WT)

- [ ] Extraction: CDK/content pack complete, `lod00`, textures usable; no crash/dead/nc mixed in.  
- [ ] Geometry: normals 4×int8, outward-facing, hard edges, TBN, indices, B envelope, list32.  
- [ ] Textures: normal channels/BC7 conversion/booleans/references.  
- [ ] Parts: hull/turret/gun clearly distinguished; chassis host reuse or physics track route.  
- [ ] Registration/collision: add-on ID/components; own Havok or explicitly shared host.  
- [ ] Acceptance: garage → battle → firing/hit/damage → exit and re-enter.

## B.5 Armor and Havok

- [ ] Four-component collision surfaces with per-face semantics; actual XML mount points localized.  
- [ ] recipe schema/geometry hash/source_havok hash/shape_item; four components complete.  
- [ ] Three branches collision/physics/trigger, root compact, independent readback.  
- [ ] Explicit update, preserve original members, meta bytes, water scripts/rendering/textures.  
- [ ] Cross-package/loose/casefold/path/ZIP64 checks; `installation.ready`.  
- [ ] Live test of the new package and rollback.

## B.6 Ships/Multiple Main Guns

- [ ] Hull/mount points/waterline/units; gun positions unique, side/deck/caliber budget; duplicate copies deduplicated.  
- [ ] Weapon defaults/mount axes/naval gun data; do not treat design parameters as runtime mechanisms.  
- [ ] Separate design collision from native Havok; ship waterline/small amphibious parameters and large-ship boundaries.  
- [ ] Native build: components/ID/node contract/host collision; dedicated builder scope.  
- [ ] Mechanism package: multiGun count, muzzles/pivot points, OH2 version, vehicle type tags, AP/APCR/HE rules, scheduling/cleanup.  
- [ ] Accept design, native, and mechanism as three separate layers.

## B.7 Helicopters/Fixed-Wing

- [ ] Rotor pivots/members non-overlapping/non-nested; axes, rotational speed, startup, downwash.  
- [ ] Onboard weapons/armor/collision/internal modules consistent with airframe geometry.  
- [ ] Z10 dedicated export conditions/client resources/in-game verification.  
- [ ] Fixed-wing model/landing gear/roll/airbrake preview; explicitly state that export is not yet integrated.  
- [ ] J-5/other runtime packages: envelope, minimum speed, airbrake, landing gear boundaries, HUD, weapons/locking, input takeover, cleanup.  
- [ ] Test flight/live combat evidence recorded per this package.

# Appendix C Workspace Archive Map

| Area | Main contents | Count/representative files |
|---|---|---|
| Root overview | Historical index, mod categories, standard pipeline, feasibility analysis, source reading notes | `00_README_总览.md`, `00_模组类别总览与整合软件输入.md`, `01_造车工坊_可行性分析.md`, `02_源码与研发归档_通读笔记_20261103.md` |
| `tank_workshop/` | Workshop source, modules, workflow documents, translation catalog, prerequisite mods | 180 Python files; `README.md`, `验收与操作流程.md`, `碰撞体完整替换与单包流程.md`, `转轴与WoT映射验收.md`, `船舶工坊与版本交付.md` |
| `tests/` | Unit, GUI, export, collision, ship, aircraft, translation regressions | 179 test files |
| `artifacts/` | Release builds, self-checks, collision replays, GUI evidence, J5, Yamato, multi-barrel acceptance, GitHub release copies | `workshop_release_20261230/`, `workshop_collision_flow_20261203/`, `multi...`, `J5_*`, `github_publish/offharbour-workshop/` |
| `技术归档与研究/` | WoWS to WoT, WT porting, multi-turret research, 99A, Blitz, AddonTanks, Havok/visual/binary research | 393 Markdown files; `WOWS转WOT技术路线/`, `WT移植研究_20261030/`, `多炮塔机制可行性研究/`, `E100-Yamato_*`, `AddonTanks_*` |
| `模型制作/` | ZBD86 armor/Havok, HMS Victory design, salvo mechanism, J5, etc. | 20 Markdown files; HMS Victory project/acceptance images/design data; ZBD86 armor low-poly model |
| `飞机/` | Helicopter samples and flight control research | `飞机与飞控_实现研究.md`, `Pears_添加式飞机专项.md`, VOUSCA/Pears samples |
| `会话归档/` | Per-round session/decision/fix records | 1,731 Markdown files, used to trace "why this was done" and specific fix contexts |
| `Offhanger 源码/` | offhangar2 source, version snapshots, deployed bytecode, research reports | Core reference for runtime mechanisms and client call surfaces |
| `模组工程/` | Add-on vehicle projects, fixed-wing/aircraft projects, functional mods, historical finished products | `添加式载具/*.wotproj`, `固定翼/J-5_*.wotproj`, `功能性模组/` |
| `核心工具与脚本/` | Python 2.7 embedding, SDK editor cache, model conversion/packaging tools | `python27_embed`, `WoT_Vehicle_SDK_Editor_1.0.0`, conversion scripts |
| `自定义模型+动画实验/` | Blender modeling, skeleton, animation experiments | Hexapod/skeleton/animation/WoT export experiments |
| `模组成品包/`, `老版本模组/`, `别人的补丁/` | Historical finished products and third-party patches | Version/sample comparison; should not be mixed with current Workshop output |
| `参考源码与素材/` | UML/converter/model references | WoT model and tool references |
| `原版客户端_解包与杂项/`, `游戏本体/` | Original packages/resources/client | Read-only reference; do not produce deliverables directly on top of them |
| `_research_20261101/`, `core_diff_reviews/`, `_diff_团队支线/`, `_integration_landie/` | Special research, diff reviews, team branch absorption records | Version comparison, absorption plans, and stage acceptance basis |

The manual's principle for using the archive is: **technical archives explain mechanisms and historical constraints; source/tests/release checks confirm current behavior; session archives trace decisions, and unverified statements in them are not treated as current capabilities.**

---

*End of manual. Baseline: 2026-12-30; future versions that modify TAP, runtime mechanisms, Havok, ship, or flight control flows should update the corresponding manual chapters and release checks in sync.*
