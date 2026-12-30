#include <QtTest>

#include <QCheckBox>
#include <QSlider>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryDir>

#include "choices.hpp"
#include "desktop-pane.hpp"
#include "pane-resets.hpp"

class TestDesktopPane : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;
    // a missing control fails the test and hands back a stand-in, so later steps cannot crash
    QCheckBox missing_box;

    void start(const QJsonObject& desktop_files)
    {
        QFile::remove(folder.filePath(QStringLiteral("choices.json")));
        QJsonObject config;
        config[QStringLiteral("desktop_files")] = desktop_files;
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

    static QVariant chosen(const Choices& choices, const char* key)
    {
        return choices.value(QStringLiteral("desktop_files"), QLatin1String(key));
    }

  private slots:
    void bothAreOffAsTheConfigSays()
    {
        start({{QStringLiteral("show"), true}, {QStringLiteral("arrange_by"), QStringLiteral("none")},
            {QStringLiteral("deselect_after_opening"), false}});
        Choices choices;
        DesktopPane pane(choices);
        QCOMPARE(box(pane, QStringLiteral("Snap icons to grid"))->isChecked(), false);
        QCOMPARE(box(pane, QStringLiteral("Deselect icons after opening"))->isChecked(), false);
    }

    void tickingThemWritesTheChoices()
    {
        start({{QStringLiteral("show"), true}});
        Choices choices;
        DesktopPane pane(choices);
        box(pane, QStringLiteral("Snap icons to grid"))->setChecked(true);
        box(pane, QStringLiteral("Deselect icons after opening"))->setChecked(true);
        QCOMPARE(chosen(choices, "arrange_by"), QVariant(QStringLiteral("grid")));
        QCOMPARE(chosen(choices, "deselect_after_opening"), QVariant(true));
        box(pane, QStringLiteral("Snap icons to grid"))->setChecked(false);
        QCOMPARE(chosen(choices, "arrange_by"), QVariant(QStringLiteral("none")));
    }

    // icons kept sorted are not on the free grid, and the old switch still counts until a choice is made
    void onlySnapToGridTicksTheBox()
    {
        start({{QStringLiteral("show"), true}, {QStringLiteral("arrange_by"), QStringLiteral("name")}});
        Choices sorted;
        DesktopPane sortedPane(sorted);
        QCOMPARE(box(sortedPane, QStringLiteral("Snap icons to grid"))->isChecked(), false);
        start({{QStringLiteral("show"), true}, {QStringLiteral("snap_to_grid"), true}});
        Choices old;
        DesktopPane oldPane(old);
        QCOMPARE(box(oldPane, QStringLiteral("Snap icons to grid"))->isChecked(), true);
    }

    void theyShowWhatIsChosen()
    {
        start({{QStringLiteral("show"), true}, {QStringLiteral("arrange_by"), QStringLiteral("grid")},
            {QStringLiteral("deselect_after_opening"), true}});
        Choices choices;
        DesktopPane pane(choices);
        QCOMPARE(box(pane, QStringLiteral("Snap icons to grid"))->isChecked(), true);
        QCOMPARE(box(pane, QStringLiteral("Deselect icons after opening"))->isChecked(), true);
    }

    // a config from before the choice leaves it out, and the shell hides the icons then
    void hidingWithWindowsIsOnUntilUnticked()
    {
        const QString words = QStringLiteral("Hide icons while a window is open");
        start({{QStringLiteral("show"), true}});
        Choices unset;
        DesktopPane unsetPane(unset);
        QCOMPARE(box(unsetPane, words)->isChecked(), true);
        box(unsetPane, words)->setChecked(false);
        QCOMPARE(chosen(unset, "hide_with_windows"), QVariant(false));

        start({{QStringLiteral("show"), true}, {QStringLiteral("hide_with_windows"), false}});
        Choices off;
        DesktopPane offPane(off);
        QCOMPARE(box(offPane, words)->isChecked(), false);
        box(offPane, words)->setChecked(true);
        QCOMPARE(chosen(off, "hide_with_windows"), QVariant(true));
    }

    void theyWaitForTheFilesToBeShown()
    {
        start({{QStringLiteral("show"), false}});
        Choices choices;
        DesktopPane pane(choices);
        QCheckBox* files = box(pane, QStringLiteral("Show the files of the Desktop folder"));
        QCOMPARE(box(pane, QStringLiteral("Snap icons to grid"))->isEnabled(), false);
        QCOMPARE(box(pane, QStringLiteral("Deselect icons after opening"))->isEnabled(), false);
        QCOMPARE(box(pane, QStringLiteral("Hide icons while a window is open"))->isEnabled(), false);
        files->setChecked(true);
        QCOMPARE(box(pane, QStringLiteral("Hide icons while a window is open"))->isEnabled(), true);
        QCOMPARE(box(pane, QStringLiteral("Snap icons to grid"))->isEnabled(), true);
        QCOMPARE(box(pane, QStringLiteral("Deselect icons after opening"))->isEnabled(), true);
    }

    void resettingThePaneTakesThemBack()
    {
        QStringList reset;
        for (const Choices::Key& key : pane_choices(QStringLiteral("desktop")))
        {
            reset << key.table + QLatin1Char('.') + key.key;
        }
        for (const char* key : {"arrange_by", "snap_to_grid", "order", "icon_size", "grid_spacing", "text_size",
                 "label_position", "label_align", "show_item_info", "show_icon_preview", "view_options_place"})
        {
            QVERIFY2(reset.contains(QStringLiteral("desktop_files.") + QLatin1String(key)), qPrintable(reset.join(' ')));
        }
        QVERIFY2(reset.contains(QStringLiteral("desktop_files.deselect_after_opening")), qPrintable(reset.join(' ')));
        QVERIFY2(reset.contains(QStringLiteral("desktop_files.hide_with_windows")), qPrintable(reset.join(' ')));
        QVERIFY2(reset.contains(QStringLiteral("panel.line_strength")), qPrintable(reset.join(' ')));
    }

    QSlider* lineSlider(QWidget& pane)
    {
        auto* found = pane.findChild<QSlider*>(QStringLiteral("menu_bar_line"));
        if (found == nullptr)
        {
            QTest::qFail("no slider named menu_bar_line", __FILE__, __LINE__);
        }
        return found;
    }

    // none to Mavericks' solid black, which is where it starts
    void theLineSliderStartsAtMavericks()
    {
        start({{QStringLiteral("show"), true}});
        Choices choices;
        DesktopPane pane(choices);
        QSlider* slider = lineSlider(pane);
        if (slider == nullptr)
        {
            return;
        }
        QCOMPARE(slider->minimum(), 0);
        QCOMPARE(slider->maximum(), 4);
        QCOMPARE(slider->value(), 4);
    }

    void movingTheLineSliderWritesTheStrength()
    {
        start({{QStringLiteral("show"), true}});
        Choices choices;
        DesktopPane pane(choices);
        QSlider* slider = lineSlider(pane);
        if (slider == nullptr)
        {
            return;
        }
        QVERIFY(slider->isEnabled());
        slider->setSliderDown(true);
        slider->setValue(2);
        slider->setSliderDown(false);
        QCOMPARE(choices.value(QStringLiteral("panel"), QStringLiteral("line_strength")), QVariant(0.5));
        slider->setSliderDown(true);
        slider->setValue(0);
        slider->setSliderDown(false);
        QCOMPARE(choices.value(QStringLiteral("panel"), QStringLiteral("line_strength")), QVariant(0.0));
    }

    void theLineSliderShowsAChosenStrength()
    {
        start({{QStringLiteral("show"), true}});
        Choices first;
        first.set(QStringLiteral("panel"), QStringLiteral("line_strength"), 0.5);
        Choices choices;
        DesktopPane pane(choices);
        QSlider* slider = lineSlider(pane);
        if (slider == nullptr)
        {
            return;
        }
        QCOMPARE(slider->value(), 2);
    }
};

QTEST_MAIN(TestDesktopPane)
#include "test-desktop-pane.moc"
