#!/usr/bin/env python3
"""Build-time overlay for PyPI: take package metadata from main's
pyproject.toml but keep version and dependencies from the tagged release.

  scripts/pypi_meta.py <main pyproject.toml> <tag pyproject.toml>
"""

import re
import sys
from pathlib import Path

main_text = Path(sys.argv[1]).read_text()
tag_path = Path(sys.argv[2])
tag_text = tag_path.read_text()

version = re.search(r'(?m)^version = ".*"$', tag_text).group(0)
deps = re.search(r"dependencies = \[.*?\]", tag_text, re.S).group(0)

out = re.sub(r'(?m)^version = ".*"$', version, main_text)
out = re.sub(r"dependencies = \[.*?\]", lambda _: deps, out, flags=re.S)
tag_path.write_text(out)
print(version)
