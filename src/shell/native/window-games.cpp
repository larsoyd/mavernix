#include "window-games.hpp"

#include <QDebug>
#include <QDir>
#include <QFile>
#include <QFutureWatcher>
#include <QJsonArray>
#include <QRegularExpression>
#include <QStandardPaths>
#include <QtConcurrent>

#include "thumbnails.hpp"

using namespace game_facts;

namespace
{
QByteArray contents(const QString& path)
{
    QFile file(path);
    return file.open(QIODevice::ReadOnly) ? file.readAll() : QByteArray();
}

// app ids that say what a window is and not whose it is
bool isGeneric(const QString& appId)
{
    static const QRegularExpression generic("^(|toolkit|picture[- ]in[- ]picture)$",
                                            QRegularExpression::CaseInsensitiveOption);
    return generic.match(appId).hasMatch();
}

QList<Shortcut> installedEntries()
{
    QList<Shortcut> entries;
    QStringList seen;
    for (const QString& path : QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation))
    {
        const QDir folder(path);
        for (const QString& name : folder.entryList({"*.desktop"}, QDir::Files))
        {
            if (!seen.contains(name))
            {
                seen << name;
                entries << shortcutOf(folder.filePath(name), QString::fromUtf8(contents(folder.filePath(name))));
            }
        }
    }
    return entries;
}
}

WindowGames::WindowGames(QObject* parent) : QObject(parent)
{
    connect(&compositor, &CompositorSocket::connected, this, &WindowGames::startWatching);
    connect(&compositor, &CompositorSocket::eventReceived, this, [this](const QJsonObject& event) {
        const QString name = event.value("event").toString();
        const QJsonObject view = event.value("view").toObject();
        if (name == "view-mapped")
        {
            takeView(view);
            resolveLaunchers();
        }
        else if (name == "view-unmapped")
        {
            views.remove(view.value("id").toInt(-1));
            resolveLaunchers();
        }
        else if (name == "view-app-id-changed" || name == "view-title-changed")
        {
            changeView(view);
        }
    });
    compositor.open();
}

int WindowGames::revision() const
{
    return changes;
}

void WindowGames::startWatching()
{
    const QJsonObject wanted{
        {"events", QJsonArray{"view-mapped", "view-unmapped", "view-app-id-changed", "view-title-changed"}}};
    compositor.request("window-rules/events/watch", wanted, [](const QJsonObject&) {});
    compositor.request("window-rules/list-views", {}, [this](const QJsonObject& answer) {
        for (const QJsonValue& window : answer.value("list").toArray())
        {
            takeView(window.toObject());
        }
        resolveLaunchers();
    });
}

// all of it is kept by app id, and nameless windows share nothing
void WindowGames::takeProcess(const QJsonObject& description)
{
    if (description.value("app-id").toString().isEmpty())
    {
        return;
    }
    takeWindow(description);
    takeShortcut(description);
    takeProgram(description);
}

void WindowGames::takeWindow(const QJsonObject& description)
{
    const QString appId = description.value("app-id").toString();
    const int pid = description.value("pid").toInt(-1);
    const ProcessGame game = gameOfEnvironment(contents(QString("/proc/%1/environ").arg(pid)));
    const ProcessGame previous = games.value(appId);
    if (game.steamId == previous.steamId && game.name == previous.name)
    {
        return;
    }
    qDebug().noquote() << "[games] app=" + appId << "steam_id=" + game.steamId << "name=" + game.name;
    games.insert(appId, game);
    changes += 1;
    emit changed();
}

void WindowGames::takeView(const QJsonObject& description)
{
    takeProcess(description);
    if (description.value("role").toString("toplevel") != "toplevel")
    {
        return;
    }
    View view{description.value("app-id").toString(), description.value("title").toString(),
              description.value("pid").toInt(-1), {}, false, false, false, {}};
    inspect(view);
    views.insert(description.value("id").toInt(-1), view);
}

void WindowGames::changeView(const QJsonObject& description)
{
    const auto view = views.find(description.value("id").toInt(-1));
    if (view == views.end())
    {
        return;
    }
    const QString appId = description.value("app-id").toString(view->appId);
    const QString title = description.value("title").toString(view->title);
    if (appId == view->appId && title == view->title)
    {
        return;
    }
    const bool renamed = appId != view->appId;
    view->appId = appId;
    view->title = title;
    if (renamed)
    {
        takeProcess({{"app-id", appId}, {"pid", view->pid}});
    }
    resolveLaunchers();
}

