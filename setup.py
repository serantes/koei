"""Compile the translations and install the desktop files.

The project metadata lives in pyproject.toml.
"""

import subprocess
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

ROOT = Path(__file__).resolve().parent


class BuildPy(build_py):
    """Build the package with its translation catalogs."""

    def run(self):
        """Compile the catalogs before the package files are collected."""
        for source in sorted(ROOT.glob("po/*/koei.po")):
            target = (ROOT / "src/koei/locale" / source.parent.name
                      / "LC_MESSAGES/koei.mo")
            target.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["msgfmt", "--check", "-o", target, source], check=True)
        super().run()


setup(
    cmdclass={"build_py": BuildPy},
    data_files=[
        ("share/applications", ["data/koei.desktop"]),
        *((f"share/{icon.parent.relative_to('data')}", [str(icon)])
          for icon in sorted(Path("data").glob("icons/**/koei.png"))),
        ("share/icons/hicolor/scalable/apps",
         ["data/icons/hicolor/scalable/apps/koei.svg"]),
    ],
)
