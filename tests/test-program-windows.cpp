#include <QQmlComponent>
#include <QQmlEngine>
#include <QRandomGenerator>
#include <QtTest>

#include <memory>

// where one program's windows go when all of them are shown
class TestProgramWindows : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    static QVariantMap rect(const QRectF& at, int id = 0)
    {
        return {{"id", id}, {"x", at.x()}, {"y", at.y()}, {"width", at.width()}, {"height", at.height()}};
    }

    static QRectF rect(const QVariant& value)
    {
        const QVariantMap at = value.toMap();
        return {at.value("x").toDouble(), at.value("y").toDouble(), at.value("width").toDouble(), at.value("height").toDouble()};
    }

    QVariantMap place(const QList<QRectF>& windows, const QRectF& area, double label = 20)
    {
        QVariantList given;
        for (const QRectF& window : windows)
        {
            given.append(rect(window, int(given.size()) + 1));
        }
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "place", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, given), Q_ARG(QVariant, rect(area)),
            Q_ARG(QVariant, label));
        return result.toMap();
    }

    QList<QRectF> places(const QList<QRectF>& windows, const QRectF& area, double label = 20)
    {
        const QVariantMap found = place(windows, area, label);
        QList<QRectF> all;
        for (int id = 1; id <= windows.size(); id++)
        {
            all.append(rect(found.value(QString::number(id))));
        }
        return all;
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/ProgramWindowsLayout.js\" as Layout\n"
                          "QtObject {\n"
                          "  function place(windows, area, label) { return Layout.place(windows, area, label) }\n"
                          "  function next(from, direction) {\n"
                          "    const at = (key, x, bottom, high) => ({ key: key, x: x, y: bottom - high, width: 100, height: high })\n"
                          "    return Layout.next([at('b', 200, 100, 60), at('a', 0, 100, 90), at('c', 0, 200, 60), at('d', 210, 200, 20), at('low', 100, 300, 60)], from, direction)\n"
                          "  }\n"
                          "  function none(direction) { return Layout.next([], '', direction) }\n"
                          "  function titled(typed) {\n"
                          "    return Layout.titled([{ key: 'one', title: 'Letter to Mum' }, { key: 'two', title: 'Muse — Player' },\n"
                          "                          { key: 'three', title: 'Ærlig talt.txt' }, { key: 'four', title: '' }], typed)\n"
                          "  }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void noWindowsHaveNoPlaces()
    {
        QVERIFY(place({}, QRectF(0, 0, 1000, 800)).isEmpty());
    }

    // in the middle with its title under it, and no larger than it is
    void aSmallWindowKeepsItsSizeInTheMiddle()
    {
        QCOMPARE(places({QRectF(900, 700, 300, 200)}, QRectF(100, 50, 1000, 800)).first(), QRectF(450, 340, 300, 200));
    }

    // half a pixel would blur a window that is drawn as large as it is
    void theyStandOnWholePixels()
    {
        for (const QRectF& at : places({QRectF(0, 0, 301, 199), QRectF(400, 0, 300, 200), QRectF(0, 300, 299, 201)}, QRectF(33, 0, 1887, 1013), 23))
        {
            QCOMPARE(at.topLeft(), QPointF(at.topLeft().toPoint()));
        }
    }

    // 8 from every side of its cell, the title 20 high between it and the lowest 8
    void aLargeOneFillsItsCell()
    {
        QCOMPARE(places({QRectF(0, 0, 2000, 1000)}, QRectF(0, 0, 1016, 2000)).first(), QRectF(8, 740, 1000, 500));
        QCOMPARE(places({QRectF(0, 0, 1000, 2000)}, QRectF(0, 0, 4000, 1036)).first(), QRectF(1750, 8, 500, 1000));
    }

    void rowsAreChosenByWhatShowsTheMost_data()
    {
        QTest::addColumn<int>("count");
        QTest::addColumn<QSizeF>("window");
        QTest::addColumn<QSizeF>("area");
        QTest::addColumn<int>("rows");
        QTest::newRow("two beside each other") << 2 << QSizeF(1000, 800) << QSizeF(1600, 900) << 1;
        QTest::newRow("two wide ones over each other") << 2 << QSizeF(3000, 600) << QSizeF(1600, 900) << 2;
        QTest::newRow("four") << 4 << QSizeF(1600, 900) << QSizeF(1600, 900) << 2;
        QTest::newRow("four small ones, all whole either way") << 4 << QSizeF(100, 80) << QSizeF(1600, 900) << 1;
        QTest::newRow("four tall ones") << 4 << QSizeF(400, 1200) << QSizeF(1600, 900) << 1;
        QTest::newRow("four very wide ones") << 4 << QSizeF(3000, 300) << QSizeF(1600, 900) << 4;
        QTest::newRow("five on a screen on its side") << 5 << QSizeF(1600, 900) << QSizeF(1080, 1920) << 5;
        QTest::newRow("nine") << 9 << QSizeF(1600, 900) << QSizeF(1920, 1080) << 3;
    }

    void rowsAreChosenByWhatShowsTheMost()
    {
        QFETCH(int, count);
        QFETCH(QSizeF, window);
        QFETCH(QSizeF, area);
        QFETCH(int, rows);
        QList<QRectF> windows;
        for (int number = 0; number < count; number++)
        {
            windows.append(QRectF(QPointF(10 * number, 10 * number), window));
        }
        QSet<int> tops;
        for (const QRectF& at : places(windows, QRectF(QPointF(0, 0), area)))
        {
            tops.insert(qRound(at.bottom()));
        }
        QCOMPARE(int(tops.size()), rows);
    }

    // two rows need room for two titles
    void titlesCountWhenRowsAreChosen()
    {
        const QList<QRectF> wide = {QRectF(0, 0, 1500, 700), QRectF(10, 10, 1500, 700)};
        const QRectF area(0, 0, 1600, 900);
        const QList<QRectF> low = places(wide, area, 0), high = places(wide, area, 200);
        QVERIFY(low[1].top() > low[0].bottom());
        QCOMPARE(high[0].bottom(), high[1].bottom());
    }

    // rows from the top by where they stand, and in each from the left
    void theyKeepTheirPlacesToEachOther()
    {
        const QList<QRectF> at = places({QRectF(900, 20, 800, 500), QRectF(0, 600, 800, 500), QRectF(0, 0, 800, 500), QRectF(900, 610, 800, 500)},
            QRectF(0, 0, 1600, 900));
        QVERIFY(at[2].x() < at[0].x() && at[1].x() < at[3].x());
        QCOMPARE(at[2].bottom(), at[0].bottom());
        QCOMPARE(at[1].bottom(), at[3].bottom());
        QVERIFY(at[0].bottom() < at[1].top());
    }

    void aShortLastRowIsInTheMiddle()
    {
        const QList<QRectF> at = places({QRectF(0, 0, 800, 500), QRectF(900, 0, 800, 500), QRectF(400, 600, 800, 500)}, QRectF(0, 0, 1600, 1100));
        QCOMPARE(at[2].center().x(), 800.0);
        QCOMPARE(at[0].center().x(), 400.0);
    }

    // the same windows are at the same places whatever is in front
    void theOrderTheyAreUsedInDoesNotMatter()
    {
        const QRectF one(0, 0, 800, 500), two(900, 30, 700, 500), three(100, 600, 600, 400);
        const QRectF area(0, 0, 1600, 900);
        const QList<QRectF> first = places({one, two, three}, area), second = places({three, one, two}, area);
        QCOMPARE(first[0], second[1]);
        QCOMPARE(first[1], second[2]);
        QCOMPARE(first[2], second[0]);
    }

    void arrowsWalkTheWindows_data()
    {
        QTest::addColumn<QString>("from");
        QTest::addColumn<QString>("direction");
        QTest::addColumn<QString>("to");
        QTest::newRow("the first at first") << "" << "right" << "a";
        QTest::newRow("the first at first, down") << "" << "down" << "a";
        QTest::newRow("the last at first, back") << "" << "left" << "low";
        QTest::newRow("the last at first, up") << "" << "up" << "low";
        QTest::newRow("right") << "a" << "right" << "b";
        QTest::newRow("left") << "d" << "left" << "c";
        QTest::newRow("down") << "b" << "down" << "d";
        QTest::newRow("up") << "c" << "up" << "a";
        QTest::newRow("to one between two") << "c" << "down" << "low";
        QTest::newRow("on to the next row") << "b" << "right" << "c";
        QTest::newRow("back to the row before") << "c" << "left" << "b";
        QTest::newRow("up to the next row, not past it") << "low" << "up" << "c";
        QTest::newRow("no further on") << "low" << "right" << "low";
        QTest::newRow("no further back") << "a" << "left" << "a";
        QTest::newRow("no further up") << "b" << "up" << "b";
        QTest::newRow("one that has gone") << "x" << "right" << "a";
    }

    void arrowsWalkTheWindows()
    {
        QFETCH(QString, from);
        QFETCH(QString, direction);
        QFETCH(QString, to);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "next", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, from), Q_ARG(QVariant, direction));
        QCOMPARE(result.toString(), to);
        QMetaObject::invokeMethod(probe.get(), "none", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, direction));
        QCOMPARE(result.toString(), QString());
    }

    void lettersFindATitle_data()
    {
        QTest::addColumn<QString>("typed");
        QTest::addColumn<QString>("key");
        QTest::newRow("its beginning") << "let" << "one";
        QTest::newRow("its beginning before a word in another") << "mu" << "two";
        QTest::newRow("a word in it") << "mum" << "one";
        QTest::newRow("capitals or not") << "PLAY" << "two";
        QTest::newRow("letters past z") << "ærl" << "three";
        QTest::newRow("the middle of a word") << "etter" << "";
        QTest::newRow("nothing like it") << "zebra" << "";
    }

    void lettersFindATitle()
    {
        QFETCH(QString, typed);
        QFETCH(QString, key);
        QVariant result;
        QMetaObject::invokeMethod(probe.get(), "titled", Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, typed));
        QCOMPARE(result.toString(), key);
    }

    void anyWindowsFitWithoutTouching()
    {
        QRandomGenerator random(20270102);
        for (int round = 0; round < 400; round++)
        {
            const int count = 1 + random.bounded(round % 10 == 0 ? 40 : 9);
            const QRectF area(random.bounded(200), random.bounded(100), 600 + random.bounded(3000), 400 + random.bounded(1500));
            QList<QRectF> windows;
            for (int number = 0; number < count; number++)
            {
                windows.append(QRectF(random.bounded(6000) - 3000, random.bounded(1400), 1 + random.bounded(3440), 1 + random.bounded(1440)));
            }
            const QList<QRectF> at = places(windows, area);
            for (int number = 0; number < count; number++)
            {
                const QString which = QString("round %1 window %2").arg(round).arg(number);
                QVERIFY2(area.adjusted(-0.01, -0.01, 0.01, 0.01).contains(at[number].adjusted(0, 0, 0, 20)), qPrintable(which));
                QVERIFY2(at[number].width() <= windows[number].width() + 0.01 && at[number].height() <= windows[number].height() + 0.01, qPrintable(which));
                QVERIFY2(qAbs(at[number].width() * windows[number].height() - at[number].height() * windows[number].width()) < 0.01 * windows[number].width() * windows[number].height() + 1, qPrintable(which));
                for (int other = 0; other < number; other++)
                {
                    QVERIFY2(!at[number].adjusted(0, 0, 0, 20).intersects(at[other].adjusted(0, 0, 0, 20)), qPrintable(which));
                }
            }
        }
    }
};

QTEST_GUILESS_MAIN(TestProgramWindows)
#include "test-program-windows.moc"