void WindowGames::inspect(View& view) const
{
    // a withdrawn x11 window has no pid and says nothing about the launch
    if (view.pid <= 0)
    {
        return;
    }
    view.unit = entryIdsOfCgroup(contents(QString("/proc/%1/cgroup").arg(view.pid)));
    for (const QString& id : std::as_const(view.unit))
    {
        const QString file = QStandardPaths::locate(QStandardPaths::ApplicationsLocation, id + ".desktop");
        if (file.isEmpty())
        {
            continue;
        }
        const Shortcut entry = shortcutOf(file, QString::fromUtf8(contents(file)));
        view.installed = true;
        view.terminal = isTerminal(entry);
        view.loader = opensWindowsPrograms(entry);
        if (view.loader)
        {
            qDebug().noquote() << "[games] app=" + view.appId << "launcher=" + id << "skipped=loader";
            view.unit.clear();
        }
        break;
    }
    if (view.loader || (view.installed && !view.terminal))
    {
        return;
    }
    QString program = QFileInfo(QString("/proc/%1/exe").arg(view.pid)).symLinkTarget().section('/', -1);
    program.remove(" (deleted)");
    view.program = entryOfProgram(program, installedEntries());
}

// from the unit, else a sibling window, else the program
QStringList WindowGames::entriesOf(int id) const
{
    const View view = views.value(id);
    if (view.loader || (view.installed && !(view.terminal && isGeneric(view.appId))))
    {
        return view.unit;
    }
    for (auto other = views.begin(); other != views.end(); ++other)
    {
        const bool sharesUnit = !view.terminal && !view.unit.isEmpty() && other->unit == view.unit;
        if (other.key() != id && !other->loader && !isGeneric(other->appId) && (other->pid == view.pid || sharesUnit))
        {
            return other->installed && !other->terminal ? other->unit : QStringList{other->appId};
        }
    }
    return view.program.isEmpty() ? view.unit : QStringList{view.program};
}

void WindowGames::resolveLaunchers()
{
    QHash<QString, QStringList> byApp;
    QHash<QPair<QString, QString>, QStringList> byWindow;
    // in the order of their ids, so the newest window speaks for its app id
    for (auto view = views.cbegin(); view != views.cend(); ++view)
    {
        if (view->pid > 0)
        {
            const QStringList ids = entriesOf(view.key());
            byApp.insert(view->appId, ids);
            byWindow.insert({view->appId, view->title}, ids);
        }
    }
    bool differs = false;
    for (auto window = byWindow.cbegin(); window != byWindow.cend(); ++window)
    {
        differs = differs || windowLaunchers.value(window.key()) != window.value();
    }
    // a closed window is no news, its toplevel may outlive it for a moment
    windowLaunchers = byWindow;
    for (auto app = byApp.cbegin(); app != byApp.cend(); ++app)
    {
        if (launchers.value(app.key()) != app.value())
        {
            qDebug().noquote() << "[games] app=" + app.key() << "launcher=" + app.value().join(',');
            launchers.insert(app.key(), app.value());
            differs = true;
        }
    }
    if (differs)
    {
        changes += 1;
        emit changed();
    }
}

// the desktop launcher a window came from when no installed entry names it
void WindowGames::takeShortcut(const QJsonObject& description)
{
    const QString appId = description.value("app-id").toString();
    const int pid = description.value("pid").toInt(-1);
    if (pid <= 0)
    {
        return;
    }
    const QStringList installed = QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
    const QString launched = launchedShortcut(contents(QString("/proc/%1/environ").arg(pid)), pid, installed);
    Shortcut found = launched.isEmpty() ? Shortcut{} : shortcutOf(launched, QString::fromUtf8(contents(launched)));
    QString via = "environ";
    if (found.name.isEmpty())
    {
        QList<Shortcut> desktop;
        const QDir folder(shortcutFolder);
        for (const QString& name : folder.entryList({"*.desktop"}, QDir::Files))
        {
            desktop << shortcutOf(folder.filePath(name), QString::fromUtf8(contents(folder.filePath(name))));
        }
        const QList<Shortcut> claims = shortcutsFor(appId, desktop);
        if (claims.size() > 1)
        {
            qWarning().noquote() << "[games] app=" + appId << "shortcut=none reason=clash count=" +
                                                                     QString::number(claims.size());
        }
        found = claims.size() == 1 ? claims.first() : Shortcut{};
        via = "desktop";
    }
    if (found.path == shortcuts.value(appId).path)
    {
        return;
    }
    qDebug().noquote() << "[games] app=" + appId << "shortcut=" + found.path << "via=" + via;
    shortcuts.insert(appId, found);
    changes += 1;
    emit changed();
}

