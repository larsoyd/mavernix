#include <QDir>
#include <QFile>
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
    QByteArray monitor(const QString& name, int bus, char id)
    {
        const QString base = "class/drm/" + name;
        QDir().mkpath(file(base));
        put(base + "/status", "connected\n");
        QByteArray edid(128, id);
        put(base + "/edid", edid);
        put("value-" + QString::number(bus), "100");
        QByteArray report = "Display 1\n  I2C bus: /dev/i2c-" + QByteArray::number(bus)
            + "\n  DRM connector: " + name.toUtf8() + "\n  EDID hex dump:\n";
        for (int offset = 0; offset < 128; offset += 16)
            report += "    +" + QByteArray::number(offset, 16).rightJustified(4, '0') + "   "
                + edid.mid(offset, 16).toHex(' ') + "   ................\n";
        return report;
    }
    DisplayBrightness::Options options() const { return {root.path(), file("ddc"), 500}; }

  private slots:
    void init()
    {
        QVERIFY(root.isValid());
        for (const auto& entry : QDir(root.path()).entryInfoList(QDir::NoDotAndDotDot | QDir::AllEntries))
        {
            if (entry.isDir())
                QVERIFY(QDir(entry.filePath()).removeRecursively());
            else
                QVERIFY(QFile::remove(entry.filePath()));
        }
        QVERIFY(QFile::copy(QFINDTESTDATA("brightness-ddc.py"), file("ddc")));
        QVERIFY(QFile::setPermissions(file("ddc"), QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner));
        put("detection", monitor("card0-DP-1", 7, 'a') + monitor("card0-DP-2", 8, 'b'));
    }
    void missingTool()
    {
        QTemporaryDir root;
        QVERIFY(root.isValid());
        const QString connector = root.path() + "/class/drm/card0-DP-1";
        QVERIFY(QDir().mkpath(connector));
        QFile status(connector + "/status");
        QVERIFY(status.open(QIODevice::WriteOnly));
        status.write("connected\n");
        status.close();
        QFile edid(connector + "/edid");
        QVERIFY(edid.open(QIODevice::WriteOnly));
        edid.write(QByteArray(128, 'a'));
        edid.close();
        DisplayBrightness brightness({root.path(), root.path() + "/missing", 100});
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
        brightness.flush();
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.percent(), 75);
        QCOMPARE(get("value-8"), QByteArray("150"));
        QCOMPARE(get("value-7"), QByteArray("100"));
        brightness.setPercent(0);
        brightness.flush();
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.percent(), 5);
    }

    void latestDragValue()
    {
        put("mode", "slow");
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(60);
        brightness.flush();
        QTRY_VERIFY(get("calls").contains("setvcp"));
        for (int i = 61; i <= 80; ++i)
            brightness.setPercent(i);
        brightness.flush();
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(brightness.percent(), 80);
        QCOMPARE(get("calls").count("setvcp"), 2);
    }

    void switchDuringWrite()
    {
        put("mode", "slow");
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(60);
        brightness.flush();
        QTRY_VERIFY(get("calls").contains("setvcp"));
        brightness.setPercent(80);
        brightness.select("DP-2");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        QCOMPARE(brightness.percent(), 50);
        QCOMPARE(get("value-7"), QByteArray("120"));
        QCOMPARE(get("value-8"), QByteArray("100"));
        QCOMPARE(get("calls").count("setvcp"), 1);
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
        QVERIFY(!get("calls").contains("setvcp"));
        put("mode", "");
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
    }

    void refusesChangedIdentity()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        put("class/drm/card0-DP-1/edid", QByteArray(128, 'x'));
        brightness.setPercent(70);
        brightness.flush();
        QCOMPARE(brightness.state(), DisplayBrightness::Unavailable);
        QVERIFY(!get("calls").contains("setvcp"));
    }

    void ambiguousMonitors()
    {
        put("detection", monitor("card0-DP-1", 7, 'a') + monitor("card0-DP-2", 8, 'a'));
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ambiguous);
        QVERIFY(!get("calls").contains("setvcp"));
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
        brightness.flush();
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(get("value-8"), QByteArray("130"));
        QCOMPARE(get("value-7"), QByteArray("100"));
    }

    void invalidDisplay()
    {
        QByteArray report = monitor("card0-DP-1", 7, 'a');
        report.replace("Display 1", "Invalid display");
        put("detection", report);
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unsupported);
        QVERIFY(!get("calls").contains("getvcp"));
    }

    void missingEdidInDetection()
    {
        put("detection", "Display 1\n I2C bus: /dev/i2c-7\n");
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Unsupported);
    }

    void disconnectedBeforeFlush()
    {
        DisplayBrightness brightness(options());
        brightness.select("DP-1");
        QTRY_COMPARE(brightness.state(), DisplayBrightness::Ready);
        brightness.setPercent(70);
        put("class/drm/card0-DP-1/status", "disconnected\n");
        brightness.flush();
        QCOMPARE(brightness.state(), DisplayBrightness::Unavailable);
        QVERIFY(!get("calls").contains("setvcp"));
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
        brightness.flush();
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
        brightness.flush();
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
        brightness.flush();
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
        QTRY_VERIFY(!brightness.pending());
        QCOMPARE(percent->text(), QString("61%"));
        put("mode", "permission");
        brightness.select("DP-1");
        QTRY_VERIFY(retry->isVisible());
        QVERIFY(!slider->isEnabled());
        QVERIFY(note->text().contains("denied"));
        QVERIFY(pane.rect().contains(QRect(note->mapTo(&pane, QPoint()), note->size())));
        QVERIFY(pane.rect().contains(QRect(percent->mapTo(&pane, QPoint()), percent->size())));
    }
};

QTEST_MAIN(TestDisplayBrightness)
#include "test-display-brightness.moc"
