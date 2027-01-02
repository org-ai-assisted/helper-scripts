## Copyright (C) 2026 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

## AI-Assisted

## ClusterFuzzLite Python Dockerfile.
## https://google.github.io/clusterfuzzlite/build-integration/python-lang/

## Image: gcr.io/oss-fuzz-base/base-builder-python -- the canonical Python base
## for OSS-Fuzz / ClusterFuzzLite, published by Google's OSS-Fuzz project. The
## language guide tells integrators to use this exact path:
##   https://github.com/google/oss-fuzz/tree/master/infra/base-images/base-builder-python
##   https://google.github.io/oss-fuzz/getting-started/new-project-guide/python-lang/
##
## The digest MUST match across our Python CFLite packages (privleap, sdwdate,
## helper-scripts) -- a developer-meta-files-tests check FAILS if they diverge.
## The ubuntu-24-04 tag matches the Ubuntu release of
## clusterfuzzlite-run-fuzzers:v1, so binaries built here load in the run
## container. The tag also keeps Dependabot on that release.
FROM gcr.io/oss-fuzz-base/base-builder-python:ubuntu-24-04@sha256:1acf413501a9ade1fcce38e141845912d816a63c5397a2fa50b279c211ef5151

## The shared CFLite library lives in org-ai-assisted/dist-ai (the single source
## for our cross-repo test/fuzz assets), NOT this package. Clone it at build
## time; build.sh sources $SRC/dist-ai/usr/share/clusterfuzzlite-lib/*.bash.
## dist-ai is public; @ai is the org's live integration line (master lags),
## matching every reusable-workflow caller.
RUN git clone --depth 1 --branch ai \
      https://github.com/org-ai-assisted/dist-ai "$SRC/dist-ai"

## Drop in the pinned portable CPython 3.13.5 + build toolchain from dist-ai's
## single source (usr/share/clusterfuzzlite-lib), so the fuzzers freeze under the
## SAME interpreter users run (Debian Trixie's 3.13.5). helper-scripts' harnesses
## parse under the base 3.11 too, but freezing under 3.13.5 keeps interpreter
## fidelity with production. build.sh puts /opt/python/bin on PATH.
RUN bash "$SRC/dist-ai/usr/share/clusterfuzzlite-lib/install-portable-cpython.sh"

COPY . $SRC/helper-scripts
COPY .clusterfuzzlite/build.sh $SRC/build.sh
WORKDIR $SRC/helper-scripts
