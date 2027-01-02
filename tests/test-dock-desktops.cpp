#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// which desktop a program was given, under any of the names its windows go by
class TestDockDesktops : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    QVariant call(const char* name, const QVariantList& given)
    {
        QVariant result;
        QVariantList all = given;
        all.resize(3);
        const bool called = QMetaObject::invokeMethod(probe.get(), name, Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, all[0]),
            Q_ARG(QVariant, all[1]), Q_ARG(QVariant, all[2]));
        return called ? result : QVariant();
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockDesktops.js\" as DockDesktops\n"
                          "QtObject {\n"
                          "  function names(entry, windows, unused) { return DockDesktops.names(entry, windows) }\n"
                          "  function given(assigned, names, unused) { return DockDesktops.given(assigned, names) }\n"
                          "  function assign(assigned, names, desktop) { return DockDesktops.assign(assigned, names, desktop) }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void aProgramGoesByItsEntryAndItsWindows()
    {
        const QVariantMap entry{{QStringLiteral("id"), QStringLiteral("org.gimp.GIMP")}, {QStringLiteral("startupClass"), QStringLiteral("gimp-3")}};
        const QVariantList windows{QVariantMap{{QStringLiteral("appId"), QStringLiteral("gimp")}},
            QVariantMap{{QStringLiteral("appId"), QStringLiteral("gimp-3")}}, QVariantMap{{QStringLiteral("appId"), QString()}}};
        QCOMPARE(call("names", {entry, windows}).toStringList(),
            QStringList({QStringLiteral("org.gimp.GIMP"), QStringLiteral("gimp-3"), QStringLiteral("gimp")}));
        QCOMPARE(call("names", {QVariant::fromValue(nullptr), windows}).toStringList(),
            QStringList({QStringLiteral("gimp"), QStringLiteral("gimp-3")}));
    }

    void anyNameTellsTheDesktop()
    {
        const QVariantMap assigned{{QStringLiteral("gimp"), 2}, {QStringLiteral("foot"), QStringLiteral("all")}};
        QCOMPARE(call("given", {assigned, QStringList{QStringLiteral("org.gimp.GIMP"), QStringLiteral("gimp")}}).toInt(), 2);
        QCOMPARE(call("given", {assigned, QStringList{QStringLiteral("foot")}}).toString(), QStringLiteral("all"));
        QVERIFY(!call("given", {assigned, QStringList{QStringLiteral("firefox")}}).isValid());
        QVERIFY(!call("given", {QVariant(), QStringList{QStringLiteral("firefox")}}).isValid());
    }

    void aDesktopIsKeptUnderEveryNameAndTheOthersStay()
    {
        const QVariantMap assigned{{QStringLiteral("gimp"), 2}, {QStringLiteral("foot"), QStringLiteral("all")}};
        const QStringList names{QStringLiteral("org.gimp.GIMP"), QStringLiteral("gimp")};
        QCOMPARE(call("assign", {assigned, names, 3}).toMap(),
            (QVariantMap{{QStringLiteral("org.gimp.GIMP"), 3}, {QStringLiteral("gimp"), 3}, {QStringLiteral("foot"), QStringLiteral("all")}}));
        QCOMPARE(call("assign", {assigned, names, QVariant()}).toMap(), (QVariantMap{{QStringLiteral("foot"), QStringLiteral("all")}}));
        QCOMPARE(call("assign", {QVariant(), names, QStringLiteral("all")}).toMap().size(), 2);
    }
};

QTEST_MAIN(TestDockDesktops)
#include "test-dock-desktops.moc"
