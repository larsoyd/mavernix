// every row of every settings pane is in the search's index, and a find opens where it is

#include <QtTest>

#include <QAbstractItemView>
#include <QCheckBox>
#include <QCompleter>
#include <QDialog>
#include <QJsonArray>
#include <QLabel>
#include <QLineEdit>
#include <QTabWidget>
#include <QTemporaryDir>

#include "choices.hpp"
#include "pane-resets.hpp"
#include "settings-index.hpp"
#include "settings-window.hpp"

// rows that are no settings, or stand for the same one as another row
static const QStringList not_settings = {QStringLiteral("Status:"), QStringLiteral("IP Address:"),
    QStringLiteral("Router:"), QStringLiteral("Login screen:"), QStringLiteral("from"), QStringLiteral("until"),
    QStringLiteral("These programs open by themselves when you log in. Untick one to keep it from opening."),
    QStringLiteral("Name:"), QStringLiteral("Glass:"), QStringLiteral("Lock:"), QStringLiteral("While dragging files:"),
    QStringLiteral("Clicking:"), QStringLiteral("Scrolling:"), QStringLiteral("Motion:"), QStringLiteral("Hidden programs:"), QStringLiteral("Attention:"),
    QStringLiteral("Open folders:"), QStringLiteral("On the left or right:"), QStringLiteral("Time options:"),
    QStringLiteral("Date options:"), QStringLiteral("Drawn in the desktop's look"), QStringLiteral("tray")};

