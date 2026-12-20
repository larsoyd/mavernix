import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class MenuEnvironment(unittest.TestCase):
    def test_module_is_shared_preserves_modules_and_is_idempotent(self):
        script = Path(__file__).resolve().parents[1] / "src/session/global-menu.sh"
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder) / "gtk-3.0/libmavernix-global-menu.so"
            module.parent.mkdir()
            module.touch()
            for existing, other, disabled, expected in (
                ("", "", "", str(module)),
                ("other", "", "", "other:" + str(module)),
                (str(module), "", "", str(module)),
                ("appmenu-gtk-module", "", "", "appmenu-gtk-module"),
                ("other", "unity-gtk-module", "", "other"),
                ("other", "", "0", "other"),
            ):
                with self.subTest(existing=existing, other=other, disabled=disabled):
                    env = dict(os.environ, GTK3_MODULES=existing, GTK_MODULES=other,
                               MAVERNIX_GLOBAL_MENU=disabled, library_dir=folder)
                    result = subprocess.run(["bash", "-c", 'source "$1"; source "$1"; printf %s "$GTK3_MODULES"',
                                             "test", str(script)], env=env, capture_output=True, text=True,
                                            check=True, timeout=5)
                    self.assertEqual(result.stdout, expected)

    def test_gtk4_label_module_folder_joins_the_module_path_once(self):
        script = Path(__file__).resolve().parents[1] / "src/session/global-menu.sh"
        with tempfile.TemporaryDirectory() as folder:
            modules = Path(folder) / "gtk-4.0"
            for existing, installed, switch, expected in (
                ("", True, "", str(modules)),
                ("/opt/gtk", True, "", f"/opt/gtk:{modules}"),
                (f"{modules}:/opt/gtk", True, "", f"{modules}:/opt/gtk"),
                ("/opt/gtk", False, "", "/opt/gtk"),
                ("", False, "", ""),
                # the switch that turns smooth labels off leaves the folder out, the menu's switch does not
                ("/opt/gtk", True, "labels", "/opt/gtk"),
                ("/opt/gtk", True, "menu", f"/opt/gtk:{modules}"),
            ):
                with self.subTest(existing=existing, installed=installed, switch=switch):
                    shutil.rmtree(modules, ignore_errors=True)
                    if installed:
                        (modules / "immodules").mkdir(parents=True)
                        (modules / "immodules/libmavernix-smooth-labels.so").touch()
                    env = dict(os.environ, GTK_PATH=existing, library_dir=folder,
                               MAVERNIX_SMOOTH_LABELS="0" if switch == "labels" else "1",
                               MAVERNIX_GLOBAL_MENU="0" if switch == "menu" else "1")
                    result = subprocess.run(["bash", "-c", 'source "$1"; source "$1"; printf %s "${GTK_PATH-unset}"',
                                             "test", str(script)], env=env, capture_output=True, text=True,
                                            check=True, timeout=5)
                    self.assertEqual(result.stdout, expected)


if __name__ == "__main__":
    unittest.main()
