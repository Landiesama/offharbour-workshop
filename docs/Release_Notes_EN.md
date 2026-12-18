**WoT Vehicle Workshop — Tool Release 2026-12-16 (r3)**

A standalone Windows desktop tool for assembling, reviewing and exporting WoT vehicle projects across the Tank, Aircraft and Ship workbenches. No Blender required.

**Changes in r3**
• Fixed: the WoT client folder is no longer hard-coded or pre-filled with a machine-specific path. Choose your own folder in the Vehicle tab; it is remembered for the next launch, and the client version is read from version.xml.
• Prerequisite checks run only against the client folder you selected. If no folder is selected, nothing is scanned or installed.
• Keeps r2's fixes: first-run language chooser (简体中文, English, Русский, Français), the language-selection startup fix, and bundled prerequisites (nosecrettanks.wotmod, offline_limiter_remover.wotmod) that auto-install missing files into `<client>\mods\<version>`. Existing files and duplicate variants stay untouched.

**Download — 7-Zip split archive, 7 parts, each under 20 MB**
WoT_Workshop_20261216_r3_Tool.7z.001
WoT_Workshop_20261216_r3_Tool.7z.002
WoT_Workshop_20261216_r3_Tool.7z.003
WoT_Workshop_20261216_r3_Tool.7z.004
WoT_Workshop_20261216_r3_Tool.7z.005
WoT_Workshop_20261216_r3_Tool.7z.006
WoT_Workshop_20261216_r3_Tool.7z.007

Put all 7 parts in one folder and extract part .001 with 7-Zip, WinRAR or Bandizip. SHA-256 checksums are in SHA256SUMS.txt.

**Install**
1. Extract part .001.
2. Run WoT_Workshop_20261216_r3.exe.
3. Pick your language on first launch.
4. Open the Vehicle tab and select your WoT client folder. Prerequisites are checked and installed automatically if needed.

**Notes**
• Tool-only package: no sample projects or user data; only the two prerequisite mods are bundled.
• Windows x64. Frozen self-check: 41/41 passed. In-game runtime and OpenGL rendering are not covered by the automated checks.
