**WoT Vehicle Workshop — Tool Release 2026-12-30**

A standalone Windows desktop tool for assembling, reviewing and exporting WoT vehicle projects across the Tank, Aircraft and Ship workbenches. No Blender required.

**Changes in this release**
• Completed the UI localization: the Tank, Aircraft and Ship workbenches, menus, dialogs, lists and common messages are now translated into English, Русский and Français; Simplified Chinese remains available.
• Added a generated translation catalogue for 2,714 interface strings and 177 message templates, with an 183-entry terminology glossary and manual corrections for the main menus, window titles and common panels.
• Translation now covers Qt-level widgets and standard dialogs: labels, buttons, combo boxes, lists, tree/table headers, tooltips, status messages, logs and file/input dialogs. Standard Qt buttons (OK/Cancel/Yes/No, etc.) follow the selected language.
• Keeps the previous fixes: first-run language chooser, the language-selection startup fix, user-selected WoT client folder, and the two bundled prerequisite mods (nosecrettanks.wotmod, offline_limiter_remover.wotmod) installed automatically into `<client>\mods\<version>` when missing.

**Download**
- `WoT_Workshop_20261230_Tool.zip` (133,186,238 bytes)
- SHA-256: `ebbf0010c915a2befb05b4897be8a838cfb16c21b1face49c9bafb640b316415`
- `SHA256SUMS.txt` and `release_check.json` are attached for verification.

**Install**
1. Download and extract `WoT_Workshop_20261230_Tool.zip`.
2. Run `WoT_Workshop_20261230/WoT_Workshop_20261230.exe`.
3. Pick your language on first launch.
4. Open the Vehicle tab and select your WoT client folder. Prerequisites are checked and installed automatically if needed.

**Notes**
• Tool-only package: no sample projects or user data; only the two prerequisite mods are bundled.
• Windows x64. Frozen self-check: 43/43 passed, including the translation catalogue, runtime templates and Qt translation boundary. In-game runtime and OpenGL rendering are not covered by the automated checks.
• Main menus, titles and common panels were reviewed by hand; long Russian/French explanatory passages may still read like machine translation.
