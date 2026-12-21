#include <QtTest>

#include <cairo.h>

#include "fill-painter.hpp"
#include "tiled-corners.hpp"
#include "uncovered-box.hpp"

namespace
{
struct pixel_t
{
    int alpha, red, green, blue;
};

bool operator ==(const pixel_t& a, const pixel_t& b)
{
    return (a.alpha == b.alpha) && (a.red == b.red) && (a.green == b.green) && (a.blue == b.blue);
}

themed::fill_t grey()
{
    themed::fill_t fill;
    fill.kind  = themed::fill_t::kind_t::COLOR;
    fill.color = {0.5, 0.5, 0.5, 1.0};
    return fill;
}

themed::fill_t white_to_black()
{
    themed::fill_t fill;
    fill.kind     = themed::fill_t::kind_t::GRADIENT;
    fill.gradient = {{0.0, {1.0, 1.0, 1.0, 1.0}}, {1.0, {0.0, 0.0, 0.0, 1.0}}};
    return fill;
}

// a bar's fill on a clear picture, freed with the test's scope
class picture_t
{
  public:
    picture_t(int width, int height) :
        surface(cairo_image_surface_create(CAIRO_FORMAT_ARGB32, width, height)), cr(cairo_create(surface)),
        width(width), height(height)
    {
        cairo_set_antialias(cr, CAIRO_ANTIALIAS_BEST);
    }

    ~picture_t()
    {
        cairo_destroy(cr);
        cairo_surface_destroy(surface);
    }

    pixel_t at(int x, int y) const
    {
        cairo_surface_flush(surface);
        const unsigned char *row = cairo_image_surface_get_data(surface) + y * cairo_image_surface_get_stride(surface);
        const uint32_t value = *reinterpret_cast<const uint32_t*>(row + 4 * x);
        return {int(value >> 24), int((value >> 16) & 255), int((value >> 8) & 255), int(value & 255)};
    }

    cairo_surface_t *surface;
    cairo_t *cr;
    const int width, height;
};
}

Q_DECLARE_METATYPE(themed::fill_t)
Q_DECLARE_METATYPE(themed::pixel_box_t)

class BarPictureTest : public QObject
{
    Q_OBJECT

    static void fills_and_heights()
    {
        QTest::addColumn<themed::fill_t>("fill");
        QTest::addColumn<double>("fill_height");
        QTest::addColumn<int>("height");
        for (const auto& [name, fill] : {std::pair{"one colour", grey()}, std::pair{"gradient", white_to_black()}})
        {
            QTest::addRow("%s ending between rows, one row under it", name) << fill << 16.5 << 17;
            QTest::addRow("%s ending between rows, two rows under it", name) << fill << 16.5 << 18;
            QTest::addRow("%s ending a quarter into a row", name) << fill << 27.25 << 29;
            QTest::addRow("%s ending on a row", name) << fill << 22.0 << 23;
            QTest::addRow("%s with nothing under it", name) << fill << 44.0 << 44;
        }
    }

  private slots:
    void a_fill_carried_on_leaves_no_row_see_through_data() { fills_and_heights(); }

    void a_fill_carried_on_leaves_no_row_see_through()
    {
        QFETCH(themed::fill_t, fill);
        QFETCH(double, fill_height);
        QFETCH(int, height);
        picture_t picture(40, height);
        themed::paint_fill_carried_on(picture.cr, fill, picture.width, fill_height, height, 1.0);
        for (int y = 0; y < height; y++)
        {
            for (int x : {0, 20, 39})
            {
                QVERIFY2(picture.at(x, y).alpha == 255,
                    qPrintable(QString("alpha %1 at %2,%3").arg(picture.at(x, y).alpha).arg(x).arg(y)));
            }
        }
    }

    void a_fill_carried_on_ends_in_its_last_colour_data() { fills_and_heights(); }

    void a_fill_carried_on_ends_in_its_last_colour()
    {
        QFETCH(themed::fill_t, fill);
        QFETCH(double, fill_height);
        QFETCH(int, height);
        picture_t picture(40, height);
        themed::paint_fill_carried_on(picture.cr, fill, picture.width, fill_height, height, 1.0);
        const int last = (fill.kind == themed::fill_t::kind_t::COLOR) ? 128 : 0;
        for (int y = std::ceil(fill_height); y < height; y++)
        {
            // the gradient's last row is half a row short of its end colour
            QVERIFY2(std::abs(picture.at(20, y).red - last) <= 12,
                qPrintable(QString("red %1 in row %2").arg(picture.at(20, y).red).arg(y)));
        }
    }

    void the_rows_of_a_fill_carried_on_are_the_fills_own_data() { fills_and_heights(); }

