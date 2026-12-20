#include <QtTest>

#include <cairo.h>
#include <pango/pangocairo.h>

#include "smooth-label.h"

namespace
{
const smooth_label_color_t BLACK = {0, 0, 0, 1}, NONE = {0, 0, 0, 0};

smooth_label_look_t flat(const smooth_label_color_t& color)
{
    return {color, color, NONE, 0};
}

// a white picture and one layout made for it, with letters where their outlines put them
class sheet_t
{
  public:
    sheet_t(const char *markup, int pixels = 40, const char *family = "DejaVu Sans",
        cairo_format_t format = CAIRO_FORMAT_ARGB32) :
        surface(cairo_image_surface_create(format, 400, 120)), width(400), height(120)
    {
        cairo_t *cr = cairo_create(surface);
        cairo_set_source_rgb(cr, 1, 1, 1);
        cairo_paint(cr);
        PangoContext *context = pango_cairo_create_context(cr);
        cairo_destroy(cr);
        cairo_font_options_t *options = cairo_font_options_create();
        cairo_font_options_set_hint_style(options, CAIRO_HINT_STYLE_NONE);
        cairo_font_options_set_hint_metrics(options, CAIRO_HINT_METRICS_OFF);
        pango_cairo_context_set_font_options(context, options);
        cairo_font_options_destroy(options);
        pango_context_set_round_glyph_positions(context, FALSE);
        layout = pango_layout_new(context);
        g_object_unref(context);
        PangoFontDescription *font = pango_font_description_from_string(family);
        pango_font_description_set_absolute_size(font, pixels * PANGO_SCALE);
        pango_layout_set_font_description(layout, font);
        pango_font_description_free(font);
        pango_layout_set_markup(layout, markup, -1);
    }

    ~sheet_t()
    {
        g_object_unref(layout);
        cairo_surface_destroy(surface);
    }

    // the line drawn with its pen at x and its baseline on row 80, false when there is no line
    bool draw(const smooth_label_look_t& look, int subpixels = SMOOTH_LABEL_RGB, bool grown = true,
        const cairo_rectangle_int_t *clip = nullptr, int x = 20, double scale = 1)
    {
        smooth_label_line_t *line = smooth_label_line_new(layout, scale, subpixels, grown);
        if (!line)
        {
            return false;
        }
        const bool painted = smooth_label_line_paint(line, surface, x, 80, clip, &look);
        smooth_label_line_free(line);
        cairo_surface_flush(surface);
        return painted;
    }

    QRgb at(int x, int y) const
    {
        const unsigned char *row = cairo_image_surface_get_data(surface) + y * cairo_image_surface_get_stride(surface);
        return *reinterpret_cast<const uint32_t*>(row + 4 * x) | 0xff000000u;
    }

    bool inked(int x, int y) const { return at(x, y) != 0xffffffffu; }

    // how much of a pixel black letters cover, undoing the gamma 2 mix with white
    double covered(int x, int y) const
    {
        const double level = qGreen(at(x, y)) / 255.0;
        return 1 - level * level;
    }

    double coverage() const
    {
        double sum = 0;
        for (int y = 0; y < height; y++)
        {
            for (int x = 0; x < width; x++)
            {
                sum += covered(x, y);
            }
        }
        return sum;
    }

    int tinted() const
    {
        int count = 0;
        for (int y = 0; y < height; y++)
        {
            for (int x = 0; x < width; x++)
            {
                const QRgb p = at(x, y);
                count += qMax(qRed(p), qMax(qGreen(p), qBlue(p))) - qMin(qRed(p), qMin(qGreen(p), qBlue(p))) > 24;
            }
        }
        return count;
    }

    // first and last inked rows and columns, null when nothing is drawn
    QRect inked_box() const
    {
        int left = width, right = -1, top = height, bottom = -1;
        for (int y = 0; y < height; y++)
        {
            for (int x = 0; x < width; x++)
            {
                if (inked(x, y))
                {
                    left = qMin(left, x), right = qMax(right, x), top = qMin(top, y), bottom = qMax(bottom, y);
                }
            }
        }
        return (right < 0) ? QRect() : QRect(QPoint(left, top), QPoint(right, bottom));
    }

