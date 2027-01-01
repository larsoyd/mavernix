#include <QtTest>

#include <QJsonDocument>
#include <QJsonObject>
#include <QTemporaryDir>
#include <QVBoxLayout>

#include "choices.hpp"
#include "search-field.hpp"

class TestSearchField : public QObject
{
    Q_OBJECT

  private:
    QTemporaryDir folder;

    void start()
    {
        QDir(folder.path()).mkpath(QStringLiteral("theme/images"));
        QImage field(41, 23, QImage::Format_ARGB32);
        field.fill(QColor(250, 250, 250));
        QVERIFY(field.save(folder.filePath(QStringLiteral("theme/images/field.png"))));
        QImage glass(13, 13, QImage::Format_ARGB32);
        glass.fill(QColor(40, 40, 40));
        QVERIFY(glass.save(folder.filePath(QStringLiteral("theme/images/glass.png"))));
        QJsonObject store{
            {QStringLiteral("search_field"), QJsonObject{{QStringLiteral("image"), QStringLiteral("images/field.png")},
                                                         {QStringLiteral("slice"), QJsonArray{0, 11, 0, 11}}}},
            {QStringLiteral("search_icon"), QStringLiteral("images/glass.png")},
        };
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

    // the ring's colour leans blue, the toolbar under it is grey
    static bool blue(const QColor& colour)
    {
        return colour.blue() - colour.red() > 25;
    }

  private slots:
    void theFieldIsTheThemesRoundPictureWithItsMagnifier()
    {
        start();
        Choices choices;
        QWidget window;
        auto* layout = new QVBoxLayout(&window);
        auto* search = new SearchField(choices);
        layout->addWidget(search);
        auto* other = new QLineEdit;
        layout->addWidget(other);
        window.show();
        window.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&window, 2000));
        other->setFocus();
        // the field and 2 px around it for the ring
        QCOMPARE(search->size(), QSize(165 + 4, 23 + 4));
        const QImage image = search->grab().toImage();
        QCOMPARE(image.pixelColor(80, 13), QColor(250, 250, 250));
        // the magnifier sits half the field's height in from the left end
        QCOMPARE(image.pixelColor(2 + 11, 13), QColor(40, 40, 40));
        QVERIFY2(!blue(image.pixelColor(80, 1)), qPrintable(image.pixelColor(80, 1).name()));
    }

    void aThemeWithoutPicturesDrawsAPlainRoundField()
    {
        const QString path = folder.filePath(QStringLiteral("bare.json"));
        QFile file(path);
        QVERIFY(file.open(QIODevice::WriteOnly));
        file.write(QJsonDocument(QJsonObject{{QStringLiteral("theme"), QJsonObject{}},
                                             {QStringLiteral("user_choices_file"), folder.filePath(QStringLiteral("c.json"))}})
                       .toJson());
        file.close();
        qputenv("DESKTOP_SHELL_SETTINGS", path.toUtf8());
        const QPalette before = QApplication::palette();
        auto restore = qScopeGuard([&before]() { QApplication::setPalette(before); });
        QPalette colours = before;
        colours.setColor(QPalette::Base, QColor(255, 0, 0));
        QApplication::setPalette(colours);
        Choices choices;
        SearchField search(choices);
        search.show();
        const QImage image = search.grab().toImage();
        QCOMPARE(image.pixelColor(80, 13), QColor(255, 0, 0));
        // the ends are round, so the corner stays clear
        QVERIFY(image.pixelColor(3, 3) != QColor(255, 0, 0));
        // the drawn 16 px glass stands in for the picture, with the text after it
        QCOMPARE(search.textMargins().left(), 2 + (23 - 16) / 2 + 2 + 16 + 4);
        bool glass = false;
        for (int x = 9; x < 25; ++x)
            glass = glass || image.pixelColor(x, 13) != QColor(255, 0, 0);
        QVERIFY(glass);
    }

    // the style puts a square ring round any field that has not said it draws its own
    void theStyleIsToldToLeaveTheRingToTheField()
    {
        start();
        Choices choices;
        SearchField search(choices);
        QVERIFY(QLineEdit().testAttribute(Qt::WA_MacShowFocusRect));
        QVERIFY(!search.testAttribute(Qt::WA_MacShowFocusRect));
    }

    void focusDrawsTheBlueRingOnlyInTheActiveWindow()
    {
        start();
        Choices choices;
        QWidget window;
        auto* layout = new QVBoxLayout(&window);
        auto* search = new SearchField(choices);
        layout->addWidget(search);
        window.show();
        window.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&window, 2000));
        search->setFocus();
        QVERIFY(search->hasFocus());
        QImage image = search->grab().toImage();
        // on the field's top border and 1 px outside it
        for (const int row : {1, 2})
        {
            QVERIFY2(blue(image.pixelColor(80, row)),
                qPrintable(QStringLiteral("row %1 %2").arg(row).arg(image.pixelColor(80, row).name())));
        }
        QWidget front;
        front.show();
        front.activateWindow();
        QVERIFY(QTest::qWaitForWindowActive(&front, 2000));
        image = search->grab().toImage();
        QVERIFY2(!blue(image.pixelColor(80, 2)), qPrintable(image.pixelColor(80, 2).name()));
    }
};

QTEST_MAIN(TestSearchField)
#include "test-search-field.moc"
