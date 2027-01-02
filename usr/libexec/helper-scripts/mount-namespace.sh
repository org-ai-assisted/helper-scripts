#!/bin/bash

## Copyright (C) 2026 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

## AI-Assisted

## Lets a script see the mounts made by its own 'sudo mount'.
##
## security-misc's pam_namespace gives every sudo its own mount namespace. A
## mount made there reaches the caller only if the mount point is below a shared
## mount while '/' itself is not shared. mount_namespace_reexec restarts the
## script once in a mount namespace set up like that:
##
##   source mount-namespace.sh
##   mount_namespace_reexec <directory>... -- <script> [args...]
##
## It returns if mounts below all directories are visible already, so a child
## script does not restart again. Mounts vanish when the script ends. The host
## does not see them.
##
## Requires the right to run any command with sudo (nsenter). Must be called by
## a non-root user, before the script has side effects. The directories must not
## be below '/tmp', '/var/tmp' or '/dev/shm': sudo sees other ones there.

## style-ok: no-strict -- sourced helper.

## style-ok: allow-exec -- process handoff is used here intentionally.

mount_namespace_propagation() {
  ## Last line: the topmost of several mounts on the same mount point.
  findmnt --noheadings --output PROPAGATION --target "${1}" | tail --lines=1
}

mount_namespace_ready() {
  local directory
  [[ "$(mount_namespace_propagation /)" != *shared* ]] || return 1
  for directory in "$@"; do
    [[ "$(mount_namespace_propagation "${directory}")" = *shared* ]] || return 1
  done
}

mount_namespace_reexec() {
  local directory_list=() environment_list=() restore_list variable holder_pid
  while [ "${1}" != '--' ]; do
    directory_list+=( "${1}" )
    shift
  done
  shift

  ## The state of the kernel decides, not a variable: a variable can be inherited
  ## from another namespace, or lost through 'env -i'.
  if mount_namespace_ready "${directory_list[@]}"; then
    unset MOUNT_NAMESPACE_REEXEC
    return 0
  fi
  if [ -n "${MOUNT_NAMESPACE_REEXEC:-}" ]; then
    printf '%s\n' "${0}: ERROR: mounts below '${directory_list[*]}' are still not visible after the restart in a new mount namespace." >&2
    exit 1
  fi

  ## What sudo, its PAM modules and the setup stage replace even with
  ## '--preserve-env'.
  restore_list=( HOME USER LOGNAME PATH TMP TEMP TEMPDIR TMPDIR LC_ALL LD_PRELOAD LD_LIBRARY_PATH PYTHONPATH )
  for variable in SUDO_COMMAND SUDO_USER SUDO_UID SUDO_GID SUDO_HOME; do
    environment_list+=( "--unset=${variable}" )
  done
  ## printenv, not '-v': a variable that is not exported must stay so.
  for variable in "${restore_list[@]}"; do
    printenv -- "${variable}" >/dev/null || environment_list+=( "--unset=${variable}" )
  done
  for variable in "${restore_list[@]}"; do
    ! printenv -- "${variable}" >/dev/null || environment_list+=( "${variable}=${!variable}" )
  done

  ## 'exec' turns this process into sudo, which leaves the current mount
  ## namespace. The holder keeps it reachable for nsenter, which is needed to
  ## keep the '/tmp' and '/dev/shm' of the caller. The setup stage ends it.
  sleep 60 >/dev/null 2>&1 &
  holder_pid="$!"

  ## 'exec' in every stage: signals reach the script, no shell in between.
  ## 'nice' changes nothing. Without it, env takes a script path with a '=' for a
  ## variable. Full path, because env looks it up in the PATH of the caller.
  exec sudo --non-interactive --preserve-env -- \
    nsenter --mount="/proc/${holder_pid}/ns/mnt" -- \
    unshare --mount --propagation slave -- \
    "${BASH}" "$(realpath -- "${BASH_SOURCE[0]}")" \
      "${holder_pid}" "${PWD}" "$(id --user)" "$(id --group)" "$(id --groups)" "$(umask)" \
      "${directory_list[@]}" -- \
      env "${environment_list[@]}" MOUNT_NAMESPACE_REEXEC=1 /usr/bin/nice --adjustment=0 -- "$@"
}

## Runs as root in the new mount namespace.
mount_namespace_setup() {
  local holder_pid="${1}" working_directory="${2}" user_id="${3}" group_id="${4}" group_list="${5}" file_mask="${6}"
  shift 6

  kill -- "${holder_pid}" || true
  while [ "${1}" != '--' ]; do
    mount --rbind -- "${1}" "${1}"
    mount --make-rshared -- "${1}"
    shift
  done
  shift
  ## Again: the old working directory is below the new mount.
  cd -- "${working_directory}"
  ## pam_umask gave root another one.
  umask "${file_mask}"
  exec setpriv --reuid="${user_id}" --regid="${group_id}" --groups="${group_list// /,}" -- "$@"
}

if [ "${BASH_SOURCE[0]}" = "${0}" ]; then
  set -o errexit
  set -o nounset
  set -o pipefail
  set -o errtrace
  shopt -s inherit_errexit
  shopt -s shift_verbose
  export LC_ALL=C
  mount_namespace_setup "$@"
fi
