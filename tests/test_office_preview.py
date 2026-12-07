"""Office documents get a picture of their first page as a thumbnail."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "session" / "office_preview.py"
spec = importlib.util.spec_from_file_location("office_preview", SCRIPT)
office_preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(office_preview)


def run(*arguments, path=None):
    environment = dict(os.environ)
    if path is not None:
        environment["PATH"] = path
    return subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True,
                          text=True, timeout=60, env=environment)


class Thumbnail(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def docx(self, text):
        made = subprocess.run(["wordcraft-cli", "run", "--cmd", f'text.insert={{"text":"{text}"}}',
                               "--save", str(self.dir / "a.docx")], capture_output=True, text=True, timeout=60)
        self.assertEqual(made.returncode, 0, made.stderr)
        return self.dir / "a.docx"

    def test_a_document_without_a_saved_picture_gets_its_first_page(self):
        out = self.dir / "out.png"
        result = run(str(self.docx("Hello page")), str(out), "256")
        self.assertEqual(result.returncode, 0, result.stderr)
        with Image.open(out) as picture:
            self.assertEqual(max(picture.size), 256)
            self.assertLess(min(picture.convert("L").getdata()), 200)

    def test_without_wordcraft_the_saved_picture_is_used(self):
        source = self.dir / "b.xlsx"
        saved = Image.new("RGB", (40, 60), (200, 10, 10))
        with zipfile.ZipFile(source, "w") as archive:
            with archive.open("docProps/thumbnail.jpeg", "w") as member:
                saved.save(member, "JPEG")
        out = self.dir / "out.png"
        result = run(str(source), str(out), "128", path=str(self.dir))
        self.assertEqual(result.returncode, 0, result.stderr)
        with Image.open(out) as picture:
            self.assertEqual(picture.size, (40, 60))

    def test_a_file_with_neither_fails_without_writing(self):
        source = self.dir / "c.docx"
        source.write_bytes(b"not a document")
        out = self.dir / "out.png"
        result = run(str(source), str(out), "128", path=str(self.dir))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(out.exists())
        self.assertIn("[office-preview]", result.stderr)


class Dolphin(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.rc, self.marker = self.dir / "dolphinrc", self.dir / "state/added"

    def enable(self, text):
        self.rc.write_text(text)
        office_preview.enable_in_dolphin(self.rc, self.marker)
        return self.rc.read_text()

    def test_the_builtin_office_previews_give_way(self):
        text = "[PreviewSettings]\nPlugins=imagethumbnail,opendocumentthumbnail,svgthumbnail\n"
        self.assertEqual(self.enable(text),
                         "[PreviewSettings]\nPlugins=imagethumbnail,mavernix-office,svgthumbnail\n")
        self.assertTrue(self.marker.exists())

    def test_a_list_without_office_previews_gains_them(self):
        self.assertEqual(self.enable("[PreviewSettings]\nPlugins=imagethumbnail\n"),
                         "[PreviewSettings]\nPlugins=imagethumbnail,mavernix-office\n")

    def test_a_later_choice_of_the_user_stays(self):
        self.marker.parent.mkdir()
        self.marker.touch()
        text = "[PreviewSettings]\nPlugins=opendocumentthumbnail\n"
        self.assertEqual(self.enable(text), text)

    def test_without_a_list_nothing_is_written(self):
        self.assertEqual(self.enable("[General]\nA=1\n"), "[General]\nA=1\n")


if __name__ == "__main__":
    unittest.main()
