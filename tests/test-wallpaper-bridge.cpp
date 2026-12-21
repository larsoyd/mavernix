#include <QDBusConnection>
#include <QDBusError>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDBusPendingCallWatcher>
#include <QSignalSpy>
#include <QTemporaryDir>
#include <QtTest>

#include "wallpaper-bridge.hpp"

class TestWallpaperBridge : public QObject
{
    Q_OBJECT

  private slots:
    void parsesDolphinScript();
    void parsesFileUrl();
    void parsesSingleQuotesAndEscapes();
    void rejectsUnsupportedScripts();
    void emitsForExistingFileAndSkipsMissing();
    void handlesDbusEvaluateScript();
};

void TestWallpaperBridge::parsesDolphinScript()
{
    const QString script = QStringLiteral(
        "const allDesktops = desktopsForActivity(currentActivity()); "
        "for (i=0; i<allDesktops.length; i++) {    d = allDesktops[i];    "
        "d.wallpaperPlugin = \"org.kde.image\";    "
        "d.currentConfigGroup = Array(\"Wallpaper\", \"org.kde.image\", \"General\");    "
        "d.writeConfig(\"Image\", \"/tmp/my wallpaper.png\")}");
    QCOMPARE(WallpaperBridge::parseWallpaperScript(script), QStringLiteral("/tmp/my wallpaper.png"));
}

void TestWallpaperBridge::parsesFileUrl()
{
    const QString script = QStringLiteral("d.writeConfig(\"Image\", \"file:///tmp/my%20wallpaper.png\")");
    QCOMPARE(WallpaperBridge::parseWallpaperScript(script), QStringLiteral("/tmp/my wallpaper.png"));
}

void TestWallpaperBridge::parsesSingleQuotesAndEscapes()
{
    const QString script = QStringLiteral(R"(d.writeConfig('Image', '/tmp/a\'b\\c.png'))");
    QCOMPARE(WallpaperBridge::parseWallpaperScript(script), QStringLiteral(R"(/tmp/a'b\c.png)"));
}

void TestWallpaperBridge::rejectsUnsupportedScripts()
{
    QCOMPARE(WallpaperBridge::parseWallpaperScript(QStringLiteral("print('hello')")), QString());
    QCOMPARE(WallpaperBridge::parseWallpaperScript(QStringLiteral("d.writeConfig(\"Color\", \"#000\")")), QString());
    QCOMPARE(WallpaperBridge::parseWallpaperScript(QStringLiteral("d.writeConfig(\"Image\", \"\")")), QString());
    QCOMPARE(WallpaperBridge::parseWallpaperScript(QStringLiteral("d.writeConfig(\"Image\", \"relative.png\")")),
             QString());
    QCOMPARE(WallpaperBridge::parseWallpaperScript(QStringLiteral("d.writeConfig(\"Image\", \"https://example.com/a.png\")")),
             QString());
}

void TestWallpaperBridge::emitsForExistingFileAndSkipsMissing()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString imagePath = dir.filePath(QStringLiteral("pic.png"));
    QFile file(imagePath);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write("png");
    file.close();

    WallpaperBridge bridge;
    QSignalSpy spy(&bridge, &WallpaperBridge::wallpaperRequested);

    const QString validScript = QStringLiteral("d.writeConfig(\"Image\", \"%1\")").arg(imagePath);
    bridge.evaluateScript(validScript);
    QCOMPARE(spy.count(), 1);
    QCOMPARE(spy.takeFirst().at(0).toString(), QFileInfo(imagePath).absoluteFilePath());

    const QString missingScript = QStringLiteral("d.writeConfig(\"Image\", \"%1\")").arg(dir.filePath("missing.png"));
    bridge.evaluateScript(missingScript);
    QCOMPARE(spy.count(), 0);

    const QString dirScript = QStringLiteral("d.writeConfig(\"Image\", \"%1\")").arg(dir.path());
    bridge.evaluateScript(dirScript);
    QCOMPARE(spy.count(), 0);
}

void TestWallpaperBridge::handlesDbusEvaluateScript()
{
    QTemporaryDir dir;
    QVERIFY(dir.isValid());
    const QString imagePath = dir.filePath(QStringLiteral("pic.png"));
    QFile file(imagePath);
    QVERIFY(file.open(QIODevice::WriteOnly));
    file.write("png");
    file.close();

    WallpaperBridge bridge;
    if (!bridge.isRegistered())
        QSKIP("No private session bus available");

    QSignalSpy spy(&bridge, &WallpaperBridge::wallpaperRequested);

    auto call = [](const QString& script) {
        QDBusMessage message = QDBusMessage::createMethodCall(
            QStringLiteral("org.kde.plasmashell"), QStringLiteral("/PlasmaShell"),
            QStringLiteral("org.kde.PlasmaShell"), QStringLiteral("evaluateScript"));
        message.setArguments({script});
        QDBusPendingCall pending = QDBusConnection::sessionBus().asyncCall(message, 5000);
        QDBusPendingCallWatcher watcher(pending);
        QSignalSpy finished(&watcher, &QDBusPendingCallWatcher::finished);
        if (!finished.wait(5000))
            return QDBusMessage::createError(QDBusError::TimedOut, QStringLiteral("D-Bus call timed out"));
        return pending.reply();
    };

    const QDBusMessage ok = call(QStringLiteral("d.writeConfig(\"Image\", \"%1\")").arg(imagePath));
    QCOMPARE(ok.type(), QDBusMessage::ReplyMessage);
    QCOMPARE(spy.count(), 1);
    QCOMPARE(spy.takeFirst().at(0).toString(), QFileInfo(imagePath).absoluteFilePath());

    const QDBusMessage unsupported = call(QStringLiteral("print('nope')"));
    QCOMPARE(unsupported.type(), QDBusMessage::ErrorMessage);
    QVERIFY(unsupported.errorName().contains(QStringLiteral("NotSupported")));
    QCOMPARE(spy.count(), 0);

    const QDBusMessage missing = call(QStringLiteral("d.writeConfig(\"Image\", \"%1\")").arg(dir.filePath("nope.png")));
    QCOMPARE(missing.type(), QDBusMessage::ErrorMessage);
    QVERIFY(missing.errorName().contains(QStringLiteral("InvalidArgs")));
    QCOMPARE(spy.count(), 0);
}

QTEST_MAIN(TestWallpaperBridge)
#include "test-wallpaper-bridge.moc"