    cairo_surface_t *surface;
    PangoLayout *layout;
    int width, height;
};

QByteArray family_of_first_run(PangoLayout *layout)
{
    PangoLayoutLine *line = pango_layout_get_line_readonly(layout, 0);
    if (!line || !line->runs)
    {
        return {};
    }
    PangoFontDescription *found = pango_font_describe(static_cast<PangoGlyphItem*>(line->runs->data)->item->analysis.font);
    const QByteArray family = pango_font_description_get_family(found);
    pango_font_description_free(found);
    return family;
}
}

class TestSmoothLabel : public QObject
{
    Q_OBJECT

  private slots:
    void a_line_stands_on_its_baseline_from_its_pen()
    {
        sheet_t sheet("I");
        QVERIFY(sheet.draw(flat(BLACK)));
        const QRect box = sheet.inked_box();
        QVERIFY2(box.isValid(), "nothing was drawn");
        // the stem of a 40 pixel I stands on row 79 and starts a few pixels right of the pen
        QCOMPARE(box.bottom(), 79);
        QVERIFY2((box.left() >= 20) && (box.left() <= 26), qPrintable(QString::number(box.left())));
        QVERIFY2((box.top() >= 48) && (box.top() <= 52), qPrintable(QString::number(box.top())));
    }

    void letters_sit_an_eighth_of_a_pixel_right_of_where_the_layout_has_them()
    {
        sheet_t sheet("I");
        QVERIFY(sheet.draw(flat(BLACK), SMOOTH_LABEL_GREY, false));
        PangoRectangle ink;
        pango_layout_get_extents(sheet.layout, &ink, nullptr);
        const double wanted = 20 + (ink.x + ink.width / 2.0) / PANGO_SCALE + 0.125;
        double sum = 0, moment = 0;
        for (int x = 0; x < sheet.width; x++)
        {
            sum += sheet.covered(x, 65);
            moment += sheet.covered(x, 65) * (x + 0.5);
        }
        QVERIFY2(sum > 2, qPrintable(QString::number(sum)));
        QVERIFY2(qAbs(moment / sum - wanted) < 0.03, qPrintable(QStringLiteral("%1 against %2").arg(moment / sum).arg(wanted)));
    }

    void the_letters_run_from_the_top_colour_to_the_bottom_one()
    {
        sheet_t sheet("I");
        QVERIFY(sheet.draw({{1, 0, 0, 1}, {0, 0, 1, 1}, NONE, 0}));
        const QRect box = sheet.inked_box();
        const int middle = box.center().x();
        const QRgb top = sheet.at(middle, box.top() + 1), bottom = sheet.at(middle, box.bottom() - 1);
        QVERIFY2((qRed(top) > 230) && (qBlue(top) < 30), qPrintable(QString::number(top, 16)));
        QVERIFY2((qBlue(bottom) > 230) && (qRed(bottom) < 30), qPrintable(QString::number(bottom, 16)));
    }

    void a_copy_in_the_shadows_colour_lies_as_many_rows_lower_data()
    {
        QTest::addColumn<int>("drop");
        QTest::newRow("one row") << 1;
        QTest::newRow("three rows") << 3;
    }

    void a_copy_in_the_shadows_colour_lies_as_many_rows_lower()
    {
        QFETCH(int, drop);
        sheet_t sheet("I");
        QVERIFY(sheet.draw({BLACK, BLACK, {1, 0, 0, 1}, drop}));
        const QRect box = sheet.inked_box();
        const int middle = box.center().x();
        QCOMPARE(box.bottom(), 79 + drop);
        for (int row = 80; row < 80 + drop; row++)
        {
            const QRgb under = sheet.at(middle, row);
            QVERIFY2((qRed(under) > 230) && (qGreen(under) < 30), qPrintable(QString::number(under, 16)));
        }
        QCOMPARE(qRed(sheet.at(middle, 79)), 0);
    }

    void black_letters_take_a_tint_at_their_edges_and_grey_ones_none_data()
    {
        QTest::addColumn<int>("subpixels");
        QTest::addColumn<bool>("tinted");
        QTest::newRow("red to blue") << int(SMOOTH_LABEL_RGB) << true;
        QTest::newRow("blue to red") << int(SMOOTH_LABEL_BGR) << true;
        QTest::newRow("none") << int(SMOOTH_LABEL_GREY) << false;
    }

    void black_letters_take_a_tint_at_their_edges_and_grey_ones_none()
    {
        QFETCH(int, subpixels);
        QFETCH(bool, tinted);
        sheet_t sheet("HI");
        QVERIFY(sheet.draw(flat(BLACK), subpixels));
        QVERIFY(sheet.coverage() > 100);
        QCOMPARE(sheet.tinted() > 20, tinted);
    }