class TestSettingsSearch : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;

    static QString plain(QString text)
    {
        return text.replace(QLatin1Char('\n'), QLatin1Char(' ')).replace(QStringLiteral("&&"), QStringLiteral("&"));
    }

    static QStringList panes()
    {
        QStringList names;
        for (const Setting& setting : all_settings())
        {
            if (!names.contains(QLatin1String(setting.pane)))
            {
                names << QLatin1String(setting.pane);
            }
        }
        return names;
    }

    static QStringList titles(const QList<FoundSetting>& found)
    {
        QStringList names;
        for (const FoundSetting& one : found)
        {
            names << one.pane + QStringLiteral(": ") + one.title;
        }
        return names;
    }

  private slots:
    void init()
    {
        QVERIFY(folder.isValid());
        const QString choices = folder.filePath(QStringLiteral("choices.json"));
        QFile::remove(choices);
        const QJsonArray bar{QStringLiteral("tray"), QStringLiteral("bluetooth"), QStringLiteral("network"),
            QStringLiteral("volume"), QStringLiteral("battery"), QStringLiteral("clock"), QStringLiteral("clipboard"),
            QStringLiteral("notifications")};
        const QJsonObject both{{QStringLiteral("panel"), true}, {QStringLiteral("dock"), true}};
        const QJsonObject config{{QStringLiteral("panel"), QJsonObject{{QStringLiteral("right"), bar}}},
            {QStringLiteral("blur"), both},
            {QStringLiteral("desktop_menus"), QJsonObject{{QStringLiteral("name"), QStringLiteral("Desktop")}}}};
        const QJsonObject side{{QStringLiteral("icon_shadow"), QJsonObject{{QStringLiteral("blur"), 3}}}};
        const QJsonObject theme{{QStringLiteral("dock"), QJsonObject{{QStringLiteral("side"), side}}}};
        const QJsonObject file{{QStringLiteral("config"), config}, {QStringLiteral("theme"), theme},
            {QStringLiteral("user_choices_file"), choices}};
        const QString path = folder.filePath(QStringLiteral("settings.json"));
        QFile settings_file(path);
        QVERIFY(settings_file.open(QIODevice::WriteOnly));
        settings_file.write(QJsonDocument(file).toJson());
        settings_file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
        // no program of this machine answers the panes, and one is installed
        qputenv("PATH", folder.path().toUtf8());
        qputenv("XDG_DATA_HOME", folder.path().toUtf8());
        QVERIFY(QDir(folder.path()).mkpath(QStringLiteral("applications")));
        QFile program(folder.filePath(QStringLiteral("applications/one.desktop")));
        QVERIFY(program.open(QIODevice::WriteOnly));
        program.write("[Desktop Entry]\nType=Application\nName=One\nExec=one\n");
    }

    void everyEntryOfTheIndexIsARowOfItsPane()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.makeEveryPane();
        QStringList missing;
        for (const Setting& setting : all_settings())
        {
            if (window.rowOf(QLatin1String(setting.pane), plain(QString::fromUtf8(setting.fallback))) == nullptr)
            {
                missing << QLatin1String(setting.pane) + QStringLiteral(": ") + QString::fromUtf8(setting.fallback);
            }
        }
        QVERIFY2(missing.isEmpty(), qPrintable(QStringLiteral("\n") + missing.join(QLatin1Char('\n'))));
    }

    // a box, or a label that ends in a colon, is a setting until somebody says it is none
    void everyRowOfAPaneIsInTheIndex()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.makeEveryPane();
        QStringList missing;
        QVERIFY(window.paneNames().size() > 20);
        for (const QString& name : window.paneNames())
        {
            QStringList known;
            for (const Setting& setting : all_settings())
            {
                if (name == QLatin1String(setting.pane))
                {
                    known << plain(QString::fromUtf8(setting.fallback));
                }
            }
            QWidget* pane = window.paneNamed(name);
            QVERIFY2(pane != nullptr, qPrintable(name));
            QStringList rows;
            for (const QCheckBox* box : pane->findChildren<QCheckBox*>())
            {
                rows << plain(box->text());
            }
            for (const QLabel* label : pane->findChildren<QLabel*>())
            {
                rows << (label->text().endsWith(QLatin1Char(':')) ? plain(label->text()) : QString());
            }
            for (const QString& row : rows)
            {
                if (!row.isEmpty() && !known.contains(row) && !not_settings.contains(row))
                {
                    missing << name + QStringLiteral(": ") + row;
                }
            }
        }
        QVERIFY2(missing.isEmpty(), qPrintable(QStringLiteral("\n") + missing.join(QLatin1Char('\n'))));
    }

    void whatWasInTheDockPaneIsFoundByAWordOfIt_data()
    {
        QTest::addColumn<QString>("typed");
        QTest::addColumn<QString>("found");
        const auto row = [](const char* typed, const char* found) {
            QTest::newRow(typed) << QString::fromUtf8(typed) << QString::fromUtf8(found);
        };
        row("size", "dock: Dock size");
        row("magnif", "dock: Magnification");
        row("position on", "dock: Position on screen");
        row("outermost", "dock: Put a side dock on the outermost display");
        row("icon shadow", "dock: Side icon shadow");
        row("hide and show", "dock: Automatically hide and show the Dock");
        row("click the front", "dock: Click the front program's icon to minimize its window");
        row("into application", "dock: Minimize windows into application icon");
        row("categories", "icons: Show categories as folders in the app grid");
        row("reflect windows", "dock: Reflect windows in the Dock's glass");
        row("reflections", "dock: Strength of the Dock’s reflections");
        row("blur behind", "dock: Blur behind the Dock");
        // by the row's words where the find has a name of its own
        row("blur, menu", "dock: Strength of the blur");
        row("banner", "notifications: Notification banners stay");
        // by what else it is called
        row("autohide", "dock: Automatically hide and show the Dock");
        row("genie", "dock: Minimize windows using");
        row("wallpaper", "desktop: Desktop picture");
    }

    void whatWasInTheDockPaneIsFoundByAWordOfIt()
    {
        QFETCH(QString, typed);
        QFETCH(QString, found);
        const QStringList names = titles(find_settings({}, panes(), typed));
        QVERIFY2(names.contains(found), qPrintable(typed + QStringLiteral(" gave ") + names.join(QStringLiteral(", "))));
    }

    void theBestMatchComesFirst()
    {
        // begins with it, then a word of it does, then it is inside one, then only another name for it
        QCOMPARE(titles(find_settings({}, panes(), QStringLiteral("magn"))).first(), QStringLiteral("dock: Magnification"));
        const QStringList names = titles(find_settings({}, panes(), QStringLiteral("lock")));
        QVERIFY2(names.indexOf(QStringLiteral("login: Lock screen style")) < names.indexOf(QStringLiteral("dock: Blur behind the Dock"))
                || !names.contains(QStringLiteral("dock: Blur behind the Dock")), qPrintable(names.join(QStringLiteral(", "))));
        QVERIFY(find_settings({}, panes(), QString()).isEmpty());
        QVERIFY(find_settings({}, panes(), QStringLiteral("  ")).isEmpty());
        QVERIFY(find_settings({}, panes(), QStringLiteral("zzzz")).isEmpty());
        // another name is found from the beginning of its words only
        QVERIFY(!find_settings({}, panes(), QStringLiteral("wallp")).isEmpty());
        QVERIFY(find_settings({}, panes(), QStringLiteral("allpaper")).isEmpty());
    }

    void aPaneThatIsNotShownHasNoFinds()
    {
        QVERIFY(find_settings({}, {QStringLiteral("dock")}, QStringLiteral("banner")).isEmpty());
        QVERIFY(!find_settings({}, {QStringLiteral("notifications")}, QStringLiteral("banner")).isEmpty());
    }

    void theDesktopsOwnWordsAreSearchedAndShown()
    {
        const QVariantMap words{{QStringLiteral("dock_side_shadow"), QStringLiteral("Dark under\nside icons:")},
            {QStringLiteral("dock_size_found"), QStringLiteral("How big the icons are")}};
        const QList<FoundSetting> found = find_settings(words, panes(), QStringLiteral("under side"));
        QCOMPARE(titles(found), QStringList{QStringLiteral("dock: Dark under side icons")});
        QCOMPARE(found.first().row, QStringLiteral("Dark under side icons:"));
        QVERIFY(find_settings(words, panes(), QStringLiteral("icon shadow")).isEmpty());
        QCOMPARE(titles(find_settings(words, panes(), QStringLiteral("how big"))),
            QStringList{QStringLiteral("dock: How big the icons are")});
    }

    // a row that this desktop or machine lacks is not offered
    void onlyWhatIsThereIsFound()
    {
        Choices choices;
        QVERIFY(has_what_it_needs(choices, QString(), 1));
        QVERIFY(has_what_it_needs(choices, QStringLiteral("bar battery"), 1));
        QVERIFY(!has_what_it_needs(choices, QStringLiteral("bar load"), 1));
        QVERIFY(!has_what_it_needs(choices, QStringLiteral("screens"), 1));
        QVERIFY(has_what_it_needs(choices, QStringLiteral("screens"), 2));
        QVERIFY(has_what_it_needs(choices, QStringLiteral("blur.dock"), 1));
        QVERIFY(!has_what_it_needs(choices, QStringLiteral("blur.nothing"), 1));
        QVERIFY(has_what_it_needs(choices, QStringLiteral("blur.nothing blur.dock"), 1));
        QVERIFY(has_what_it_needs(choices, QStringLiteral("desktop_menus.name"), 1));
        choices.set(QStringLiteral("blur"), QStringLiteral("dock"), false);
        QVERIFY(!has_what_it_needs(choices, QStringLiteral("blur.dock"), 1));

        const auto lacks = [](const QString& needs) { return needs.isEmpty(); };
        QVERIFY(!find_settings({}, panes(), QStringLiteral("battery status")).isEmpty());
        QVERIFY(find_settings({}, panes(), QStringLiteral("battery status"), lacks).isEmpty());
        QVERIFY(!find_settings({}, panes(), QStringLiteral("magnification"), lacks).isEmpty());
    }

    // the two rows of the schedule are one find
    void rowsOfOneThingAreOneFind()
    {
        const QStringList names = titles(find_settings({}, panes(), QStringLiteral("theme at night")));
        QCOMPARE(names, QStringList{QStringLiteral("general: Theme at night")});
    }

    void aFindOpensItsTabAndItsSheet()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        window.showSetting(QStringLiteral("dock"), QStringLiteral("Reflections:"));
        QCOMPARE(window.shownPlace(), QStringLiteral("dock"));
        auto* tabs = window.paneNamed(QStringLiteral("dock"))->findChild<QTabWidget*>();
        QWidget* row = window.rowOf(QStringLiteral("dock"), QStringLiteral("Reflections:"));
        QVERIFY(row != nullptr && tabs->currentWidget()->isAncestorOf(row));
        QVERIFY(row->isVisible());
        window.showSetting(QStringLiteral("dock"), QStringLiteral("Size:"));
        QCOMPARE(tabs->currentIndex(), 0);

        window.showSetting(QStringLiteral("dock"), QStringLiteral("Wait before showing:"));
        QWidget* inside = window.rowOf(QStringLiteral("dock"), QStringLiteral("Wait before showing:"));
        auto* sheet = qobject_cast<QDialog*>(inside->window());
        QVERIFY(sheet != nullptr && sheet->isVisible());
        QCOMPARE(tabs->currentIndex(), 0);
        sheet->close();

        // a tab found by its own name
        window.showSetting(QStringLiteral("keyboard"), QStringLiteral("Input Sources"));
        QCOMPARE(window.findChild<QTabWidget*>(QStringLiteral("keyboard_tabs"))->currentIndex(), 1);
    }

    void aRowThatIsNotThereOpensItsPaneAllTheSame()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        window.showSetting(QStringLiteral("dock"), QStringLiteral("No such row"));
        QCOMPARE(window.shownPlace(), QStringLiteral("dock"));
        window.showSetting(QStringLiteral("nowhere"), QStringLiteral("Size:"));
        QCOMPARE(window.shownPlace(), QStringLiteral("dock"));
    }

    void typingListsFindsAndReturnOpensTheFirst()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        auto* field = window.findChild<QLineEdit*>();
        field->setFocus();
        QTest::keyClicks(field, QStringLiteral("banner"));
        auto* list = window.findChild<QCompleter*>();
        QVERIFY(list != nullptr);
        QCOMPARE(list->completionModel()->rowCount(), 1);
        QCOMPARE(list->completionModel()->index(0, 0).data().toString(), QStringLiteral("Notification banners stay"));
        QCOMPARE(window.shownPlace(), QStringLiteral("overview"));
        // an open list has the keyboard
        QTest::keyClick(list->popup(), Qt::Key_Return);
        QCOMPARE(window.shownPlace(), QStringLiteral("notifications"));
        QCOMPARE(field->text(), QString());
        // a pane's own name still opens the pane, and one of its other names too
        for (const auto& [typed, pane] : {std::pair{"mouse", "mouse"}, std::pair{"wlan", "network"}})
        {
            QTest::keyClicks(field, QLatin1String(typed));
            QCOMPARE(window.shownPlace(), QStringLiteral("overview"));
            QTest::keyClick(list->popup(), Qt::Key_Return);
            QCOMPARE(window.shownPlace(), QLatin1String(pane));
        }
        // with the list shut the field opens the first itself
        QTest::keyClicks(field, QStringLiteral("banner"));
        list->popup()->hide();
        QTest::keyClick(field, Qt::Key_Return);
        QCOMPARE(window.shownPlace(), QStringLiteral("notifications"));
    }

    void returnOpensThePickedFindAndNotTheFirst()
    {
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        auto* field = window.findChild<QLineEdit*>();
        field->setFocus();
        QTest::keyClicks(field, QStringLiteral("dock"));
        auto* list = window.findChild<QCompleter*>();
        QVERIFY(list->popup()->isVisible());
        // the first is the pane itself, the third a row in one of its sheets
        for (int row = 0; row < 3; row++)
        {
            QTest::keyClick(list->popup(), Qt::Key_Down);
        }
        QCOMPARE(list->popup()->currentIndex().data().toString(), QStringLiteral("Dock along the edge"));
        QTest::keyClick(list->popup(), Qt::Key_Return);
        QCOMPARE(window.shownPlace(), QStringLiteral("dock"));
        QVERIFY(!list->popup()->isVisible());
        QWidget* row = window.rowOf(QStringLiteral("dock"), QStringLiteral("Along the edge:"));
        QVERIFY(row != nullptr && row->window()->isVisible());
        QCOMPARE(field->text(), QString());
    }

    // typing brings the first page back at its own height, with the page motion too
    void typingInAPaneBringsTheWholeFirstPageBack_data()
    {
        QTest::addColumn<bool>("moves");
        QTest::newRow("at once") << false;
        QTest::newRow("with the motion") << true;
    }

    void typingInAPaneBringsTheWholeFirstPageBack()
    {
        QFETCH(bool, moves);
        if (moves)
        {
            QFile file(folder.filePath(QStringLiteral("settings.json")));
            QVERIFY(file.open(QIODevice::ReadWrite));
            QJsonObject settings = QJsonDocument::fromJson(file.readAll()).object();
            settings[QStringLiteral("theme")] = QJsonObject{{QStringLiteral("animation"),
                QJsonObject{{QStringLiteral("settings_page"),
                    QJsonObject{{QStringLiteral("kind"), QStringLiteral("resize")}, {QStringLiteral("duration_ms"), 120}}}}}};
            file.resize(0);
            file.write(QJsonDocument(settings).toJson());
        }
        Choices choices;
        SettingsWindow window(choices);
        window.show();
        const int whole = window.height();
        window.showPane(QStringLiteral("notifications"));
        QTRY_VERIFY(window.height() < whole);
        QTest::qWait(250);
        auto* field = window.findChild<QLineEdit*>();
        field->setFocus();
        QTest::keyClicks(field, QStringLiteral("dock"));
        QTRY_COMPARE_WITH_TIMEOUT(window.height(), whole, 1500);
    }

    void whatMovedIsResetWhereItIsShown()
    {
        const auto keys = [](const char* pane) {
            QStringList names;
            for (const Choices::Key& key : pane_choices(QLatin1String(pane)))
            {
                names << key.table + QLatin1Char('.') + key.key;
            }
            return names;
        };
        const QStringList dock = keys("dock");
        for (const auto& [pane, key] : {std::pair{"general", "panel.hidden"}, std::pair{"datetime", "panel.clock_format"},
                 std::pair{"desktop", "blur.menu_bar"}, std::pair{"icons", "app_grid.categories"},
                 std::pair{"notifications", "notifications.banner_seconds"}})
        {
            QVERIFY2(!dock.contains(QLatin1String(key)), key);
            QVERIFY2(keys(pane).contains(QLatin1String(key)), key);
        }
        for (const char* key : {"icon_size", "largest_icon_size", "magnification", "autohide", "position", "side_screen",
                 "side_icon_shadow", "click_minimizes", "minimize_into_app_icon", "window_reflections",
                 "window_reflection_opacity", "minimize_effect", "launch_animation", "indicators", "pinning",
                 "autohide_delay_ms", "autohide_time", "menu_hold_ms", "space_springs", "spring_every_icon",
                 "scroll_opens", "slow_motion", "mark_pointed", "lock_size", "lock_contents", "lock_position"})
        {
            QVERIFY2(dock.contains(QStringLiteral("dock.") + QLatin1String(key)), key);
        }
        QVERIFY(dock.contains(QStringLiteral("blur.dock_shelf")) && dock.contains(QStringLiteral("blur.offset")));
    }
};

QTEST_MAIN(TestSettingsSearch)
#include "test-settings-search.moc"
