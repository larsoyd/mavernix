// the Default Apps pane names each program once, and picks the terminal the session opens

#include <QtTest>

#include <QComboBox>
#include <QDir>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryDir>

#include "choices.hpp"
#include "defaults-pane.hpp"

class TestDefaultsPane : public QObject
{
    Q_OBJECT

    QTemporaryDir folder;

    void write(const QString& name, const QByteArray& text)
    {
        const QString path = folder.filePath(name);
        QVERIFY(QDir().mkpath(QFileInfo(path).path()));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        QCOMPARE(file.write(text), text.size());
    }

    void write_entry(const QByteArray& id, const QByteArray& name, const QByteArray& command, const QByteArray& more)
    {
        write(QStringLiteral("data/applications/") + QString::fromUtf8(id),
            "[Desktop Entry]\nType=Application\nName=" + name + "\nExec=" + command + "\n" + more);
    }

    void terminal_is(const QJsonValue& entry)
    {
        const QJsonObject held{{QStringLiteral("commands"), QJsonObject{{QStringLiteral("terminal"), entry}}}};
        write(QStringLiteral("choices.json"), QJsonDocument(held).toJson());
    }

    static QJsonObject runs(const QStringList& run)
    {
        return {{QStringLiteral("key"), QStringLiteral("<super> KEY_T")},
            {QStringLiteral("run"), QJsonArray::fromStringList(run)}};
    }

    QJsonObject kept_terminal() const
    {
        QFile file(folder.filePath(QStringLiteral("choices.json")));
        if (!file.open(QIODevice::ReadOnly))
        {
            return {};
        }
        const QJsonObject held = QJsonDocument::fromJson(file.readAll()).object();
        return held.value(QStringLiteral("commands")).toObject().value(QStringLiteral("terminal")).toObject();
    }

    static QComboBox* list_of(QWidget& pane, const char* name) { return pane.findChild<QComboBox*>(QLatin1String(name)); }

    static QStringList names_in(const QComboBox* list)
    {
        QStringList names;
        for (int index = 0; index < list->count(); index++)
        {
            names << list->itemText(index);
        }
        return names;
    }

    QString write_picture(const QString& name, const QColor& colour)
    {
        const QString path = folder.filePath(name);
        QDir().mkpath(QFileInfo(path).path());
        QImage picture(16, 16, QImage::Format_ARGB32);
        picture.fill(colour);
        picture.save(path);
        return path;
    }

    static QColor colour_of(const QComboBox* list, const QString& name)
    {
        const QImage picture = list->itemIcon(list->findText(name)).pixmap(16, 16).toImage();
        return picture.isNull() ? QColor() : picture.pixelColor(8, 8);
    }

    static void pick(QComboBox* list, const QString& name)
    {
        const int index = list->findText(name);
        QVERIFY2(index >= 0, qPrintable(name + QStringLiteral(" is not in the list")));
        list->setCurrentIndex(index);
        emit list->activated(index);
    }

