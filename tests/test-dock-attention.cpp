#include <QFile>
#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

// when and how high an icon bounces for a program that wants attention
class TestDockAttention : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;
    std::unique_ptr<QObject> probe;

    double call(const char* name, const QVariantList& given)
    {
        QVariant result;
        QVariantList all = given;
        all.resize(5);
        QMetaObject::invokeMethod(probe.get(), name, Q_RETURN_ARG(QVariant, result), Q_ARG(QVariant, all[0]), Q_ARG(QVariant, all[1]),
            Q_ARG(QVariant, all[2]), Q_ARG(QVariant, all[3]), Q_ARG(QVariant, all[4]));
        return result.isValid() ? result.toDouble() : -1;
    }

  private slots:
    void initTestCase()
    {
        QQmlComponent component(&engine);
        component.setData("import QtQml\n"
                          "import \"file://" SHELL_DIR "/DockAttention.js\" as DockAttention\n"
                          "QtObject {\n"
                          "  function nextBounce(ms, b, c, d, e) { return DockAttention.nextBounce(ms) }\n"
                          "  function rebound(ms, b, c, d, e) { return DockAttention.rebound(ms) }\n"
                          "  function lasts(a, b, c, d, e) { return DockAttention.reboundsMs }\n"
                          "  function lift(share, height, shape, sunk, sunkBy) {\n"
                          "    return DockAttention.lift(share, height, shape, sunk, sunkBy)\n"
                          "  }\n"
                          "}\n",
            QUrl());
        probe.reset(component.create());
        QVERIFY2(probe != nullptr, qPrintable(component.errorString()));
    }

    // answers of the proved rule, one to a line as "bounce NOW = NEXT"
    void theNextBounceIsTheProvedOne()
    {
        QFile file(qEnvironmentVariable("LAYOUT_CASES", QStringLiteral(LAYOUT_CASES)));
        QVERIFY2(file.open(QIODevice::ReadOnly), qPrintable(file.errorString()));
        int seen = 0;
        while (!file.atEnd())
        {
            const QList<QByteArray> words = file.readLine().trimmed().split(' ');
            if (words.first() != "bounce")
            {
                continue;
            }
            QCOMPARE(words.size(), 4);
            QCOMPARE(call("nextBounce", {words[1].toInt()}), words[3].toDouble());
            seen++;
        }
        QVERIFY(seen >= 100);
    }

    void oneBounceHasTwoRebounds_data()
    {
        QTest::addColumn<double>("ms");
        QTest::addColumn<double>("share");
        QTest::newRow("starts") << 0.0 << 0.0;
        QTest::newRow("on its way") << 125.0 << 0.75;
        QTest::newRow("its top") << 250.0 << 1.0;
        QTest::newRow("down again") << 500.0 << 0.0;
        QTest::newRow("half as high") << 663.0 << 0.5;
        QTest::newRow("down twice") << 826.0 << 0.0;
        QTest::newRow("a quarter as high") << 932.0 << 0.25;
        QTest::newRow("done") << 1038.0 << 0.0;
        QTest::newRow("rests") << 1500.0 << 0.0;
    }

    void oneBounceHasTwoRebounds()
    {
        QFETCH(double, ms);
        QFETCH(double, share);
        QVERIFY2(qAbs(call("rebound", {ms}) - share) < 1e-9, qPrintable(QString::number(call("rebound", {ms}))));
    }

    void theyAreOverWellBeforeTheNext()
    {
        QCOMPARE(call("lasts", {}), 1038.0);
    }

    // as high as the icon, and from below the edge a hidden dock's icon comes to where it would stand
    void anIconRisesByItsOwnHeight()
    {
        const QVariantList shape{1.0, 1.0};
        QCOMPARE(call("lift", {1.0, 64, shape, 0.0, 0.0}), 65.0);
        QCOMPARE(call("lift", {0.5, 64, shape, 0.0, 0.0}), 32.5);
        QCOMPARE(call("lift", {1.0, 64, shape, 1.0, 80.0}), 80.0);
        QCOMPARE(call("lift", {1.0, 64, shape, 0.5, 40.0}), 72.5);
        QCOMPARE(call("lift", {0.0, 64, shape, 1.0, 80.0}), 0.0);
    }
};

QTEST_MAIN(TestDockAttention)
#include "test-dock-attention.moc"
