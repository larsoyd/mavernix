#include <QtTest>

#include <QImage>
#include <QTemporaryDir>

#include "file-look.hpp"

// what a preview of a file shows, read aside and told once it is known
class TestFileLook : public QObject
{
    Q_OBJECT

    QTemporaryDir folder;

    QString path(const QString& name) const { return folder.filePath(name); }
    QString made(const QString& name, const QByteArray& content)
    {
        QFile file(path(name));
        if (!file.open(QIODevice::WriteOnly) || file.write(content) != content.size())
        {
            qFatal("cannot write %s", qPrintable(name));
        }
        return path(name);
    }
    static QVariantMap seen(FileLook& look, const QString& path)
    {
        look.setPath(path);
        const bool came = QTest::qWaitFor([&] { return look.facts().value("path").toString() == path
                                                && look.facts().value("whole").toBool(); }, 5000);
        return came ? look.facts() : QVariantMap();
    }

  private slots:
    void initTestCase()
    {
        QVERIFY(folder.isValid());
        // a stand-in that draws a page for a PDF alone, and a cache of its own
        QVERIFY(QDir(folder.path()).mkpath("bin"));
        QImage(40, 60, QImage::Format_RGB32).save(path("page.png"));
        made("bin/mavernix-thumbnail", "#!/bin/sh\ncase \"$1\" in *slow.pdf) sleep 0.6 ;; *.pdf) ;; *) exit 1 ;; esac\nexec \"$PAGE_MAKER\" \"$1\" \"$2\"\n");
        made("bin/maker", "#!/usr/bin/env python3\nimport os, sys, zlib, struct\n"
                          "def chunk(kind, data): return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))\n"
                          "text = b'Thumb::MTime\\0' + str(int(os.stat(sys.argv[1]).st_mtime)).encode()\n"
                          "open(sys.argv[2], 'wb').write(b'\\x89PNG\\r\\n\\x1a\\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))"
                          " + chunk(b'tEXt', text) + chunk(b'IDAT', zlib.compress(b'\\0\\0\\0\\0')) + chunk(b'IEND', b''))\n");
        for (const char* name : {"bin/mavernix-thumbnail", "bin/maker"})
        {
            QVERIFY(QFile::setPermissions(path(name), QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner));
        }
        qputenv("PAGE_MAKER", QFile::encodeName(path("bin/maker")));
        qputenv("XDG_CACHE_HOME", QFile::encodeName(path("cache")));
        qputenv("PATH", QFile::encodeName(path("bin")) + ':' + qgetenv("PATH"));
    }

    void aPictureSaysItsSize()
    {
        QImage(300, 200, QImage::Format_RGB32).save(path("a.png"));
        FileLook look;
        const QVariantMap facts = seen(look, path("a.png"));
        QCOMPARE(facts.value("shows").toString(), QString("picture"));
        QCOMPARE(facts.value("width").toInt(), 300);
        QCOMPARE(facts.value("height").toInt(), 200);
        QCOMPARE(facts.value("bytes").toLongLong(), QFileInfo(path("a.png")).size());
        QVERIFY2(facts.value("type").toString().contains("PNG", Qt::CaseInsensitive), qPrintable(facts.value("type").toString()));
        QVERIFY(facts.value("modified").toDateTime().isValid());
    }

    void oneThatIsNoPictureInsideIsNone()
    {
        FileLook look;
        QCOMPARE(seen(look, made("broken.png", "no picture at all")).value("shows").toString(), QString("rendered"));
    }

    void textShowsItsFirstLines_data()
    {
        QTest::addColumn<QString>("name");
        QTest::addColumn<QByteArray>("content");
        QTest::addColumn<QString>("excerpt");
        QTest::newRow("plain") << "note.txt" << QByteArray("One\nTwo\n") << "One\nTwo\n";
        QTest::newRow("code") << "a.py" << QByteArray("print(1)\n") << "print(1)\n";
        QTest::newRow("letters") << "b.txt" << QByteArray("bl\xc3\xa5") << QStringLiteral("bl\u00e5");
        QTest::newRow("another encoding") << "c.txt" << QByteArray("bl\xe5") << QStringLiteral("bl\u00e5");
        QTest::newRow("lines of another system") << "d.txt" << QByteArray("a\r\nb\r\n") << "a\nb\n";
        QTest::newRow("empty") << "e.txt" << QByteArray() << "";
    }
    void textShowsItsFirstLines()
    {
        QFETCH(QString, name);
        QFETCH(QByteArray, content);
        QFETCH(QString, excerpt);
        FileLook look;
        const QVariantMap facts = seen(look, made(name, content));
        QCOMPARE(facts.value("shows").toString(), QString("text"));
        QCOMPARE(facts.value("excerpt").toString(), excerpt);
    }