    void the_rows_of_a_fill_carried_on_are_the_fills_own()
    {
        QFETCH(themed::fill_t, fill);
        QFETCH(double, fill_height);
        QFETCH(int, height);
        picture_t carried(40, height), plain(40, height);
        themed::paint_fill_carried_on(carried.cr, fill, carried.width, fill_height, height, 1.0);
        themed::paint_fill(plain.cr, fill, 0, 0, plain.width, fill_height, 1.0);
        for (int y = 0; y < std::floor(fill_height); y++)
        {
            QVERIFY2(carried.at(20, y) == plain.at(20, y), qPrintable(QString("row %1").arg(y)));
        }
    }

    void a_neighbour_takes_the_rows_or_columns_it_lies_over_data()
    {
        QTest::addColumn<themed::pixel_box_t>("neighbour");
        QTest::addColumn<themed::pixel_box_t>("left");
        const auto box = [] (int x, int y, int width, int height) { return themed::pixel_box_t{x, y, width, height}; };
        // the bar is 100,225 300x18
        QTest::newRow("the window under it starts on the bar's last row") << box(100, 242, 300, 400) << box(100, 225, 300, 17);
        QTest::newRow("the window under it starts below the bar") << box(100, 243, 300, 400) << box(100, 225, 300, 18);
        QTest::newRow("a window above it on a turned screen ends on its first row") << box(100, 0, 300, 226) << box(100, 226, 300, 17);
        QTest::newRow("a wider window under it") << box(90, 242, 320, 400) << box(100, 225, 300, 17);
        QTest::newRow("a window beside it ends on its first column") << box(0, 225, 101, 18) << box(101, 225, 299, 18);
        QTest::newRow("a window beside it starts on its last column") << box(399, 225, 50, 18) << box(100, 225, 299, 18);
        QTest::newRow("a window elsewhere") << box(500, 500, 10, 10) << box(100, 225, 300, 18);
        QTest::newRow("a window over one corner") << box(380, 240, 50, 50) << box(100, 225, 300, 18);
    }

    void a_neighbour_takes_the_rows_or_columns_it_lies_over()
    {
        QFETCH(themed::pixel_box_t, neighbour);
        QFETCH(themed::pixel_box_t, left);
        const themed::pixel_box_t got = themed::uncovered({100, 225, 300, 18}, neighbour);
        QVERIFY2(got == left, qPrintable(QString("%1,%2 %3x%4").arg(got.x).arg(got.y).arg(got.width).arg(got.height)));
    }

    void square_tiled_corners_follows_tile_gap_and_option()
    {
        // floating always stays rounded
        QCOMPARE(themed::square_tiled_corners(0, 0, false), false);
        QCOMPARE(themed::square_tiled_corners(0, 0, true), false);
        QCOMPARE(themed::square_tiled_corners(0, 12, false), false);

        // flush tiles square by default and round when asked
        QCOMPARE(themed::square_tiled_corners(1 | 2 | 4, 0, false), true);
        QCOMPARE(themed::square_tiled_corners(1 | 4, 0, false), true);
        QCOMPARE(themed::square_tiled_corners(15, 0, false), true);
        QCOMPARE(themed::square_tiled_corners(1 | 2 | 4, 0, true), false);
        QCOMPARE(themed::square_tiled_corners(15, 0, true), false);

        // gapped tiles stay rounded either way
        QCOMPARE(themed::square_tiled_corners(1 | 2 | 4, 12, false), false);
        QCOMPARE(themed::square_tiled_corners(15, 12, false), false);
        QCOMPARE(themed::square_tiled_corners(15, 12, true), false);
    }

    void zero_corner_radius_fills_top_corners_opaque()
    {
        picture_t square(40, 22), rounded(40, 22);
        themed::rounded_rectangle_path(square.cr, 0, 0, square.width, square.height, {0.0, 0.0, 0.0, 0.0});
        cairo_clip(square.cr);
        themed::paint_fill_carried_on(square.cr, grey(), square.width, 22.0, square.height, 1.0);

        themed::rounded_rectangle_path(rounded.cr, 0, 0, rounded.width, rounded.height, {4.0, 4.0, 0.0, 0.0});
        cairo_clip(rounded.cr);
        themed::paint_fill_carried_on(rounded.cr, grey(), rounded.width, 22.0, rounded.height, 1.0);

        QCOMPARE(square.at(0, 0).alpha, 255);
        QCOMPARE(square.at(39, 0).alpha, 255);
        QCOMPARE(rounded.at(0, 0).alpha, 0);
        QCOMPARE(rounded.at(39, 0).alpha, 0);
    }
};

QTEST_GUILESS_MAIN(BarPictureTest)
#include "test-bar-picture.moc"
