// where a badge sits on its icon, how wide it gets, and its ring, reds, shine and shadow

#include <QFontDatabase>
#include <QJsonObject>
#include <QtTest>

#include <cmath>

#include "dock-badge.hpp"

class TestDockBadge : public QObject
{
    Q_OBJECT

  private:
    static QImage badge(const QString& label, int side = 128, const QJsonObject& looks = {})
    {
        return draw_dock_badge(label, looks, side).convertToFormat(QImage::Format_ARGB32);
    }

    // the box of all that is close to solid, the shadow is not
    static QRect pill(const QImage& picture)
    {
        QRect box;
        for (int y = 0; y < picture.height(); y++)
        {
            for (int x = 0; x < picture.width(); x++)
            {
                if (qAlpha(picture.pixel(x, y)) > 230)
                {
                    box |= QRect(x, y, 1, 1);
                }
            }
        }
        return box;
    }

    // the box of the letters, which are the only white well inside the ring
    static QRect ink(const QImage& picture)
    {
        QRect box;
        const QRect whole = pill(picture);
        const double radius = whole.height() / 2.0, middle = whole.top() + radius;
        for (int y = whole.top(); y <= whole.bottom(); y++)
        {
            for (int x = whole.left(); x <= whole.right(); x++)
            {
                const double aside =
                    qMax(0.0, qMax(whole.left() + radius - x - 0.5, x + 0.5 - whole.right() - 1 + radius));
                const QRgb seen = picture.pixel(x, y);
                if (std::hypot(aside, y + 0.5 - middle) < radius - 6 && qGreen(seen) > 200 && qBlue(seen) > 200)
                {
                    box |= QRect(x, y, 1, 1);
                }
            }
        }
        return box;
    }

    static QByteArray told(const QRect& box)
    {
        return QStringLiteral("x %1..%2 y %3..%4")
            .arg(box.left())
            .arg(box.right() + 1)
            .arg(box.top())
            .arg(box.bottom() + 1)
            .toUtf8();
    }

    static bool near(QRgb seen, int red, int green, int blue, int slack)
    {
        return qAbs(qRed(seen) - red) <= slack && qAbs(qGreen(seen) - green) <= slack &&
               qAbs(qBlue(seen) - blue) <= slack;
    }

    static bool neue() { return QFontDatabase::hasFamily(QStringLiteral("Helvetica Neue")); }

  private slots:
    void it_hangs_from_the_top_right_of_the_icon_data()
    {
        QTest::addColumn<QString>("label");
        QTest::addColumn<int>("left");
        QTest::newRow("one digit") << "1" << 82;
        QTest::newRow("another digit") << "8" << 82;
        QTest::newRow("a dot") << QString(QChar(0x2022)) << 82;
        QTest::newRow("two digits") << "12" << 74;
        QTest::newRow("three digits") << "128" << 60;
        QTest::newRow("four digits") << "1234" << 46;
        QTest::newRow("five digits") << "12345" << 32;
    }
    void it_hangs_from_the_top_right_of_the_icon()
    {
        QFETCH(QString, label);
        QFETCH(int, left);
        if (!neue() && label.size() > 1)
        {
            QSKIP("widths are Helvetica Neue's");
        }
        const QRect box = pill(badge(label));
        QVERIFY2(qAbs(box.left() - left) <= 1, told(box));
        QCOMPARE(box.right() + 1, 122);
        QCOMPARE(box.top(), 2);
        QCOMPARE(box.bottom() + 1, 41);
    }

    void the_digits_stand_in_its_middle_data()
    {
        QTest::addColumn<QString>("label");
        for (const char* label : {"1", "8", "12", "128", "1234", "12345"})
        {
            QTest::newRow(label) << label;
        }
    }
    void the_digits_stand_in_its_middle()
    {
        QFETCH(QString, label);
        const QImage picture = badge(label);
        const QRect box = pill(picture), letters = ink(picture);
        const int left = letters.left() - box.left(), right = box.right() - letters.right();
        const int above = letters.top() - box.top(), below = box.bottom() - letters.bottom();
        // a figure one is drawn left of the middle of its own width
        QVERIFY2(qAbs(left - right) <= (label.contains('1') ? 4 : 2), told(letters));
        QVERIFY2(qAbs(above - below) <= 2, told(letters));
        QVERIFY2(letters.height() >= 17 && letters.height() <= 19, told(letters));
    }