    void aLongTextIsCutAtWholeLetters()
    {
        // two bytes a letter, so a cut by bytes would fall inside one
        FileLook look;
        const QVariantMap facts = seen(look, made("long.txt", "x" + QByteArray("\xc3\xa5").repeated(40000)));
        const QString excerpt = facts.value("excerpt").toString();
        QVERIFY2(excerpt.size() > 2000 && excerpt.size() <= 16384, qPrintable(QString::number(excerpt.size())));
        QCOMPARE(excerpt.at(0), QChar('x'));
        QCOMPARE(excerpt.mid(1), QString(excerpt.size() - 1, QChar(0xe5)));
    }

    void aFolderCountsWhatIsSeenAndMeasuresAll()
    {
        QDir inside(folder.path());
        QVERIFY(inside.mkpath("box/deep"));
        made("box/one.txt", "12345");
        made("box/.hidden", "1234567");
        made("box/deep/two.txt", "123");
        FileLook look;
        const QVariantMap facts = seen(look, path("box"));
        QCOMPARE(facts.value("shows").toString(), QString("folder"));
        QCOMPARE(facts.value("items").toInt(), 2);
        QCOMPARE(facts.value("bytes").toLongLong(), 15);
    }

    void aLinkInAFolderIsNotFollowed()
    {
        QDir inside(folder.path());
        QVERIFY(inside.mkpath("linked"));
        made("large.bin", QByteArray(50000, 'x'));
        QVERIFY(QFile::link(path("large.bin"), path("linked/link")));
        QVERIFY(QFile::link(folder.path(), path("linked/round")));
        FileLook look;
        const QVariantMap facts = seen(look, path("linked"));
        QCOMPARE(facts.value("items").toInt(), 2);
        QVERIFY2(facts.value("bytes").toLongLong() < 1000, qPrintable(facts.value("bytes").toString()));
    }

    void anythingElseIsRendered()
    {
        // with a page where one can be drawn, which the icon stands in for until then
        FileLook look;
        QSignalSpy told(&look, &FileLook::factsChanged);
        const QVariantMap page = seen(look, made("a.pdf", "%PDF-1.4\n"));
        QCOMPARE(page.value("shows").toString(), QString("rendered"));
        QCOMPARE(page.value("page").toBool(), true);
        QCOMPARE(told.size(), 2);
        const QVariantMap packed = seen(look, made("a.zip", "PK\x03\x04"));
        QCOMPARE(packed.value("shows").toString(), QString("rendered"));
        QCOMPARE(packed.value("page").toBool(), false);
    }

    void theLastOneAskedForWins()
    {
        made("first.txt", "first");
        made("second.txt", "second");
        FileLook look;
        look.setPath(path("first.txt"));
        look.setPath(path("second.txt"));
        QTRY_COMPARE(look.facts().value("excerpt").toString(), QString("second"));
        // a page that takes its time comes when another file is long shown
        look.setPath(made("slow.pdf", "%PDF-1.4\n"));
        QTRY_COMPARE(look.facts().value("shows").toString(), QString("rendered"));
        QCOMPARE(look.facts().value("whole").toBool(), false);
        look.setPath(path("second.txt"));
        QTest::qWait(1000);
        QCOMPARE(look.facts().value("excerpt").toString(), QString("second"));
        look.setPath("");
        QVERIFY(look.facts().isEmpty());
    }

    void oneThatIsGoneShowsNothing()
    {
        FileLook look;
        look.setPath(path("missing.txt"));
        QTest::qWait(200);
        QCOMPARE(look.facts().value("shows").toString(), QString());
    }

    void sizesReadAsTheFinderWritesThem_data()
    {
        QTest::addColumn<double>("bytes");
        QTest::addColumn<QString>("text");
        QTest::newRow("none") << 0.0 << "Zero bytes";
        QTest::newRow("one") << 1.0 << "1 byte";
        QTest::newRow("some") << 30.0 << "30 bytes";
        QTest::newRow("under a thousand") << 999.0 << "999 bytes";
        QTest::newRow("a thousand") << 1000.0 << "1 KB";
        QTest::newRow("whole ones") << 12700.0 << "13 KB";
        QTest::newRow("one place") << 1250000.0 << "1.3 MB";
        QTest::newRow("two places") << 4377000000.0 << "4.38 GB";
        QTest::newRow("no zeros behind") << 2000000.0 << "2 MB";
    }
    void sizesReadAsTheFinderWritesThem()
    {
        QFETCH(double, bytes);
        QFETCH(QString, text);
        QCOMPARE(FileLook().sizeText(bytes), text);
    }
};

QTEST_GUILESS_MAIN(TestFileLook)
#include "test-file-look.moc"
