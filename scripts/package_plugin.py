#!/usr/bin/env python3
"""Check and zip the QGIS plugin for plugins.qgis.org.

    python scripts/package_plugin.py            # -> dist/savana_qgis-<version>.zip

Checks: required metadata fields, a real e-mail, the icon, the LICENSE, the
plugin version equal to the package version, and no caches or binaries.
"""

from __future__ import annotations

import configparser
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "qgis_plugin" / "savana_qgis"
REQUIRED = ["name", "qgisMinimumVersion", "description", "about", "version", "author", "email", "repository",
            "tracker", "icon"]
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git"}
SKIP_SUFFIX = {".pyc", ".pyo", ".so", ".dll", ".exe", ".DS_Store"}


def main() -> int:
    cp = configparser.ConfigParser()
    cp.optionxform = str
    cp.read(PLUGIN / "metadata.txt", encoding="utf-8")
    meta = cp["general"]
    problems = [f"metadata.txt: missing {k}" for k in REQUIRED if not meta.get(k, "").strip()]
    if meta.get("email", "").endswith("@example.com"):
        problems.append("metadata.txt: set a real e-mail address (the reviewers write to it)")
    if not (PLUGIN / meta.get("icon", "icons/icon.png")).is_file():
        problems.append("icon file missing")
    if not (PLUGIN / "LICENSE").is_file():
        problems.append("LICENSE missing in the plugin folder")
    pkg = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
    if meta["version"] != pkg:
        problems.append(f"plugin version {meta['version']} != package version {pkg}")
    for p in problems:
        print("PROBLEM:", p)
    out = ROOT / "dist" / f"savana_qgis-{meta['version']}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PLUGIN.rglob("*")):
            rel = f.relative_to(PLUGIN.parent)
            if f.is_dir() or SKIP_DIRS & set(rel.parts) or f.suffix in SKIP_SUFFIX or f.name in SKIP_SUFFIX:
                continue
            z.write(f, rel.as_posix())
    print(f"Wrote {out} ({out.stat().st_size / 1024:.0f} kB)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
