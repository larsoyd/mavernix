#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

class TestScreenPlace : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    static QVariantMap screen(const QString& name, int x, int y, int width, int height)
    {
        return {{QStringLiteral("name"), name}, {QStringLiteral("x"), x}, {QStringLiteral("y"), y},
            {QStringLiteral("width"), width}, {QStringLiteral("height"), height}};
    }

    QString under(const QVariantList& screens, double x, double y)
    {
        QVariant result;
        const bool called = QMetaObject::invokeMethod(probe.get(), "under", Q_RETURN_ARG(QVariant, result),
            Q_ARG(QVariant, QVariant(screens)), Q_ARG(QVariant, x), Q_ARG(QVariant, y));
        return called ? result.toString() : QStringLiteral("[not called]");
    }

    // a wide screen with two smaller ones on its right, and one left of the origin
    const QVariantList row = {screen(QStringLiteral("wide"), 0, 0, 3440, 1440), screen(QStringLiteral("next"), 3440, 0, 2560, 1440),
        screen(QStringLiteral("far"), 6000, 200, 2560, 1440), screen(QStringLiteral("left"), -1280, -100, 1280, 720)};

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/ScreenPlace.js\" as ScreenPlace\n"
                          "QtObject {\n"
                          "  function under(screens, x, y) { return ScreenPlace.under(screens, x, y)?.name ?? \"none\" }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    void aPointIsOnTheScreenAroundIt_data()
    {
        QTest::addColumn<double>("x");
        QTest::addColumn<double>("y");
        QTest::addColumn<QString>("wanted");
        QTest::newRow("middle") << 1720.0 << 720.0 << "wide";
        QTest::newRow("first corner") << 0.0 << 0.0 << "wide";
        QTest::newRow("last bit of a screen") << 3439.996 << 1439.996 << "wide";
        QTest::newRow("a shared edge is the next one's") << 3440.0 << 10.0 << "next";
        QTest::newRow("far one's top") << 6000.0 << 200.0 << "far";
        QTest::newRow("above the far one") << 6100.0 << 199.0 << "none";
        QTest::newRow("under the wide one") << 100.0 << 1440.0 << "none";
        QTest::newRow("past the last") << 8560.0 << 300.0 << "none";
        QTest::newRow("left of the origin") << -5.0 << 100.0 << "left";
        QTest::newRow("no place") << qQNaN() << qQNaN() << "none";
    }

    void aPointIsOnTheScreenAroundIt()
    {
        QFETCH(double, x);
        QFETCH(double, y);
        QFETCH(QString, wanted);
        QCOMPARE(under(row, x, y), wanted);
    }

    void noScreensHoldNothing()
    {
        QCOMPARE(under({}, 10, 10), QStringLiteral("none"));
    }
};

QTEST_GUILESS_MAIN(TestScreenPlace)
#include "test-screen-place.moc"
