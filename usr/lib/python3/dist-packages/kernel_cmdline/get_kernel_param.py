#!/usr/bin/python3 -Bsu

## Copyright (C) 2026 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

"""
CLI for getting parameters from the kernel command line.
"""

import sys
from pathlib import Path
from typing import NoReturn

from .kernel_cmdline_lib import get_kernel_param


def print_usage() -> None:
    """
    Prints usage information.
    """

    print(
        """Usage:
  get-kernel-param param-name""",
        file=sys.stderr,
    )


def main() -> NoReturn:
    """
    Main function.
    """

    if not 2 <= len(sys.argv) <= 3:
        print_usage()
        sys.exit(1)

    target_kernel_param: str = sys.argv[1]
    cmdline_path_list: list[tuple[Path, bool]] | None = None
    if len(sys.argv) > 2:
        cmdline_path_list = [(Path(sys.argv[2]), False)]

    kernel_param_rslt: str | bool = get_kernel_param(
        target_kernel_param, cmdline_path_list
    )
    if isinstance(kernel_param_rslt, str):
        if kernel_param_rslt == "":
            print("GKP_SET_BLANK")
        else:
            print(kernel_param_rslt)
    else:
        if kernel_param_rslt:
            print("GKP_PRESENT")
        else:
            print("GKP_ABSENT")
    sys.exit(0)


if __name__ == "__main__":
    main()
