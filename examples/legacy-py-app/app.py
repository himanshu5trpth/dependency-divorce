"""Sample legacy CLI app using deprecated optparse for Dependency Divorce demos."""

from __future__ import annotations

import optparse


def build_parser() -> optparse.OptionParser:
    parser = optparse.OptionParser(description="Legacy greeting utility")
    parser.add_option("-n", "--name", default="world", help="Name to greet")
    parser.add_option("-u", "--upper", action="store_true", default=False, help="Uppercase output")
    return parser


def format_greeting(argv: list[str] | None = None) -> str:
    parser = build_parser()
    parsed = parser.parse_args(argv)
    opts = parsed[0] if isinstance(parsed, tuple) else parsed
    msg = f"Hello, {opts.name}!"
    return msg.upper() if opts.upper else msg


if __name__ == "__main__":
    print(format_greeting())