    void blue_on_the_left_mirrors_the_fringes()
    {
        sheet_t rgb("I"), bgr("I");
        QVERIFY(rgb.draw(flat(BLACK), SMOOTH_LABEL_RGB));
        QVERIFY(bgr.draw(flat(BLACK), SMOOTH_LABEL_BGR));
        const QRect box = rgb.inked_box();
        const QRgb a = rgb.at(box.left(), 70), b = bgr.at(box.left(), 70);
        QVERIFY2(qRed(a) != qBlue(a), "the left edge of the stem has no fringe");
        QCOMPARE(qRed(a), qBlue(b));
        QCOMPARE(qBlue(a), qRed(b));
    }

    void grown_letters_are_wider_than_thin_ones_by_the_same_step_on_each_side()
    {
        sheet_t grown("I"), thin("I");
        QVERIFY(grown.draw(flat(BLACK), SMOOTH_LABEL_GREY, true));
        QVERIFY(thin.draw(flat(BLACK), SMOOTH_LABEL_GREY, false));
        // a 40 pixel stem grows by 0.3 of a pixel a side, the most a stem may grow
        double wide = 0, narrow = 0, wide_moment = 0, narrow_moment = 0;
        for (int x = 0; x < grown.width; x++)
        {
            wide += grown.covered(x, 65);
            narrow += thin.covered(x, 65);
            wide_moment += grown.covered(x, 65) * x;
            narrow_moment += thin.covered(x, 65) * x;
        }
        QVERIFY2(narrow > 2, qPrintable(QString::number(narrow)));
        QVERIFY2(qAbs(wide - narrow - 0.6) < 0.06, qPrintable(QStringLiteral("%1 %2").arg(wide).arg(narrow)));
        QVERIFY2(qAbs(wide_moment / wide - narrow_moment / narrow) < 0.03, "the stem moved as it grew");
    }

    void a_line_stays_inside_its_clip()
    {
        sheet_t whole("HHHH"), cut("HHHH");
        QVERIFY(whole.draw(flat(BLACK)));
        const cairo_rectangle_int_t clip = {60, 55, 50, 15};
        QVERIFY(cut.draw(flat(BLACK), SMOOTH_LABEL_RGB, true, &clip));
        int outside = 0, differing = 0, inside = 0;
        for (int y = 0; y < cut.height; y++)
        {
            for (int x = 0; x < cut.width; x++)
            {
                const bool in = (x >= 60) && (x < 110) && (y >= 55) && (y < 70);
                outside += !in && cut.inked(x, y);
                differing += in && (cut.at(x, y) != whole.at(x, y));
                inside += in && cut.inked(x, y);
            }
        }
        QCOMPARE(outside, 0);
        QCOMPARE(differing, 0);
        QVERIFY(inside > 100);
    }

    void a_line_running_off_the_pictures_edge_keeps_the_rest_in_place()
    {
        sheet_t whole("HHHH"), moved("HHHH");
        QVERIFY(whole.draw(flat(BLACK), SMOOTH_LABEL_RGB, true, nullptr, 20));
        QVERIFY(moved.draw(flat(BLACK), SMOOTH_LABEL_RGB, true, nullptr, -30));
        int differing = 0, inked = 0;
        for (int y = 0; y < moved.height; y++)
        {
            for (int x = 0; x < moved.width - 50; x++)
            {
                differing += moved.at(x, y) != whole.at(x + 50, y);
                inked += moved.inked(x, y);
            }
        }
        QCOMPARE(differing, 0);
        QVERIFY(inked > 100);
    }

