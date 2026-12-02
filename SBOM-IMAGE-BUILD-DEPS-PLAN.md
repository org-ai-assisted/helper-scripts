# Image-layer SBOM build dependencies -- implementation plan

STATUS: TEMPORARY design note for AI review. Delete once implemented.

## Goal

Make the image-level SBOM (`/usr/share/sbom/system.cdx.json`) include the BUILD
dependencies of the packages derivative-maker builds, as CycloneDX
`scope=excluded` components (build-supply-chain transparency, not runtime attack
surface). Parallels the already-landed source-layer change (genmkfile emits
`Build-Depends` as `scope=excluded`).

## Findings (verified against real code)

- Three SBOM layers: source (genmkfile, per-package, names-only), package
  (reprepro), image (debsbom via `derivative-sbom`).
- Source layer already emits `Build-Depends` as `scope=excluded` (names only,
  from `debian/control`): `genmkfile/usr/share/genmkfile/sbom-cyclonedx.py:139-144`,
  `make-helper-one.bsh:1336-1339`.
- Image layer: `76_sbom -> derivative-sbom -> debsbom generate` (no `--root` /
  `--from-pkglist`) enumerates ONLY the image's installed dpkg DB.
  `initializer-dist/.../chroot-scripts-post.d/76_sbom`;
  `helper-scripts/usr/bin/derivative-sbom:80-94`.
- debsbom has NO `.buildinfo` / `Installed-Build-Depends` code path at all
  (verified against `github.com/siemens/debsbom` HEAD 0.10.2): `generate` reads
  only `var/lib/dpkg/status`, `arch-native`, apt `extended_states`, apt `lists`,
  and `usr/share/doc/*/copyright`. The `debsbom-decisions(1)` footnote "requires
  downloading the .buildinfo ... not possible offline" is MISLEADING: the blocker
  is a missing code path, not availability.
- `.buildinfo` files are produced during the package build into `DISTDIR` =
  `genmkfile-packages-result` on the host (`variables.d/70_cowbuilder.bsh:35`).
- The LOCAL reprepro repo (`/srv/derivative-maker[/slot]/aptrepo_local/<deriv>`)
  has NO `Tracking:` line, so it does NOT carry `.buildinfo` (verified firsthand in
  `aptrepo_local/<deriv>/conf/distributions`). The REMOTE repo does
  (`aptrepo_remote/<deriv>/conf/distributions:91`:
  `Tracking: minimal includebuildinfos includechanges keepsources`). This
  divergence is itself a bug -- unifying the two is part of this plan (section 1).
- The local repo IS bind-mounted into the image chroot by
  `help-steps/create-local-apt-repo`, active exactly around the `76_sbom` hook:
  `build-steps.d/4300_run-chroot-scripts-post-d` mount `:94`, `run-parts` `:106`,
  unmount `:114`. Exposure is settled -- REUSE it, do not reinvent. (The names
  "add-local-test-repo" / "create-local-temp-apt-repo" appear only in COMMENTS
  describing this pattern -- `dist-ai/usr/bin/dm-qubes-template-build:89-91`,
  `qubes/qubes-template-*/local-repo.conf.example:23`; the live implementation is
  `create-local-apt-repo` + `local-apt-repo-store.bsh` + `local-apt-repo-sources.bsh`.
  See open question Q-NAME.)

## Design (reuse-first)

### 1. Availability -- buildinfo reliably in BOTH repos (unify local + remote)

- REQUIREMENT: `.buildinfo` must be reliably added to BOTH the local and the remote
  reprepro repos. Today only the remote carries it (remote `distributions` has
  `Tracking: minimal includebuildinfos includechanges keepsources`; the local has
  no `Tracking:` line). That divergence is the bug.
- FIX: UNIFY the local and remote `distributions` configs as much as possible -- the
  local distro gets at least the same `Tracking:` line as the remote
  (`includebuildinfos`), so buildinfo is carried identically in both; minimize any
  other difference between the two configs.
- The local repo is already bind-mounted into the chroot by `create-local-apt-repo`,
  so once it carries buildinfo the SBOM hook reads it with NO new mount.
