#include <QDBusConnection>
#include <QDBusConnectionInterface>
#include <QDBusMessage>
#include <QTemporaryDir>
#include <QtTest>

#include <memory>

#include "launcher-counts.hpp"

// the numbers programs send for their dock icons, each program on a connection of its own
class TestLauncherCounts : public QObject
{
    Q_OBJECT

  private:
    std::unique_ptr<LauncherCounts> counts;
    QStringList programs;

    QDBusConnection program(const QString& name)
    {
        if (!programs.contains(name))
        {
            programs.append(name);
        }
        return QDBusConnection::connectToBus(QDBusConnection::SessionBus, name);
    }

    void quit(const QString& name)
    {
        QDBusConnection::disconnectFromBus(name);
        programs.removeAll(name);
    }

    void send(const QString& name, const QString& address, const QVariantMap& properties, bool to_the_launcher = false)
    {
        const QString path = QStringLiteral("/com/canonical/unity/launcherentry");
        const QString interface = QStringLiteral("com.canonical.Unity.LauncherEntry");
        QDBusMessage update = to_the_launcher
                                  ? QDBusMessage::createTargetedSignal(QStringLiteral("com.canonical.Unity"), path,
                                        interface, QStringLiteral("Update"))
                                  : QDBusMessage::createSignal(path, interface, QStringLiteral("Update"));
        update << address << properties;
        QVERIFY(program(name).send(update));
    }

    static QVariantMap count(qlonglong number, bool visible = true)
    {
        return {{"count", number}, {"count-visible", visible}};
    }

    QString label(const QString& id) const { return counts->label(id, counts->revision()); }

  private slots:
    void init()
    {
        QVERIFY(QDBusConnection::sessionBus().isConnected());
        counts = std::make_unique<LauncherCounts>();
    }

    void cleanup()
    {
        counts.reset();
        for (const QString& name : QStringList(programs))
        {
            quit(name);
        }
    }

    void a_program_is_counted_under_its_entry()
    {
        send("discord", "application://discord.desktop", count(3));
        QTRY_COMPARE(label("discord"), QString("3"));
        QCOMPARE(counts->programs(counts->revision()), QStringList{"discord"});
        QCOMPARE(label("spotify"), QString());
    }

    void the_address_may_lack_its_scheme()
    {
        send("mail", "org.mozilla.Thunderbird.desktop", count(12));
        QTRY_COMPARE(label("org.mozilla.Thunderbird"), QString("12"));
    }

    void a_signal_sent_to_the_launcher_alone_arrives()
    {
        send("mail", "application://thunderbird.desktop", count(7), true);
        QTRY_COMPARE(label("thunderbird"), QString("7"));
    }

    void a_part_of_the_state_changes_only_that_part()
    {
        send("chat", "application://chat.desktop", {{"count", qlonglong(5)}});
        send("chat", "application://chat.desktop", {{"count-visible", true}});
        QTRY_COMPARE(label("chat"), QString("5"));
        send("chat", "application://chat.desktop", {{"count", qlonglong(6)}});
        QTRY_COMPARE(label("chat"), QString("6"));
        send("chat", "application://chat.desktop", {{"count-visible", false}});
        QTRY_COMPARE(label("chat"), QString());
        QVERIFY(counts->tellsCounts("chat", counts->revision()));
    }

    void nothing_to_count_shows_nothing()
    {
        send("chat", "application://chat.desktop", count(4));
        QTRY_COMPARE(label("chat"), QString("4"));
        send("chat", "application://chat.desktop", count(0));
        QTRY_COMPARE(label("chat"), QString());
        send("chat", "application://chat.desktop", count(-1));
        send("chat", "application://after.desktop", count(1));
        QTRY_COMPARE(label("after"), QString("1"));
        QCOMPARE(label("chat"), QString());
    }

