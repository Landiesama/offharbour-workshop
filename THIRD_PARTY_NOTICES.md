# Third-party notices

The MIT license in `LICENSE` covers the original WoT Vehicle Workshop source code, tests, build scripts, and documentation in this repository. It does not relicense third-party components, upstream tools, game assets, or add-on mods that retain their own authors' terms.

## Bundled upstream tools and runtimes

- **Python 2.7.18 embedded runtime** — located at `核心工具与脚本/02_核心工具/python27_embed/`. Distributed under the Python Software Foundation License; the full license text is included at `核心工具与脚本/02_核心工具/python27_embed/LICENSE.txt`.
- **vgmstream** — located at `tools/audio/vgmstream/`. The project's license text is included at `tools/audio/vgmstream/COPYING`.
- **wwiser** — `tools/audio/wwiser.pyz` is a separate upstream tool from <https://github.com/bnnm/wwiser>. Refer to that project for its licensing terms.
- **bw_pack5.py** — the shared BigWorld packed-XML reader/writer used by the Workshop is included at `核心工具与脚本/02_核心工具/bw_pack5.py` for source-build compatibility.

## Python dependencies

The Workshop depends on PySide6/Shiboken6, PyOpenGL, NumPy, Pillow, imageio-ffmpeg, and PyInstaller (for building releases), as listed in `tank_workshop/requirements.txt` and `requirements-dev.txt`. These packages are installed from their upstream distributions and remain under their respective licenses.

## Add-on content and TAP 2.0

The release packages, especially **TAP 2.0 "Three Services United"**, aggregate third-party add-on mods, interface API packages, offline runtime components, textures, audio banks, and other resources. These components remain the responsibility of their original authors and are not relicensed by this repository. In particular, the TAP 2.0 package retains the separate identities of the ModsSettings API, ModsList API, and Gameface packages.

The Workshop also bundles `nosecrettanks.wotmod` and `offline_limiter_remover.wotmod` under `tank_workshop/prerequisites/` so that the offline prerequisite check can install them. Original authorship and terms for those add-ons remain with their authors.

World of Tanks itself, its client files, and its game content are not part of this project. Use the Workshop with a client you are entitled to use.
