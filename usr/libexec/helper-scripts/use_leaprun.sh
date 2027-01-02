#!/bin/bash

## Copyright (C) 2025 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

## style-ok: no-strict -- sourced library.

leaprun_useable_output() {
   printf "%s\n" "${*}" >&2
}

leaprun_useable_test() {
   ## use_leaprun is used by sourcing scripts.
   # shellcheck disable=SC2034
   use_leaprun='no'

   ## privleap / leaprun is supposed to work fine even if called as root.
   ## Not giving special treatment for account 'root'.

   if ! [ -x '/usr/bin/leaprun' ]; then
      leaprun_useable_result="${0}: WARNING: leaprun executable cannot be found. Cannot use privleap."
      leaprun_useable_output "${leaprun_useable_result}"
      return 0
   fi

   local my_user_id
   if ! my_user_id="$(id --user)"; then
      leaprun_useable_result="${0}: WARNING: Failed to execute 'id --user'. Cannot use privleap."
      leaprun_useable_output "${leaprun_useable_result}"
      return 0
   fi

   local comm_socket="/run/privleapd/comm/${my_user_id}"

   if ! [ -S "${comm_socket}" ]; then
      leaprun_useable_result="${0}: WARNING: Cannot communicate with privleapd. Socket '${comm_socket}' does not exist. Cannot use privleap.

You might be able to create a privleap socket by executing: sudo leapctl --create '${USER:-${my_user_id}}'"
      leaprun_useable_output "${leaprun_useable_result}"
      return 0
   fi

   ## Ask privleapd a real question. A bare connect() that hangs up without
   ## sending a request is a protocol violation, which privleapd logs as an ERROR.
   ## 'timeout' bounds a privleapd that accepts the connection but never answers.
   ## '/dev/null' because leaprun makes its stdin non-blocking.
   local leaprun_output leaprun_exit_code
   leaprun_exit_code=0
   leaprun_output="$(timeout --kill-after=10 10 leaprun --check -- leaprun-useable-test 2>&1 </dev/null)" || leaprun_exit_code="$?"
   ## 1: privleapd answered, but this account may not run the test action. It may
   ## still be authorized for others, so privleap is usable.
   if [ "${leaprun_exit_code}" != '0' ] && [ "${leaprun_exit_code}" != '1' ]; then
      leaprun_useable_result="${0}: WARNING: privleapd did not answer on socket '${comm_socket}'. Cannot use privleap.

leaprun exit code: '${leaprun_exit_code}'
leaprun output: '${leaprun_output}'"
      leaprun_useable_output "${leaprun_useable_result}"
      return 0
   fi

   # shellcheck disable=SC2034
   use_leaprun='yes'
}

leaprun_useable_test
