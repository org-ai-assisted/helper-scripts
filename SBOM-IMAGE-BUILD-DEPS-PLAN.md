# Image-layer SBOM build dependencies -- implementation plan

STATUS: TEMPORARY design note for AI review. Delete once implemented.

## Goal

Make the image-level SBOM (`/usr/share/sbom/system.cdx.json`) include the BUILD
dependencies of the packages derivative-maker builds, as CycloneDX
`scope=excluded` components (build-supply-chain transparency, not runtime attack
surface). Parallels the already-landed source-layer change (genmkfile emits
`Build-Depends` as `scope=excluded`).

## Findings (verified against real code, submodules materialized)

- Three SBOM layers: source (genmkfile, per-package), package (reprepro), image
  (debsbom via `derivative-sbom`).
- Source layer already emits build-deps as `scope=excluded`, but from the DECLARED
  `debian/control` `Build-Depends` via `grep-dctrl`
  (`make-helper-one.bsh:1339,1363` -> `sbom-cyclonedx.py:95,145`). Measured: this
  captures only the DIRECT declared set -- e.g. security-misc declares 6, while its
  `.buildinfo` `Installed-Build-Depends` lists ~292 (the full versioned build-chroot
  closure). Declared-only is a hollow build record.
- Image layer: `derivative-sbom` runs `debsbom generate` (dpkg DB only, NO build-dep
  path) and, when `fragments.d` is non-empty, pipes it through `sbom-fragment-merge`
  (`derivative-sbom:80-93`).
- `sbom-fragment-merge` does NOT dedup: it `die()`s on any duplicate `purl` or
  `bom-ref` (`sbom-fragment-merge:131-133`). So per-package build-dep fragments are
  NOT an option (every package shares `debhelper`/`build-essential`/... -> duplicate
  purls -> merge aborts). Build-deps must be ONE pre-deduped fragment.
- `.buildinfo` is produced at PACKAGE-build time into `DISTDIR`
  (`genmkfile-packages-result`), beside the `.deb` (`make-helper-one.bsh:2062`). No
  reprepro involvement is needed to obtain it.
- genmkfile's derivative reprepro-add already uses `reprepro include <.changes>`
  with `--ignore=surprisingarch` (`make-helper-one.bsh:2931`); the package-publish
  path is orthogonal to this feature and needs no change.

## Design

Generate ONE image-level build-dep fragment on the HOST from `DISTDIR` `.buildinfo`,
scoped to the image's installed packages, and let the existing merge pick it up.
No reprepro-repo tracking changes, no bind-mount of the repo for this purpose.

### 1. Generator -- `.buildinfo` -> one deduped fragment (no bespoke parser)

- New helper `helper-scripts/usr/libexec/helper-scripts/sbom-build-deps-fragment`:
  - Input: the `DISTDIR` holding the built `.buildinfo` files, and the image's
    installed-package set (the chroot dpkg DB, `CHROOT_FOLDER/var/lib/dpkg/status`).
  - For each built package INSTALLED in the image, parse its `.buildinfo`
    `Installed-Build-Depends` with python-debian `Deb822`/`PkgRelation` (the SAME
    library debsbom uses -- NO new parser).
  - Union across packages, DEDUP by purl, emit ONE CycloneDX fragment
    `build-deps.cdx.json`.
- Each build dep is a deb component with an UNQUALIFIED purl
  `pkg:deb/debian/<name>@<exact-version>` (NO `?arch=&distro=` qualifiers), bom-ref
  `<purl>#build-depends`, `scope=excluded`, type `library` -- the SAME shape the
  source layer already uses (`sbom-cyclonedx.py:28-34`; reuse that pattern).
