# Changelog

All notable changes to this project are documented in this file.

## [1.0.0-alpha.9](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.8...v1.0.0-alpha.9) (2027-01-02)

### Features

* **deps:** decouple BiRefNet background removal from TRELLIS ([13a1caf](https://github.com/lvsouza/ai-game-tools/commit/13a1cafdced296be505f1537e901f3e1440aca5c))
* **ui:** add mask editor for image editing ([9ddad0e](https://github.com/lvsouza/ai-game-tools/commit/9ddad0e0af3c8f6246473ba1e3c57e0864492617))
* **ui:** add multi-reference, framing and outpainting tools ([5cb99b1](https://github.com/lvsouza/ai-game-tools/commit/5cb99b1802aeb21ff44280add825d28e75f4d6f9))
* **ui:** show release notes and direct installer downloads in update modal ([b4825dd](https://github.com/lvsouza/ai-game-tools/commit/b4825ddfa26ac2d24edffd0a6a985e4c8b260601))
* **ui:** stream live FLUX image preview during generation ([28fc68a](https://github.com/lvsouza/ai-game-tools/commit/28fc68a205bf3fe716b9f3f2b4ec3f7c3cf2f0df))

## [1.0.0-alpha.8](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.7...v1.0.0-alpha.8) (2026-12-29)

### Features

* **mesh:** decompress EXT_meshopt_compression GLBs before Blender import ([0898ae9](https://github.com/lvsouza/ai-game-tools/commit/0898ae938a2608693c75362074294465e4229084))
* **ui:** support clipboard paste in file upload fields ([78e073d](https://github.com/lvsouza/ai-game-tools/commit/78e073d11ab564c2a02f6554c7aa41df8953185c))

## [1.0.0-alpha.7](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.6...v1.0.0-alpha.7) (2026-12-27)

### ⚠ BREAKING CHANGES

* **cli:** remove deprecated generation commands

### Features

* **animation:** unify rig bone mapping and retarget across tools ([21caf53](https://github.com/lvsouza/ai-game-tools/commit/21caf53766cf4e76be7db3539ff7003bad64268e))
* **character:** add experimental GNM character tool and Python docs ([21462e5](https://github.com/lvsouza/ai-game-tools/commit/21462e5f50b735c3120a81b0008e15b90e204f26))
* **vegetation:** enhance catalog functionality with scopes and filters ([320476e](https://github.com/lvsouza/ai-game-tools/commit/320476ef4fc2037978f05febc2c373a3cda16c99))

### Bug Fixes

* **ui:** prevent 3D preview disappearing at some camera angles ([a2f1b94](https://github.com/lvsouza/ai-game-tools/commit/a2f1b947f6e2b61b26f1840f2d76f533632921ce))

### Refactoring

* **cli:** remove deprecated generation commands ([30835e7](https://github.com/lvsouza/ai-game-tools/commit/30835e70b22341b0de25bcd4951dfd23b76d3c29))

## [1.0.0-alpha.6](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.5...v1.0.0-alpha.6) (2026-12-26)

### Features

* **naming:** generate natural titles with hybrid naming ([32a4364](https://github.com/lvsouza/ai-game-tools/commit/32a43642dfb9c063cd8786ae385bc6189a61eba1))
* **ui:** add Trees workspace for procedural vegetation ([7e4d4a2](https://github.com/lvsouza/ai-game-tools/commit/7e4d4a202c743d19a87cadb1e84588573d15705e))
* **vegetation:** support all TreeGen objects, ground tiles and Python authoring ([39d8a78](https://github.com/lvsouza/ai-game-tools/commit/39d8a78b47bbdaa83619cafd8ea80d7e9fbd1808))

### Bug Fixes

* **release:** show actual asset filenames on GitHub releases ([e2c27f6](https://github.com/lvsouza/ai-game-tools/commit/e2c27f66b29e4c0dacfec74aa6ea0f960e44cfad))

## [1.0.0-alpha.5](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.4...v1.0.0-alpha.5) (2026-12-26)

### Features

* **release:** add native installers and standardize artifact names ([9c4461d](https://github.com/lvsouza/ai-game-tools/commit/9c4461d6d49bf08fe6ec793a580523eff1d4e54e))

## [1.0.0-alpha.4](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.3...v1.0.0-alpha.4) (2026-12-26)

### Features

* **release:** standardize linux artifact names and add deb package ([5ee33f2](https://github.com/lvsouza/ai-game-tools/commit/5ee33f222634968058eface473704bf28550a5e1))
* **vegetation:** integrate TreeGen Studio with headless exports ([9ded51d](https://github.com/lvsouza/ai-game-tools/commit/9ded51d911716968faec89505489bb79a1a6fc72))
* **vegetation:** run TreeGen on Node with headless WebGL2 ([f7e3f85](https://github.com/lvsouza/ai-game-tools/commit/f7e3f85fef50514ed7ffd011f022fa32ad11d1b2))

### Bug Fixes

* **treegen:** emit valid PNG chunks and validate smoke artifacts ([f20ed9a](https://github.com/lvsouza/ai-game-tools/commit/f20ed9ab6c3219cf66609a3e21f5e65b25a7449e))
* **ui:** neutralize shared 3D preview stage lighting ([55f34a7](https://github.com/lvsouza/ai-game-tools/commit/55f34a74871a9dd20e141e5e02187df2a4e54af3))

## [1.0.0-alpha.3](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.2...v1.0.0-alpha.3) (2026-12-26)

### Features

* **audio:** add timeline audio editor ([e19e872](https://github.com/lvsouza/ai-game-tools/commit/e19e872c42a4ba71194fe5f66c4bf905b4337be6))
* **cli:** refresh PATH and container during update ([451d8ff](https://github.com/lvsouza/ai-game-tools/commit/451d8ff92a4dfc1603843fdb6426c8cdcb9af58c))
* **scripts:** make py canonical and add deps, asset history and host downloads ([da7dd77](https://github.com/lvsouza/ai-game-tools/commit/da7dd779707d99d1ff2f3f05566de9b8b92a2c32))

### Bug Fixes

* **ci:** use Intel macOS runner and release-only native builds ([b7c180d](https://github.com/lvsouza/ai-game-tools/commit/b7c180d4c9bf1b87654cd713ed9d954a327658b2))
* **ui:** anchor update modal and add installer and docker tabs ([f8744ad](https://github.com/lvsouza/ai-game-tools/commit/f8744ad76906f15bd78e4f8bfda85fd3e43c0f75))

### Documentation

* **cli:** add offline help topics, generated tool references and SDK help ([7530dab](https://github.com/lvsouza/ai-game-tools/commit/7530dab91a4775f58d7fb9c4fa4fb924ca825be4))

## [1.0.0-alpha.2](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.1...v1.0.0-alpha.2) (2026-12-25)

### Features

* **model3d:** add quality-preserving TRELLIS.2 work profiles ([f27a20a](https://github.com/lvsouza/ai-game-tools/commit/f27a20a03f2b73591862af544f2f38aacbd3830f))

### Bug Fixes

* **release:** publish raw macOS and Windows CLI executables ([e16809f](https://github.com/lvsouza/ai-game-tools/commit/e16809f43420c4e24cd21e3c7a19e4bce5398e68))

## [1.0.0-alpha.1](https://github.com/lvsouza/ai-game-tools/compare/v1.0.0-alpha.0...v1.0.0-alpha.1) (2026-12-25)

### Features

* add ArdyTimelineTabs component for managing animations ([03eef5d](https://github.com/lvsouza/ai-game-tools/commit/03eef5d407166bc8b0b57e9bd6f5a58c2537887f))
* **ardy:** add deletion, grounding and 3D constraint editing ([e852f51](https://github.com/lvsouza/ai-game-tools/commit/e852f51df973c2d0479d58c4cd7c4e201b6af611))
* **ardy:** add sidebar clear and configurable prompt duration ([868dda0](https://github.com/lvsouza/ai-game-tools/commit/868dda0bdf3400afae305bd712a6550db30d9d0b))
* **ardy:** enhance ARDY editor with animation fields and final GLB export ([ceb398a](https://github.com/lvsouza/ai-game-tools/commit/ceb398a8db4c95ad0337f6503bd45ce6f5287a1c))
* **ardy:** keep only final clips and add ephemeral Download all ([0186538](https://github.com/lvsouza/ai-game-tools/commit/01865385e6f129c7815c20d7cf7cba8b5c43d5a7))
* **asset:** remove unused humanoide-walk.glb file ([b9d069d](https://github.com/lvsouza/ai-game-tools/commit/b9d069d1a9f00d4c8254120fd1242f00e3500231))
* **assets:** validate content capabilities before queueing jobs ([29be1b5](https://github.com/lvsouza/ai-game-tools/commit/29be1b5ccd16ee7505e34e4699ecb77651003d96))
* Enhance ARDY editor functionality and session management ([902c2a2](https://github.com/lvsouza/ai-game-tools/commit/902c2a2332944403203e238fd6a37a1975d085d3))
* **scripts:** add container Python execution with SDK and internal steps ([31f3f31](https://github.com/lvsouza/ai-game-tools/commit/31f3f31c22e1cdd08f6b53ef8f6b3ded9cee4d58))
* **ui:** add GitHub and YouTube links to topbar ([d6a2e4c](https://github.com/lvsouza/ai-game-tools/commit/d6a2e4cb316b73c724ae890ee97abf7574a55062))
* **ui:** add update indicator for new GitHub releases ([b92e58f](https://github.com/lvsouza/ai-game-tools/commit/b92e58fcbdfa238b43c64c33ac5313e8f8fe7161))

### Bug Fixes

* **ardy:** isolate variation artifacts and clips ([f8a2978](https://github.com/lvsouza/ai-game-tools/commit/f8a29780087bc18e90208e1ee1250c3d51cd6e7b))
* **release:** configure stable release branch and alpha channel ([fbac633](https://github.com/lvsouza/ai-game-tools/commit/fbac6339515b2c4cd8dac543904fae16eed8283a))

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Release entries are generated automatically from Conventional Commits by
Semantic Release.

## [1.0.0-alpha.0] - 2026-12-24

### Features

- Initial alpha baseline of AIGameTools: CLI shell + container server/web UI,
  tools for audio, image, 3D, mesh processing, rigging and animation, on-demand
  runtime/model installer, AppImage build and slim container image.