  private slots:
    void initTestCase()
    {
        QVERIFY(folder.isValid());
        qputenv("HOME", folder.path().toUtf8());
        qputenv("XDG_DATA_HOME", folder.filePath(QStringLiteral("data")).toUtf8());
        qputenv("XDG_DATA_DIRS", folder.filePath(QStringLiteral("none")).toUtf8());
        qputenv("XDG_CONFIG_HOME", folder.filePath(QStringLiteral("config")).toUtf8());
        qputenv("XDG_CONFIG_DIRS", folder.filePath(QStringLiteral("none")).toUtf8());
        qputenv("PATH", folder.filePath(QStringLiteral("bin")).toUtf8());
        qunsetenv("XDG_CURRENT_DESKTOP");

        // as Chrome, Thunderbird and kitty install or leave them
        const QByteArray web = "MimeType=x-scheme-handler/https;\n";
        const QByteArray mail = "MimeType=x-scheme-handler/mailto;\n";
        const QByteArray folders = "MimeType=inode/directory;\n";
        const QByteArray hidden = "NoDisplay=true\n";
        const QByteArray terminal = "Categories=System;TerminalEmulator;\n";
        write_entry("google-chrome.desktop", "Google Chrome", "true %U", web);
        write_entry("com.google.Chrome.desktop", "Google Chrome", "true %U", web + hidden);
        write_entry("firefox.desktop", "Firefox", "true %u", web);
        write_entry("firefox-other.desktop", "Firefox", "true --other %u", web);
        write_entry("org.mozilla.Thunderbird.desktop", "Thunderbird", "true %u", mail);
        write_entry("userapp-Thunderbird-A.desktop", "Thunderbird", "/bin/true %u", mail + hidden);
        write_entry("userapp-Mailer-A.desktop", "Mailer", "true %u", mail + hidden);
        write_entry("userapp-Mailer-B.desktop", "Mailer", "true %u", mail + hidden);
        write_entry("files.desktop", "Files", "true %u",
            folders + "Icon=" + write_picture(QStringLiteral("own.png"), Qt::blue).toUtf8() + "\n");
        write_entry("url-launcher.desktop", "URL Launcher", "true +open %U", folders + hidden + terminal);
        write_entry("foot.desktop", "Foot", "foot", terminal + "Icon=in-another-theme\n");
        write_entry("foot-server.desktop", "Foot Server", "foot --server", terminal);
        write_entry("alacritty.desktop", "Alacritty", "through-tunnel alacritty", terminal);
        write_entry("konsole.desktop", "Konsole", "env \"A=b c\" konsole %U",
            "Categories=Qt;KDE;System;TerminalEmulator;\n");
        write_entry("editor.desktop", "Editor", "editor", "Categories=Utility;\n");
        write(QStringLiteral("data/applications/mimeinfo.cache"),
            "[MIME Cache]\n"
            "x-scheme-handler/https=com.google.Chrome.desktop;google-chrome.desktop;firefox.desktop;"
            "firefox-other.desktop;\n"
            "x-scheme-handler/mailto=userapp-Thunderbird-A.desktop;org.mozilla.Thunderbird.desktop;"
            "userapp-Mailer-A.desktop;userapp-Mailer-B.desktop;\n"
            "inode/directory=files.desktop;url-launcher.desktop;\n");
        for (const char* program : {"bin/true", "bin/foot", "bin/through-tunnel", "bin/env", "bin/editor"})
        {
            write(QLatin1String(program), "#!/bin/sh\n");
            QVERIFY(QFile::setPermissions(folder.filePath(QLatin1String(program)),
                QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner));
        }
        write(QStringLiteral("icons/small/index.theme"),
            "[Icon Theme]\nName=small\nDirectories=16x16/apps\n[16x16/apps]\nSize=16\nType=Fixed\n");
        write_picture(QStringLiteral("icons/small/16x16/apps/application-x-executable.png"), Qt::green);
        write_picture(QStringLiteral("icons/small/16x16/apps/of-the-theme.png"), Qt::yellow);
        QIcon::setThemeSearchPaths({folder.filePath(QStringLiteral("icons"))});
        QIcon::setThemeName(QStringLiteral("small"));
        write(QStringLiteral("config/mimeapps.list"),
            "[Default Applications]\n"
            "x-scheme-handler/https=google-chrome.desktop;\n"
            "x-scheme-handler/mailto=userapp-Thunderbird-A.desktop;\n");

        const QJsonObject commands{{QStringLiteral("terminal"), runs({QStringLiteral("foot")})}};
        const QJsonObject config{{QStringLiteral("commands"), commands}};
        const QJsonObject settings{{QStringLiteral("config"), config}, {QStringLiteral("default_config"), config},
            {QStringLiteral("user_choices_file"), folder.filePath(QStringLiteral("choices.json"))}};
        write(QStringLiteral("settings.json"), QJsonDocument(settings).toJson());
        qputenv("DESKTOP_SHELL_SETTINGS", folder.filePath(QStringLiteral("settings.json")).toUtf8());
    }

