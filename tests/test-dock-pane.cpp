#include <QtTest>

#include <QCheckBox>
#include <QComboBox>
#include <QDialog>
#include <QDialogButtonBox>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPushButton>
#include <QRadioButton>
#include <QSlider>
#include <QTabWidget>
#include <QTemporaryDir>

#include "choices.hpp"
#include "dock-pane.hpp"
#include "pane-resets.hpp"

class TestDockPane : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;
    // a missing control fails the test and hands back a stand-in, so later steps cannot crash
    QRadioButton missing_button;

    void start(bool side_shadow_in_theme = true)
    {
        QFile::remove(folder.filePath(QStringLiteral("choices.json")));
        QJsonObject dock;
        dock[QStringLiteral("position")] = QStringLiteral("bottom");
        dock[QStringLiteral("side_screen")] = QStringLiteral("main");
        dock[QStringLiteral("side_icon_shadow")] = 0.22;
        QJsonObject config;
        config[QStringLiteral("dock")] = dock;
        QJsonObject settings;
        settings[QStringLiteral("config")] = config;
        settings[QStringLiteral("default_config")] = config;
        QJsonObject theme{{QStringLiteral("animation"),
            QJsonObject{{QStringLiteral("minimize"), QJsonObject{{QStringLiteral("kind"), QStringLiteral("scale")}}},
                {QStringLiteral("dock_hide"), QJsonObject{{QStringLiteral("show_delay_ms"), 100}}}}}};
        if (side_shadow_in_theme)
        {
            QJsonObject shadow;
            shadow[QStringLiteral("color")] = QStringLiteral("#000000");
            shadow[QStringLiteral("blur")] = 3;
            QJsonObject side;
            side[QStringLiteral("icon_shadow")] = shadow;
            QJsonObject dock_looks;
            dock_looks[QStringLiteral("side")] = side;
            theme[QStringLiteral("dock")] = dock_looks;
        }
        settings[QStringLiteral("theme")] = theme;
        settings[QStringLiteral("user_choices_file")] = folder.filePath(QStringLiteral("choices.json"));
        const QString path = folder.filePath(QStringLiteral("settings.json"));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(QJsonDocument(settings).toJson());
        file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
    }

    QRadioButton* button(QWidget& pane, const QString& words)
    {
        for (QRadioButton* found : pane.findChildren<QRadioButton*>())
        {
            if (found->text() == words)
            {
                return found;
            }
        }
        QTest::qFail(qPrintable(QStringLiteral("no button reads \"%1\"").arg(words)), __FILE__, __LINE__);
        return &missing_button;
    }

    QCheckBox missing_check;

    QCheckBox* check(QWidget& pane, const QString& words)
    {
        for (QCheckBox* found : pane.findChildren<QCheckBox*>())
        {
            if (found->text() == words)
            {
                return found;
            }
        }
        QTest::qFail(qPrintable(QStringLiteral("no check reads \"%1\"").arg(words)), __FILE__, __LINE__);
        return &missing_check;
    }

    QCheckBox* outermost(QWidget& pane)
    {
        return check(pane, QStringLiteral("Put a side dock on the outermost display"));
    }

    QSlider missing_slider;

    QSlider* sideShadow(QWidget& pane)
    {
        auto* found = pane.findChild<QSlider*>(QStringLiteral("side_icon_shadow"));
        if (found == nullptr)
        {
            QTest::qFail("no side icon shadow slider", __FILE__, __LINE__);
            return &missing_slider;
        }
        return found;
    }

  private slots:
    void theDockStartsAtTheBottom()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        QCOMPARE(button(pane, QStringLiteral("Bottom"))->isChecked(), true);
        QCOMPARE(button(pane, QStringLiteral("Left"))->isChecked(), false);
        QCOMPARE(button(pane, QStringLiteral("Right"))->isChecked(), false);
    }

    void choosingASideWritesIt()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        button(pane, QStringLiteral("Left"))->click();
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("position")).toString(), QStringLiteral("left"));
        button(pane, QStringLiteral("Right"))->click();
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("position")).toString(), QStringLiteral("right"));
    }

    // the dock's own menu changes it too while the pane is open
    void theRowFollowsTheFile()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        Choices other;
        other.set(QStringLiteral("dock"), QStringLiteral("position"), QStringLiteral("right"));
        QTRY_VERIFY_WITH_TIMEOUT(button(pane, QStringLiteral("Right"))->isChecked(), 3000);
    }

    void aSideDockStaysOnTheMainDisplayAtFirst()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        QCOMPARE(outermost(pane)->isChecked(), false);
        QCOMPARE(outermost(pane)->isEnabled(), false);
        button(pane, QStringLiteral("Right"))->click();
        QCOMPARE(outermost(pane)->isEnabled(), true);
        outermost(pane)->click();
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("side_screen")).toString(),
            QStringLiteral("outermost"));
        outermost(pane)->click();
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("side_screen")).toString(), QStringLiteral("main"));
        button(pane, QStringLiteral("Bottom"))->click();
        QCOMPARE(outermost(pane)->isEnabled(), false);
    }

    void theOutermostCheckFollowsTheFile()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        Choices other;
        other.set(QStringLiteral("dock"), QStringLiteral("side_screen"), QStringLiteral("outermost"));
        QTRY_VERIFY_WITH_TIMEOUT(outermost(pane)->isChecked(), 3000);
    }

    void theSideShadowStartsAtItsDefaultAndOnlyForASide()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        QSlider* slider = sideShadow(pane);
        QCOMPARE(slider->value(), 3);
        QCOMPARE(slider->isEnabled(), false);
        button(pane, QStringLiteral("Left"))->click();
        QCOMPARE(slider->isEnabled(), true);
        button(pane, QStringLiteral("Bottom"))->click();
        QCOMPARE(slider->isEnabled(), false);
    }

    void movingTheSideShadowWritesItsStrength()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        button(pane, QStringLiteral("Right"))->click();
        QSlider* slider = sideShadow(pane);
        slider->setValue(0);
        emit slider->sliderReleased();
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("side_icon_shadow")).toDouble(), 0.0);
        slider->setValue(slider->maximum());
        emit slider->sliderReleased();
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("side_icon_shadow")).toDouble(), 0.4);
    }

    void aSideDockChosenElsewhereEnablesTheShadow()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        Choices other;
        other.set(QStringLiteral("dock"), QStringLiteral("position"), QStringLiteral("left"));
        QTRY_VERIFY_WITH_TIMEOUT(sideShadow(pane)->isEnabled(), 3000);
    }

    void aThemeWithoutASideShadowHasNoSlider()
    {
        start(false);
        Choices choices;
        DockPane pane(choices);
        QCOMPARE(sideShadow(pane)->isVisibleTo(sideShadow(pane)->window()), false);
        start();
        Choices themed;
        DockPane themed_pane(themed);
        QCOMPARE(sideShadow(themed_pane)->isVisibleTo(sideShadow(themed_pane)->window()), true);
    }

    void resettingThePaneTakesItBack()
    {
        QStringList reset;
        for (const Choices::Key& key : pane_choices(QStringLiteral("dock")))
        {
            reset << key.table + QLatin1Char('.') + key.key;
        }
        QVERIFY2(reset.contains(QStringLiteral("dock.position")), qPrintable(reset.join(' ')));
        QVERIFY2(reset.contains(QStringLiteral("dock.side_screen")), qPrintable(reset.join(' ')));
        QVERIFY2(reset.contains(QStringLiteral("dock.side_icon_shadow")), qPrintable(reset.join(' ')));
    }

    // every box of a key, as it stands where nobody chose and what a click writes
    void aBoxStartsAsTheDockBehavesAndWritesItsKey_data()
    {
        QTest::addColumn<QString>("words");
        QTest::addColumn<QString>("key");
        QTest::addColumn<bool>("at_first");
        const auto row = [](const char* words, const char* key, bool at_first) {
            QTest::newRow(key) << QString::fromUtf8(words) << QString::fromLatin1(key) << at_first;
        };
        row("Magnification:", "magnification", false);
        row("Minimize windows into application icon", "minimize_into_app_icon", false);
        row("Animate opening applications", "launch_animation", true);
        row("Show indicator lights for open applications", "indicators", true);
        row("Automatically hide and show the Dock", "autohide", false);
        row("Click the front program's icon to minimize its window", "click_minimizes", false);
        row("Hide all other programs when one is clicked", "single_program", false);
        row("Show their icons dimmed", "dim_hidden", false);
        row("Bounce the icon of a program that wants it", "attention_bounce", true);
        row("Scroll on an icon to open it", "scroll_opens", false);
        row("Space opens the icon under the pointer", "space_springs", true);
        row("Open every icon they rest on, not only folders", "spring_every_icon", false);
        row("Size", "lock_size", false);
        row("Contents", "lock_contents", false);
        row("Position", "lock_position", false);
        row("Reflect windows in the Dock's glass", "window_reflections", false);
        row("Hold Shift for slow motion", "slow_motion", false);
        row("Mark the item under the pointer", "mark_pointed", false);
    }

    void aBoxStartsAsTheDockBehavesAndWritesItsKey()
    {
        QFETCH(QString, words);
        QFETCH(QString, key);
        QFETCH(bool, at_first);
        start();
        Choices choices;
        DockPane pane(choices);
        QCOMPARE(check(pane, words)->isChecked(), at_first);
        check(pane, words)->click();
        QCOMPARE(choices.value(QStringLiteral("dock"), key), QVariant(!at_first));
        check(pane, words)->click();
        QCOMPARE(choices.value(QStringLiteral("dock"), key), QVariant(at_first));
        // and it shows what another program writes
        Choices other;
        other.set(QStringLiteral("dock"), key, !at_first);
        QTRY_COMPARE_WITH_TIMEOUT(check(pane, words)->isChecked(), !at_first, 3000);
    }

    void theMinimizeEffectIsTheThemesUntilOneIsPicked()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        auto* effects = pane.findChild<QComboBox*>();
        QVERIFY(effects != nullptr);
        QCOMPARE(effects->currentText(), QStringLiteral("Scale effect"));
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("minimize_effect")).isValid(), false);
        effects->setCurrentIndex(2);
        emit effects->activated(2);
        QCOMPARE(effects->currentText(), QStringLiteral("Suck effect"));
        QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("minimize_effect")).toString(), QStringLiteral("suck"));
        DockPane again(choices);
        QCOMPARE(again.findChild<QComboBox*>()->currentText(), QStringLiteral("Suck effect"));
    }

    void theRowStandsInTheMiddleUntilItIsPinned()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        QCOMPARE(button(pane, QStringLiteral("Middle"))->isChecked(), true);
        for (const auto& [words, name] : {std::pair{"Start", "start"}, std::pair{"End", "end"}, std::pair{"Middle", "middle"}})
        {
            button(pane, QLatin1String(words))->click();
            QCOMPARE(choices.value(QStringLiteral("dock"), QStringLiteral("pinning")).toString(), QLatin1String(name));
        }
        // a second set of buttons beside the screen's sides
        QCOMPARE(button(pane, QStringLiteral("Bottom"))->isChecked(), true);
    }

    void aSliderStandsAtWhatTheDockDoesAndWritesItsStops_data()
    {
        QTest::addColumn<QString>("name");
        QTest::addColumn<int>("at_first");
        QTest::addColumn<double>("least");
        QTest::addColumn<double>("most");
        QTest::newRow("hold") << QStringLiteral("menu_hold_ms") << 2 << 200.0 << 1500.0;
        // the theme here waits 100 ms
        QTest::newRow("wait") << QStringLiteral("autohide_delay_ms") << 1 << 0.0 << 1200.0;
        // from slow to at once
        QTest::newRow("slide") << QStringLiteral("autohide_time") << 2 << 3.0 << 0.0;
    }

    void aSliderStandsAtWhatTheDockDoesAndWritesItsStops()
    {
        QFETCH(QString, name);
        QFETCH(int, at_first);
        QFETCH(double, least);
        QFETCH(double, most);
        start();
        Choices choices;
        DockPane pane(choices);
        auto* slider = pane.findChild<QSlider*>(name);
        QVERIFY(slider != nullptr);
        QCOMPARE(slider->value(), at_first);
        slider->setValue(0);
        emit slider->sliderReleased();
        QCOMPARE(choices.value(QStringLiteral("dock"), name).toDouble(), least);
        slider->setValue(slider->maximum());
        emit slider->sliderReleased();
        QCOMPARE(choices.value(QStringLiteral("dock"), name).toDouble(), most);
    }

    void whatIsLockedCannotBeChangedHereEither()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        auto* size = pane.findChild<QSlider*>(QStringLiteral("icon_size"));
        QVERIFY(size != nullptr);
        QVERIFY(size->isEnabled());
        check(pane, QStringLiteral("Size"))->click();
        QVERIFY(!size->isEnabled());
        QVERIFY(button(pane, QStringLiteral("Left"))->isEnabled());
        check(pane, QStringLiteral("Size"))->click();
        check(pane, QStringLiteral("Position"))->click();
        QVERIFY(size->isEnabled());
        QVERIFY(!button(pane, QStringLiteral("Left"))->isEnabled());
        QVERIFY(!button(pane, QStringLiteral("Start"))->isEnabled());
        check(pane, QStringLiteral("Position"))->click();
        QVERIFY(button(pane, QStringLiteral("Left"))->isEnabled());
    }

    void whatHangsOnASwitchWaitsForIt()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        auto* strength = pane.findChild<QSlider*>(QStringLiteral("window_reflection_opacity"));
        auto* largest = pane.findChild<QSlider*>(QStringLiteral("largest_icon_size"));
        QVERIFY(strength != nullptr && largest != nullptr);
        QVERIFY(!strength->isEnabled() && !largest->isEnabled());
        check(pane, QStringLiteral("Reflect windows in the Dock's glass"))->click();
        check(pane, QStringLiteral("Magnification:"))->click();
        QVERIFY(strength->isEnabled() && largest->isEnabled());
        Choices other;
        other.set(QStringLiteral("dock"), QStringLiteral("window_reflections"), false);
        QTRY_VERIFY_WITH_TIMEOUT(!strength->isEnabled(), 3000);
    }

    void thePaneIsFourTabsAndTwoSheets()
    {
        start();
        Choices choices;
        DockPane pane(choices);
        auto* tabs = pane.findChild<QTabWidget*>();
        QVERIFY(tabs != nullptr);
        QCOMPARE(tabs->count(), 4);
        QCOMPARE(pane.findChildren<QDialog*>().size(), 2);
        pane.show();
        for (QDialog* sheet : pane.findChildren<QDialog*>())
        {
            QVERIFY(!sheet->isVisible());
        }
        int opened = 0;
        for (QPushButton* options : pane.findChildren<QPushButton*>())
        {
            if (options->text() != QStringLiteral("Options…"))
            {
                continue;
            }
            options->click();
            QDialog* open = nullptr;
            for (QDialog* sheet : pane.findChildren<QDialog*>())
            {
                open = sheet->isVisible() ? sheet : open;
            }
            QVERIFY(open != nullptr);
            opened++;
            open->findChild<QDialogButtonBox*>()->button(QDialogButtonBox::Close)->click();
            QVERIFY(!open->isVisible());
        }
        QCOMPARE(opened, 2);
    }
};

QTEST_MAIN(TestDockPane)
#include "test-dock-pane.moc"
