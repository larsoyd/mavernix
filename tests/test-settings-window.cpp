#include <QtTest>

#include <QAbstractButton>
#include <QComboBox>
#include <QJsonArray>
#include <QMessageBox>
#include <QPushButton>
#include <QSlider>
#include <QTabWidget>
#include <QTemporaryDir>
#include <QWindow>

#include "choices.hpp"
#include "clipboard-pane.hpp"
#include "datetime-pane.hpp"
#include "pane-parts.hpp"
#include "settings-window.hpp"
#include "sound-pane.hpp"
#include "windows-pane.hpp"

class TestSettingsWindow : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;

    template <typename Pane> int made(const SettingsWindow& window)
    {
        return int(window.findChildren<Pane*>().size());
    }

    static QPushButton* button(const SettingsWindow& window, const QString& text)
    {
        for (QPushButton* candidate : window.findChildren<QPushButton*>())
        {
            if (candidate->text() == text)
            {
                return candidate;
            }
        }
        return nullptr;
    }

  private slots:
    void init()
    {
        QVERIFY(folder.isValid());
        const QString choices = folder.filePath(QStringLiteral("choices.json"));
        QFile choices_file(choices);
        QVERIFY(choices_file.open(QIODevice::WriteOnly));
        choices_file.write(R"({"windows": {"gaps": true}})");
        choices_file.close();
        const QVariantMap settings{{QStringLiteral("groups"),
            QVariantList{QVariantList{QStringLiteral("windows"), QStringLiteral("clipboard"), QStringLiteral("datetime")}}}};
        const QJsonObject file{{QStringLiteral("config"), QJsonObject{{QStringLiteral("settings"),
                                                              QJsonObject::fromVariantMap(settings)}}},
            {QStringLiteral("user_choices_file"), choices}};
        const QString path = folder.filePath(QStringLiteral("settings.json"));
        QFile settings_file(path);
        QVERIFY(settings_file.open(QIODevice::WriteOnly));
        settings_file.write(QJsonDocument(file).toJson());
        settings_file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
    }

    void opening_makes_no_pane()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        QCOMPARE(window.panesMade(), 0);
        QCOMPARE(made<WindowsPane>(window), 0);
        QCOMPARE(made<ClipboardPane>(window), 0);
        QCOMPARE(window.shownPlace(), QStringLiteral("overview"));
    }

    void a_pane_shown_again_is_made_once()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        window.showPane(QStringLiteral("windows"));
        window.showOverview();
        window.showPane(QStringLiteral("windows"));
        QCOMPARE(window.shownPlace(), QStringLiteral("windows"));
        QCOMPARE(made<WindowsPane>(window), 1);
        QCOMPARE(made<ClipboardPane>(window), 0);
        QVERIFY(window.findChild<WindowsPane*>()->isVisible());
    }

    // the compositor echoes each step of a resize, and an echo can come in after the last step
    void a_late_size_from_outside_does_not_stay()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        window.showPane(QStringLiteral("clipboard"));
        const int wanted = window.height();
        window.windowHandle()->resize(window.width(), wanted + 211);
        QTRY_COMPARE_WITH_TIMEOUT(window.windowHandle()->height(), wanted, 1000);
        QCOMPARE(window.height(), wanted);
    }

    void reset_all_remakes_only_panes_made()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        window.showPane(QStringLiteral("windows"));
        WindowsPane* before = window.findChild<WindowsPane*>();
        window.showOverview();
        QPushButton* reset = button(window, QStringLiteral("Reset All Settings…"));
        QVERIFY(reset != nullptr);
        QTimer::singleShot(0, []() {
            auto* asking = qobject_cast<QMessageBox*>(QApplication::activeModalWidget());
            QVERIFY(asking != nullptr);
            for (QAbstractButton* answer : asking->buttons())
            {
                if (asking->buttonRole(answer) == QMessageBox::DestructiveRole)
                {
                    answer->click();
                }
            }
        });
        reset->click();
        QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
        QCOMPARE(made<WindowsPane>(window), 1);
        QVERIFY(window.findChild<WindowsPane*>() != before);
        QCOMPARE(made<ClipboardPane>(window), 0);
        QCOMPARE(made<DateTimePane>(window), 0);
        QCOMPARE(window.panesMade(), 1);
    }

    void fit_check_makes_every_pane()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.makeEveryPane();
        QCOMPARE(window.panesMade(), 3);
        QCOMPARE(made<WindowsPane>(window), 1);
        QCOMPARE(made<ClipboardPane>(window), 1);
        QCOMPARE(made<DateTimePane>(window), 1);
    }

    void a_sound_device_shows_its_whole_name_where_the_pane_has_room_data()
    {
        QTest::addColumn<QString>("device");
        QTest::addColumn<bool>("fits");
        QTest::newRow("short") << QStringLiteral("Speakers") << true;
        QTest::newRow("headset") << QStringLiteral("USB Wireless Gaming Headset Analog Stereo") << true;
        QTest::newRow("longer than the pane") << QStringLiteral("High Definition Audio Controller ").repeated(4) << false;
    }

    void a_sound_device_shows_its_whole_name_where_the_pane_has_room()
    {
        QFETCH(QString, device);
        QFETCH(bool, fits);
        const QJsonObject names{{QStringLiteral("media.class"), QStringLiteral("Audio/Sink")},
            {QStringLiteral("node.name"), QStringLiteral("sink")}, {QStringLiteral("node.description"), device}};
        const QJsonObject node{{QStringLiteral("type"), QStringLiteral("PipeWire:Interface:Node")},
            {QStringLiteral("info"), QJsonObject{{QStringLiteral("props"), names}}}};
        QFile listing(folder.filePath(QStringLiteral("pw-dump")));
        QVERIFY(listing.open(QIODevice::WriteOnly));
        listing.write("#!/bin/sh\ncat <<'END'\n" + QJsonDocument(QJsonArray{node}).toJson() + "END\n");
        listing.close();
        QVERIFY(listing.setPermissions(QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner));
        const QByteArray path = qgetenv("PATH");
        const auto restore = qScopeGuard([&path]() { qputenv("PATH", path); });
        qputenv("PATH", folder.path().toUtf8() + ':' + path);

        Choices choices;
        SoundPane pane(choices);
        pane.setFixedWidth(intro_width_px);
        auto* tabs = pane.findChild<QTabWidget*>();
        QVERIFY(tabs != nullptr);
        tabs->setCurrentIndex(1);
        pane.show();
        const QWidget* page = tabs->currentWidget();
        const auto* chooser = page->findChild<QComboBox*>();
        QVERIFY(chooser != nullptr);
        QCOMPARE(chooser->currentText(), device);

        QComboBox unbound;
        unbound.addItem(device);
        const int whole = unbound.sizeHint().width();
        QCOMPARE(chooser->width() >= whole, fits);
        QVERIFY2(chooser->geometry().right() < page->width() - divider_inset_px,
            qPrintable(QStringLiteral("right=%1 page=%2").arg(chooser->geometry().right()).arg(page->width())));
    }

    // the tabs share the height of the tallest, the room left over goes below the rows
    void the_rows_of_a_short_sound_tab_stay_together()
    {
        Choices choices;
        SoundPane pane(choices);
        auto* tabs = pane.findChild<QTabWidget*>();
        QVERIFY(tabs != nullptr);
        tabs->setCurrentIndex(2);
        pane.show();
        const QWidget* page = tabs->currentWidget();
        const auto* chooser = page->findChild<QComboBox*>();
        const auto* slider = page->findChild<QSlider*>();
        QVERIFY(chooser != nullptr && slider != nullptr);
        const int gap = slider->mapTo(page, QPoint(0, 0)).y() - chooser->geometry().bottom() - 1;
        QCOMPARE(gap, row_gap_px);
    }
};

QTEST_MAIN(TestSettingsWindow)
#include "test-settings-window.moc"