    void the_ring_the_reds_and_the_shine()
    {
        const QImage picture = badge(QStringLiteral("12345"));
        // clear of the digits
        const int x = 32 + 10;
        const auto at = [&picture](int column, int row) { return picture.pixel(column, row); };
        QVERIFY(near(at(77, 2), 255, 255, 255, 2) && near(at(77, 3), 255, 255, 255, 2));
        QVERIFY2(near(at(77, 4), 0xef, 0xbf, 0xbf, 4), QColor(at(77, 4)).name().toUtf8());
        QVERIFY2(near(at(77, 38), 0xef, 0xbf, 0xbf, 4), QColor(at(77, 38)).name().toUtf8());
        QVERIFY(near(at(77, 39), 255, 255, 255, 2) && near(at(77, 40), 255, 255, 255, 2));
        // palest at the top, fading down to a round edge just above the middle
        const QRgb top = at(77, 6), lower = at(77, 11), under = at(x, 23), foot = at(x + 10, 36);
        QVERIFY2(qGreen(top) > 125 && qGreen(top) < 146, QColor(top).name().toUtf8());
        QVERIFY2(qGreen(lower) < qGreen(top) - 15 && qGreen(lower) > 95, QColor(lower).name().toUtf8());
        QVERIFY2(near(under, 0xf0, 0x19, 0x19, 8), QColor(under).name().toUtf8());
        QVERIFY2(near(foot, 0xc6, 0x04, 0x04, 6), QColor(foot).name().toUtf8());
        const QImage beside = badge(QStringLiteral("1"));
        QVERIFY(qGreen(beside.pixel(108, 18)) > 45);
        QVERIFY(qGreen(beside.pixel(108, 21)) < 30);
    }

    void the_shadow_falls_below()
    {
        const QImage picture = badge(QStringLiteral("8"));
        const auto dark = [&picture](int y) { return qAlpha(picture.pixel(102, y)); };
        QVERIFY2(dark(41) > 95 && dark(41) < 135, QByteArray::number(dark(41)));
        QVERIFY2(dark(43) > 60 && dark(43) < 100, QByteArray::number(dark(43)));
        QVERIFY2(dark(46) < 20, QByteArray::number(dark(46)));
        QCOMPARE(qAlpha(picture.pixel(102, 50)), 0);
        QVERIFY2(dark(1) < 25, QByteArray::number(dark(1)));
        QCOMPARE(qRgb(0, 0, 0) & 0xffffff, picture.pixel(102, 42) & 0xffffff);
    }

    void a_long_label_is_cut_in_its_middle_and_stays_on_the_icon()
    {
        const QImage picture = badge(QStringLiteral("1234567890123"));
        const QRect box = pill(picture);
        QVERIFY2(box.left() >= 0 && box.left() <= 24, told(box));
        QCOMPARE(box.right() + 1, 122);
        // its left end is as round as its right one
        for (int y = 2; y < 41; y++)
        {
            const int left = qAlpha(picture.pixel(box.left() + 2, y)),
                      right = qAlpha(picture.pixel(box.right() - 2, y));
            QVERIFY2(
                qAbs(left - right) <= 12, qPrintable(QStringLiteral("row %1: %2 and %3").arg(y).arg(left).arg(right)));
        }
        const QRect letters = ink(picture);
        QVERIFY2(letters.left() - box.left() >= 6 && box.right() - letters.right() >= 6, told(letters));
        // the first and the last digit are still there, one from the middle is not
        QVERIFY(picture != badge(QStringLiteral("9234567890123")));
        QVERIFY(picture != badge(QStringLiteral("1234567890129")));
        QCOMPARE(picture, badge(QStringLiteral("1234569890123")));
    }

    void the_digits_keep_their_weight_on_red()
    {
        const auto cover = [](const char* label) {
            const QImage picture = badge(QString::fromLatin1(label));
            int pixels = 0;
            for (int y = 12; y < 31; y++)
            {
                for (int x = 92; x < 113; x++)
                {
                    const QRgb seen = picture.pixel(x, y);
                    pixels += qMin(qRed(seen), qMin(qGreen(seen), qBlue(seen))) > 150 ? 1 : 0;
                }
            }
            return pixels;
        };
        if (!neue())
        {
            QSKIP("the weight is Helvetica Neue's");
        }
        QVERIFY2(qAbs(cover("8") - 137) <= 10, QByteArray::number(cover("8")));
        QVERIFY2(qAbs(cover("1") - 63) <= 10, QByteArray::number(cover("1")));
    }