    void an_underlined_letter_gets_a_line_under_it_and_no_other()
    {
        sheet_t plain("HIH"), marked("H<u>I</u>H");
        QVERIFY(plain.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        QVERIFY(marked.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        const QRect letters = plain.inked_box(), with_line = marked.inked_box();
        QCOMPARE(letters.bottom(), 79);
        QVERIFY2(with_line.bottom() > 80, qPrintable(QString::number(with_line.bottom())));
        // the line is as wide as the I's own advance, between the two H
        int first = marked.width, last = -1;
        for (int x = 0; x < marked.width; x++)
        {
            if (marked.inked(x, with_line.bottom()))
            {
                first = qMin(first, x), last = qMax(last, x);
            }
        }
        const int third = letters.width() / 3;
        QVERIFY2(first > letters.left() + third, qPrintable(QString::number(first)));
        QVERIFY2(last < letters.right() - third, qPrintable(QString::number(last)));
        QVERIFY2(last - first >= 8, qPrintable(QString::number(last - first)));
    }

    void a_heavier_cut_of_a_variable_face_is_drawn_heavier()
    {
        sheet_t regular("HHHH", 40, "Adwaita Sans"), bold("<b>HHHH</b>", 40, "Adwaita Sans");
        QVERIFY2(family_of_first_run(regular.layout) == "Adwaita Sans",
            "the Adwaita Sans face is missing, this case needs a variable face");
        QVERIFY(regular.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        QVERIFY(bold.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        QVERIFY2(bold.coverage() > 1.2 * regular.coverage(),
            qPrintable(QStringLiteral("%1 %2").arg(bold.coverage()).arg(regular.coverage())));
    }

    void a_layout_that_cannot_be_drawn_as_one_plain_line_makes_none_data()
    {
        QTest::addColumn<QByteArray>("markup");
        QTest::newRow("a picture glyph") << QByteArray("a\xf0\x9f\x98\x80" "b");
        QTest::newRow("a letter no face has") << QByteArray("a\xd7\xbf" "b");
        QTest::newRow("two lines") << QByteArray("one\ntwo");
        QTest::newRow("a colour of its own") << QByteArray("a<span foreground=\"red\">b</span>");
        QTest::newRow("struck through") << QByteArray("a<s>b</s>");
        QTest::newRow("underlined twice") << QByteArray("a<span underline=\"double\">b</span>");
        QTest::newRow("raised") << QByteArray("a<span rise=\"5000\">b</span>");
    }

    void a_layout_that_cannot_be_drawn_as_one_plain_line_makes_none()
    {
        QFETCH(QByteArray, markup);
        sheet_t sheet(markup.constData());
        const double before = sheet.coverage();
        QVERIFY(!smooth_label_line_new(sheet.layout, 1, SMOOTH_LABEL_RGB, true));
        QCOMPARE(sheet.coverage(), before);
    }

    void a_line_at_twice_the_scale_is_the_line_of_letters_twice_the_size()
    {
        sheet_t doubled("HiH", 20), large("HiH", 40);
        QVERIFY(doubled.draw({BLACK, BLACK, {1, 0, 0, 1}, 2}, SMOOTH_LABEL_RGB, true, nullptr, 20, 2));
        QVERIFY(large.draw({BLACK, BLACK, {1, 0, 0, 1}, 2}));
        int differing = 0;
        for (int y = 0; y < large.height; y++)
        {
            for (int x = 0; x < large.width; x++)
            {
                differing += qAbs(qGreen(doubled.at(x, y)) - qGreen(large.at(x, y))) > 16;
            }
        }
        QVERIFY(large.coverage() > 100);
        QCOMPARE(differing, 0);
    }

    void a_doubled_underline_is_twice_as_thick()
    {
        sheet_t doubled("<u>HH</u>", 20), plain("<u>HH</u>", 20);
        QVERIFY(doubled.draw(flat(BLACK), SMOOTH_LABEL_GREY, true, nullptr, 20, 2));
        QVERIFY(plain.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        // rows of the line under the first letter's stem, which has no ink of its own below row 79
        auto rows = [] (const sheet_t& sheet)
        {
            int count = 0;
            for (int y = 80; y < sheet.height; y++)
            {
                count += sheet.inked(22, y);
            }
            return count;
        };
        QVERIFY2(rows(plain) > 0, "no line was drawn under the letters");
        QCOMPARE(rows(doubled), 2 * rows(plain));
    }

    void a_mark_sits_where_the_face_puts_it_above_its_letter()
    {
        sheet_t bare("X"), marked("X\xcc\x81");
        QVERIFY(bare.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        QVERIFY(marked.draw(flat(BLACK), SMOOTH_LABEL_GREY));
        const int raised = bare.inked_box().top() - marked.inked_box().top();
        QVERIFY2(raised >= 4, qPrintable(QString::number(raised)));
    }

    void a_low_line_clears_the_tails_of_its_letters()
    {
        sheet_t bare("gjpqy"), low("<span underline=\"low\">gjpqy</span>");
        QVERIFY(bare.draw(flat(BLACK), SMOOTH_LABEL_GREY, false));
        QVERIFY(low.draw(flat(BLACK), SMOOTH_LABEL_GREY, false));
        const int tails = bare.inked_box().bottom();
        // the line of 40 pixel letters is 2 pixels thick: 2 clear rows, then the line alone
        int crossed = 0;
        for (int x = 0; x < low.width; x++)
        {
            crossed += low.inked(x, tails + 1) + low.inked(x, tails + 2);
        }
        QCOMPARE(crossed, 0);
        QCOMPARE(low.inked_box().bottom(), tails + 4);
    }

    void an_underline_keeps_its_ink_where_a_tail_crosses_it()
    {
        sheet_t sheet("<u>gjpqy</u>");
        QVERIFY(sheet.draw(flat(BLACK), SMOOTH_LABEL_GREY, false));
        PangoRectangle logical;
        pango_layout_get_pixel_extents(sheet.layout, nullptr, &logical);
        // the first row of the line, found under the gap after the first letter's tail
        int row = 80;
        while ((row < sheet.height) && (sheet.covered(20 + logical.width - 1, row) < 0.99))
        {
            row++;
        }
        QVERIFY2(row < 90, "no line was drawn under the letters");
        for (int x = 20; x < 20 + logical.width; x++)
        {
            QVERIFY2(sheet.covered(x, row) > 0.99, qPrintable(QStringLiteral("a hole at column %1").arg(x)));
        }
    }

    void an_empty_line_draws_nothing()
    {
        sheet_t sheet("");
        sheet.draw(flat(BLACK));
        QVERIFY(!sheet.inked_box().isValid());
    }

    void a_picture_without_alpha_takes_the_letters_as_a_solid_one_does()
    {
        sheet_t solid("Hi"), plain("Hi", 40, "DejaVu Sans", CAIRO_FORMAT_RGB24);
        // the byte such a picture leaves unused may hold anything
        unsigned char *data = cairo_image_surface_get_data(plain.surface);
        for (int at = 3; at < cairo_image_surface_get_stride(plain.surface) * plain.height; at += 4)
        {
            data[at] = 0;
        }
        cairo_surface_mark_dirty(plain.surface);
        QVERIFY(solid.draw({BLACK, BLACK, {1, 0, 0, 0.5}, 1}));
        QVERIFY(plain.draw({BLACK, BLACK, {1, 0, 0, 0.5}, 1}));
        int differing = 0;
        for (int y = 0; y < solid.height; y++)
        {
            for (int x = 0; x < solid.width; x++)
            {
                differing += solid.at(x, y) != plain.at(x, y);
            }
        }
        QVERIFY(solid.coverage() > 100);
        QCOMPARE(differing, 0);
    }

    void a_picture_whose_pixels_are_not_colours_is_left_alone()
    {
        sheet_t sheet("Hi");
        cairo_surface_t *grey = cairo_image_surface_create(CAIRO_FORMAT_A8, 400, 120);
        smooth_label_line_t *line = smooth_label_line_new(sheet.layout, 1, SMOOTH_LABEL_RGB, true);
        QVERIFY(line);
        const smooth_label_look_t look = flat(BLACK);
        QVERIFY(!smooth_label_line_paint(line, grey, 20, 80, nullptr, &look));
        smooth_label_line_free(line);
        cairo_surface_flush(grey);
        const unsigned char *data = cairo_image_surface_get_data(grey);
        int touched = 0;
        for (int at = 0; at < cairo_image_surface_get_stride(grey) * 120; at++)
        {
            touched += data[at] != 0;
        }
        cairo_surface_destroy(grey);
        QCOMPARE(touched, 0);
    }

    void a_picture_that_only_records_is_left_alone()
    {
        sheet_t sheet("Hi");
        cairo_surface_t *record = cairo_recording_surface_create(CAIRO_CONTENT_COLOR_ALPHA, nullptr);
        smooth_label_line_t *line = smooth_label_line_new(sheet.layout, 1, SMOOTH_LABEL_RGB, true);
        QVERIFY(line);
        const smooth_label_look_t look = flat(BLACK);
        QVERIFY(!smooth_label_line_paint(line, record, 20, 80, nullptr, &look));
        smooth_label_line_free(line);
        cairo_surface_destroy(record);
    }
};

QTEST_APPLESS_MAIN(TestSmoothLabel)
#include "test-smooth-label.moc"
