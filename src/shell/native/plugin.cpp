// Makes the module's types known to QML under their QML names.

#include "plugin.hpp"

#include <QFile>
#include <QIcon>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlEngine>
#include <qqml.h>

#include "activated-start.hpp"
#include "active-window.hpp"
#include "application-menu.hpp"
#include "bluetooth-agent.hpp"
#include "clipboard-history.hpp"
#include "desktop-aside.hpp"
#include "desktops.hpp"
#include "dock-badge.hpp"
#include "dock-dig.hpp"
#include "drag-watch.hpp"
#include "emoji-set.hpp"
#include "entry-cursor.hpp"
#include "file-kind.hpp"
#include "file-look.hpp"
#include "folder-contents.hpp"
#include "folder-watch.hpp"
#include "held-keys.hpp"
#include "hidden-programs.hpp"
#include "icon-files.hpp"
#include "icon-origins.hpp"
#include "item-picture.hpp"
#include "login-items.hpp"
#include "launcher-counts.hpp"
#include "lid-watch.hpp"
#include "main-screen.hpp"
#include "menu-registrar.hpp"
#include "open-windows.hpp"
#include "overview-gesture.hpp"
#include "pointer-place.hpp"
#include "program-desktops.hpp"
#include "program-files.hpp"
#include "program-life.hpp"
#include "recent-items.hpp"
#include "running-apps.hpp"
#include "session-watch.hpp"
#include "shortcut-pause.hpp"
#include "sound-pack.hpp"
#include "thumbnails.hpp"
#include "typed-text.hpp"
#include "wallpaper-bridge.hpp"
#include "unresponsive-programs.hpp"
#include "window-attention.hpp"
#include "window-games.hpp"
#include "window-picture-provider.hpp"
#include "window-pictures.hpp"
#include "zone-picker.hpp"

// The shell's own icon theme, which the user may pick apart from the
// programs' (Settings, App Style). Set here, inside the shell alone: the
// environment's QT_QPA_SYSTEM_ICON_THEME stays the programs', as the Dock
// hands its environment to every program it starts. This runs as shell.qml
// is read, before any icon is drawn.
static void use_shell_icon_theme()
{
    QFile settings(qEnvironmentVariable("DESKTOP_SHELL_SETTINGS"));
    if (!settings.open(QIODevice::ReadOnly))
    {
        return;
    }
    const QString theme =
        QJsonDocument::fromJson(settings.readAll()).object().value(QStringLiteral("shell_icon_theme")).toString();
    if (!theme.isEmpty())
    {
        QIcon::setThemeName(theme);
    }
}