// the icon of the exe a wine window runs, as the finder shows it
void WindowGames::takeProgram(const QJsonObject& description)
{
    const QString appId = description.value("app-id").toString();
    const int pid = description.value("pid").toInt(-1);
    if (pid <= 0)
    {
        return;
    }
    const QString program = programOfMaps(appId, contents(QString("/proc/%1/maps").arg(pid)));
    if (program == programs.value(appId))
    {
        return;
    }
    programs.insert(appId, program);
    changes += 1;
    emit changed();
    if (program.isEmpty())
    {
        return;
    }
    // a preview can take seconds to make
    auto* watcher = new QFutureWatcher<QString>(this);
    connect(watcher, &QFutureWatcher<QString>::finished, this, [this, watcher, appId, program] {
        watcher->deleteLater();
        qDebug().noquote() << "[games] app=" + appId << "program=" + program << "icon=" + watcher->result();
        programIcons.insert(program, watcher->result());
        changes += 1;
        emit changed();
    });
    watcher->setFuture(QtConcurrent::run([program] {
        QString error;
        return thumbnail_for(program, &error).isNull() ? QString() : thumbnail_file(program);
    }));
}

QString WindowGames::steamId(const QString& appId, int) const
{
    const QString own = steamIdOfAppId(appId);
    return own.isEmpty() ? games.value(appId).steamId : own;
}

QString WindowGames::gameName(const QString& appId, int) const
{
    return games.value(appId).name;
}

QStringList WindowGames::steamFolders() const
{
    const QString data = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation);
    QStringList folders{data + "/Steam", QDir::homePath() + "/.steam/steam",
                        QDir::homePath() + "/.var/app/com.valvesoftware.Steam/data/Steam"};
    for (const QString& root : QStringList(folders))
    {
        const QByteArray libraries = contents(root + "/steamapps/libraryfolders.vdf");
        folders << steamLibraries(QString::fromUtf8(libraries));
    }
    return folders;
}

QString WindowGames::steamName(const QString& id) const
{
    for (const QString& folder : steamFolders())
    {
        const QString name = manifestName(QString::fromUtf8(contents(folder + "/steamapps/appmanifest_" + id + ".acf")));
        if (!name.isEmpty())
        {
            return name;
        }
    }
    return {};
}

QString WindowGames::steamIcon(const QString& id) const
{
    for (const QString& folder : steamFolders())
    {
        const QString cache = folder + "/appcache/librarycache/" + id;
        const QString icon = clientIconOf(QDir(cache).entryList(QDir::Files));
        if (!icon.isEmpty())
        {
            return cache + "/" + icon;
        }
    }
    return {};
}

QString WindowGames::lutrisIcon(const QString& gameName) const
{
    return game_facts::lutrisIcon(gameName);
}

QString WindowGames::shortcutName(const QString& appId, int) const
{
    return shortcuts.value(appId).name;
}

QString WindowGames::shortcutIcon(const QString& appId, int) const
{
    return shortcuts.value(appId).icon;
}

QString WindowGames::programIcon(const QString& appId, int) const
{
    return programIcons.value(programs.value(appId));
}

QStringList WindowGames::launcherEntries(const QString& appId, int) const
{
    return launchers.value(appId);
}

QStringList WindowGames::windowLauncherEntries(const QString& appId, const QString& title, int) const
{
    const auto found = windowLaunchers.constFind({appId, title});
    if (found != windowLaunchers.constEnd())
    {
        return *found;
    }
    // the title may be ahead of the compositor's word, nameless windows share nothing
    return appId.isEmpty() ? QStringList() : launchers.value(appId);
}
