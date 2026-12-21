#include "wallpaper-bridge.hpp"

#include <QDBusConnection>
#include <QDBusError>
#include <QDebug>
#include <QFileInfo>
#include <QRegularExpression>
#include <QUrl>

namespace
{
const QString PLASMA_SERVICE = QStringLiteral("org.kde.plasmashell");
const QString PLASMA_PATH = QStringLiteral("/PlasmaShell");

QString unescapeJsString(const QString& raw, QChar quote)
{
    QString result;
    result.reserve(raw.size());
    for (qsizetype i = 0; i < raw.size(); ++i)
    {
        if (raw[i] == QLatin1Char('\\') && i + 1 < raw.size())
        {
            const QChar next = raw[i + 1];
            if (next == QLatin1Char('\\') || next == quote)
            {
                result.append(next);
                ++i;
                continue;
            }
        }
        result.append(raw[i]);
    }
    return result;
}
} // namespace

WallpaperBridge::WallpaperBridge(QObject* parent) : QObject(parent)
{
    auto bus = QDBusConnection::sessionBus();
    if (!bus.registerObject(PLASMA_PATH, this, QDBusConnection::ExportAllSlots))
        return;
    registered = bus.registerService(PLASMA_SERVICE);
    if (!registered)
    {
        bus.unregisterObject(PLASMA_PATH);
        qWarning().noquote() << "Shell.Native: could not take" << PLASMA_SERVICE << bus.lastError().message();
    }
}

WallpaperBridge::~WallpaperBridge()
{
    if (registered)
    {
        auto bus = QDBusConnection::sessionBus();
        bus.unregisterService(PLASMA_SERVICE);
        bus.unregisterObject(PLASMA_PATH);
    }
}

bool WallpaperBridge::isRegistered() const
{
    return registered;
}

QString WallpaperBridge::parseWallpaperScript(const QString& script)
{
    // match writeConfig("Image", "...") or single-quoted equivalent with escaped quotes
    static const QRegularExpression pattern(
        QStringLiteral(R"(writeConfig\s*\(\s*(['"])Image\1\s*,\s*(['"])((?:\\.|(?!\2).)*)\2\s*\))"));
    const QRegularExpressionMatch match = pattern.match(script);
    if (!match.hasMatch())
        return {};

    const QChar quote = match.captured(2).at(0);
    const QString value = unescapeJsString(match.captured(3), quote);
    if (value.isEmpty())
        return {};

    if (value.startsWith(QLatin1String("file://")))
    {
        const QUrl url(value);
        if (!url.isLocalFile())
            return {};
        return url.toLocalFile();
    }

    if (!QFileInfo(value).isAbsolute())
        return {};
    return value;
}

QString WallpaperBridge::evaluateScript(const QString& script)
{
    const QString path = parseWallpaperScript(script);
    if (path.isEmpty())
    {
        if (calledFromDBus())
            sendErrorReply(QDBusError::NotSupported,
                           QStringLiteral("Only setting the desktop picture is supported on Mavernix"));
        return {};
    }

    const QFileInfo info(path);
    if (!info.exists() || !info.isFile())
    {
        if (calledFromDBus())
            sendErrorReply(QDBusError::InvalidArgs,
                           QStringLiteral("Image file does not exist: %1").arg(path));
        return {};
    }

    emit wallpaperRequested(info.absoluteFilePath());
    return {};
}
