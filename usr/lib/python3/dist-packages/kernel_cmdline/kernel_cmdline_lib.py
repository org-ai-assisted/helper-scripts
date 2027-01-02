#!/usr/bin/python3 -Bsu

## Copyright (C) 2026 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

# pylint: disable=broad-exception-caught, global-statement

"""
Reads the kernel command line and parses variables from it.
"""

from pathlib import Path

_kernel_param_list: list[str] = []
_kernel_cmdline_read: bool = False
## If the bool parameter of a tuple is 'False', the contents of the file are
## space-separated, otherwise they are NUL-separated.
_kernel_cmdline_path_list: list[tuple[Path, bool]] = [
    (Path("/proc/cmdline"), False),
    (Path("/proc/1/cmdline"), True),
]
_last_cmdline_path_list: list[tuple[Path, bool]] | None = None


def _read_kernel_cmdline(
    cmdline_path_list: list[tuple[Path, bool]] | None = None,
) -> bool:
    """
    Reads the kernel command line from the first readable cmdline file and
    splits it into individual parameters.
    """

    global _kernel_param_list
    global _kernel_cmdline_read

    if cmdline_path_list is None:
        cmdline_path_list = _kernel_cmdline_path_list

    kernel_cmdline: str | None = None
    is_nul_separated: bool = False
    for proc_cmdline_path, nul_separated_maybe in cmdline_path_list:
        try:
            kernel_cmdline = proc_cmdline_path.read_text(encoding="utf-8")
            is_nul_separated = nul_separated_maybe
            break
        except Exception:
            ## Try the next potential file.
            pass
    if kernel_cmdline is None:
        return False
    separator: str = "\0" if is_nul_separated else " "
    _kernel_param_list = [
        stripped
        for x in kernel_cmdline.split(separator)
        if (stripped := x.strip()) != ""
    ]
    _kernel_cmdline_read = True
    return True


def get_kernel_param(
    param_name: str,
    cmdline_path_list: list[tuple[Path, bool]] | None = None,
) -> str | bool:
    """
    Searches for the requested kernel parameter in _kernel_param_list. If it
    is present and has a value assigned, returns the value. If it is present
    and has no value assigned, returns True. If it is not present, returns
    False.
    """

    global _last_cmdline_path_list
    global _kernel_cmdline_read

    if cmdline_path_list != _last_cmdline_path_list:
        _kernel_cmdline_read = False
        ## A copy, so that a caller editing its list causes a new read.
        _last_cmdline_path_list = (
            None if cmdline_path_list is None else cmdline_path_list.copy()
        )

    if not _kernel_cmdline_read:
        if not _read_kernel_cmdline(cmdline_path_list):
            return False

    out_val: str | bool = False

    for kernel_param in _kernel_param_list:
        if kernel_param == param_name:
            out_val = True
        elif kernel_param.startswith(f"{param_name}="):
            out_val = kernel_param[len(param_name) + 1 :]

    return out_val