- WHY unqualified (finding #4, verified against the merge): `sbom-fragment-merge`
  `die()`s on any duplicate `purl` (`sbom-fragment-merge:131-133`). debsbom QUALIFIES
  its runtime purls (`?arch=&distro=`), so an unqualified build-dep purl is always a
  DISTINCT string -- even for a package that is BOTH installed-at-runtime and a build
  dep -- and the merge never sees a duplicate. Do NOT "correct" the build-dep purl to
  add debsbom's qualifiers: that makes it match the runtime purl and the merge dies.
  (Confirm debsbom always qualifies; if a bare runtime purl is ever possible, add a
  distinct `#build-depends` purl subpath rather than qualifiers.)
- Reproducible: components sorted, deterministic refs (same discipline as
  `sbom-cyclonedx.py`/`derivative-sbom`).

### 2. Scope -- the image's installed built packages only

- Intersecting `DISTDIR` `.buildinfo` with the chroot dpkg DB bounds the fragment to
  packages actually installed in THIS image (resolves the over-inclusion the shared
  reprepro repo would have caused). Upstream Debian packages have no local
  `.buildinfo` and are out of scope by nature (their build provenance is Debian's).

### 3. Merge -- REUSE `sbom-fragment-merge`, plus the excluded-scope skip

- `derivative-sbom` already merges `fragments.d/*.cdx.json`. The new fragment is
  picked up automatically -- no new merge/dedup/reproducibility code.
- ONE shared-tool change: `sbom-fragment-merge` currently wires EVERY top-level
  fragment component's bom-ref into the root runtime `dependsOn`
  (`wire_root_dependencies`, `sbom-fragment-merge:191-231,383-388`). A
  `scope=excluded` build dep must NOT be wired in (a scanner must not read a
  build-only tool as shipped runtime attack surface). Change: SKIP a component whose
  `scope == "excluded"` in the wiring loop (leave it in `components[]`, out of root
  `dependsOn`) -- the tool already does exactly this for a component with no bom-ref.

### 4. Sequencing + enforcement

- The generator runs on the HOST during image assembly, BEFORE the SBOM merge, and
  writes the fragment into `CHROOT_FOLDER/usr/share/sbom/fragments.d/build-deps.cdx.json`
  so `derivative-sbom` (run by the existing post-chroot SBOM hook) merges it. No new
  chroot hook, no in-chroot python-debian dependency.
- ENFORCEMENT (official builds): when the build produced local packages AND is
  redistributable, the fragment is MANDATORY -- a missing `.buildinfo` / empty
  fragment is a HARD ERROR. Gate on BOTH `dist_build_redistributable=true` AND the
  build-actually-produced-derivative-packages condition (finding #3): if no local
  packages were built (e.g. remote-only / `build_remote_derivative_pkgs` path with no
  local build), there are no `.buildinfo` to read and enforcement must NOT hard-fail.
- FAIL-CLOSED on the redistributable switch: treat any value not exactly `false` as
  redistributable; never `[ "${x:-}" = "true" ]` (fails open on unset). Match the
  real idiom used by the enforcement it mirrors (finding #5 -- reconcile against
  `15_redistributable.bsh`, do not invent a contradicting idiom).
- Non-official builds: guarded no-op when no `.buildinfo` is present.

## AI-review findings reconciliation

- #1 HIGH (Tracking line won't ingest `.buildinfo`): MOOT -- we read `.buildinfo`
  from `DISTDIR`, not a reprepro repo; no `Tracking` unification, no `surprisingarch`
  fight. (The old section-1 reprepro approach is dropped.)
- #2 MED (reader over-includes the shared repo): RESOLVED by scoping to the chroot
  dpkg set (section 2).
- #3 MED (enforcement decoupled from whether local packages were built): ADDRESSED --
  gate on built-packages-exist AND redistributable (section 4).
- #4 LOW (purl qualifiers load-bearing for merge): ADOPTED as the reviewer meant it
  -- keep build-dep purls UNQUALIFIED (distinct from debsbom's qualified runtime
  purls) so `sbom-fragment-merge` never sees a duplicate; do NOT add qualifiers (that
  triggers the `die()`). Section 1.
- #5 LOW (fail-closed idiom contradicts `15_redistributable.bsh`): ADDRESSED --
  mirror the real guard idiom (section 4).
- #6 NOTE (surprisingarch/wrapper premise unverifiable): RESOLVED -- verified
  (`make-helper-one.bsh:2931`); orthogonal to this feature.

## Files touched (anticipated)

- helper-scripts: new `usr/libexec/helper-scripts/sbom-build-deps-fragment`;
  `sbom-fragment-merge` (excluded-scope wiring skip).
- derivative-maker: one host-side build-step invocation of the generator during image
  assembly (before the SBOM merge), passing `DISTDIR` + `CHROOT_FOLDER`.
- dist-ai: regression tests (below).
- genmkfile: NO change required for the image layer. (Separately, CodeRabbit #7 on
  the source layer is handled in its own PR; switching the source layer to
  `.buildinfo` is a possible later unification, not required here.)

## Testing (dist-ai, canary-verified)

- Generator unit: fixture `.buildinfo` set + a fixture dpkg DB -> expected ONE
  `scope=excluded` fragment (qualified purls, `#build-depends` refs, deduped across
  packages, scoped to the installed set, sorted, reproducible across two runs).
- `sbom-fragment-merge`: an excluded-scope fragment component is NOT wired into root
  `dependsOn` (canary: FAILS on the current tool); a non-excluded component still IS;
  a duplicate purl across fragments still `die()`s (unchanged).
- E2E/image: the merged image SBOM carries the `scope=excluded` build-dep components
  and none appear in root `dependsOn`.

## Reuse scorecard

| Piece | Status |
|---|---|
| Fragment merge / dedup-by-die / reproducibility | Reused (`sbom-fragment-merge`) |
| `.buildinfo` availability | Reused as-is from `DISTDIR` (no reprepro change) |
| Image installed-set scoping | Chroot dpkg DB intersection |
| Root `dependsOn` wiring for excluded scope | One small `sbom-fragment-merge` tweak |
| CycloneDX component construction | Pattern reused from `sbom-cyclonedx.py` |
| `.buildinfo` -> components | New, small, `Deb822` (no parser) |
