#include <QtTest>

#include "assignments.hpp"

using namespace program_desktops;

class TestDesktopAssignments : public QObject
{
    Q_OBJECT

  private slots:
    void eachProgramHasItsDesktop()
    {
        const assignments_t read = read_assignments("firefox=all foot=2");
        QCOMPARE(read.size(), size_t(2));
        QCOMPARE(read.at("firefox"), EVERY_DESKTOP);
        QCOMPARE(read.at("foot"), 2);
        QVERIFY(read_assignments("").empty());
    }

    // a window class may hold anything, so the settings write it percent encoded
    void aNameMayHoldSpacesAndSigns()
    {
        const assignments_t read = read_assignments("Mod%20Organizer=3 a%3Db%25=all");
        QCOMPARE(read.at("Mod Organizer"), 3);
        QCOMPARE(read.at("a=b%"), EVERY_DESKTOP);
    }

    void whatMakesNoSenseIsLeftOut_data()
    {
        QTest::addColumn<QString>("text");
        for (const char* text : {"foot", "foot=", "=2", "foot=0", "foot=-1", "foot=two", "foot=2x", "foot=99999999999", "fo%2=1", "fo%zz=1"})
        {
            QTest::newRow(text) << QString::fromLatin1(text);
        }
    }

    void whatMakesNoSenseIsLeftOut()
    {
        QFETCH(QString, text);
        const assignments_t read = read_assignments((text + QStringLiteral(" kept=1")).toStdString());
        QCOMPARE(read.size(), size_t(1));
        QCOMPARE(read.at("kept"), 1);
    }

    void theNextDesktopWithAWindowIsTheNearestToTheRight_data()
    {
        QTest::addColumn<QList<int>>("windows");
        QTest::addColumn<int>("current");
        QTest::addColumn<int>("next");
        QTest::newRow("the right one") << QList<int>{1, 3} << 1 << 3;
        QTest::newRow("the nearest") << QList<int>{1, 3, 2} << 1 << 2;
        QTest::newRow("round the end") << QList<int>{0, 3} << 3 << 0;
        QTest::newRow("the nearest round the end") << QList<int>{2, 1, 3} << 3 << 1;
        QTest::newRow("only here") << QList<int>{2, 2} << 2 << -1;
        QTest::newRow("nowhere") << QList<int>{} << 0 << -1;
        QTest::newRow("not here, but elsewhere") << QList<int>{1} << 3 << 1;
    }

    void theNextDesktopWithAWindowIsTheNearestToTheRight()
    {
        QFETCH(QList<int>, windows);
        QFETCH(int, current);
        QFETCH(int, next);
        QCOMPARE(next_desktop({windows.cbegin(), windows.cend()}, current), next);
    }
};

QTEST_GUILESS_MAIN(TestDesktopAssignments)
#include "test-desktop-assignments.moc"
