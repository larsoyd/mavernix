#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// which number a dock icon's badge shows
class TestDockCounts : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    QVariant call(const char* function, const QVariantList& arguments)
    {
        QVariant result;
        if (!QMetaObject::invokeMethod(probe.get(), "call", Q_RETURN_ARG(QVariant, result),
                Q_ARG(QVariant, QString(function)), Q_ARG(QVariant, QVariant(arguments))))
        {
            qFatal("no probe");
        }
        return result;
    }

    QString label(const QString& told, bool tells, const QStringList& titles, int waiting)
    {
        return call("label", {told, tells, titles, waiting}).toString();
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockCounts.js\" as DockCounts\n"
                          "QtObject {\n"
                          "  function call(name, a) {\n"
                          "    const given = DockCounts[name](...a)\n"
                          "    return given\n"
                          "  }\n"
                          "  function same(name, a) { return DockCounts[name](...a) === a[0] }\n"
                          "}\n",
            QUrl("file://" SHELL_DIR "/probe.qml"));
        probe.reset(component.create());
        QVERIFY2(probe, qPrintable(component.errorString()));
    }

    void a_title_holds_a_count_data()
    {
        QTest::addColumn<QString>("title");
        QTest::addColumn<QString>("count");
        QTest::newRow("a page in Chrome") << "(3) WhatsApp - Google Chrome" << "3";
        QTest::newRow("two digits") << "(12) Messenger" << "12";
        QTest::newRow("more than it counts") << "(99+) YouTube - Mozilla Firefox" << "99+";
        QTest::newRow("a mail page") << "Inbox (4) - someone@example.org - Example Mail - Google Chrome" << "4";
        QTest::newRow("none") << "WhatsApp - Google Chrome" << "";
        QTest::newRow("nothing unread") << "(0) WhatsApp - Google Chrome" << "";
        QTest::newRow("a year") << "(2019) A film - Google Chrome" << "";
        QTest::newRow("a year in the middle") << "A film (2019) - Google Chrome" << "";
        QTest::newRow("a part number") << "Lecture (3) - Example Video - Google Chrome" << "";
        QTest::newRow("a copied file") << "report (1).pdf - Google Chrome" << "";
        QTest::newRow("words") << "(live) Concert - Google Chrome" << "";
        QTest::newRow("no space after it") << "(3)D printing - Google Chrome" << "";
        QTest::newRow("empty") << "" << "";
    }
    void a_title_holds_a_count()
    {
        QFETCH(QString, title);
        QFETCH(QString, count);
        QCOMPARE(call("inTitle", {title}).toString(), count);
        QCOMPARE(label("", false, {title}, 0), count);
    }

    void a_window_without_a_title_has_no_count() { QCOMPARE(call("inTitle", {QVariant()}).toString(), QString()); }

    void the_programs_own_number_comes_first()
    {
        QCOMPARE(label("5", true, {"(3) Chat"}, 2), QString("5"));
        QCOMPARE(label(QString(QChar(0x2022)), false, {"(3) Chat"}, 2), QString(QChar(0x2022)));
    }

    void a_program_that_counts_itself_is_believed_when_it_says_nothing()
    {
        QCOMPARE(label("", true, {"(3) Chat"}, 2), QString());
    }

    void the_title_comes_before_the_notifications()
    {
        QCOMPARE(label("", false, {"News", "(3) Chat", "(12) Mail", "(4) Other"}, 2), QString("12"));
        QCOMPARE(label("", false, {"(9) Chat", "(99+) Mail"}, 0), QString("99+"));
        QCOMPARE(label("", false, {"News"}, 2), QString("2"));
        QCOMPARE(label("", false, {}, 0), QString());
    }

    void every_program_with_something_to_say_has_a_label()
    {
        const auto told = [](const char* label) { return QVariantMap{{"label", QString(label)}, {"tells", true}}; };
        const QVariantMap labels = call("labels",
            {QVariantMap{{"chat", told("3")}, {"mail", told("")}},
                QVariantMap{{"web", QStringList{"(4) Inbox"}}, {"page", QStringList{"(6) Chat"}},
                    {"mail", QStringList{"(9) Mail"}}, {"quiet", QStringList{"News"}}},
                QVariantMap{{"web", QVariantList{7}}, {"other", QVariantList{1, 2}}, {"mail", QVariantList{5}}}})
                                       .toMap();
        QCOMPARE(labels, (QVariantMap{{"chat", "3"}, {"web", "4"}, {"page", "6"}, {"other", "2"}}));
    }

    void a_folder_adds_up_its_programs_data()
    {
        QTest::addColumn<QStringList>("labels");
        QTest::addColumn<QString>("sum");
        QTest::newRow("two counts") << QStringList{"5", "128"} << "133";
        QTest::newRow("one of three") << QStringList{"", "7", ""} << "7";
        QTest::newRow("none") << QStringList{"", ""} << "";
        QTest::newRow("empty") << QStringList{} << "";
        QTest::newRow("zeros") << QStringList{"0", "0"} << "";
        QTest::newRow("words do not count") << QStringList{QStringLiteral("•"), "new", "3"} << "3";
        QTest::newRow("only words") << QStringList{QStringLiteral("•")} << "";
        QTest::newRow("a page that stops counting") << QStringList{"99+", "5"} << "104+";
        QTest::newRow("part numbers") << QStringList{"3 new", "1.5", "-2", "4"} << "4";
    }
    void a_folder_adds_up_its_programs()
    {
        QFETCH(QStringList, labels);
        QFETCH(QString, sum);
        QCOMPARE(call("sum", {labels}).toString(), sum);
    }

    void only_programs_that_get_messages_wait_to_be_read_data()
    {
        QTest::addColumn<QStringList>("categories");
        QTest::addColumn<QString>("hint");
        QTest::addColumn<bool>("gets");
        QTest::addColumn<QString>("id");
        QTest::newRow("a browser") << QStringList{"Network", "WebBrowser"} << "" << true << "org.example.Program";
        QTest::newRow("a chat program") << QStringList{"Network", "InstantMessaging"} << "" << true
                                        << "org.example.Program";
        QTest::newRow("a mail program") << QStringList{"Network", "Email"} << "" << true << "org.example.Program";
        QTest::newRow("a music player") << QStringList{"Audio", "Music", "Player"} << "" << false
                                        << "org.example.Program";
        QTest::newRow("a game shop") << QStringList{"Network", "FileTransfer", "Game"} << "" << false
                                     << "org.example.Program";
        QTest::newRow("a phone link telling of a message")
            << QStringList{"Utility"} << "im.received" << true << "org.example.Program";
        QTest::newRow("new mail from a helper") << QStringList{} << "email.arrived" << true << "org.example.Program";
        QTest::newRow("a device") << QStringList{} << "device.added" << false << "org.example.Program";
        QTest::newRow("a word that only starts alike")
            << QStringList{} << "image.saved" << false << "org.example.Program";
        QTest::newRow("a web app of Chrome")
            << QStringList{} << "" << true << "chrome-kajebgjangihfbkjfejcanhanjmmbcfd-Default";
        QTest::newRow("a web app of Firefox") << QStringList{} << "" << true << "FFPWA-01HZX4K2T9M3";
        QTest::newRow("a program named after Chrome") << QStringList{"Utility"} << "" << false << "chrome-gnome-shell";
    }
    void only_programs_that_get_messages_wait_to_be_read()
    {
        QFETCH(QStringList, categories);
        QFETCH(QString, hint);
        QFETCH(bool, gets);
        QFETCH(QString, id);
        QCOMPARE(call("getsMessages", {id, categories, QVariantMap{{"category", hint}}}).toBool(), gets);
        if (hint.isEmpty())
        {
            QCOMPARE(call("getsMessages", {id, categories, QVariant()}).toBool(), gets);
        }
    }

    void notifications_wait_until_closed_or_seen()
    {
        QVariantMap waiting;
        const auto step = [&](const char* function, const QVariantList& rest) {
            waiting = call(function, QVariantList{waiting} + rest).toMap();
            return waiting;
        };
        step("arrived", {"chrome", 1});
        step("arrived", {"chrome", 2});
        step("arrived", {"mail", 3});
        // one that is replaced comes again under its id
        step("arrived", {"chrome", 2});
        QCOMPARE(waiting, (QVariantMap{{"chrome", QVariantList{1, 2}}, {"mail", QVariantList{3}}}));
        step("closed", {1});
        QCOMPARE(waiting, (QVariantMap{{"chrome", QVariantList{2}}, {"mail", QVariantList{3}}}));
        step("closed", {77});
        QCOMPARE(waiting.size(), 2);
        step("closed", {2});
        QCOMPARE(waiting, (QVariantMap{{"mail", QVariantList{3}}}));
        step("seen", {"chrome"});
        step("seen", {"mail"});
        QCOMPARE(waiting, QVariantMap());
    }

    void what_changes_nothing_gives_the_same_object_back()
    {
        const QVariantMap waiting{{"chrome", QVariantList{1}}};
        for (const auto& [function, rest] :
            QList<std::pair<QString, QVariantList>>{{"arrived", {"chrome", 1}}, {"closed", {2}}, {"seen", {"mail"}}})
        {
            QVariant same;
            QMetaObject::invokeMethod(probe.get(), "same", Q_RETURN_ARG(QVariant, same), Q_ARG(QVariant, function),
                Q_ARG(QVariant, QVariant(QVariantList{waiting} + rest)));
            QVERIFY2(same.toBool(), qPrintable(function));
        }
    }
};

QTEST_GUILESS_MAIN(TestDockCounts)
#include "test-dock-counts.moc"
