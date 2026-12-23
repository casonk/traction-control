#!/usr/bin/env python3
"""Check a repository's GitHub topics and code of conduct.

* ``.github/repository.toml``, where present, must declare at least one topic (``repo_settings.py`` applies them).
* A local ``CODE_OF_CONDUCT.md`` overrides the account default, so it must be the Contributor Covenant 3.0; a
  repository without one inherits the default and passes.

Read-only. Prints one line per gap and exits 1 when there is any, 2 when a file cannot be read.
"""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

CONDUCT_PATHS = ("CODE_OF_CONDUCT.md", ".github/CODE_OF_CONDUCT.md", "docs/CODE_OF_CONDUCT.md")
COVENANT_3 = "contributor-covenant.org/version/3/0"


def gaps(repo: Path) -> list[str]:
    found = []
    settings = repo / ".github" / "repository.toml"
    if settings.is_file():
        data = tomllib.loads(settings.read_text(encoding="utf-8"))
        if not data.get("repository", {}).get("topics"):
            found.append("topics: .github/repository.toml declares none")
    for relative in CONDUCT_PATHS:
        path = repo / relative
        if path.is_file() and COVENANT_3 not in path.read_text(encoding="utf-8", errors="replace"):
            found.append(f"code of conduct: {relative} is not the Contributor Covenant 3.0 (remove it to inherit)")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", type=Path, required=True, help="repository checkout")
    args = parser.parse_args(argv)
    try:
        found = gaps(args.repo)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"cannot read: {exc}", file=sys.stderr)
        return 2
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