void ShellNativePlugin::registerTypes(const char* uri)
{
    use_shell_icon_theme();

    const int major_version = 1;
    const int minor_version = 0;

    qmlRegisterType<ActivatedStart>(uri, major_version, minor_version, "ActivatedStart");
    qmlRegisterType<ActiveWindow>(uri, major_version, minor_version, "ActiveWindow");
    qmlRegisterType<ApplicationMenu>(uri, major_version, minor_version, "ApplicationMenu");
    qmlRegisterType<BluetoothAgent>(uri, major_version, minor_version, "BluetoothAgent");
    qmlRegisterType<ClipboardHistory>(uri, major_version, minor_version, "ClipboardHistory");
    qmlRegisterType<ClipboardSearch>(uri, major_version, minor_version, "ClipboardSearch");
    qmlRegisterType<DesktopAside>(uri, major_version, minor_version, "DesktopAside");
    qmlRegisterType<Desktops>(uri, major_version, minor_version, "Desktops");
    qmlRegisterType<DockDig>(uri, major_version, minor_version, "DockDig");
    qmlRegisterType<DragWatch>(uri, major_version, minor_version, "DragWatch");
    qmlRegisterType<EmojiSet>(uri, major_version, minor_version, "EmojiSet");
    qmlRegisterType<EntryCursor>(uri, major_version, minor_version, "EntryCursor");
    qmlRegisterType<FileKind>(uri, major_version, minor_version, "FileKind");
    qmlRegisterType<FileLook>(uri, major_version, minor_version, "FileLook");
    qmlRegisterType<FolderContents>(uri, major_version, minor_version, "FolderContents");
    qmlRegisterType<FolderWatch>(uri, major_version, minor_version, "FolderWatch");
    qmlRegisterType<HeldKeys>(uri, major_version, minor_version, "HeldKeys");
    qmlRegisterType<HiddenPrograms>(uri, major_version, minor_version, "HiddenPrograms");
    qmlRegisterType<ProgramDesktops>(uri, major_version, minor_version, "ProgramDesktops");
    qmlRegisterType<LoginItems>(uri, major_version, minor_version, "LoginItems");
    qmlRegisterType<IconOrigins>(uri, major_version, minor_version, "IconOrigins");
    qmlRegisterType<IconFiles>(uri, major_version, minor_version, "IconFiles");
    qmlRegisterType<ItemPicture>(uri, major_version, minor_version, "ItemPicture");
    qmlRegisterType<LauncherCounts>(uri, major_version, minor_version, "LauncherCounts");
    qmlRegisterType<LidWatch>(uri, major_version, minor_version, "LidWatch");
    qmlRegisterType<MainScreen>(uri, major_version, minor_version, "MainScreen");
    qmlRegisterType<MenuRegistrar>(uri, major_version, minor_version, "MenuRegistrar");
    qmlRegisterType<OpenWindows>(uri, major_version, minor_version, "OpenWindows");
    qmlRegisterType<OverviewGesture>(uri, major_version, minor_version, "OverviewGesture");
    qmlRegisterType<PointerPlace>(uri, major_version, minor_version, "PointerPlace");
    qmlRegisterType<ProgramFiles>(uri, major_version, minor_version, "ProgramFiles");
    qmlRegisterType<ProgramLife>(uri, major_version, minor_version, "ProgramLife");
    qmlRegisterType<RecentItems>(uri, major_version, minor_version, "RecentItems");
    qmlRegisterType<RunningApps>(uri, major_version, minor_version, "RunningApps");
    qmlRegisterType<SessionWatch>(uri, major_version, minor_version, "SessionWatch");
    qmlRegisterType<ShortcutPause>(uri, major_version, minor_version, "ShortcutPause");
    qmlRegisterType<SoundPack>(uri, major_version, minor_version, "SoundPack");
    qmlRegisterType<TypedText>(uri, major_version, minor_version, "TypedText");
    qmlRegisterType<UnresponsivePrograms>(uri, major_version, minor_version, "UnresponsivePrograms");
    qmlRegisterType<WallpaperBridge>(uri, major_version, minor_version, "WallpaperBridge");
    qmlRegisterType<WindowAttention>(uri, major_version, minor_version, "WindowAttention");
    qmlRegisterType<WindowGames>(uri, major_version, minor_version, "WindowGames");
    qmlRegisterType<WindowPictures>(uri, major_version, minor_version, "WindowPictures");
    qmlRegisterType<ZonePicker>(uri, major_version, minor_version, "ZonePicker");
}

void ShellNativePlugin::initializeEngine(QQmlEngine* engine, const char* uri)
{
    Q_UNUSED(uri)
    // The engine takes ownership of the providers.
    engine->addImageProvider(QStringLiteral("window-picture"), new WindowPictureProvider);
    engine->addImageProvider(QStringLiteral("svg-icon"), new SvgIconProvider);
    engine->addImageProvider(QStringLiteral("theme-icon"), new ThemeIconProvider);
    engine->addImageProvider(QStringLiteral("fitted-icon"), new FittedIconProvider);
    engine->addImageProvider(QStringLiteral("date-page"), new DatePageProvider);
    engine->addImageProvider(QStringLiteral("dock-badge"), new DockBadgeProvider);
    engine->addImageProvider(QStringLiteral("thumbnail"), new ThumbnailProvider);
}
