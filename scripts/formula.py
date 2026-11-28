#!/usr/bin/env python3
"""Write a Homebrew formula for one maas-cli release.

  scripts/formula.py --version 3.8.0 --revision <sha> --out Formula/maas-cli.rb
  scripts/formula.py --version 3.7.5 --revision <sha> --series --out Formula/maas-cli@3.7.rb

--series makes the versioned formula (maas-cli@X.Y), which is keg only so
it can sit next to the main one. Link it with `brew link --force` or call
$(brew --prefix maas-cli@X.Y)/bin/maas.
"""

import argparse
from pathlib import Path

TEMPLATE = '''class {cls} < Formula
  desc "MAAS client CLI for macOS, forked from canonical/maas"
  homepage "https://github.com/jibsonline/maas-cli"
  url "https://github.com/jibsonline/maas-cli.git",
      tag:      "v{version}",
      revision: "{revision}"
  license "AGPL-3.0-only"
{keg}
  depends_on "python@3.14"

  def install
    python = Formula["python@3.14"].opt_bin/"python3.14"
    system python, "-m", "venv", libexec
    system libexec/"bin/pip", "install", "--no-cache-dir", buildpath
    bin.install_symlink libexec/"bin/maas"
  end

  test do
    assert_match "Log in to a remote API", shell_output("#{{bin}}/maas --help")
  end
end
'''


def class_name(series):
    # maas-cli -> MaasCli, maas-cli@3.7 -> MaasCliAT37
    return "MaasCli" + (f"AT{series.replace('.', '')}" if series else "")


def render(version, revision, series=None):
    keg = "\n  keg_only :versioned_formula\n" if series else ""
    return TEMPLATE.format(
        cls=class_name(series), version=version, revision=revision, keg=keg
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--revision", required=True)
    ap.add_argument("--series", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    series = ".".join(a.version.split(".")[:2]) if a.series else None
    Path(a.out).write_text(render(a.version, a.revision, series))


if __name__ == "__main__":
    main()
