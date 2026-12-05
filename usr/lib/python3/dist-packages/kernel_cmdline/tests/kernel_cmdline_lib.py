#!/usr/bin/python3 -Bsu

## Copyright (C) 2026 - 2026 ENCRYPTED SUPPORT LLC <adrelanos@whonix.org>
## See the file COPYING for copying conditions.

# pylint: disable=broad-exception-caught, protected-access

"""
Tests for the kernel cmdline reader and parser.
"""

import tempfile
import shutil
from pathlib import Path
from typing import Any
import unittest

from kernel_cmdline import kernel_cmdline_lib


class TestKernelCmdline(unittest.TestCase):
    """
    Tests for the kernel cmdline reader and parser.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.expect_param_list: list[str] = [
            "standalone",
            "emptyval=",
            "withval=theval",
            "dupval=firstval",
            "dupempty=notemptyyet",
            "dupstandalone",
            "standalone2",
            "emptyval2=",
            "withval2=theotherval",
            "dupval=newval",
            "dupempty=",
            "dupstandalone",
        ]
        self.tmpdir: str | None = None
        self.space_cmdline_path: Path | None = None
        self.nul_cmdline_path: Path | None = None
        super().__init__(*args, **kwargs)

    def setUp(self) -> None:
        """
        Prep sample command line files.
        """

        self.tmpdir = tempfile.mkdtemp()
        self.space_cmdline_path = Path(self.tmpdir, "space-cmdline")
        self.space_cmdline_path.write_text(
            " ".join(self.expect_param_list),
            encoding="utf-8",
        )
        self.nul_cmdline_path = Path(self.tmpdir, "nul-cmdline")
        self.nul_cmdline_path.write_text(
            "\0".join(self.expect_param_list) + "\0",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        """
        Removes the testing samples dir.
        """

        assert self.tmpdir is not None
        shutil.rmtree(self.tmpdir)

    def _reset_kernel_param_state(self) -> None:
        """
        Makes the kernel_cmdline_lib library think it has not read a kernel
        command line yet.
        """

        kernel_cmdline_lib._kernel_param_list = []
        kernel_cmdline_lib._kernel_cmdline_read = False

    def test_read_space_cmdline(self) -> None:
        """
        Tests reading a space-separated command line.
        """

        assert self.space_cmdline_path is not None

        self._reset_kernel_param_state()
        cmdline_path_list: list[tuple[Path, bool]] = [
            (self.space_cmdline_path, False)
        ]
        self.assertTrue(
            kernel_cmdline_lib._read_kernel_cmdline(cmdline_path_list)
        )
        self.assertEqual(
            kernel_cmdline_lib._kernel_param_list, self.expect_param_list
        )

    def test_read_nul_cmdline(self) -> None:
        """
        Tests reading a NUL-separated command line.
        """

        assert self.nul_cmdline_path is not None

        self._reset_kernel_param_state()
        cmdline_path_list: list[tuple[Path, bool]] = [
            (self.nul_cmdline_path, True),
        ]
        self.assertTrue(
            kernel_cmdline_lib._read_kernel_cmdline(cmdline_path_list)
        )
        self.assertEqual(
            kernel_cmdline_lib._kernel_param_list, self.expect_param_list
        )

    def test_read_cmdline_fallback(self) -> None:
        """
        Tests that when presented with multiple command line candidates, the
        first working candidate is chosen, failing candidates are silently
        skipped, and the reader fails if no candidates work.
        """

        assert self.space_cmdline_path is not None
        assert self.nul_cmdline_path is not None

        self._reset_kernel_param_state()
        cmdline_path_list: list[tuple[Path, bool]] = [
            (self.space_cmdline_path, False),
            (self.nul_cmdline_path, True),
        ]
        self.assertTrue(
            kernel_cmdline_lib._read_kernel_cmdline(cmdline_path_list)
        )
        self.assertEqual(
            kernel_cmdline_lib._kernel_param_list, self.expect_param_list
        )

        self._reset_kernel_param_state()
        self.space_cmdline_path.chmod(0o000)
        self.assertTrue(
            kernel_cmdline_lib._read_kernel_cmdline(cmdline_path_list)
        )
        self.assertEqual(
            kernel_cmdline_lib._kernel_param_list, self.expect_param_list
        )

        self._reset_kernel_param_state()
        self.nul_cmdline_path.chmod(0o000)
        self.assertFalse(
            kernel_cmdline_lib._read_kernel_cmdline(cmdline_path_list)
        )
        self.assertEqual(kernel_cmdline_lib._kernel_param_list, [])

        self.space_cmdline_path.chmod(0o660)
        self.nul_cmdline_path.chmod(0o660)

    def test_parse_cmdline(self) -> None:
        """
        Tests that command line arguments are properly located and parsed out.
        """

        assert self.space_cmdline_path is not None
        assert self.nul_cmdline_path is not None

        self._reset_kernel_param_state()
        cmdline_path_list: list[tuple[Path, bool]] = [
            (self.space_cmdline_path, False),
            (self.nul_cmdline_path, True),
        ]

        self.assertTrue(
            kernel_cmdline_lib.get_kernel_param(
                "standalone", cmdline_path_list
            )
        )
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("emptyval", cmdline_path_list),
            "",
        )
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("withval", cmdline_path_list),
            "theval",
        )
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("dupval", cmdline_path_list),
            "newval",
        )
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("dupempty", cmdline_path_list),
            "",
        )
        self.assertTrue(
            kernel_cmdline_lib.get_kernel_param(
                "dupstandalone", cmdline_path_list
            )
        )
        self.assertTrue(
            kernel_cmdline_lib.get_kernel_param(
                "standalone2", cmdline_path_list
            )
        )
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param(
                "emptyval2", cmdline_path_list
            ),
            "",
        )
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("withval2", cmdline_path_list),
            "theotherval",
        )
        self.assertTrue(
            kernel_cmdline_lib.get_kernel_param(
                "withval=theval", cmdline_path_list
            )
        )
        self.assertTrue(
            kernel_cmdline_lib.get_kernel_param(
                "dupval=firstval", cmdline_path_list
            )
        )
        self.assertTrue(
            kernel_cmdline_lib.get_kernel_param(
                "dupval=newval", cmdline_path_list
            )
        )
        self.assertFalse(
            kernel_cmdline_lib.get_kernel_param("missing", cmdline_path_list)
        )

    def test_explicit_path_list_not_cached(self) -> None:
        """
        An explicit cmdline_path_list is honored on every call, not just the
        first one per process. The process-global cache is keyed to the
        default paths only, so an explicit list must never read stale data
        from, or leak its own data into, that cache.
        """

        assert self.tmpdir is not None
        assert self.space_cmdline_path is not None

        self._reset_kernel_param_state()

        other_cmdline_path: Path = Path(self.tmpdir, "other-cmdline")
        other_cmdline_path.write_text("otherval=theotherval", encoding="utf-8")

        first_path_list: list[tuple[Path, bool]] = [
            (self.space_cmdline_path, False)
        ]
        second_path_list: list[tuple[Path, bool]] = [
            (other_cmdline_path, False)
        ]

        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("withval", first_path_list),
            "theval",
        )
        ## The second call must read its own file, not the first call's.
        self.assertEqual(
            kernel_cmdline_lib.get_kernel_param("otherval", second_path_list),
            "theotherval",
        )
        self.assertFalse(
            kernel_cmdline_lib.get_kernel_param("withval", second_path_list)
        )
        ## An explicit list must not have populated the default-path cache.
        self.assertFalse(kernel_cmdline_lib._kernel_cmdline_read)

    def test_whitespace_only_tokens_dropped(self) -> None:
        """
        Whitespace-only chunks (e.g. a trailing newline, or a trailing space
        before the newline) must drop out of the parsed list, not survive as
        an empty-string parameter. Otherwise get_kernel_param("") matches.
        """

        assert self.tmpdir is not None

        for raw in ("\n", "foo=1 \n", " ", "foo=1\n\n"):
            with self.subTest(raw=raw):
                self._reset_kernel_param_state()
                path: Path = Path(self.tmpdir, "ws-cmdline")
                path.write_text(raw, encoding="utf-8")
                path_list: list[tuple[Path, bool]] = [(path, False)]
                parsed = kernel_cmdline_lib._parse_kernel_cmdline(path_list)
                assert parsed is not None
                self.assertNotIn("", parsed)
                self.assertFalse(
                    kernel_cmdline_lib.get_kernel_param("", path_list)
                )
