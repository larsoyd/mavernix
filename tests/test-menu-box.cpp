#include <QQmlComponent>
#include <QQmlEngine>
#include <QtTest>

#include <memory>

class TestMenuBox : public QObject
{
    Q_OBJECT

  private:
    QQmlEngine engine;

    // one menu with a single row, given a submenu or not, under the given [menu] looks
    qreal width(const QString& looks, bool submenu)
    {
        QQmlComponent component(&engine);
        component.setData(QStringLiteral(
            "import QtQuick\n"
            "import \"file://" SHELL_DIR "\"\n"
            "MenuBox {\n"
            "    settings: ({theme_directory: '', theme: {menu: %1, fonts: {menu: {family: 'sans-serif', size: 14}}}})\n"
            "    items: [{id: 1, label: 'Claude — 81.0% remaining', enabled: true, separator: false,\n"
            "             checkable: false, checked: false, shortcut: [],\n"
            "             children: %2}]\n"
            "}\n").arg(looks, submenu ? QStringLiteral("[{id: 2, label: 'Weekly', enabled: false, separator: false, "
                                                       "checkable: false, checked: false, shortcut: [], children: []}]")
                                       : QStringLiteral("[]")).toUtf8(),
            QUrl());
        std::unique_ptr<QObject> menu(component.create());
        if (!menu) {
            qWarning() << component.errorString();
            return -1;
        }
        return menu->property("width").toReal();
    }

    // a whole [menu] table, so a missing key cannot hide behind a warning
    static QString looks(const QString& arrowShape)
    {
        return QStringLiteral(
            "Object.assign({background: '#fffffff2', corner_radius: 5, padding: 4, item_height: 19,"
            " text_baseline_row: 14, text_inset: 21, text_color: '#000000', disabled_text_color: '#00000066',"
            " separator_height: 12, separator_line_row: 7, separator_color: '#0000001a', highlight: {color: '#3d7fe0'},"
            " highlight_text_color: '#ffffff', shortcut_end_inset: 11, shortcut_gap: 20, rim: '#00000024',"
            " submenu_arrow: '\u25b6', check_mark: '\u2713', key_symbols: {}}, %1)").arg(arrowShape);
    }

  private slots:
    void init()
    {
        QTest::failOnWarning(QRegularExpression(QStringLiteral(".*")));
    }

    void drawnArrowGetsRoomAfterTheLabel()
    {
        const QString drawn = looks(QStringLiteral(
            "{submenu_arrow_shape: {width: 7, height: 9, color: '#404040', end_inset: 13, middle_above_baseline: 5}}"));
        const qreal plain = width(drawn, false);
        QVERIFY(plain > 0);
        // gap, then the triangle, then its own end inset in place of the shortcut's
        QCOMPARE(width(drawn, true) - plain, 20 + 7 + 13 - 11);
    }

    void textArrowGetsRoomAfterTheLabel()
    {
        const QString text = looks(QStringLiteral("{}"));
        const qreal plain = width(text, false);
        QVERIFY(plain > 0);
        QVERIFY(width(text, true) - plain > 20);
    }
};

QTEST_MAIN(TestMenuBox)
#include "test-menu-box.moc"