    void cleanup() { QFile::remove(folder.filePath(QStringLiteral("choices.json"))); }

    void a_hidden_twin_is_not_listed_beside_the_program()
    {
        Choices choices;
        DefaultsPane pane(choices);
        const QComboBox* web = list_of(pane, "web");
        QVERIFY2(web, "the pane has no list of web browsers");
        // two shown entries are two installs, both in the menus as well
        QCOMPARE(names_in(web),
            QStringList({QStringLiteral("Firefox"), QStringLiteral("Firefox"), QStringLiteral("Google Chrome")}));
        QCOMPARE(web->currentText(), QStringLiteral("Google Chrome"));
        QCOMPARE(web->currentData().toString(), QStringLiteral("google-chrome.desktop"));
    }

    void a_usual_program_set_through_its_hidden_twin_is_shown_as_chosen()
    {
        Choices choices;
        DefaultsPane pane(choices);
        const QComboBox* mail = list_of(pane, "mail");
        QVERIFY2(mail, "the pane has no list of mail programs");
        QCOMPARE(names_in(mail), QStringList({QStringLiteral("Mailer"), QStringLiteral("Thunderbird")}));
        QCOMPARE(mail->currentText(), QStringLiteral("Thunderbird"));
        QCOMPARE(mail->currentData().toString(), QStringLiteral("org.mozilla.Thunderbird.desktop"));
    }

    void a_hidden_program_without_a_twin_can_still_be_chosen()
    {
        Choices choices;
        DefaultsPane pane(choices);
        const QComboBox* folders = list_of(pane, "folders");
        QVERIFY2(folders, "the pane has no list for folders");
        QVERIFY2(folders->findText(QStringLiteral("URL Launcher")) >= 0, qPrintable(names_in(folders).join(QLatin1Char(','))));
    }

    void the_terminals_are_listed_with_the_desktops_own_chosen()
    {
        Choices choices;
        DefaultsPane pane(choices);
        const QComboBox* terminals = list_of(pane, "terminal");
        QVERIFY2(terminals, "the pane has no list of terminals");
        QCOMPARE(names_in(terminals),
            QStringList({QStringLiteral("Alacritty"), QStringLiteral("Foot"), QStringLiteral("Konsole")}));
        QCOMPARE(terminals->currentText(), QStringLiteral("Foot"));
    }

    void a_terminal_started_through_another_program_is_recognised()
    {
        terminal_is(runs({QStringLiteral("through-tunnel"), QStringLiteral("alacritty")}));
        Choices choices;
        DefaultsPane pane(choices);
        const QComboBox* terminals = list_of(pane, "terminal");
        QVERIFY2(terminals, "the pane has no list of terminals");
        QCOMPARE(terminals->currentText(), QStringLiteral("Alacritty"));
        QCOMPARE(terminals->count(), 3);
    }

    void picking_a_terminal_keeps_its_key()
    {
        terminal_is(runs({QStringLiteral("foot")}));
        Choices choices;
        DefaultsPane pane(choices);
        QVERIFY2(list_of(pane, "terminal"), "the pane has no list of terminals");
        pick(list_of(pane, "terminal"), QStringLiteral("Konsole"));
        QCOMPARE(kept_terminal(), runs({QStringLiteral("env"), QStringLiteral("A=b c"), QStringLiteral("konsole")}));
    }

    void the_users_own_command_is_listed_and_can_be_picked_again()
    {
        const QStringList own({QStringLiteral("foot"), QStringLiteral("-e"), QStringLiteral("tmux new")});
        const QString shown = QStringLiteral("foot -e \"tmux new\"");
        terminal_is(runs(own));
        Choices choices;
        DefaultsPane pane(choices);
        QComboBox* terminals = list_of(pane, "terminal");
        QVERIFY2(terminals, "the pane has no list of terminals");
        QCOMPARE(terminals->count(), 4);
        QCOMPARE(terminals->currentText(), shown);
        pick(terminals, QStringLiteral("Foot"));
        QCOMPARE(kept_terminal(), runs({QStringLiteral("foot")}));
        pick(terminals, shown);
        QCOMPARE(kept_terminal(), runs(own));
    }

