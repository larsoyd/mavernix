#include <QDir>
#include <QFile>
#include <QTemporaryDir>
#include <QtTest>

#include "program-files.hpp"

// which programs take a dropped file, and how they are started with it
class TestProgramFiles : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;
    ProgramFiles programs;

    void entry(const QString& path, const QString& exec, const QString& kinds, const QString& more = {})
    {
        const QString file = folder.filePath("data/applications/" + path + ".desktop");
        QDir().mkpath(QFileInfo(file).path());
        QFile out(file);
        QVERIFY(out.open(QIODevice::WriteOnly));
        out.write(("[Desktop Entry]\nType=Application\nName=An App\nIcon=an-icon\nExec=" + exec + "\nMimeType=" + kinds + "\n" +
                   more + "[Desktop Action other]\nExec=wrong %F\nMimeType=video/mp4;\n")
                      .toUtf8());
    }

    QString file(const QString& name, const QByteArray& content = "x")
    {
        QFile out(folder.filePath(name));
        if (!out.open(QIODevice::WriteOnly))
        {
            qFatal("no fixture file");
        }
        out.write(content);
        return out.fileName();
    }

  private slots:
    void initTestCase()
    {
        QVERIFY(QDir().mkpath(folder.filePath("config")));
        qputenv("XDG_DATA_HOME", folder.filePath("data").toUtf8());
        qputenv("XDG_CONFIG_HOME", folder.filePath("config").toUtf8());
        entry("words", "words %U", "text/plain;");
        entry("pictures", "pictures %f", "image/png;image/jpeg;");
        entry("folders", "folders %u", "inode/directory;");
        entry("web", "web %u", "x-scheme-handler/https;text/html;");
        entry("none", "none --quiet", "text/plain;");
        entry("wine/Programs/Note Pad", "note %f", "text/plain;");
        entry("added", "added %f", "");
        QFile list(folder.filePath("config/mimeapps.list"));
        QVERIFY(list.open(QIODevice::WriteOnly));
        list.write("[Added Associations]\ntext/plain=added.desktop;gone.desktop;\n[Removed Associations]\nimage/jpeg=pictures.desktop;\n"
                   "[Default Applications]\nimage/png=words.desktop\n");
    }

    void aProgramTakesTheKindsItNames_data()
    {
        QTest::addColumn<QString>("id");
        QTest::addColumn<QStringList>("names");
        QTest::addColumn<bool>("takes");
        QTest::newRow("its kind") << "words" << QStringList{"a.txt"} << true;
        QTest::newRow("a kind made from its kind") << "words" << QStringList{"a.py"} << true;
        QTest::newRow("another kind") << "words" << QStringList{"a.zip"} << false;
        QTest::newRow("a default it was given") << "words" << QStringList{"a.png"} << true;
        QTest::newRow("all of them") << "words" << QStringList{"a.txt", "b.txt"} << true;
        QTest::newRow("one of them not") << "words" << QStringList{"a.txt", "b.zip"} << false;
        QTest::newRow("a kind taken from it") << "pictures" << QStringList{"a.jpg"} << false;
        QTest::newRow("no place for a file in its command") << "none" << QStringList{"a.txt"} << false;
        QTest::newRow("an entry in a subfolder") << "wine-Programs-Note Pad" << QStringList{"a.txt"} << true;
        QTest::newRow("a kind added to it") << "added" << QStringList{"a.txt"} << true;
        QTest::newRow("no such program") << "gone" << QStringList{"a.txt"} << false;
        QTest::newRow("nothing held") << "words" << QStringList{} << false;
    }
    void aProgramTakesTheKindsItNames()
    {
        QFETCH(QString, id);
        QFETCH(QStringList, names);
        QFETCH(bool, takes);
        QStringList paths;
        for (const QString& name : names)
        {
            paths.append(file(name));
        }
        QCOMPARE(programs.takes(id, paths), takes);
    }

    void aFolderIsAKindToo()
    {
        QVERIFY(QDir().mkpath(folder.filePath("box.txt")));
        QCOMPARE(programs.takes("folders", {folder.filePath("box.txt")}), true);
        QCOMPARE(programs.takes("words", {folder.filePath("box.txt")}), false);
    }

    void aWebAddressGoesToABrowser()
    {
        QCOMPARE(programs.takes("web", {"https://example.org/a.txt"}), true);
        QCOMPARE(programs.takes("words", {"https://example.org/a.txt"}), false);
        QCOMPARE(programs.takes("web", {"ftp://example.org/a"}), false);
    }

    void onlyAPlaceInTheCommandOpensFiles()
    {
        QCOMPARE(programs.opensFiles("words"), true);
        QCOMPARE(programs.opensFiles("none"), false);
        QCOMPARE(programs.opensFiles("gone"), false);
        // a doubled percent sign is a plain one, and no place for a file
        entry("dates", "dates --format=%%f", "text/plain;");
        QCOMPARE(programs.opensFiles("dates"), false);
    }

    void commandsHoldTheFiles_data()
    {
        QTest::addColumn<QString>("exec");
        QTest::addColumn<QList<QStringList>>("commands");
        using Runs = QList<QStringList>;
        QTest::newRow("all at once") << "app %F" << Runs{{"app", "/a b", "/c"}};
        QTest::newRow("addresses") << "app -x %U" << Runs{{"app", "-x", "file:///a%20b", "file:///c"}};
        QTest::newRow("one run each") << "app %f" << Runs{{"app", "/a b"}, {"app", "/c"}};
        QTest::newRow("one address each") << "app %u" << Runs{{"app", "file:///a%20b"}, {"app", "file:///c"}};
        QTest::newRow("inside a word") << "app --open=%f" << Runs{{"app", "--open=/a b"}, {"app", "--open=/c"}};
        QTest::newRow("the other codes") << "app %i %c %% %k %v %F" << Runs{{"app", "--icon", "an-icon", "An App", "%", "KEY", "/a b", "/c"}};
        QTest::newRow("quotes") << R"(env "WINEPREFIX=/my wine" "say \\"hi\\" \\$HOME" %F)"
                                << Runs{{"env", "WINEPREFIX=/my wine", "say \"hi\" $HOME", "/a b", "/c"}};
        QTest::newRow("backslashes") << R"(wine "C:\\\\\\\\Games\\\\\\\\a.exe" %f)"
                                     << Runs{{"wine", "C:\\\\Games\\\\a.exe", "/a b"}, {"wine", "C:\\\\Games\\\\a.exe", "/c"}};
        QTest::newRow("no place") << "app --quiet" << Runs{};
    }
    void commandsHoldTheFiles()
    {
        QFETCH(QString, exec);
        QFETCH(QList<QStringList>, commands);
        entry("made", exec, "text/plain;");
        for (QStringList& command : commands)
        {
            command.replaceInStrings("KEY", folder.filePath("data/applications/made.desktop"));
        }
        QList<QStringList> made;
        for (const QVariant& command : programs.commands("made", {"/a b", "/c"}))
        {
            made.append(command.toStringList());
        }
        QCOMPARE(made, commands);
    }

    void aChangedEntryIsReadAgain()
    {
        entry("turns", "turns", "text/plain;");
        QCOMPARE(programs.opensFiles("turns"), false);
        entry("turns", "turns %F", "text/plain;");
        QCOMPARE(programs.opensFiles("turns"), true);
    }

    void aLauncherFileNamesItsProgram()
    {
        const QString inside = folder.filePath("data/applications/words.desktop");
        QCOMPARE(programs.idOfLauncher(inside), QStringLiteral("words"));
        QCOMPARE(programs.fileOf("words"), inside);
        QCOMPARE(programs.fileOf("gone"), QString());
        QCOMPARE(programs.idOfLauncher(folder.filePath("data/applications/wine/Programs/Note Pad.desktop")),
            QStringLiteral("wine-Programs-Note Pad"));
        // a copy elsewhere is its program when the file name is an installed one
        QVERIFY(QFile::copy(inside, folder.filePath("words.desktop")));
        QCOMPARE(programs.idOfLauncher(folder.filePath("words.desktop")), QStringLiteral("words"));
        QCOMPARE(programs.idOfLauncher(file("loose.desktop")), QString());
        QCOMPARE(programs.idOfLauncher(file("words.txt")), QString());
    }
};

QTEST_GUILESS_MAIN(TestProgramFiles)
#include "test-program-files.moc"