- ROOT-FIX, never suppress: enabling tracking on the local distro may resurface the
  reprepro condition previously worked around with `--ignore=surprisingarch`.
  `--ignore` is NOT acceptable here -- investigate the real cause (candidate: the
  local distro's very broad `Architectures:` list vs the buildinfo's declared arch)
  and ROOT-FIX it so buildinfo adds cleanly to both repos. (The old genmkfile
  changelog's "leave local trackingless" rationale is out of scope -- we unify.)
- Tracking brings a `tracking.db` + tracking-aware removal; `dm-reprepro-wrapper`
  must apply the SAME tracking handling to the local repo as to the remote (part of
  unifying the two add paths). The local store is rebuilt per build, so it applies
  on the next build.

### 2. Reader -- a small fragment generator (no bespoke parser)

- New helper, e.g. `helper-scripts/usr/libexec/helper-scripts/sbom-build-deps-fragment`:
  reads each `.buildinfo` in the exposed local repo, parses the
  `Installed-Build-Depends` field with python-debian's `Deb822` / `PkgRelation`
  (the SAME library debsbom uses -- NO new parser), and writes ONE CycloneDX
  fragment to `${SBOM_FRAGMENTS_DIR:-/usr/share/sbom/fragments.d}/build-deps.cdx.json`.
- Each build dep is a deb component: purl `pkg:deb/debian/<name>@<exact-version>`,
  bom-ref `<purl>#build-depends`, `scope=excluded`, type `library`. Exact versions
  come from `Installed-Build-Depends` (richer than source-control `Build-Depends`).
- Reproducible: components sorted, `PYTHONHASHSEED=0`, deterministic refs (same
  discipline as `sbom-cyclonedx.py` + `derivative-sbom`).

### 3. Merge -- REUSE the existing fragment merger (no new code)

- `derivative-sbom` already pipes debsbom through
  `usr/libexec/helper-scripts/sbom-fragment-merge` when `fragments.d` is non-empty
  (`derivative-sbom:90-91`). The new fragment is picked up automatically. No new
  merge / dedup / reproducibility logic.

### 4. One shared-tool change -- keep `scope=excluded` OUT of the runtime graph

- `sbom-fragment-merge` currently wires EVERY top-level fragment component's
  bom-ref into the root's runtime `dependsOn`
  (`wire_root_dependencies`, `sbom-fragment-merge:191-231,383-388`). For
  `scope=excluded` build deps we must NOT (matches the source layer; a scanner
  must not treat a build-only tool as shipped runtime attack surface).
- Change: in the wiring loop, SKIP a component whose `scope == "excluded"` (leave
  it in `components[]`, out of root `dependsOn`) -- the tool already does exactly
  this for a component with no bom-ref. Small, root-level, benefits any future
  excluded fragment.

### 5. Sequencing + enforcement

- New `initializer-dist` chroot-scripts-post hook, e.g. `75_sbom_build_deps`, runs
  INSIDE the chroot BEFORE `76_sbom`, while the local repo is mounted. It runs
  `sbom-build-deps-fragment` to drop the fragment; `76_sbom`'s `derivative-sbom`
  then merges it.
- ENFORCEMENT (mandatory for OFFICIAL builds): when `dist_build_redistributable=true`
  (set by `help-steps/dm-build-official`), the build-dep fragment is MANDATORY -- a
  missing local repo / `.buildinfo` / empty fragment is a HARD ERROR that fails the
  build, so an official image SBOM can never silently ship without build deps. Mirror
  the existing guard in `variables.d/15_redistributable.bsh:79-90` (error unless an
  escape-hatch env var is set), with an escape hatch
  (e.g. `dist_build_redistributable_allow_no_build_deps=true`, via env or
  `buildconfig.d/*.conf`) for testing/special builds.
- FAIL-CLOSED on the switch: `dist_build_redistributable` is already defaulted and
  exported (`default_if_empty dist_build_redistributable "false"; export ...` --
  `variables.d/10_misc.bsh:52-53`), so it is always a definite `true`/`false`. The
  guard MUST treat any value that is not exactly `false` as redistributable (i.e.
  enforce), so an unset or garbage value can NEVER skip enforcement -- never gate
  with `[ "${dist_build_redistributable:-}" = "true" ]` (that fails OPEN on unset).
- Non-official (personal) builds (`dist_build_redistributable=false`): guarded no-op
  when the repo / `.buildinfo` is absent -- never fail a personal build over a
  missing fragment.

## Scope

Only packages WE build have a local `.buildinfo`, so the image build-dep section
naturally covers the derivative's own packages. Upstream Debian packages have no
local `.buildinfo` and are excluded by nature (their build provenance is Debian's,
out of scope for an air-gapped build).

## Files touched (anticipated)

- derivative-maker: `aptrepo_local/<deriv>/conf/distributions` (Tracking line);
  possibly `build-steps.d` sequencing if the hook needs the repo path exported.
- helper-scripts: new `usr/libexec/helper-scripts/sbom-build-deps-fragment`;
  `sbom-fragment-merge` (excluded-scope skip).
- initializer-dist: new `chroot-scripts-post.d/75_sbom_build_deps`.
- dist-ai: regression tests (below).

## Testing (dist-ai, canary-verified)

- Generator unit: a fixture `.buildinfo` -> expected `scope=excluded` fragment
  (exact-version purls, `#build-depends` refs, sorted, reproducible across two
  runs).
- `sbom-fragment-merge`: an excluded-scope fragment component is NOT wired into
  root `dependsOn` (canary: FAILS on the current tool), while a non-excluded
  fragment component still IS.
- E2E/image: the merged image SBOM contains the `scope=excluded` build-dep
  components and none appear in root `dependsOn`.

## Reuse scorecard

| Piece | Status |
|---|---|
| Fragment merge / dedup / reproducibility | Reused as-is (`sbom-fragment-merge`, already invoked) |
| Local-repo exposure into chroot | Reused as-is (`create-local-apt-repo`) |
| Availability of `.buildinfo` | UNIFY local + remote reprepro `Tracking` (local gets `includebuildinfos`); root-fix any `surprisingarch` issue, no `--ignore` |
| Official-build enforcement | `dist_build_redistributable` (fail-closed), mirroring `15_redistributable.bsh` |
| Root `dependsOn` wiring for excluded scope | One small tweak to `sbom-fragment-merge` |
| CycloneDX component construction | Pattern reused from `sbom-cyclonedx.py` |
| `.buildinfo` -> components generator | New, small, `Deb822` (no parser) |

## Open questions for the maintainer

- Q-NAME: confirm the exposure helper. No `help-steps/create-local-temp-apt-repo`
  file exists; the live mechanism is `create-local-apt-repo` (+
  `local-apt-repo-store.bsh` / `local-apt-repo-sources.bsh`). Is that what "do not
  re-invent" meant, or is there an unmerged helper to use?
- Q-CLOSURE: `Installed-Build-Depends` is the FULL recursive build closure (every
  build-affecting package incl. `build-essential` + essentials + recursive deps,
  exact-versioned) -- potentially hundreds of components per built package. Include
  the full closure (true build provenance, large) or filter to the declared
  `Build-Depends` set (lean, matches the source layer)? Recommend: full closure,
  deduped across packages (honest build record; dedup keeps size sane).
- Q-ENFORCE: name of the official-build escape-hatch env var for skipping the
  mandatory build-dep SBOM (proposed `dist_build_redistributable_allow_no_build_deps`,
  paralleling `dist_build_redistributable_allow_no_repo`).

DECIDED (maintainer):
- Local/remote reprepro tracking is UNIFIED; the local distro tracks at least the
  same as the remote (`includebuildinfos`). Any `surprisingarch`/other issue is
  root-fixed, not `--ignore`d. (Former Q-TRACKING.)
- Build-dep SBOM is mandatory for official (`dist_build_redistributable=true`)
  builds; the enforcement switch fails closed (section 5).
- Q-HOOKNUM: hook number/name (`75_sbom_build_deps` before `76_sbom`).
