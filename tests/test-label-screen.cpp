// first, as the test library's signals keyword would rename a field in the toolkit's headers
#include "label-screen.h"

#include <QtTest>

class TestLabelScreen : public QObject
{
    Q_OBJECT

  private slots:
    void letters_take_colour_only_where_subpixels_lie_side_by_side_data()
    {
        QTest::addColumn<int>("layout");
        QTest::addColumn<int>("letters");
        QTest::newRow("a screen that cannot say") << int(GDK_SUBPIXEL_LAYOUT_UNKNOWN) << int(SMOOTH_LABEL_RGB);
        QTest::newRow("no subpixels") << int(GDK_SUBPIXEL_LAYOUT_NONE) << int(SMOOTH_LABEL_GREY);
        QTest::newRow("red to blue") << int(GDK_SUBPIXEL_LAYOUT_HORIZONTAL_RGB) << int(SMOOTH_LABEL_RGB);
        QTest::newRow("blue to red") << int(GDK_SUBPIXEL_LAYOUT_HORIZONTAL_BGR) << int(SMOOTH_LABEL_BGR);
        QTest::newRow("red over blue") << int(GDK_SUBPIXEL_LAYOUT_VERTICAL_RGB) << int(SMOOTH_LABEL_GREY);
        QTest::newRow("blue over red") << int(GDK_SUBPIXEL_LAYOUT_VERTICAL_BGR) << int(SMOOTH_LABEL_GREY);
    }

    void letters_take_colour_only_where_subpixels_lie_side_by_side()
    {
        QFETCH(int, layout);
        QFETCH(int, letters);
        QCOMPARE(label_subpixels(GdkSubpixelLayout(layout)), letters);
    }
};

QTEST_APPLESS_MAIN(TestLabelScreen)
#include "test-label-screen.moc"
