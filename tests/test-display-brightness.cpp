#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QTemporaryDir>
#include <QTest>
#include <QLabel>
#include <QPushButton>
#include <QSlider>
#include <QJsonDocument>
#include <QJsonObject>

#include "display-brightness.hpp"
#include "display-pane.hpp"
#include "choices.hpp"

class TestDisplayBrightness : public QObject
{
    Q_OBJECT

    QTemporaryDir root;
    QString file(const QString& name) const { return root.path() + '/' + name; }
    void put(const QString& name, const QByteArray& data)
    {
        QFile output(file(name));
        QVERIFY(output.open(QIODevice::WriteOnly));
        QCOMPARE(output.write(data), data.size());
    }
    QByteArray get(const QString& name)
    {
        QFile input(file(name));
        if (!input.open(QIODevice::ReadOnly))
            return {};
        return input.readAll();
    }
    QByteArray monitor(const QString& name, int bus, char id, int dispno = 1)
    {
        const QString base = "class/drm/" + name;
        QDir().mkpath(file(base));
        put(base + "/status", "connected\n");
        const QByteArray edid(128, id);
        put(base + "/edid", edid);
        put("value-" + QString::number(bus), "100");
        return QByteArray::number(bus) + ' ' + QByteArray::number(dispno) + ' ' + name.toUtf8() + ' ' + edid.toHex() + '\n';
    }
    int count(const QByteArray& call) { return get("calls").count("\n" + call) + get("calls").startsWith(call); }
    QList<qint64> times(const QByteArray& call)
    {
        QList<qint64> found;
        for (const auto& line : get("calls").split('\n'))
            if (line.startsWith(call))
                found.append(line.mid(line.indexOf('@') + 1).toLongLong());
        return found;
    }
    DisplayBrightness::Options options() const { return {root.path(), qEnvironmentVariable("FAKE_DDCUTIL"), 500}; }

  private slots:
    void initTestCase()
    {
        QVERIFY2(QFileInfo(qEnvironmentVariable("FAKE_DDCUTIL")).isFile(), "FAKE_DDCUTIL names no built library");
        QVERIFY(root.isValid());
        qputenv("FAKE_DDCUTIL_ROOT", root.path().toUtf8());
    }
    void init()
    {
        for (const auto& entry : QDir(root.path()).entryInfoList(QDir::NoDotAndDotDot | QDir::AllEntries))
        {
            if (entry.isDir())
                QVERIFY(QDir(entry.filePath()).removeRecursively());
            else
                QVERIFY(QFile::remove(entry.filePath()));
        }
        put("detection", monitor("card0-DP-1", 7, 'a') + monitor("card0-DP-2", 8, 'b'));
    }
    void missingLibrary()
    {
        monitor("card0-DP-1", 7, 'a');
        DisplayBrightness brightness({root.path(), root.path() + "/missing.so", 100});
        brightness.select("DP-1");
        QTRY_COMPARE_WITH_TIMEOUT(brightness.state(), DisplayBrightness::MissingTool, 1000);
        QCOMPARE(brightness.percent(), -1);
    }