    void a_mark_without_a_number_is_a_dot()
    {
        send("web", "application://chrome-mail.desktop",
            {{"count", qlonglong(0)}, {"count-visible", false}, {"urgent", true}});
        QTRY_COMPARE(label("chrome-mail"), QString(QChar(0x2022)));
        send("web", "application://chrome-mail.desktop",
            {{"count", qlonglong(2)}, {"count-visible", true}, {"urgent", true}});
        QTRY_COMPARE(label("chrome-mail"), QString("2"));
    }

    void progress_alone_says_nothing_of_counts()
    {
        send("copy", "application://files.desktop", {{"progress", 0.5}, {"progress-visible", true}});
        send("copy", "application://after.desktop", count(1));
        QTRY_COMPARE(label("after"), QString("1"));
        QVERIFY(!counts->tellsCounts("files", counts->revision()));
        QCOMPARE(label("files"), QString());
        QCOMPARE(counts->programs(counts->revision()), QStringList({"after", "files"}));
    }

    void progress_shows_only_while_it_is_said_to()
    {
        const auto progress = [this](const QString& id) { return counts->progress(id, counts->revision()); };
        QCOMPARE(progress("files"), -1.0);
        send("copy", "application://files.desktop", {{"progress", 0.25}});
        send("copy", "application://after.desktop", count(1));
        QTRY_COMPARE(label("after"), QString("1"));
        QCOMPARE(progress("files"), -1.0);
        QCOMPARE(progress("after"), -1.0);
        send("copy", "application://files.desktop", {{"progress-visible", true}});
        QTRY_COMPARE(progress("files"), 0.25);
        send("copy", "application://files.desktop", {{"progress", 0.5}});
        QTRY_COMPARE(progress("files"), 0.5);
        // a count beside it changes nothing here
        send("copy", "application://files.desktop", count(3));
        QTRY_COMPARE(label("files"), QString("3"));
        QCOMPARE(progress("files"), 0.5);
        send("copy", "application://files.desktop", {{"progress-visible", false}});
        QTRY_COMPARE(progress("files"), -1.0);
    }

    // it may move many times a second
    void a_step_of_progress_writes_no_file()
    {
        QTemporaryDir folder;
        const QString file = folder.filePath("counts");
        counts->setKeptIn(file);
        send("copy", "application://files.desktop", {{"progress", 0.1}, {"progress-visible", true}});
        QTRY_COMPARE(counts->progress("files", counts->revision()), 0.1);
        QVERIFY(QFile::remove(file));
        send("copy", "application://files.desktop", {{"progress", 0.2}});
        QTRY_COMPARE(counts->progress("files", counts->revision()), 0.2);
        QVERIFY(!QFile::exists(file));
        send("copy", "application://files.desktop", {{"progress", 0.3}, {"progress-visible", false}});
        QTRY_VERIFY(QFile::exists(file));
    }

    void progress_out_of_range_is_full_or_empty()
    {
        const auto progress = [this](const QString& id) { return counts->progress(id, counts->revision()); };
        send("copy", "application://over.desktop", {{"progress", 7.0}, {"progress-visible", true}});
        send("copy", "application://under.desktop", {{"progress", -2.0}, {"progress-visible", true}});
        send("copy", "application://none.desktop", {{"progress", std::nan("")}, {"progress-visible", true}});
        QTRY_COMPARE(counts->programs(counts->revision()).size(), 3);
        QCOMPARE(progress("over"), 1.0);
        QCOMPARE(progress("under"), 0.0);
        QCOMPARE(progress("none"), 0.0);
    }

    void one_program_may_speak_for_many()
    {
        send("web", "application://chrome-a.desktop", count(1));
        send("web", "application://chrome-b.desktop", count(2));
        send("mail", "application://mail.desktop", count(3));
        QTRY_COMPARE(counts->programs(counts->revision()).size(), 3);
        quit("web");
        QTRY_COMPARE(counts->programs(counts->revision()), QStringList{"mail"});
        QCOMPARE(label("mail"), QString("3"));
    }

