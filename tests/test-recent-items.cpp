#include <QtTest>

#include <QTemporaryDir>

#include "recent-items.hpp"

class TestRecentItems : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir data;

    // one document per call, a minute newer than the one before
    QByteArray bookmarks;
    int minute = 0;

    void opened(const QString& name, const QByteArrayList& applications)
    {
        QFile file(data.filePath(name));
        QVERIFY(file.open(QIODevice::WriteOnly));
        const QByteArray time = QStringLiteral("2027-01-02T05:%1:00.000000Z").arg(++minute, 2, 10, QLatin1Char('0')).toUtf8();
        bookmarks += "<bookmark href=\"" + QUrl::fromLocalFile(file.fileName()).toEncoded() + "\" added=\"" + time +
            "\" modified=\"" + time + "\" visited=\"" + time + "\"><info><metadata owner=\"http://freedesktop.org\">"
            "<mime:mime-type type=\"text/plain\"/><bookmark:applications>" + applications.join() +
            "</bookmark:applications></metadata></info></bookmark>\n";
    }

    static QByteArray by(const QByteArray& name, const QByteArray& command)
    {
        return "<bookmark:application name=\"" + name + "\" exec=\"" + command + "\" modified=\"\" count=\"1\"/>";
    }

    static QStringList names(const QVariantList& documents)
    {
        QStringList result;
        for (const QVariant& document : documents)
        {
            result << document.toMap().value(QStringLiteral("name")).toString();
        }
        return result;
    }

  private slots:
    void initTestCase()
    {
        qputenv("XDG_DATA_HOME", data.path().toUtf8());
        opened(QStringLiteral("letter.txt"), {by("org.kde.kate", "kate -b %u")});
        opened(QStringLiteral("picture.png"), {by("org.kde.gwenview", "gwenview %u"), by("", "dolphin %f")});
        opened(QStringLiteral("code.py"), {by("Geany", "&apos;geany %u&apos;")});
        opened(QStringLiteral("song.wav"), {by("", "env GDK_BACKEND=x11 UBUNTU_MENUPROXY=0 /usr/bin/audacity %f")});
        opened(QStringLiteral("both.txt"), {by("geany", "geany %u"), by("org.kde.kate", "kate -b %u")});
        QFile file(data.filePath(QStringLiteral("recently-used.xbel")));
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write("<?xml version=\"1.0\"?><xbel version=\"1.0\" xmlns:bookmark=\"http://www.freedesktop.org/standards/desktop-bookmarks\""
                   " xmlns:mime=\"http://www.freedesktop.org/standards/shared-mime-info\">" + bookmarks + "</xbel>");
    }

    void aProgramsDocumentsAreFoundByItsIdNameOrCommand_data()
    {
        QTest::addColumn<QStringList>("program");
        QTest::addColumn<QStringList>("documents");
        QTest::newRow("its id") << QStringList{QStringLiteral("org.kde.kate")}
                                << QStringList{QStringLiteral("both.txt"), QStringLiteral("letter.txt")};
        QTest::newRow("its name in another case, and a quoted command")
            << QStringList{QStringLiteral("geany")} << QStringList{QStringLiteral("both.txt"), QStringLiteral("code.py")};
        QTest::newRow("its command behind env") << QStringList{QStringLiteral("org.audacityteam.Audacity"), QStringLiteral("audacity")}
                                                << QStringList{QStringLiteral("song.wav")};
        QTest::newRow("one of several programs of a document") << QStringList{QStringLiteral("dolphin")}
                                                               << QStringList{QStringLiteral("picture.png")};
        QTest::newRow("part of a name is not it") << QStringList{QStringLiteral("kat")} << QStringList{};
        QTest::newRow("no name matches none") << QStringList{QString()} << QStringList{};
    }

    void aProgramsDocumentsAreFoundByItsIdNameOrCommand()
    {
        QFETCH(QStringList, program);
        QFETCH(QStringList, documents);
        RecentItems items;
        QCOMPARE(names(items.documentsOf(program)), documents);
    }

    void theMenuOfAllKeepsItsNewest()
    {
        RecentItems items;
        QCOMPARE(names(items.documents()).first(), QStringLiteral("both.txt"));
        QCOMPARE(items.documents().size(), 5);
    }

    void aProgramHasAtMostTen()
    {
        for (int number = 0; number < 12; number++)
        {
            opened(QStringLiteral("many-%1.txt").arg(number), {by("many", "many %u")});
        }
        QFile file(data.filePath(QStringLiteral("recently-used.xbel")));
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write("<?xml version=\"1.0\"?><xbel version=\"1.0\" xmlns:bookmark=\"b\" xmlns:mime=\"m\">" + bookmarks + "</xbel>");
        file.close();
        RecentItems items;
        const QStringList found = names(items.documentsOf({QStringLiteral("many")}));
        QCOMPARE(found.size(), 10);
        QCOMPARE(found.first(), QStringLiteral("many-11.txt"));
        // those of a program used less are still found past the newest of all
        QCOMPARE(names(items.documentsOf({QStringLiteral("audacity")})), QStringList{QStringLiteral("song.wav")});
    }
};

QTEST_GUILESS_MAIN(TestRecentItems)
#include "test-recent-items.moc"
