# Contributing to AIGameTools

Thanks for helping improve AIGameTools! This project uses Conventional Commits
and Semantic Release to keep a precise, automated history of every change.

## Commit convention

Every commit on `main` and every pull request title must follow
[Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <short lowercase summary>

<body: what changed and why>

BREAKING CHANGE: <details, when applicable>
```

Allowed types:

| Type | Use for |
|---|---|
| `feat` | A new user-facing capability |
| `fix` | A bug fix |
| `perf` | Performance improvements |
| `refactor` | Code restructuring without behavior change |
| `docs` | Documentation only |
| `style` | Formatting/whitespace only |
| `test` | Tests only |
| `build` | Build system, dependencies, packaging |
| `ci` | GitHub Actions and CI configuration |
| `chore` | Maintenance that does not fit the other types |
| `revert` | Reverting a previous commit |

Useful scopes: `cli`, `container`, `ui`, `installer`, `mesh`, `rig`, `animation`,
`audio`, `image`, `model3d`, `release`, `deps`. Scopes are optional.

Examples:

```
feat(ui): add animation retargeting preview
fix(cli): preserve file permissions when downloading artifacts
docs: document the alpha release channel
chore(release): 1.0.0-alpha.1 [skip ci]
```

A breaking change uses `!` after the type/scope (`feat(cli)!: ...`) or a
`BREAKING CHANGE:` footer.

## Pull requests

1. Fork or create a feature branch from `main`.
2. Keep the PR focused on one change and add/update tests when relevant.
3. Write the PR title in Conventional Commits format; it is validated by the
   `semantic-pr` workflow. On squash merge, the PR title becomes the commit.
4. Make sure CI passes (`build` workflow).

Direct pushes to `main` are allowed for maintainers, but commit messages still
need to follow Conventional Commits so Semantic Release can version them.

## Local checks

```bash
python3 src/ui/test_server.py
python3 src/ui/test_adapters.py
python3 src/ui/test_meshopt.py      # EXT_meshopt_compression helper and fixtures
python3 src/ui/test_scripts.py      # Python-in-container scripts/SDK/help
python3 src/ui/test_treegen.py      # TreeGen recipe/spec helpers
python3 src/ui/test_character.py    # Character/GNM recipe and runtime smoke tests
(cd src/cli && cargo test)
(cd src/ui/web && npm ci && npm run build)

./build-appimage.sh
python3 scripts/package-deb.py
./build-container.sh --tag aigametools:local
VERSION="$(tr -d '[:space:]' < VERSION)"
bash scripts/smoke-test.sh \
  "./dist/aigametools-${VERSION}-linux-x86_64.appimage" \
  aigametools:local \
  "$VERSION" \
  "./dist/aigametools-${VERSION}-linux-x86_64.deb"

# native installers (run on macOS / Windows respectively)
bash scripts/package-native-cli.sh universal-apple-darwin
./scripts/package-native-cli.ps1 -Target x86_64-pc-windows-msvc
```

`./build/test_appimage.sh --shell-only` runs the full setup/info/deps/jobs flow
against a local container image.

The macOS `.pkg` requires `pkgbuild`/`pkgutil` (Xcode Command Line Tools). The
Windows `.exe` installer requires Inno Setup 6 or newer (`ISCC.exe`); the
packaging script installs it through Chocolatey when available and missing.

## Versioning and releases

- Versions follow [Semantic Versioning 2.0.0](https://semver.org/).
- While the project is in alpha, every push to `main` releases the next
  `v1.0.0-alpha.N` pre-release automatically through Semantic Release. During
  this alpha phase all release rules advance the alpha counter while keeping
  the `1.0.0` base, so even features and breaking changes stay inside
  `1.0.0-alpha.N`; restore normal minor/major rules and change the
  `.releaserc.json` channel when the project leaves alpha.
- The `.releaserc.json` branches are:
  - `stable`: a dormant release branch required by Semantic Release's branch
    validation. Do not push to it during alpha; it is reserved for promotion.
  - `main`: the alpha prerelease branch (`channel: false` keeps the default
    channel so existing alpha tags are recognized).
  The workflow runs on pushes to `main` only; feature work continues there
  normally.
- `VERSION` is the human-readable source of truth; `scripts/set-version.py`
  synchronizes `src/cli/Cargo.toml`, `src/cli/Cargo.lock`,
  `src/ui/web/package.json` and `src/ui/web/package-lock.json`. Do not edit
  those versions by hand.
- Semantic Release updates `CHANGELOG.md`, creates the GitHub pre-release with
  generated notes, attaches the versioned Linux artifacts
  (`aigametools-<version>-linux-x86_64.appimage` and
  `aigametools-<version>-linux-x86_64.deb`), their SHA-256 checksums and the
  `LICENSE` file, and pushes the container image to GHCR with the version tag,
  `latest`, the `alpha` channel tag and a short commit tag.
- Native installers for macOS (`universal-apple-darwin`, `.pkg`) and Windows
  (`x86_64-pc-windows-msvc`, `.exe`) are built from the release tag by the
  `native` matrix job and uploaded to the same release, each with a `.sha256`
  checksum file. The Windows installer installs per-user and adds its install
  directory to the user `PATH`; the macOS `.pkg` installs
  `/usr/local/bin/aigametools` and registers `/usr/local/bin` through
  `/etc/paths.d/aigametools`. Installers are stored as GitHub Release assets,
  never committed to git. The job runs only for published releases (not on
  pull requests); macOS uses the `macos-15-intel` runner label to avoid the
  constrained arm64 pool while still producing a universal binary.
- If a macOS job is cancelled with
  `The job was not acquired by Runner of type hosted`, the build never started
  because of GitHub-hosted runner capacity. Re-run the failed job (prefer
  `gh run rerun --job <job-id>` or "Re-run failed jobs") after a few minutes;
  no new version or commit is needed.
- Release commits are created as
  `chore(release): <version> [skip ci]`; the `[skip ci]` marker prevents a
  release loop.
- To leave the alpha channel later, change the branch configuration in
  `.releaserc.json` (for example remove `"prerelease": "alpha"` from `main`
  and make it a release branch, or move releases to `stable` and enable the
  workflow there). Restore the normal minor/major release rules at the same
  time. The next release will then be the corresponding `beta` or `1.0.0`
  version.

### How releases are built and published

`.github/workflows/build.yml` runs on pull requests and on pushes to `main`:

1. Runs frontend build, backend tests and CLI tests.
2. On pull requests it builds the AppImage, `.deb` and container and runs
   smoke tests without publishing anything.
3. On releases, the `native` job builds and smoke-tests the macOS `.pkg` and
   Windows `.exe` installers from the release tag and uploads them to the
   GitHub release. It does not run on pull requests.
4. On the first push to a repository without a semver tag, it bootstraps
   `v1.0.0-alpha.0` (from `VERSION`) and publishes the first pre-release.
5. On later pushes to `main`, Semantic Release computes the next version,
   runs `scripts/release-prepare.sh` (sync version, build AppImage/`.deb`/
   container, checksums, smoke tests), commits `CHANGELOG.md` and version
   files, creates the GitHub pre-release, attaches assets and runs
   `scripts/release-publish.sh` to push the container tags.

Container images are published to
`ghcr.io/lvsouza/ai-game-tools`. `aigametools setup` and `aigametools update`
pull the image matching the CLI version by default; use `--image IMAGE` to
override it.

## Reporting issues

Include the output of `aigametools version` and `aigametools info` when relevant,
plus the container version and the command/logs that reproduced the problem.
