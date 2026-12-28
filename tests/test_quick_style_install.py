"""KDE's Quick programs find their colours and icons under the session's style name.

Kirigami loads the first plugin in its platform folder whose file name holds
the Quick style's name, and falls back to plain colours without a word.

    BUILD_DIR=build python -m unittest tests/test_quick_style_install.py
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

BUILD_DIR = Path(os.environ["BUILD_DIR"]).resolve()


class TestQuickStyleInstall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="mavernix-quick-style-")
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        subprocess.run(["meson", "install", "-C", BUILD_DIR, "--no-rebuild", "--tags", "quick-style",
                        "--destdir", cls.root], check=True, timeout=30, capture_output=True, text=True)
        options = json.loads((BUILD_DIR / "meson-info" / "intro-buildoptions.json").read_text())
        folders = {option["name"]: option["value"] for option in options}
        cls.libraries = cls.root / Path(folders["prefix"], folders["libdir"]).relative_to("/")

    def test_the_quick_style_is_installed(self):
        style = self.libraries / "mavernix" / "qml" / "kvantum" / "qmldir"
        self.assertIn("import org.kde.desktop auto", style.read_text().splitlines())

    def test_kirigami_finds_kdes_colours_under_the_styles_name(self):
        plugins = self.libraries / "qt6" / "plugins" / "kf6" / "kirigami" / "platform"
        named = [path for path in plugins.glob("*") if "kvantum" in path.name]
        self.assertEqual([os.readlink(path) for path in named], ["org.kde.desktop.so"])


if __name__ == "__main__":
    unittest.main()
