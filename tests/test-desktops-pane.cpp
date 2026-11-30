#include <QtTest>

#include <QCheckBox>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryDir>

#include "choices.hpp"
#include "desktops-pane.hpp"

static const QString POINTER_BOX = QStringLiteral("Brighten the menu bar of the display with the pointer");
static const QString OWN_MENUS_BOX = QStringLiteral("Give each display the menus of its own window");

class TestDesktopsPane : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;
    QCheckBox missing_box;

    void start(const QJsonObject& panel)
    {
        QFile::remove(folder.filePath(QStringLiteral("choices.json")));
        QJsonObject config;
        config[QStringLiteral("panel")] = panel;
        QJsonObject settings;
        settings[QStringLiteral("config")] = config;
        settings[QStringLiteral("user_choices_file")] = folder.filePath(QStringLiteral("choices.json"));
        const QString path = folder.filePath(QStringLiteral("settings.json"));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(QJsonDocument(settings).toJson());
        file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
    }

    QCheckBox* box(QWidget& pane, const QString& words)
    {
        for (QCheckBox* found : pane.findChildren<QCheckBox*>())
        {
            if (found->text() == words)
            {
                return found;
            }
        }
        QTest::qFail(qPrintable(QStringLiteral("no tick box reads \"%1\"").arg(words)), __FILE__, __LINE__);
        return &missing_box;
    }

  private slots:
    void pointerLeadsWhenTheConfigSaysNothing()
    {
        start({{QStringLiteral("every_screen"), true}, {QStringLiteral("menus_per_screen"), true}});
        Choices choices;
        DesktopsPane pane(choices);
        QCOMPARE(box(pane, POINTER_BOX)->isChecked(), true);
        QCOMPARE(box(pane, POINTER_BOX)->isEnabled(), true);
    }

    void theConfigCanTurnItOff()
    {
        start({{QStringLiteral("every_screen"), true}, {QStringLiteral("menus_per_screen"), true},
            {QStringLiteral("bar_follows_pointer"), false}});
        Choices choices;
        DesktopsPane pane(choices);
        QCOMPARE(box(pane, POINTER_BOX)->isChecked(), false);
    }

    void tickingItWritesTheChoice()
    {
        start({{QStringLiteral("every_screen"), true}, {QStringLiteral("menus_per_screen"), true}});
        Choices choices;
        DesktopsPane pane(choices);
        box(pane, POINTER_BOX)->setChecked(false);
        QCOMPARE(choices.value(QStringLiteral("panel"), QStringLiteral("bar_follows_pointer")), QVariant(false));
        box(pane, POINTER_BOX)->setChecked(true);
        QCOMPARE(choices.value(QStringLiteral("panel"), QStringLiteral("bar_follows_pointer")), QVariant(true));
    }

    // only bars with menus of their own fade, so the box waits for that one
    void itWaitsForMenusOfTheirOwn()
    {
        start({{QStringLiteral("every_screen"), true}, {QStringLiteral("menus_per_screen"), false}});
        Choices choices;
        DesktopsPane pane(choices);
        QCOMPARE(box(pane, POINTER_BOX)->isEnabled(), false);
        box(pane, OWN_MENUS_BOX)->setChecked(true);
        QCOMPARE(box(pane, POINTER_BOX)->isEnabled(), true);
        box(pane, OWN_MENUS_BOX)->setChecked(false);
        QCOMPARE(box(pane, POINTER_BOX)->isEnabled(), false);
    }

    void aDisplayWithoutBarsLeavesItOff()
    {
        start({{QStringLiteral("every_screen"), false}, {QStringLiteral("menus_per_screen"), true}});
        Choices choices;
        DesktopsPane pane(choices);
        QCOMPARE(box(pane, POINTER_BOX)->isEnabled(), false);
    }
};

QTEST_MAIN(TestDesktopsPane)
#include "test-desktops-pane.moc"