    void the_shadow_grows_with_the_icon()
    {
        const QImage picture = badge(QStringLiteral("8"), 512);
        const auto dark = [&picture](int y) { return qAlpha(picture.pixel(408, y)); };
        QVERIFY2(dark(174) > 60 && dark(174) < 100, QByteArray::number(dark(174)));
        QVERIFY2(dark(180) > 15, QByteArray::number(dark(180)));
        QVERIFY2(dark(192) < 6, QByteArray::number(dark(192)));
    }

    void it_is_the_same_at_every_size_data()
    {
        QTest::addColumn<int>("side");
        for (const int side : {48, 96, 171, 256, 512})
        {
            QTest::newRow(QByteArray::number(side)) << side;
        }
    }
    void it_is_the_same_at_every_size()
    {
        QFETCH(int, side);
        const QImage picture = badge(QStringLiteral("3"), side);
        QCOMPARE(picture.size(), QSize(side, side));
        const double unit = side / 128.0;
        const QRect box = pill(picture);
        QVERIFY2(qAbs(box.left() - 82 * unit) <= 1.6 && qAbs(box.right() + 1 - 122 * unit) <= 1.6, told(box));
        QVERIFY2(qAbs(box.top() - 2 * unit) <= 1.6 && qAbs(box.bottom() + 1 - 41 * unit) <= 1.6, told(box));
        const QRgb foot = picture.pixel(int(102 * unit), int(35 * unit));
        QVERIFY2(qRed(foot) > 180 && qGreen(foot) < 40, QColor(foot).name().toUtf8());
    }

    void nothing_to_say_draws_nothing()
    {
        QVERIFY(badge(QString()).isNull() || pill(badge(QString())).isNull());
        QVERIFY(draw_dock_badge(QStringLiteral("1"), {}, 0).isNull());
    }

    void a_theme_changes_its_parts()
    {
        const QJsonObject looks{{"fill", QJsonObject{{"color", "#0000ffff"}}}, {"height", 20}, {"min_width", 20},
            {"padding", 4}, {"right", 0}, {"top", 0}, {"font_size", 14},
            {"ring", QJsonObject{{"color", "#00ff00"}, {"width", 2}}}, {"shine", QJsonObject{}},
            {"outline", "#00000000"}, {"shadows", QJsonArray{}}, {"text_color", "#ffff00"}};
        const QImage picture = badge(QStringLiteral("8"), 128, looks);
        const QRect box = pill(picture);
        QCOMPARE(box, QRect(108, 0, 20, 20));
        QVERIFY(near(picture.pixel(118, 0), 0, 255, 0, 40));
        QVERIFY(near(picture.pixel(112, 10), 0, 0, 255, 2));
        QCOMPARE(qAlpha(picture.pixel(118, 21)), 0);
        int yellow = 0;
        for (int y = 3; y < 17; y++)
        {
            for (int x = 111; x < 125; x++)
            {
                yellow += near(picture.pixel(x, y), 255, 255, 0, 60) ? 1 : 0;
            }
        }
        QVERIFY2(yellow > 8, QByteArray::number(yellow));
    }

    void an_address_carries_the_label_and_the_looks()
    {
        DockBadgeProvider provider;
        QSize size;
        const QString asked = QStringLiteral(R"({"label":"8","looks":{"right":0,"top":0}})");
        const QImage plain = provider.requestImage(asked, &size, QSize(128, 128));
        QCOMPARE(size, QSize(128, 128));
        QCOMPARE(pill(plain.convertToFormat(QImage::Format_ARGB32)).right(), 127);
        // as it arrives when the address was escaped
        const QImage escaped =
            provider.requestImage(QString::fromUtf8(QUrl::toPercentEncoding(asked)), &size, QSize(128, 128));
        QCOMPARE(escaped, plain);
        provider.requestImage(asked, &size, QSize(171, 171));
        QCOMPARE(size, QSize(171, 171));
        provider.requestImage(asked, &size, QSize());
        QCOMPARE(size, QSize(128, 128));
        QVERIFY(provider.requestImage(QStringLiteral("nonsense"), &size, QSize(128, 128)).isNull());
    }
};

QTEST_MAIN(TestDockBadge)
#include "test-dock-badge.moc"