    void a_program_started_anew_starts_from_nothing()
    {
        send("old", "application://chat.desktop", count(9));
        QTRY_COMPARE(label("chat"), QString("9"));
        send("new", "application://chat.desktop", {{"count", qlonglong(2)}});
        send("new", "application://after.desktop", count(1));
        QTRY_COMPARE(label("after"), QString("1"));
        QCOMPARE(label("chat"), QString());
        // the one before going away takes nothing from it
        send("new", "application://chat.desktop", {{"count-visible", true}});
        QTRY_COMPARE(label("chat"), QString("2"));
        quit("old");
        send("new", "application://after.desktop", count(5));
        QTRY_COMPARE(label("after"), QString("5"));
        QCOMPARE(label("chat"), QString("2"));
    }

    void an_address_without_a_program_is_refused()
    {
        send("odd", "", count(3));
        send("odd", "application://", count(3));
        send("odd", "application://.desktop", count(3));
        send("odd", "application://after.desktop", count(1));
        QTRY_COMPARE(label("after"), QString("1"));
        QCOMPARE(counts->programs(counts->revision()), QStringList{"after"});
    }

    void the_same_again_changes_nothing()
    {
        send("chat", "application://chat.desktop", count(4));
        QTRY_COMPARE(label("chat"), QString("4"));
        const int before = counts->revision();
        send("chat", "application://chat.desktop", count(4));
        send("chat", "application://after.desktop", count(1));
        QTRY_COMPARE(label("after"), QString("1"));
        QCOMPARE(counts->revision(), before + 1);
    }

    void the_launchers_name_is_held_while_it_listens()
    {
        const QString name = QStringLiteral("com.canonical.Unity");
        QVERIFY(program("asker").interface()->isServiceRegistered(name));
        counts.reset();
        QVERIFY(!program("asker").interface()->isServiceRegistered(name));
    }

    void a_restarted_shell_still_knows_the_counts()
    {
        QTemporaryDir folder;
        const QString file = folder.filePath("counts");
        counts->setKeptIn(file);
        send("chat", "application://chat.desktop", count(4));
        send("chat", "application://chat.desktop", {{"progress", 0.75}, {"progress-visible", true}});
        send("gone", "application://gone.desktop", count(8));
        QTRY_COMPARE(counts->programs(counts->revision()).size(), 2);
        counts.reset();
        quit("gone");

        counts = std::make_unique<LauncherCounts>();
        counts->setKeptIn(file);
        QCOMPARE(label("chat"), QString("4"));
        QCOMPARE(counts->progress("chat", counts->revision()), 0.75);
        QVERIFY(counts->tellsCounts("chat", counts->revision()));
        QCOMPARE(counts->programs(counts->revision()), QStringList{"chat"});
        // and lets go of one that ends later
        quit("chat");
        QTRY_COMPARE(counts->programs(counts->revision()), QStringList());
    }

    void counts_of_another_login_are_not_taken_over()
    {
        QTemporaryDir folder;
        const QString file = folder.filePath("counts");
        const QString sender = program("chat").baseService();
        QFile kept(file);
        QVERIFY(kept.open(QIODevice::WriteOnly));
        kept.write(QStringLiteral(
            R"({"bus":"another","counts":[{"program":"chat","sender":"%1","count":4,"visible":true,"told":true}]})")
                .arg(sender)
                .toUtf8());
        kept.close();
        counts->setKeptIn(file);
        QCOMPARE(counts->programs(counts->revision()), QStringList());
    }

    void an_unreadable_file_is_no_counts()
    {
        QTemporaryDir folder;
        const QString file = folder.filePath("counts");
        QFile kept(file);
        QVERIFY(kept.open(QIODevice::WriteOnly));
        kept.write("{\"bus\":");
        kept.close();
        counts->setKeptIn(file);
        QCOMPARE(counts->programs(counts->revision()), QStringList());
        send("chat", "application://chat.desktop", count(4));
        QTRY_COMPARE(label("chat"), QString("4"));
    }
};

QTEST_GUILESS_MAIN(TestLauncherCounts)
#include "test-launcher-counts.moc"
