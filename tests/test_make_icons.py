import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/apps/theme-installer/backend"))
import make_dark_theme
import make_icons
import make_theme

FOLDER_BLUE = (150, 190, 212, 255)

# the emblem folders kio 6.31's new folder dialog offers
DOLPHIN_EMBLEM_FOLDERS = ["folder-bookmark", "folder-cloud", "folder-development", "folder-games", "folder-mail",
                          "folder-music", "folder-print", "folder-tar", "folder-temp", "folder-important"]

# where mavericks' own folders put their emblem, measured at 512 pixels
EMBLEM_CENTRE = (256, 294)
EMBLEM_HEIGHTS = (180, 256)

# sizes kate, dolphin and konsole ask for plus gtk's large tool bar
EVERY_ACTION_FOLDER = {(size, scale) for size in (16, 18, 22, 24, 32) for scale in (1, 2)}


def folder_picture(size):
    picture = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(picture).rectangle((0, size // 8, size - 1, size * 7 // 8), fill=FOLDER_BLUE)
    return picture


def changed_box(before, after):
    difference = ImageChops.difference(before.convert("RGB"), after.convert("RGB")).convert("L")
    return difference.point(lambda value: 255 if value > 6 else 0).getbbox()


class ActionIconTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.work = Path(self.folder.name)
        self.art = self.work / "artwork" / "sartfile"
        self.art.mkdir(parents=True)
        self.theme = self.work / "theme"

    def tearDown(self):
        self.folder.cleanup()

    def shape(self, entry, size, density, colour=(0, 0, 0, 255)):
        Image.new("RGBA", size, colour).save(self.art / f"{entry:03d}-{density}x.png")

    def test_template_is_painted_like_a_toolbar_glyph_and_centred(self):
        self.shape(127, (9, 10), 1)
        self.shape(127, (18, 20), 2)
        contexts = make_icons.write_action_icons(self.work, self.theme, {"go-previous": 127}, {})
        self.assertEqual(contexts, EVERY_ACTION_FOLDER - {(32, 2)})
        for folder, square, density in (("22x22", 22, 1), ("16x16", 16, 1), ("22x22@2", 44, 2)):
            with self.subTest(folder=folder):
                picture = Image.open(self.theme / folder / "actions" / "go-previous.png").convert("RGBA")
                self.assertEqual(picture.size, (square, square))
                left, top, right, bottom = picture.getbbox()
                self.assertLessEqual(abs(left - (square - right)), 1)
                self.assertEqual(picture.getpixel((left + 1, top))[:3], make_theme.TOOLBAR_GLYPH_TOP)
                below = picture.getpixel((left + 1, bottom - 1))
                self.assertEqual(below[:3], (255, 255, 255))
                self.assertLess(below[3], 255)
                self.assertEqual(picture.getpixel((0, 0))[3], 0)

    def test_action_icon_centres_dark_glyph_ignoring_bottom_emboss(self):
        # emboss adds a light row below the glyph and must not pull the dark shape up
        self.shape(201, (14, 14), 1)
        self.shape(201, (28, 28), 2)
        self.shape(202, (10, 10), 1)
        self.shape(202, (20, 20), 2)
        make_icons.write_action_icons(self.work, self.theme, {"media-playback-start": 201, "view-split": 202}, {})
        for name, folder, square, want_top, want_bot in (
            ("media-playback-start", "16x16", 16, 1, 14),
            ("media-playback-start", "16x16@2", 32, 2, 29),
            ("view-split", "16x16", 16, 3, 12),
            ("view-split", "16x16@2", 32, 6, 25),
        ):
            with self.subTest(name=name, folder=folder):
                im = Image.open(self.theme / folder / "actions" / f"{name}.png").convert("RGBA")
                ys = [y for y in range(square) for x in range(square)
                      if im.getpixel((x, y))[3] > 40 and sum(im.getpixel((x, y))[:3]) // 3 < 160]
                self.assertEqual((min(ys), max(ys)), (want_top, want_bot))


    def test_picture_larger_than_the_square_is_shrunk_from_its_finest_art(self):
        # qt would otherwise shrink the whole 22 px square into a menu's 16 and leave the glyph faint
        self.shape(188, (18, 18), 1)
        # the finer art is inked on its right half only, so a shrink of the coarse one shows
        finer = Image.new("RGBA", (36, 36), (0, 0, 0, 0))
        finer.paste((0, 0, 0, 255), (18, 0, 36, 36))
        finer.save(self.art / "188-2x.png")
        make_icons.write_action_icons(self.work, self.theme, {"folder-new": 188}, {})
        for folder, square, glyph in (("16x16", 16, 7), ("22x22", 22, 18), ("16x16@2", 32, 14), ("22x22@2", 44, 18)):
            with self.subTest(folder=folder):
                picture = Image.open(self.theme / folder / "actions" / "folder-new.png").convert("RGBA")
                self.assertEqual(picture.size, (square, square))
                # the shrink rings faintly past the edges, so measure the solid ink
                left, top, right, bottom = picture.getchannel("A").point(lambda a: 255 * (a >= 128)).getbbox()
                self.assertEqual(right - left, glyph)
                self.assertEqual(picture.getpixel((left + glyph // 2, top + glyph // 2))[3], 255)

    def glyph(self, folder, name):
        path = self.theme / folder / "actions" / f"{name}.png"
        self.assertTrue(path.is_file(), f"{path} was not written")
        picture = Image.open(path).convert("RGBA")
        return picture, picture.crop(picture.getbbox())

    def test_every_size_kde_asks_for_has_its_own_square_so_no_glyph_is_scaled(self):
        # kate's side bar asks 32 px and dolphin's zoom slider and undo 18, and kde scales the nearest file
        self.shape(127, (9, 10), 1)
        self.shape(127, (18, 20), 2)
        self.drawing("Applications/Tabs.app/NewTab.pdf", 14, 12)
        contexts = make_icons.write_action_icons(
            self.work, self.theme, {"go-previous": 127, "tab-new": "Applications/Tabs.app/NewTab.pdf"}, {})
        self.assertEqual(contexts, EVERY_ACTION_FOLDER)
        for name in ("go-previous", "tab-new"):
            _, one = self.glyph("22x22", name)
            _, two = self.glyph("22x22@2", name)
            for folder, square, same in (("18x18", 18, one), ("24x24", 24, one), ("18x18@2", 36, two),
                                         ("24x24@2", 48, two)):
                with self.subTest(name=name, folder=folder):
                    picture, glyph = self.glyph(folder, name)
                    self.assertEqual(picture.size, (square, square))
                    self.assertEqual(glyph.tobytes(), same.tobytes())
            # a 32 px square holds the double density drawing, as finder's 32 px side bar glyphs do
            with self.subTest(name=name, folder="32x32"):
                picture, glyph = self.glyph("32x32", name)
                self.assertEqual(picture.tobytes(), self.glyph("16x16@2", name)[0].tobytes())
        picture, glyph = self.glyph("32x32@2", "tab-new")
        self.assertEqual((picture.size, glyph.width), ((64, 64), 56))
        self.assertFalse((self.theme / "32x32@2" / "actions" / "go-previous.png").exists())

    def test_a_coloured_picture_of_one_density_keeps_its_pixels_in_every_square_it_fits(self):
        self.shape(239, (17, 11), 1, (200, 20, 20, 180))
        make_icons.write_action_icons(self.work, self.theme, {}, {"zoom-in": 239})
        for folder in ("18x18", "22x22", "24x24"):
            with self.subTest(folder=folder):
                _, glyph = self.glyph(folder, "zoom-in")
                self.assertEqual((glyph.size, glyph.getpixel((8, 5))), ((17, 11), (200, 20, 20, 180)))
        for folder in ("32x32", "18x18@2"):
            self.assertFalse((self.theme / folder / "actions" / "zoom-in.png").exists(), folder)

    def test_a_picture_file_too_wide_for_a_square_is_shrunk_from_it_in_place_of_scaling_a_larger_square(self):
        # imagekit's zoom in picture is 21 wide and dolphin's zoom slider asks for 18
        source = "System/Library/ImageKit/ik_zoomp_big.tiff"
        target = self.work / "root" / source
        target.parent.mkdir(parents=True)
        Image.new("RGBA", (21, 15), (255, 255, 255, 255)).save(target)
        make_icons.write_action_icons(self.work, self.theme, {}, {"zoom-in": source})
        for folder, size in (("16x16", (14, 10)), ("18x18", (16, 11)), ("22x22", (21, 15)), ("24x24", (21, 15))):
            with self.subTest(folder=folder):
                _, glyph = self.glyph(folder, "zoom-in")
                self.assertEqual(glyph.size, size)
        self.assertFalse((self.theme / "18x18@2" / "actions" / "zoom-in.png").exists())

    def test_picture_with_one_density_is_shrunk_from_that_one(self):
        self.shape(188, (18, 18), 1)
        make_icons.write_action_icons(self.work, self.theme, {"folder-new": 188}, {})
        self.assertTrue((self.theme / "16x16" / "actions" / "folder-new.png").exists())
        self.assertFalse((self.theme / "16x16@2" / "actions" / "folder-new.png").exists())
        self.assertTrue((self.theme / "22x22" / "actions" / "folder-new.png").exists())

    def test_coloured_picture_is_drawn_as_it_is(self):
        self.shape(239, (14, 14), 1, (200, 20, 20, 180))
        make_icons.write_action_icons(self.work, self.theme, {}, {"edit-clear": 239})
        picture = Image.open(self.theme / "16x16" / "actions" / "edit-clear.png").convert("RGBA")
        self.assertEqual(picture.getpixel((8, 8)), (200, 20, 20, 180))

    def drawing(self, source, width, height):
        content = f"0 0 {width} {height} re f"
        objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
                   f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {width} {height}]/Contents 4 0 R>>",
                   f"<</Length {len(content)}>>stream\n{content}\nendstream"]
        text, offsets = "%PDF-1.4\n", []
        for number, body in enumerate(objects, 1):
            offsets.append(len(text))
            text += f"{number} 0 obj{body}endobj\n"
        table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
        text += f"xref\n0 5\n0000000000 65535 f \n{table}trailer<</Size 5/Root 1 0 R>>\nstartxref\n{len(text)}\n%%EOF\n"
        target = self.work / "root" / source
        target.parent.mkdir(parents=True)
        target.write_bytes(text.encode())

    def test_vector_template_keeps_its_size_where_it_fits_and_shrinks_where_it_does_not(self):
        self.drawing("Applications/Tabs.app/NewTab.pdf", 20, 16)
        contexts = make_icons.write_action_icons(self.work, self.theme, {"tab-new": "Applications/Tabs.app/NewTab.pdf"}, {})
        self.assertEqual(contexts, EVERY_ACTION_FOLDER)
        # the page is all black, so the painted box is the page plus the emboss line under it
        # shrunk to 14 wide the page is 11.2 high, and a part covered row still counts
        for folder, square, glyph in (("22x22", 22, (20, 17)), ("22x22@2", 44, (40, 34)),
                                      ("16x16", 16, (14, 13)), ("16x16@2", 32, (28, 25))):
            with self.subTest(folder=folder):
                picture = Image.open(self.theme / folder / "actions" / "tab-new.png").convert("RGBA")
                self.assertEqual(picture.size, (square, square))
                left, top, right, bottom = picture.getbbox()
                self.assertEqual((right - left, bottom - top), glyph)
                self.assertLessEqual(abs(left - (square - right)), 1)
                self.assertEqual(picture.getpixel((left + 1, top))[:3], make_theme.TOOLBAR_GLYPH_TOP)
                self.assertEqual(picture.getpixel((left + 1, bottom - 1))[:3], (255, 255, 255))

    def icon_file(self, source, pictures):
        """An icns of PNG elements, each a picture inked on the given share of its width from the right."""
        elements = b""
        for element_type, (size, inked) in pictures.items():
            picture = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            picture.paste((0, 0, 0, 255), (size - round(size * inked), 0, size, size))
            data = io.BytesIO()
            picture.save(data, "PNG")
            elements += element_type + (8 + len(data.getvalue())).to_bytes(4, "big") + data.getvalue()
        target = self.work / "root" / source
        target.parent.mkdir(parents=True)
        target.write_bytes(b"icns" + (8 + len(elements)).to_bytes(4, "big") + elements)

    def test_side_bar_template_keeps_its_16_point_drawing_and_shrinks_it_where_too_big(self):
        # the 32 point drawing has thinner lines, so it is inked on its right half to show if it is taken
        source = f"{make_icons.SYSTEM_ICONS}/SidebarApplicationsFolder.icns"
        self.icon_file(source, {b"icp4": (16, 1), b"ic11": (32, 1), b"ic12": (64, 0.5)})
        contexts = make_icons.write_action_icons(self.work, self.theme, {"system-run": source}, {})
        self.assertEqual(contexts, EVERY_ACTION_FOLDER)
        # a 64 px square shrinks the 32 point drawing to 56, half of it inked
        for folder, square, glyph in (("22x22", 22, 16), ("22x22@2", 44, 32), ("16x16", 16, 14), ("16x16@2", 32, 28),
                                      ("32x32", 32, 28), ("32x32@2", 64, 28)):
            with self.subTest(folder=folder):
                picture = Image.open(self.theme / folder / "actions" / "system-run.png").convert("RGBA")
                self.assertEqual(picture.size, (square, square))
                left, top, right, bottom = picture.getchannel("A").point(lambda a: 255 * (a >= 128)).getbbox()
                self.assertEqual(right - left, glyph)
                self.assertEqual(picture.getpixel((left + 1, top))[:3], make_theme.TOOLBAR_GLYPH_TOP)

    def test_side_bar_template_without_a_double_density_drawing_is_refused(self):
        source = f"{make_icons.SYSTEM_ICONS}/SidebarApplicationsFolder.icns"
        self.icon_file(source, {b"icp4": (16, 1), b"ic12": (64, 1)})
        with self.assertRaisesRegex(SystemExit, "no 16 point drawing at double density"):
            make_icons.write_action_icons(self.work, self.theme, {"system-run": source}, {})

    def test_an_installer_without_the_art_is_refused_unless_missing_art_is_allowed(self):
        # a mojave installer has neither mavericks' shared art nor its tool bar files
        with self.assertRaises(SystemExit):
            make_icons.write_action_icons(self.work, self.theme, {"folder-new": 188}, {"zoom-in": "Gone.app/zoom.tiff"})
        written = make_icons.write_action_icons(self.work, self.theme, {"folder-new": 188},
                                                {"zoom-in": "Gone.app/zoom.tiff"}, allow_missing=True)
        self.assertEqual(written, set())
        self.assertFalse(list(self.theme.glob("*/actions/*.png")))

    def test_open_with_takes_finders_applications_glyph(self):
        # kde's open with menu and its other application item ask for system-run
        self.assertEqual(make_icons.ACTION_TEMPLATES.get("system-run"),
                         f"{make_icons.SYSTEM_ICONS}/SidebarApplicationsFolder.icns")

    def test_filter_is_our_own_funnel_drawn_from_the_backend(self):
        # mavericks has no funnel, and gtk programs ask for filter-symbolic and kde ones for view-filter
        funnel = Path(make_icons.__file__).with_name("toolbar-templates") / "filter.pdf"
        for name in ("filter-symbolic", "view-filter"):
            self.assertEqual(make_icons.ACTION_TEMPLATES.get(name), funnel, name)
        make_icons.write_action_icons(self.work, self.theme, {"filter-symbolic": funnel}, {})
        for folder, square, density in (("16x16", 16, 1), ("22x22", 22, 1), ("16x16@2", 32, 2)):
            with self.subTest(folder=folder):
                picture = Image.open(self.theme / folder / "actions" / "filter-symbolic.png").convert("RGBA")
                left, top, right, bottom = picture.getbbox()
                # 13 points across, 11 down with the emboss line under it
                self.assertEqual((right - left, bottom - top), (13 * density, 12 * density))
                self.assertLessEqual(abs(left - (square - right)), 1)
                rim = sum(picture.getpixel((x, top + density))[3] == 255 for x in range(square))
                stem = sum(picture.getpixel((x, bottom - 2 * density))[3] == 255 for x in range(square))
                self.assertEqual((rim, stem), (13 * density, 3 * density))
                # the page's empty top row takes the gradient's first step, so only the order is fixed
                shade_top = picture.getpixel((square // 2, top))[0]
                shade_stem = picture.getpixel((square // 2, bottom - 2 * density))[0]
                self.assertLess(make_theme.TOOLBAR_GLYPH_TOP[0], shade_top)
                self.assertLess(shade_top, shade_stem)

    def test_dolphin_and_kate_menus_take_no_glyph_from_breeze(self):
        # names a headless dolphin and kate loaded from breeze in their menus and the file menu
        menu_names = ["edit-cut", "edit-copy", "edit-paste", "edit-duplicate", "edit-rename", "edit-delete",
                      "user-trash", "trash-empty", "document-share", "tag", "activities", "archive-insert",
                      "archive-extract", "document-properties", "documentinfo", "document-open",
                      "document-open-folder", "document-new", "document-save", "document-save-as",
                      "document-close", "document-print", "edit-undo", "edit-redo", "edit-select-all",
                      "edit-select-none", "edit-select-invert", "list-add", "list-remove", "view-visible",
                      "view-fullscreen", "view-restore", "window-new", "window-close", "application-exit",
                      "help-contents", "swap-panels", "process-stop", "zoom-original", "notifications",
                      "view-split-top-bottom", "view-sidetree", "go-home", "search"]
        named = {**make_icons.ACTION_TEMPLATES, **make_icons.ACTION_PICTURES, **make_icons.ACTION_MIRRORS}
        self.assertEqual([name for name in menu_names if name not in named], [])

    def test_drawn_templates_are_one_14_point_page_each(self):
        templates = Path(make_icons.__file__).with_name("toolbar-templates")
        drawn = {source for source in make_icons.ACTION_TEMPLATES.values()
                 if isinstance(source, Path) and source.name != "filter.pdf"}
        self.assertEqual({path.name for path in drawn},
                         {"cut.pdf", "duplicate.pdf", "new-document.pdf", "open.pdf", "save.pdf", "new-window.pdf",
                          "quit.pdf", "help.pdf", "swap.pdf", "extract.pdf", "select-all.pdf", "select-invert.pdf"})
        for path in sorted(drawn):
            with self.subTest(template=path.name):
                self.assertEqual(path.parent, templates)
                info = subprocess.run(["pdfinfo", str(path)], capture_output=True, text=True, timeout=30).stdout
                self.assertIn("Pages:           1\n", info)
                self.assertRegex(info, r"Page size:\s+14 x 14 pts")
                make_icons.write_action_icons(self.work, self.theme, {"probe": path}, {})
                for folder, square in (("16x16", 16), ("16x16@2", 32)):
                    picture = Image.open(self.theme / folder / "actions" / "probe.png").convert("RGBA")
                    left, top, right, bottom = picture.getbbox()
                    # the glyph keeps its drawn size, so it fills most of a menu's square
                    self.assertGreaterEqual(min(right - left, bottom - top), square * 9 // 16)
                    self.assertLessEqual(abs(left - (square - right)), 1)

    def test_redo_is_undo_turned_around(self):
        arrow = Image.new("RGBA", (12, 10), (0, 0, 0, 0))
        ImageDraw.Draw(arrow).polygon([(0, 5), (6, 0), (6, 10)], fill=(0, 0, 0, 255))
        arrow.save(self.art / "199-1x.png")
        arrow.resize((24, 20)).save(self.art / "199-2x.png")
        self.assertEqual(make_icons.ACTION_MIRRORS["edit-redo"], "edit-undo")
        make_icons.write_action_icons(self.work, self.theme, {"edit-undo": 199}, {}, {"edit-redo": "edit-undo"})
        for folder in ("16x16", "22x22", "16x16@2", "22x22@2"):
            with self.subTest(folder=folder):
                undo = Image.open(self.theme / folder / "actions" / "edit-undo.png")
                redo = Image.open(self.theme / folder / "actions" / "edit-redo.png")
                self.assertEqual(redo.tobytes(), undo.transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes())
                self.assertNotEqual(redo.tobytes(), undo.tobytes())

    def test_redo_is_left_out_where_undo_has_no_picture(self):
        self.shape(199, (12, 10), 1)
        self.shape(127, (9, 10), 1)
        self.shape(127, (18, 20), 2)
        make_icons.write_action_icons(self.work, self.theme, {"edit-undo": 199, "go-previous": 127}, {},
                                      {"edit-redo": "edit-undo"})
        self.assertTrue((self.theme / "16x16" / "actions" / "edit-redo.png").is_file())
        self.assertFalse((self.theme / "16x16@2" / "actions" / "edit-redo.png").exists())

    def test_missing_vector_template_is_refused(self):
        with self.assertRaises(SystemExit):
            make_icons.write_action_icons(self.work, self.theme, {"tab-new": "Applications/Tabs.app/NewTab.pdf"}, {})

    def test_vector_template_that_cannot_be_drawn_is_refused(self):
        target = self.work / "root" / "Applications/Tabs.app/NewTab.pdf"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"not a drawing")
        with self.assertRaises(SystemExit):
            make_icons.write_action_icons(self.work, self.theme, {"tab-new": "Applications/Tabs.app/NewTab.pdf"}, {})

    def test_missing_shared_art_is_refused(self):
        with self.assertRaises(SystemExit):
            make_icons.write_action_icons(self.work, self.theme, {"go-next": 128}, {})

    def test_index_lists_actions(self):
        text = make_icons.index_text({(22, 1): {"actions"}, (22, 2): {"actions"}})
        self.assertIn("[22x22/actions]\nSize=22\nContext=Actions", text)
        self.assertIn("[22x22@2/actions]\nSize=22\nContext=Actions\nScale=2", text)

    def test_dark_theme_keeps_breeze_dark_for_actions(self):
        light = self.work / "sea-lion"
        icons = light / "share" / "icons" / "SeaLion"
        for folder in ("16x16/places", "22x22/actions"):
            (icons / folder).mkdir(parents=True)
        (light / "share" / "sounds").mkdir()
        (icons / "index.theme").write_text(make_icons.index_text({(16, 1): {"places"}, (22, 1): {"actions"}}))
        make_dark_theme.make_icon_theme(light, self.work / "sea-lion-dark")
        dark = (self.work / "sea-lion-dark/share/icons/SeaLionDark/index.theme").read_text()
        self.assertIn("16x16/places", dark)
        self.assertNotIn("actions", dark)


class DialogPictureTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        work = Path(self.folder.name)
        self.root, self.artwork, self.images = work / "root", work / "artwork", work / "images"
        loginwindow = self.root / make_theme.DIALOG_PICTURES_DIR
        loginwindow.mkdir(parents=True)
        for file_name in make_theme.DIALOG_PICTURES.values():
            Image.new("RGBA", (128, 128), (9, 9, 9, 255)).save(loginwindow / file_name)
        (self.artwork / "sartfile").mkdir(parents=True)
        for suffix, size, colour in (("1x", 128, (200, 150, 40, 255)), ("2x", 256, (40, 150, 200, 255))):
            Image.new("RGBA", (size, size), colour).save(
                self.artwork / "sartfile" / f"{make_theme.SECURITY_LOCK_ART_ENTRY:03d}-{suffix}.png")
        self.images.mkdir()

    def tearDown(self):
        self.folder.cleanup()

    def test_the_password_dialog_gets_the_lock_of_mavericks_own_password_dialog(self):
        icons = make_theme.make_dialog_pictures(self.root, self.artwork, self.images)
        self.assertEqual(icons["dialog-password"], "images/dialog/dialog-password.png")
        small = Image.open(self.images / "dialog" / "dialog-password.png")
        dense = Image.open(self.images / "dialog" / "dialog-password@2x.png")
        self.assertEqual((small.size, dense.size), ((64, 64), (128, 128)))
        self.assertEqual((small.getpixel((32, 32)), dense.getpixel((64, 64))), ((200, 150, 40, 255), (200, 150, 40, 255)))

    def test_missing_lock_art_is_refused(self):
        for found in (self.artwork / "sartfile").iterdir():
            found.unlink()
        with self.assertRaises(SystemExit):
            make_theme.make_dialog_pictures(self.root, self.artwork, self.images)


class EngravingTests(unittest.TestCase):
    def mask(self, size, box):
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rectangle(box, fill=255)
        return mask

    def test_inside_takes_the_fill_and_far_outside_stays(self):
        folder = folder_picture(64)
        engraved = make_icons.engrave(folder, self.mask(64, (20, 20, 43, 43)), 64)
        k, b, across, down = make_icons.ENGRAVINGS[64][0][0]
        x, y = 32, 32
        expected = round(FOLDER_BLUE[0] * k + b + across * x / 63 + down * y / 63)
        self.assertLessEqual(abs(engraved.getpixel((x, y))[0] - expected), 1)
        self.assertLess(engraved.getpixel((x, y))[2], FOLDER_BLUE[2])
        self.assertEqual(engraved.getpixel((5, 20)), FOLDER_BLUE)
        self.assertEqual(engraved.getpixel((5, 2))[3], 0)

    def test_fill_darkens_less_to_the_right_and_lower_down(self):
        size = 512
        engraved = make_icons.engrave(folder_picture(size), self.mask(size, (60, 100, 451, 411)), size)
        fill = make_icons.ENGRAVINGS[size][0]
        for x, y in ((100, 300), (420, 300), (256, 150), (256, 380)):
            with self.subTest(x=x, y=y):
                for band, (k, b, across, down) in enumerate(fill):
                    expected = FOLDER_BLUE[band] * k + b + across * x / (size - 1) + down * y / (size - 1)
                    self.assertLessEqual(abs(engraved.getpixel((x, y))[band] - expected), 1.5)

    def test_lower_edge_gets_a_light_line_and_upper_edge_a_shadow(self):
        size = 512
        folder = folder_picture(size)
        engraved = make_icons.engrave(folder, self.mask(size, (180, 200, 331, 351)), size)
        filled = make_icons.engraved_fill(folder, make_icons.ENGRAVINGS[size][0])
        self.assertGreater(sum(engraved.getpixel((256, 353))[:3]), sum(FOLDER_BLUE[:3]))
        self.assertLess(sum(engraved.getpixel((256, 201))[:3]), sum(filled.getpixel((256, 201))[:3]) - 6)
        self.assertEqual(engraved.getpixel((256, 150)), FOLDER_BLUE)

    def test_emblem_past_the_folder_leaves_it_see_through(self):
        size = 512
        engraved = make_icons.engrave(folder_picture(size), self.mask(size, (170, 0, 341, 256)), size)
        self.assertEqual(engraved.getchannel("A").crop((0, 0, size, size // 8)).getextrema(), (0, 0))

    def test_small_emblems_are_drawn_crisp(self):
        with tempfile.TemporaryDirectory() as folder:
            artwork = Path(folder) / "bar.svg"
            artwork.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">'
                               '<rect x="100" y="100" width="312" height="312"/>'
                               '<rect x="40" y="0" width="6" height="512"/></svg>')
            small, large = make_icons.emblem_mask(artwork, 16), make_icons.emblem_mask(artwork, 64)
        self.assertEqual(small.getpixel((8, 8)), 255)
        self.assertEqual(small.getpixel((1, 8)), 0)
        self.assertTrue(0 < large.getpixel((5, 8)) < 255)

    def test_size_without_fitted_engraving_is_refused(self):
        with self.assertRaises(SystemExit):
            make_icons.engrave(folder_picture(48), self.mask(48, (10, 10, 30, 30)), 48)


class EmblemFolderTests(unittest.TestCase):
    def test_every_new_folder_emblem_has_an_icon(self):
        drawn = {path.stem for path in make_icons.EMBLEM_FOLDERS.glob("*.svg")}
        for name in DOLPHIN_EMBLEM_FOLDERS:
            with self.subTest(name=name):
                self.assertTrue(name in make_icons.ICONS or name in drawn)

    def test_emblems_sit_where_mavericks_puts_its_own(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = Path(folder)
            sizes = [16, 32, 64, 128, 256, 512]
            for folder_size in sizes + ["22x22", "22x22@2"]:
                place = theme / (folder_size if isinstance(folder_size, str) else f"{folder_size}x{folder_size}")
                (place / "places").mkdir(parents=True)
                folder_picture(22 if isinstance(folder_size, str) else folder_size).save(place / "places" / "folder.png")
            written = make_icons.write_emblem_folders(theme)
            self.assertEqual(sorted(path.name for path in theme.glob("22x22*/places/*.png")), ["folder.png"] * 2)
            names = sorted(path.stem for path in make_icons.EMBLEM_FOLDERS.glob("*.svg"))
            self.assertEqual(len(names), 8)
            self.assertEqual(written, len(names) * len(sizes))
            for name in names:
                for size in sizes:
                    with self.subTest(name=name, size=size):
                        picture = Image.open(theme / f"{size}x{size}" / "places" / f"{name}.png")
                        self.assertEqual(picture.size, (size, size))
                        box = changed_box(folder_picture(size), picture)
                        self.assertIsNotNone(box)
                        if size != 512:
                            continue
                        left, top, right, bottom = box
                        self.assertLessEqual(abs((left + right) / 2 - EMBLEM_CENTRE[0]), 8)
                        self.assertLessEqual(abs((top + bottom) / 2 - EMBLEM_CENTRE[1]), 8)
                        self.assertTrue(EMBLEM_HEIGHTS[0] <= bottom - top <= EMBLEM_HEIGHTS[1] + 6)

    def test_side_bar_shows_each_emblem_as_a_glyph(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = Path(folder)
            written = make_icons.write_side_bar_emblems(theme)
            self.assertEqual(written, {(22, 1), (22, 2)})
            for path in make_icons.EMBLEM_FOLDERS.glob("*.svg"):
                for place, square, density in (("22x22", 22, 1), ("22x22@2", 44, 2)):
                    with self.subTest(name=path.stem, place=place):
                        picture = Image.open(theme / place / "places" / f"{path.stem}.png").convert("RGBA")
                        self.assertEqual(picture.size, (square, square))
                        left, top, right, bottom = picture.getbbox()
                        self.assertEqual(max(right - left, bottom - top - density), 16 * density)
                        self.assertLessEqual(abs(left - (square - right)), 1)
                        darkest = min(sum(pixel[:3]) for pixel in picture.getdata() if pixel[3] == 255)
                        self.assertLessEqual(abs(darkest - sum(make_icons.SIDE_BAR_GLYPH_BOTTOM)), 12)

    def test_emblem_artwork_is_plain_vector(self):
        for path in make_icons.EMBLEM_FOLDERS.glob("*.svg"):
            with self.subTest(name=path.name):
                text = path.read_text()
                self.assertIn('viewBox="0 0 512 512"', text)
                self.assertIsNone(re.search(r"<(image|filter|clipPath|mask|text)\b", text))


# what kde's icon loader puts in the sheet for a row, text colour first
KDE_SHEET = (".ColorScheme-Text {{ color:{text}; }}.ColorScheme-Background{{ color:#ededed; }}"
             ".ColorScheme-Highlight{{ color:#5199db; }}.ColorScheme-HighlightedText{{ color:#ffffff; }}")


def drawn(svg_text, text_colour=None):
    """What librsvg draws, with the colour sheet swapped as kde swaps it when a colour is given."""
    if text_colour is not None:
        svg_text, swaps = re.subn(r'(<style [^>]*id="current-color-scheme"[^>]*>)[^<]*(</style>)',
                                  lambda found: found.group(1) + KDE_SHEET.format(text=text_colour) + found.group(2),
                                  svg_text)
        if swaps != 1:
            raise AssertionError(f"the glyph holds {swaps} colour sheets")
    run = subprocess.run(["rsvg-convert"], input=svg_text.encode(), capture_output=True, timeout=30)
    if run.returncode != 0:
        raise AssertionError(f"rsvg-convert rc={run.returncode} err={run.stderr[:200]!r}")
    return Image.open(io.BytesIO(run.stdout)).convert("RGBA")


def largest_difference(first, second):
    return max(band.getextrema()[1] for band in ImageChops.difference(first, second).split())


def glyph(size):
    """A blue-grey shape with a soft edge and a lighter line, as the side bar's own are."""
    picture = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(picture)
    draw.ellipse((size // 8, size // 8, size * 7 // 8, size * 7 // 8), fill=(103, 114, 129, 255))
    draw.line((size // 4, size // 2, size * 3 // 4, size // 2), fill=(150, 160, 172, 255))
    draw.point((size // 8, size // 2), fill=(103, 114, 129, 90))
    return picture


class SideBarGlyphTests(unittest.TestCase):
    def test_a_glyph_is_as_drawn_while_the_text_is_dark(self):
        for size in (22, 44):
            for colour in (None, "#000000"):
                with self.subTest(size=size, colour=colour):
                    picture = drawn(make_icons.side_bar_svg(glyph(size)), colour)
                    self.assertEqual(picture.size, (size, size))
                    self.assertLessEqual(largest_difference(picture, glyph(size)), 2)

    def test_a_glyph_turns_white_on_a_selected_row_and_keeps_its_shape(self):
        picture = drawn(make_icons.side_bar_svg(glyph(22)), "#ffffff")
        solid = [pixel for pixel, was in zip(picture.getdata(), glyph(22).getdata()) if was[3] == 255]
        self.assertGreater(len(solid), 100)
        self.assertGreaterEqual(min(min(pixel[:3]) for pixel in solid), 250)
        self.assertEqual(min(pixel[3] for pixel in solid), 255)
        clear = [pixel[3] for pixel, was in zip(picture.getdata(), glyph(22).getdata()) if was[3] == 0]
        self.assertEqual(max(clear), 0)

    def test_light_text_of_a_dark_look_lightens_the_glyph(self):
        picture = drawn(make_icons.side_bar_svg(glyph(22)), "#d0d0d0")
        solid = [pixel for pixel, was in zip(picture.getdata(), glyph(22).getdata()) if was[3] == 255]
        self.assertGreaterEqual(min(min(pixel[:3]) for pixel in solid), 200)

    def test_the_colour_sheet_holds_only_the_text_colour(self):
        text = make_icons.side_bar_svg(glyph(22))
        self.assertEqual(re.findall(r"<style\b[^>]*>([^<]*)</style>", text), [".ColorScheme-Text{color:#000000;}"])
        self.assertIn('<style type="text/css" id="current-color-scheme">', text)

    def test_a_picture_kept_as_a_drawing_has_no_colour_sheet_and_draws_the_same(self):
        picture = glyph(64)
        text = make_icons.picture_svg(picture)
        self.assertNotIn("<style", text)
        self.assertLessEqual(largest_difference(drawn(text), picture), 2)

    def test_index_lets_kde_recolour_and_the_dark_theme_does_not(self):
        text = make_icons.index_text({(22, 1): {"places"}})
        self.assertIn("\nFollowsColorScheme=true\n", text.split("\n\n")[0] + "\n")
        with tempfile.TemporaryDirectory() as folder:
            light = Path(folder) / "sea-lion"
            icons = light / "share" / "icons" / "SeaLion"
            (icons / "22x22/places").mkdir(parents=True)
            (light / "share" / "sounds").mkdir()
            (icons / "index.theme").write_text(text)
            make_dark_theme.make_icon_theme(light, Path(folder) / "sea-lion-dark")
            dark = (Path(folder) / "sea-lion-dark/share/icons/SeaLionDark/index.theme").read_text()
            self.assertIn("22x22/places", dark)
            self.assertNotIn("FollowsColorScheme", dark)

    def theme(self, folder):
        """A theme holding user-home as the side bar has it and at two other sizes, and two names it lacks there."""
        theme = Path(folder)
        for place, size in (("22x22", 22), ("22x22@2", 44), ("16x16", 16), ("128x128", 128)):
            for context in ("places", "devices", "mimetypes"):
                (theme / place / context).mkdir(parents=True)
            glyph(size).save(theme / place / "places" / "user-home.png")
            glyph(size).save(theme / place / "places" / "folder-symbolic.png")
        glyph(22).save(theme / "22x22" / "devices" / "computer.png")
        glyph(64).save(theme / "128x128" / "devices" / "computer.png")
        glyph(16).save(theme / "16x16" / "mimetypes" / "user-home.png")
        glyph(16).save(theme / "16x16" / "places" / "folder.png")
        (theme / "22x22" / "actions").mkdir()
        glyph(22).save(theme / "22x22" / "actions" / "go-next.png")
        glyph(22).save(theme / "22x22" / "actions" / "user-home.png")
        (theme / "index.theme").write_text("[Icon Theme]\nName=SeaLion\nInherits=breeze\nDirectories=22x22/places\n"
                                           "\n[22x22/places]\nSize=22\n")
        return theme

    def test_every_size_of_a_side_bar_name_becomes_a_drawing_and_only_its_glyph_recolours(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = self.theme(folder)
            self.assertEqual(make_icons.draw_side_bar_names(theme), 8)
            self.assertEqual(sorted(str(path.relative_to(theme)) for path in theme.rglob("*.png")),
                             ["128x128/places/folder-symbolic.png", "16x16/places/folder-symbolic.png",
                              "16x16/places/folder.png", "22x22/actions/go-next.png",
                              "22x22/places/folder-symbolic.png", "22x22@2/places/folder-symbolic.png"])
            for place, size in (("22x22", 22), ("22x22@2", 44), ("16x16", 16), ("128x128", 128)):
                with self.subTest(place=place):
                    text = (theme / place / "places" / "user-home.svg").read_text()
                    self.assertEqual("<style" in text, place.startswith("22x22"))
                    self.assertLessEqual(largest_difference(drawn(text), glyph(size)), 2)
            self.assertNotIn("<style", (theme / "16x16" / "mimetypes" / "user-home.svg").read_text())
            self.assertNotIn("<style", (theme / "22x22" / "actions" / "user-home.svg").read_text())
            self.assertNotIn("<style", (theme / "128x128" / "devices" / "computer.svg").read_text())
            self.assertIn("<style", (theme / "22x22" / "devices" / "computer.svg").read_text())

    def test_an_older_theme_is_marked_once_and_a_second_run_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = self.theme(folder)
            make_icons.draw_side_bar_names(theme)
            index = (theme / "index.theme").read_text()
            self.assertEqual(index.count("FollowsColorScheme=true"), 1)
            self.assertTrue(index.startswith("[Icon Theme]\nName=SeaLion\n"))
            self.assertIn("\n\n[22x22/places]\nSize=22\n", index)
            before = {path: path.read_bytes() for path in theme.rglob("*") if path.is_file()}
            self.assertEqual(make_icons.draw_side_bar_names(theme), 0)
            self.assertEqual({path: path.read_bytes() for path in theme.rglob("*") if path.is_file()}, before)


class ProgramIconTests(unittest.TestCase):
    def test_bandstand_takes_itunes(self):
        self.assertEqual(make_icons.ICONS["bandstand"], ("apps", "Applications/iTunes.app"))

    def test_kdenlive_drawn_at_every_size(self):
        with tempfile.TemporaryDirectory() as folder:
            theme = Path(folder)
            written = make_icons.write_program_art(theme)
            for size, _ in written:
                picture = Image.open(theme / f"{size}x{size}" / "apps" / "kdenlive.png")
                self.assertEqual(picture.size, (size, size), f"size={size}")
            self.assertEqual({size for size, _ in written}, {16, 32, 48, 64, 128, 256, 512})

    def test_index_sets_sixteen_pixel_toolbar_icons(self):
        text = make_icons.index_text({(16, 1): {"actions"}})
        self.assertIn("\nMainToolbarDefault=16\n", text)
        self.assertIn("\nToolbarDefault=16\n", text)


class StatusIconTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.work = Path(self.folder.name)
        self.theme = self.work / "theme"

    def tearDown(self):
        self.folder.cleanup()

    def write_pdf(self, relative, width, height, fill="0 0 0"):
        content = f"{fill} rg 0 0 {width} {height} re f"
        objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
                   f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {width} {height}]/Contents 4 0 R>>",
                   f"<</Length {len(content)}>>stream\n{content}\nendstream"]
        text, offsets = "%PDF-1.4\n", []
        for number, body in enumerate(objects, 1):
            offsets.append(len(text))
            text += f"{number} 0 obj{body}endobj\n"
        table = "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
        text += f"xref\n0 5\n0000000000 65535 f \n{table}trailer<</Size 5/Root 1 0 R>>\nstartxref\n{len(text)}\n%%EOF\n"
        target = self.work / "root" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode())

    def populate_status_pdfs(self):
        self.write_pdf(make_theme.BATTERY_PIECES["outline"], 22, 12, "0.2 0.2 0.2")
        for cap in ("bar_left", "bar_middle", "bar_right"):
            self.write_pdf(make_theme.BATTERY_PIECES[cap], 1, 6, "0 0 0")
        for source in make_icons.STATUS_THEME_PICTURES.values():
            self.write_pdf(source, 22, 12, "0 0 0")

    def test_status_icons_write_levels_aliases_and_wireless(self):
        self.populate_status_pdfs()
        written = make_icons.write_status_icons(self.work, self.theme)
        self.assertEqual(written, {(size, scale) for size in make_icons.STATUS_ICON_SIZES for scale in (1, 2)})
        folder = self.theme / "22x22" / "status"
        for level in range(0, 101, 10):
            img = Image.open(folder / f"battery-level-{level}.png").convert("RGBA")
            self.assertEqual(img.size, (22, 22))
        empty = Image.open(folder / "battery-level-0.png").convert("RGBA")
        full = Image.open(folder / "battery-level-100.png").convert("RGBA")
        self.assertNotEqual(empty.tobytes(), full.tobytes())
        for name in ("battery", "battery-good", "battery-low", "battery-caution", "battery-empty",
                     "battery-full", "battery-good-charging", "battery-full-charged", "battery-missing",
                     "battery-level-50-charging", "battery-level-100-charged", "network-wireless"):
            self.assertTrue((folder / f"{name}.png").exists(), name)

    def test_missing_status_pdfs_refused_unless_allowed(self):
        with self.assertRaises(SystemExit):
            make_icons.write_status_icons(self.work, self.theme)
        self.assertEqual(make_icons.write_status_icons(self.work, self.theme, allow_missing=True), set())

    def test_solaar_action_and_device_aliases_present(self):
        for name in ("changes-prevent", "changes-allow", "security-high", "security-low",
                     "emblem-system", "document-revert"):
            self.assertIn(name, make_icons.ACTION_TEMPLATES)
        for name in ("preferences-desktop-peripherals", "input-trackball", "input-tablet",
                     "input-dialpad", "input-headset", "audio-headset", "audio-headphones"):
            self.assertIn(name, make_icons.ICONS)

    def test_zoom_icons_are_painted_like_the_tool_bars_other_glyphs(self):
        # a picture in its own colours went white on white at the ends of a zoom slider
        for name, glyph in (("zoom-out", "TB_zoomOut.pdf"), ("zoom-in", "TB_zoomIn.pdf")):
            self.assertNotIn(name, make_icons.ACTION_PICTURES)
            self.assertEqual(make_icons.ACTION_TEMPLATES[name], f"{make_icons.PREVIEW}/{glyph}")

    def test_star_icons_use_favorites_star_not_bookmarks_book(self):
        bookmarks_template = make_icons.ACTION_TEMPLATES["bookmarks"]
        star_pdf = "Applications/FaceTime.app/Contents/Resources/vc-contacts-favorites-badge.pdf"
        for name in ("rating", "emblem-favorite", "favorites", "folder-favorites"):
            self.assertEqual(make_icons.ACTION_TEMPLATES[name], star_pdf, name)
            self.assertNotEqual(make_icons.ACTION_TEMPLATES[name], bookmarks_template, name)


if __name__ == "__main__":
    unittest.main()
