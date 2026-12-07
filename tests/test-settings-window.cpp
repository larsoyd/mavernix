#include <QtTest>

#include <QAbstractButton>
#include <QMessageBox>
#include <QPushButton>
#include <QTemporaryDir>

#include "choices.hpp"
#include "clipboard-pane.hpp"
#include "datetime-pane.hpp"
#include "settings-window.hpp"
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
};

QTEST_MAIN(TestSettingsWindow)
#include "test-settings-window.moc"
