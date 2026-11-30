#include <QtTest>

#include <QJsonDocument>
#include <QJsonObject>
#include <QSignalSpy>
#include <QTemporaryDir>

#include "back-forward.hpp"
#include "choices.hpp"

// each picture one flat grey, so a pixel says which one was drawn
static const QList<QPair<QString, int>> PICTURES = {
    {QStringLiteral("capsule"), 200},
    {QStringLiteral("capsule-pressed"), 60},
    {QStringLiteral("capsule-inactive"), 120},
    {QStringLiteral("line"), 10},
    {QStringLiteral("line-inactive"), 230},
    {QStringLiteral("back"), 30},
    {QStringLiteral("back-dim"), 150},
    {QStringLiteral("forward"), 40},
    {QStringLiteral("forward-dim"), 160},
};

class TestBackForward : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;

    static QJsonObject picture(const QString& name, bool sliced)
    {
        QJsonObject fill{{QStringLiteral("image"), QStringLiteral("images/%1.png").arg(name)}};
        if (sliced)
            fill[QStringLiteral("slice")] = QJsonArray{0, 5, 0, 5};
        return fill;
    }

    void start(bool withInactiveLine)
    {
        QDir(folder.path()).mkpath(QStringLiteral("theme/images"));
        for (const auto& [name, grey] : PICTURES)
        {
            const bool glyph = name.startsWith(QLatin1String("back")) || name.startsWith(QLatin1String("forward"));
            const QSize size = glyph ? QSize(9, 11) : name.startsWith(QLatin1String("line")) ? QSize(1, 20) : QSize(32, 23);
            QImage image(size, QImage::Format_ARGB32);
            image.fill(QColor(grey, grey, grey));
            QVERIFY(image.save(folder.filePath(QStringLiteral("theme/images/%1.png").arg(name))));
        }
        QJsonObject store{
            {QStringLiteral("back_forward_size"), QJsonArray{53, 23}},
            {QStringLiteral("back_forward"), picture(QStringLiteral("capsule"), true)},
            {QStringLiteral("back_forward_pressed"), picture(QStringLiteral("capsule-pressed"), true)},
            {QStringLiteral("back_forward_inactive"), picture(QStringLiteral("capsule-inactive"), true)},
            {QStringLiteral("back_forward_separator"), picture(QStringLiteral("line"), false)},
            {QStringLiteral("back_forward_separator_width"), 1},
            {QStringLiteral("back_forward_separator_inset"), QJsonArray{1, 2}},
            {QStringLiteral("back_glyph"), QStringLiteral("images/back.png")},
            {QStringLiteral("back_glyph_disabled"), QStringLiteral("images/back-dim.png")},
            {QStringLiteral("forward_glyph"), QStringLiteral("images/forward.png")},
            {QStringLiteral("forward_glyph_disabled"), QStringLiteral("images/forward-dim.png")},
        };
        if (withInactiveLine)
            store[QStringLiteral("back_forward_separator_inactive")] = picture(QStringLiteral("line-inactive"), false);
        QJsonObject settings{
            {QStringLiteral("theme"), QJsonObject{{QStringLiteral("app_store"), store}}},
            {QStringLiteral("theme_directory"), folder.filePath(QStringLiteral("theme"))},
            {QStringLiteral("user_choices_file"), folder.filePath(QStringLiteral("choices.json"))},
        };
        const QString path = folder.filePath(QStringLiteral("settings.json"));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(QJsonDocument(settings).toJson());
        file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
    }

    static int grey(const QImage& image, int x, int y)
    {
        return image.pixelColor(x, y).green();
    }

    static void activate(QWidget& window)
    {
        window.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&window, 2000));
    }

  private slots:
    void drawsOneCapsuleWithALineAndTwoTriangles()
    {
        start(true);
        Choices choices;
        BackForward pair(choices);
        pair.setUsable(true, true);
        pair.show();
        activate(pair);
        QCOMPARE(pair.size(), QSize(53, 23));
        const QImage image = pair.grab().toImage();
        QCOMPARE(grey(image, 3, 12), 200);
        QCOMPARE(grey(image, 49, 12), 200);
        // the line sits on the seam, the first column of the right half
        QCOMPARE(grey(image, 26, 10), 10);
        QCOMPARE(grey(image, 26, 0), 200);
        QCOMPARE(grey(image, 26, 22), 200);
        QCOMPARE(grey(image, 13, 11), 30);
        QCOMPARE(grey(image, 40, 11), 40);
    }

    void aHalfWithNowhereToGoIsDimmedAndIgnoresClicks()
    {
        start(true);
        Choices choices;
        BackForward pair(choices);
        pair.setUsable(false, true);
        pair.show();
        activate(pair);
        QSignalSpy back(&pair, &BackForward::backChosen);
        QSignalSpy forward(&pair, &BackForward::forwardChosen);
        const QImage image = pair.grab().toImage();
        QCOMPARE(grey(image, 13, 11), 150);
        QCOMPARE(grey(image, 40, 11), 40);
        QTest::mouseClick(&pair, Qt::LeftButton, {}, QPoint(10, 11));
        QTest::mouseClick(&pair, Qt::LeftButton, {}, QPoint(45, 11));
        QCOMPARE(back.count(), 0);
        QCOMPARE(forward.count(), 1);
    }

    void aPressedHalfDarkensAlone()
    {
        start(true);
        Choices choices;
        BackForward pair(choices);
        pair.setUsable(true, true);
        pair.show();
        activate(pair);
        QSignalSpy back(&pair, &BackForward::backChosen);
        QTest::mousePress(&pair, Qt::LeftButton, {}, QPoint(10, 11));
        const QImage image = pair.grab().toImage();
        QCOMPARE(grey(image, 3, 12), 60);
        QCOMPARE(grey(image, 49, 12), 200);
        QCOMPARE(back.count(), 0);
        // let go outside the half and nothing is chosen
        QTest::mouseRelease(&pair, Qt::LeftButton, {}, QPoint(45, 11));
        QCOMPARE(back.count(), 0);
        QCOMPARE(grey(pair.grab().toImage(), 3, 12), 200);
    }

    void aWindowBehindOthersFadesTheWholePair()
    {
        start(true);
        Choices choices;
        BackForward pair(choices);
        pair.setUsable(true, true);
        QWidget other;
        pair.show();
        other.show();
        activate(other);
        QVERIFY(!pair.isActiveWindow());
        const QImage image = pair.grab().toImage();
        QCOMPARE(grey(image, 3, 12), 120);
        QCOMPARE(grey(image, 26, 10), 230);
        QCOMPARE(grey(image, 13, 11), 150);
        QCOMPARE(grey(image, 40, 11), 160);
    }

    void aThemeWithoutPicturesDrawsColoursAndTriangles()
    {
        QJsonObject store{
            {QStringLiteral("back_forward_size"), QJsonArray{56, 24}},
            {QStringLiteral("back_forward"), QJsonObject{{QStringLiteral("color"), QStringLiteral("#ffffff")},
                                                         {QStringLiteral("radius"), 4},
                                                         {QStringLiteral("border"), QJsonObject{{QStringLiteral("color"), QStringLiteral("#b0b0b0")},
                                                                                                {QStringLiteral("width"), 1}}}}},
            {QStringLiteral("back_forward_separator"), QJsonObject{{QStringLiteral("color"), QStringLiteral("#b0b0b0")}}},
            {QStringLiteral("back_forward_separator_width"), 1},
            {QStringLiteral("back_forward_separator_inset"), QJsonArray{1, 1}},
            {QStringLiteral("arrow_color"), QStringLiteral("#000000")},
        };
        QJsonObject settings{
            {QStringLiteral("theme"), QJsonObject{{QStringLiteral("app_store"), store}}},
            {QStringLiteral("theme_directory"), folder.path()},
            {QStringLiteral("user_choices_file"), folder.filePath(QStringLiteral("choices.json"))},
        };
        const QString path = folder.filePath(QStringLiteral("plain.json"));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(QJsonDocument(settings).toJson());
        file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
        Choices choices;
        BackForward pair(choices);
        pair.setUsable(true, true);
        pair.show();
        activate(pair);
        QCOMPARE(pair.size(), QSize(56, 24));
        const QImage image = pair.grab().toImage();
        QCOMPARE(image.pixelColor(4, 3), QColor("#ffffff"));
        QCOMPARE(image.pixelColor(10, 0), QColor("#b0b0b0"));
        QCOMPARE(image.pixelColor(28, 12), QColor("#b0b0b0"));
        // a dark triangle in the middle of each half
        QVERIFY2(grey(image, 14, 12) < 100, qPrintable(QString::number(grey(image, 14, 12))));
        QVERIFY2(grey(image, 42, 12) < 100, qPrintable(QString::number(grey(image, 42, 12))));
    }

    void anOlderThemeKeepsItsOneLine()
    {
        start(false);
        Choices choices;
        BackForward pair(choices);
        pair.setUsable(true, true);
        QWidget other;
        pair.show();
        other.show();
        activate(other);
        QCOMPARE(grey(pair.grab().toImage(), 26, 10), 10);
    }
};

QTEST_MAIN(TestBackForward)
#include "test-back-forward.moc"