    void a_long_command_does_not_widen_the_lists()
    {
        terminal_is(runs({QStringLiteral("foot"), QString(400, QLatin1Char('m'))}));
        Choices choices;
        DefaultsPane pane(choices);
        const QComboBox* terminals = list_of(pane, "terminal");
        QVERIFY2(terminals, "the pane has no list of terminals");
        QVERIFY2(terminals->minimumWidth() < 330, qPrintable(QString::number(terminals->minimumWidth())));
        QVERIFY(terminals->currentText().startsWith(QStringLiteral("foot mm")));
    }

    void a_missing_or_removed_terminal_reads_as_not_set()
    {
        for (const QJsonValue& entry : {QJsonValue(runs({QStringLiteral("gone-terminal")})), QJsonValue()})
        {
            terminal_is(entry);
            Choices choices;
            DefaultsPane pane(choices);
            QComboBox* terminals = list_of(pane, "terminal");
            QVERIFY2(terminals, "the pane has no list of terminals");
            QCOMPARE(terminals->currentText(), QStringLiteral("Not set"));
            const QJsonObject before = kept_terminal();
            pick(terminals, QStringLiteral("Not set"));
            QCOMPARE(kept_terminal(), before);
        }
        // the key was removed with the command, so picking a terminal brings none back
        Choices choices;
        DefaultsPane pane(choices);
        pick(list_of(pane, "terminal"), QStringLiteral("Foot"));
        QCOMPARE(kept_terminal().value(QStringLiteral("run")).toArray(), QJsonArray({QStringLiteral("foot")}));
        QVERIFY(kept_terminal().value(QStringLiteral("key")).toString().isEmpty());
    }

    void a_program_has_the_icon_the_dock_shows()
    {
        const QString files = QStringLiteral("Files");
        const QString foot = QStringLiteral("Foot");
        const auto colours_with = [&](const QString& files_choice, const QString& foot_choice) {
            const QJsonObject icons{{QStringLiteral("files"), files_choice}, {QStringLiteral("foot"), foot_choice}};
            write(QStringLiteral("choices.json"), QJsonDocument(QJsonObject{{QStringLiteral("app_icons"), icons}}).toJson());
            Choices choices;
            DefaultsPane pane(choices);
            return QList<QColor>{colour_of(list_of(pane, "folders"), files), colour_of(list_of(pane, "terminal"), foot)};
        };
        const QColor plain_program(Qt::green);
        QCOMPARE(colours_with(QString(), QString()), QList<QColor>({QColor(Qt::blue), plain_program}));
        const QString picked = write_picture(QStringLiteral("picked.png"), Qt::red);
        QCOMPARE(colours_with(picked, QStringLiteral("of-the-theme")), QList<QColor>({QColor(Qt::red), QColor(Qt::yellow)}));
        // a choice that is gone gives way to the program's own
        QCOMPARE(colours_with(folder.filePath(QStringLiteral("gone.png")), QStringLiteral("gone-name")),
            QList<QColor>({QColor(Qt::blue), plain_program}));
    }

    void a_terminal_changed_elsewhere_shows_when_the_pane_is_opened_again()
    {
        terminal_is(runs({QStringLiteral("through-tunnel"), QStringLiteral("alacritty")}));
        Choices choices;
        DefaultsPane pane(choices);
        pane.show();
        pane.hide();
        QCOMPARE(choices.remove({{QStringLiteral("commands"), QString()}}), QString());
        pane.show();
        const QComboBox* terminals = list_of(pane, "terminal");
        QVERIFY2(terminals, "the pane has no list of terminals");
        QCOMPARE(terminals->currentText(), QStringLiteral("Foot"));
        QCOMPARE(terminals->count(), 3);
    }
};

QTEST_MAIN(TestDefaultsPane)
#include "test-defaults-pane.moc"
