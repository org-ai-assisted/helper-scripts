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


def _parse_kernel_cmdline(
    cmdline_path_list: list[tuple[Path, bool]],
) -> list[str] | None:
    """
    Reads the kernel command line from the first readable cmdline file and
    splits it into individual parameters. Returns the parameter list, or None
    if no candidate file was readable. Pure: does not touch the module cache.
    """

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
        return None
    separator: str = "\0" if is_nul_separated else " "
    ## Strip BEFORE filtering: a whitespace-only chunk (e.g. the trailing
    ## newline /proc/cmdline emits) must drop out, not survive as an empty "".
    return [
        stripped
        for x in kernel_cmdline.split(separator)
        if (stripped := x.strip()) != ""
    ]


def _read_kernel_cmdline(
    cmdline_path_list: list[tuple[Path, bool]] | None = None,
) -> bool:
    """
    Populates the process-global cache from the default cmdline paths (the
    kernel command line is immutable, so caching it once is safe).
    """

    global _kernel_param_list
    global _kernel_cmdline_read

    if cmdline_path_list is None:
        cmdline_path_list = _kernel_cmdline_path_list

    param_list: list[str] | None = _parse_kernel_cmdline(cmdline_path_list)
    if param_list is None:
        return False
    _kernel_param_list = param_list
    _kernel_cmdline_read = True
    return True


def get_kernel_param(
    param_name: str,
    cmdline_path_list: list[tuple[Path, bool]] | None = None,
) -> str | bool:
    """
    Searches for the requested kernel parameter. If it is present and has a
    value assigned, returns the value. If it is present and has no value
    assigned, returns True. If it is not present, returns False.

    With the default paths the parsed command line is cached process-wide. An
    explicit cmdline_path_list is parsed fresh on every call and never consults
    or populates that cache, so each call honors the paths it was given.
    """

    param_list: list[str]
    if cmdline_path_list is not None:
        parsed: list[str] | None = _parse_kernel_cmdline(cmdline_path_list)
        if parsed is None:
            return False
        param_list = parsed
    else:
        if not _kernel_cmdline_read:
            if not _read_kernel_cmdline():
                return False
        param_list = _kernel_param_list

    out_val: str | bool = False

    for kernel_param in param_list:
        if kernel_param == param_name:
            out_val = True
        elif kernel_param.startswith(f"{param_name}="):
            bit_list: list[str] = kernel_param.split("=", maxsplit=1)
            assert len(bit_list) == 2
            out_val = bit_list[1]

    return out_val
