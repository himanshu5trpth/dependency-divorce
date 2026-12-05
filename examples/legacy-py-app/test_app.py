"""Unit tests for the sample legacy app (passes before and after optparse -> argparse)."""

from __future__ import annotations

import unittest

from app import format_greeting


class TestLegacyApp(unittest.TestCase):
    def test_default_greeting(self) -> None:
        self.assertEqual(format_greeting([]), "Hello, world!")

    def test_named_uppercase_greeting(self) -> None:
        self.assertEqual(format_greeting(["--name", "Himanshu", "--upper"]), "HELLO, HIMANSHU!")


if __name__ == "__main__":
    unittest.main()