    void selectedMonitorAndConversion()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-2");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 50);
        brightness.setPercent(75);
        QVERIFY(brightness.pending());
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 75);
        QCOMPARE(get("value-8"), QByteArray("150"));
        QCOMPARE(get("value-7"), QByteArray("100"));
        brightness.setPercent(0);
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.percent(), 5);
        QCOMPARE(get("value-8"), QByteArray("10"));
    }

    void detectsOnceAndReadsAhead()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QTRY_COMPARE(count("get 8"), 1);
        put("value-8", "60");
        brightness.select("DP-2");
        QCOMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 50);
        QTRY_COMPARE(brightness.percent(), 30);
        brightness.select("DP-1");
        QCOMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(count("list"), 1);
        QCOMPARE(count("redetect"), 0);
    }

    void dragWritesSpacedWithoutReadback()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QTRY_COMPARE(count("get 8"), 1);
        const int reads = count("get 7");
        QElapsedTimer drag;
        drag.start();
        for (int percent = 51; percent <= 90; ++percent)
        {
            brightness.setPercent(percent);
            QTest::qWait(30);
        }
        const qint64 dragged = drag.elapsed();
        QCOMPARE(count("get 7"), reads);
        QTRY_VERIFY_WITH_TIMEOUT(!brightness.pending(), 3000);
        QCOMPARE(get("value-7"), QByteArray("180"));
        QCOMPARE(count("get 7"), reads + 1);
        const auto sets = times("set 7");
        QVERIFY2(sets.size() >= 2 && sets.size() <= dragged / 400 + 2, qPrintable(QString::number(sets.size())));
        for (int i = 1; i < sets.size(); ++i)
            QVERIFY2(sets[i] - sets[i - 1] >= 400, qPrintable(QString("gap=%1").arg(sets[i] - sets[i - 1])));
    }

    void firstWriteIsPrompt()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QTRY_COMPARE(count("get 8"), 1);
        QElapsedTimer touched;
        touched.start();
        brightness.setPercent(70);
        QTRY_COMPARE_WITH_TIMEOUT(count("set 7"), 1, 1000);
        QVERIFY2(touched.elapsed() < 250, qPrintable(QString::number(touched.elapsed())));
    }

    void latestDragValue()
    {
        put("mode", "slow");
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(60);
        QTRY_COMPARE(count("set 7"), 1);
        for (int i = 61; i <= 80; ++i)
            brightness.setPercent(i);
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.percent(), 80);
        QCOMPARE(count("set 7"), 2);
    }

    void switchDuringWrite()
    {
        put("mode", "slow");
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(60);
        QTRY_COMPARE(count("set 7"), 1);
        brightness.setPercent(80);
        brightness.select("DP-2");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QTRY_VERIFY(!brightness.pending());
        QTest::qWait(700);
        QCOMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 50);
        QCOMPARE(get("value-7"), QByteArray("120"));
        QCOMPARE(get("value-8"), QByteArray("100"));
        QCOMPARE(count("set "), 1);
    }

    void returnShowsLastWrite()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QTRY_COMPARE(count("get 8"), 1);
        brightness.setPercent(75);
        QTRY_COMPARE(count("set 7"), 1);
        QTRY_COMPARE(brightness.percent(), 75);
        QVERIFY(brightness.pending());
        brightness.select("DP-2");
        brightness.select("DP-1");
        QCOMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 75);
    }

    void failures_data()
    {
        QTest::addColumn<QByteArray>("mode");
        QTest::addColumn<int>("state");
        QTest::newRow("permissions") << QByteArray("permission") << int(DisplayBrightness::PermissionDenied);
        QTest::newRow("unsupported") << QByteArray("unsupported") << int(DisplayBrightness::Unsupported);
        QTest::newRow("malformed") << QByteArray("malformed") << int(DisplayBrightness::Unavailable);
        QTest::newRow("timeout") << QByteArray("timeout") << int(DisplayBrightness::Unavailable);
    }

    void failures()
    {
        QFETCH(QByteArray, mode);
        QFETCH(int, state);
        put("mode", mode);
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE_WITH_TIMEOUT(int(brightness.state()), state, 1500);
        QCOMPARE(brightness.percent(), -1);
        QCOMPARE(count("set "), 0);
        put("mode", "");
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
    }

    void retryDetectsAgain()
    {
        put("mode", "permission");
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::PermissionDenied);
        put("mode", "");
        brightness.retry();
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(count("redetect"), 1);
    }

    void pluggedInAfterDetection()
    {
        put("detection", monitor("card0-DP-1", 7, 'a'));
        const QByteArray later = monitor("card0-DP-2", 8, 'b');
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        put("detection", monitor("card0-DP-1", 7, 'a') + later);
        brightness.select("DP-2");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(count("redetect"), 1);
        brightness.select("DP-1");
        brightness.select("DP-2");
        QCOMPARE(count("redetect"), 1);
    }

    void refusesChangedIdentity()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        put("class/drm/card0-DP-1/edid", QByteArray(128, 'x'));
        brightness.setPercent(70);
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unavailable);
        QCOMPARE(count("set "), 0);
    }

    void ambiguousMonitors()
    {
        put("detection", monitor("card0-DP-1", 7, 'a') + monitor("card0-DP-2", 8, 'a'));
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ambiguous);
        QCOMPARE(count("set "), 0);
    }

    void identicalEdidsWithConnectorBus()
    {
        put("detection", monitor("card0-DP-1", 7, 'a') + monitor("card0-DP-2", 8, 'a'));
        QVERIFY(QDir().mkpath(file("i2c-8")));
        QVERIFY(QFile::link(file("i2c-8"), file("class/drm/card0-DP-2/ddc")));
        DisplayBrightness brightness(options());
        brightness.select("DP-2");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(65);
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(get("value-8"), QByteArray("130"));
        QCOMPARE(get("value-7"), QByteArray("100"));
    }

    void invalidDisplay()
    {
        put("detection", monitor("card0-DP-1", 7, 'a', -1));
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unsupported);
        QCOMPARE(count("get "), 0);
    }

    void unknownEdid()
    {
        monitor("card0-DP-1", 7, 'a');
        put("detection", "7 1 card0-DP-1 " + QByteArray(128, 'z').toHex() + '\n');
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unsupported);
        QCOMPARE(count("list"), 1);
        QCOMPARE(count("redetect"), 0);
    }

    void disconnectedBeforeWrite()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(70);
        put("class/drm/card0-DP-1/status", "disconnected\n");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unavailable);
        QCOMPARE(count("set "), 0);
    }

    void builtInPanel()
    {
        monitor("card0-eDP-1", 9, 'c');
        QVERIFY(QDir().mkpath(file("class/backlight/panel")));
        put("class/backlight/panel/brightness", "300");
        put("class/backlight/panel/max_brightness", "600");
        DisplayBrightness brightness(options());
        brightness.select("eDP-1");
        QCOMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 50);
        QVERIFY(get("calls").isEmpty());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(75);
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(get("class/backlight/panel/brightness"), QByteArray("300"));
        QCOMPARE(get("value-7"), QByteArray("150"));
    }

    void failedWriteKeepsConfirmedValue()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        put("mode", "write-error");
        brightness.setPercent(70);
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unavailable);
        QCOMPARE(brightness.percent(), 50);
    }

    void readbackWins()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        put("mode", "ignored");
        brightness.setPercent(70);
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.percent(), 50);
        QCOMPARE(brightness.state(), DisplayBrightness::Unavailable);
    }

    void paneKeyboardAndStates()
    {
        const QJsonObject settings{{"config", QJsonObject{}}, {"user_choices_file", file("choices.json")}};
        put("settings.json", QJsonDocument(settings).toJson());
        qputenv("DESKTOP_SHELL_SETTINGS", file("settings.json").toUtf8());
        qputenv("WAYFIRE_SOCKET", file("no-compositor").toUtf8());
        Choices choices;
        DisplayBrightness brightness(options());
        DisplayPane pane(choices, nullptr, &brightness);
        pane.resize(668, 500);
        pane.show();
        auto* slider = pane.findChild<QSlider*>("displayBrightness");
        auto* percent = pane.findChild<QLabel*>("brightnessPercent");
        auto* note = pane.findChild<QLabel*>("brightnessNote");
        auto* retry = pane.findChild<QPushButton*>("brightnessRetry");
        QVERIFY(slider && percent && note && retry);
        brightness.select("DP-1");
        QVERIFY(!slider->isEnabled());
        QVERIFY(note->text().contains("Checking"));
        QTRY_VERIFY(slider->isEnabled());
        QCOMPARE(slider->width(), 260);
        QCOMPARE(percent->text(), QString("50%"));
        slider->setFocus();
        QTest::keyClick(slider, Qt::Key_Right);
        QCOMPARE(slider->value(), 51);
        QTest::keyClick(slider, Qt::Key_PageUp);
        QCOMPARE(slider->value(), 61);
        QCOMPARE(percent->text(), QString("61%…"));
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(percent->text(), QString("61%"));
        QCOMPARE(slider->value(), 61);
        QCOMPARE(get("value-7"), QByteArray("122"));
        put("mode", "permission");
        brightness.retry();
        QTRY_VERIFY(retry->isVisible());
        QVERIFY(!slider->isEnabled());
        QVERIFY(note->text().contains("denied"));
        QVERIFY(pane.rect().contains(QRect(note->mapTo(&pane, QPoint()), note->size())));
        QVERIFY(pane.rect().contains(QRect(percent->mapTo(&pane, QPoint()), percent->size())));
        put("mode", "");
        retry->click();
        QTRY_VERIFY(slider->isEnabled());
        QVERIFY(!retry->isVisible());
    }
};

QTEST_MAIN(TestDisplayBrightness)
#include "test-display-brightness.moc"
