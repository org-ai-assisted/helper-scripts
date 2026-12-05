#!/bin/bash

## Copyright (C) 2025 - 2025 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

## Lock file mechanism to prevent duplicate script instances per user
##
## Two ways to use it:
##   * Source it to self-lock the sourcing script. Only one instance of the
##     script will be able to run at a time.
##   * Execute it as  'lockfile.sh <lock-key> -- <command> [args...]'  to run the
##     command under a per-key lock (skipping, non-zero, if the key is already
##     held).

## Based on flock man page.
## > [ "${FLOCKER}" != "${0}" ] && exec env FLOCKER="${0}" flock -en "${0}" "${0}" "$@" || :

## style-ok: no-strict -- sourced helper.

## style-ok: allow-exec -- process handoff is used here intentionally.

true "${BASH_SOURCE[0]}: START"

true "${BASH_SOURCE[0]}: INFO: FLOCKER: ${FLOCKER-}"

## The self-lock dir is the per-uid /run/flocker/${EUID} under the ROOT-OWNED
## /run/flocker (mode 0711), NOT the user-owned /run/user/${EUID}. Only root can
## create an entry in a root-owned parent, so no unprivileged process can pre-plant
## a symlink the lock then resolves through. In a real user session the
## user-runtime-dir@.service drop-in (helper-scripts 36_flocker-dir.conf) has already
## created the per-uid dir as a nosymfollow tmpfs via per-uid-runtime-mount. Before
## any session (image build / early boot) only root runs locking scripts, and root
## creates the dir on demand just below -- a plain dir, the degraded form of that
## tmpfs, still safe because root owns the 0711 parent (/run is root-owned, so the
## parent itself cannot be pre-planted either).
##
## No fallback outside /run/flocker by design. A 1777 dir under /run invites TOCTOU;
## a ${HOME}/.cache fallback would split-brain a pre-login and a post-login instance
## into two different locks. A non-root caller with no session dir therefore FAILS
## CLOSED below rather than locking against the wrong inode.
##
## FLOCKER_RUN_DIR_BASE overrides the base for the test harness (a user-owned
## tmpdir), mirroring msgcollector's MSGCOLLECTOR_RUN_DIR_BASE; unset -> the
## production /run/flocker. An adversary-set base only breaks the caller's OWN
## single-instance lock (a self-DoS), never crosses a privilege boundary, and
## adversary-controlled process env is out of scope by threat model.
flocker_run_base="${FLOCKER_RUN_DIR_BASE:-/run/flocker}"
flocker_temp_folder="${flocker_run_base}/${EUID}"
if [ ! -e "${flocker_temp_folder}" ] && [ "${EUID}" = "0" ]; then
  # shellcheck disable=SC2174
  if ! mkdir --parents --mode=0711 -- "${flocker_run_base}" \
    || ! mkdir --parents --mode=0700 -- "${flocker_temp_folder}"; then
    printf '%s\n' "$0: ERROR: could not create lock dir at '${flocker_temp_folder}'!" 1>&2
    exit 1
  fi
fi
if [ ! -d "${flocker_temp_folder}" ] || [ -L "${flocker_temp_folder}" ] || [ ! -O "${flocker_temp_folder}" ]; then
  printf '%s\n' "$0: ERROR: no per-user lock dir with proper ownership at '${flocker_temp_folder}', cannot create a lock directory!" 1>&2
  exit 1
fi

## If lockfile.sh is called with arguments, and LOCK_NAME is not set, $1 is
## used as the name of the lock file, and remaining arguments are the command
## to run. LOCK_NAME exists so that lockfile.sh can be inlined into
## dist-installer-cli without causing $1 to be interpreted as a lockfile.
lockfile_wrap="no"
if [ "${BASH_SOURCE[0]}" = "${0}" ] && [ -z "${LOCK_NAME-}" ] && [ "${#}" -ge 1 ]; then
  lockfile_wrap="yes"
  LOCK_NAME="${1}"
fi

## The lock key defaults to this script's own path. A caller that runs the same
## script concurrently for different keys can set LOCK_NAME to lock per key
## instead.
if [ -n "${LOCK_NAME-}" ]; then
  flocker_key="${LOCK_NAME}"
else
  flocker_key="$(realpath -- "${0}")"
fi

flocker_path_substituted="${flocker_key//_/_underscore_}"
flocker_path_substituted="${flocker_path_substituted//\//_slash_}"
flocker_path_substituted="${flocker_path_substituted//./_dot_}"
flocker_lockfile="${flocker_temp_folder}/${flocker_path_substituted}"

if ! test -f "${flocker_lockfile}"; then
  ## style-ok: lpe-symlink-follow -- lockfile under /run/flocker/${EUID} (0700, per-uid, root-owned parent); no cross-user symlink plant.
  touch -- "${flocker_lockfile}"
fi

if [ "${FLOCKER-}" != "${0}" ]; then
  true "${BASH_SOURCE[0]}: INFO: FLOCKER set to self: no"

  if ! flock --exclusive --nonblock "${flocker_lockfile}" /usr/bin/true 2>/dev/null; then
    printf '%s\n' "${0}: another instance is already running; exiting." 1>&2
    exit 75
  fi

  if test -o xtrace; then
    ## shellopts_with_xtrace dedups ':xtrace' for the re-exec. Sourced in-branch
    ## so the common (non-xtrace) lock path stays dependency-free. Safe to source:
    ## xtrace.bsh is a co-installed sibling, and the dist-installer-cli standalone
    ## inlines it (build-dist-installer-cli), so the function is always defined
    ## wherever lockfile.sh runs. Out-param, NOT $(...): a command substitution
    ## subshell without inherit_errexit (this no-strict helper sets none) drops
    ## errexit from SHELLOPTS, which would re-exec the lock + command fail-open.
    # shellcheck source=./xtrace.bsh
    source "${HELPER_SCRIPTS_PATH:-}"/usr/libexec/helper-scripts/xtrace.bsh
    shellopts_with_xtrace
    # shellcheck disable=SC2154  # shellopts_with_xtrace_out set by shellopts_with_xtrace
    exec env SHELLOPTS="${shellopts_with_xtrace_out}" FLOCKER="${0}" flock --conflict-exit-code 75 --close --exclusive --nonblock "${flocker_lockfile}" "${0}" "${@}"
  else
    exec env FLOCKER="${0}" flock --conflict-exit-code 75 --close --exclusive --nonblock "${flocker_lockfile}" "${0}" "${@}"
  fi
  ## Never reached due to 'exec' above.
fi

## If we get this far and lockfile_wrap is set to 'yes', we're in wrap mode.
## The above code will have re-executed this script with the lock held, so now
## we just need to hand off to the target command.
if [ "${lockfile_wrap}" = "yes" ]; then
  shift # Get rid of the lock key name
  if [ "${#}" -ge 1 ] && [ "${1}" = "--" ]; then
    shift # We support end-of-options even though we don't have any options
  fi
  if [ "${#}" -lt 1 ]; then
    printf '%s\n' "${0}: ERROR: usage: ${0} <lock-key> -- <command> [args...]" 1>&2
    exit 2
  fi
  unset LOCK_NAME FLOCKER
  exec -- "${@}"
fi

## FLOCKER is set and lockfile_wrap is not set to 'yes', therefore we've
## successfully locked already and can allow the sourcing script to run.

true "${BASH_SOURCE[0]}: INFO: FLOCKER set to self: yes"

true "${BASH_SOURCE[0]}: END"
