#pragma once

#include <QHash>
#include <QJsonObject>
#include <QMap>
#include <QObject>
#include <QString>
#include <QStringList>

#include "compositor-socket.hpp"
#include "game-facts.hpp"

class WindowGames : public QObject
{
    Q_OBJECT
    // bindings on steamId and gameName read this to update
    Q_PROPERTY(int revision READ revision NOTIFY changed)
    // where the desktop keeps its launchers
    Q_PROPERTY(QString shortcutFolder MEMBER shortcutFolder)

  public:
    explicit WindowGames(QObject* parent = nullptr);

    int revision() const;

    Q_INVOKABLE QString steamId(const QString& appId, int revision) const;
    Q_INVOKABLE QString gameName(const QString& appId, int revision) const;
    Q_INVOKABLE QString steamName(const QString& id) const;
    Q_INVOKABLE QString steamIcon(const QString& id) const;
    Q_INVOKABLE QString lutrisIcon(const QString& gameName) const;
    Q_INVOKABLE QStringList launcherEntries(const QString& appId, int revision) const;
    // for windows an app id cannot tell apart
    Q_INVOKABLE QStringList windowLauncherEntries(const QString& appId, const QString& title, int revision) const;
    Q_INVOKABLE QString shortcutName(const QString& appId, int revision) const;
    Q_INVOKABLE QString shortcutIcon(const QString& appId, int revision) const;
    Q_INVOKABLE QString programIcon(const QString& appId, int revision) const;

  signals:
    void changed();

  private:
    struct View
    {
        QString appId;
        QString title;
        qint64 pid = -1;
        // the entries its systemd unit names, and what stands in when they say nothing
        QStringList unit;
        bool installed = false;
        bool terminal = false;
        bool loader = false;
        QString program;
    };

    void startWatching();
    void takeView(const QJsonObject& description);
    void changeView(const QJsonObject& description);
    void takeProcess(const QJsonObject& description);
    void takeWindow(const QJsonObject& description);
    void takeShortcut(const QJsonObject& description);
    void takeProgram(const QJsonObject& description);
    void inspect(View& view) const;
    QStringList entriesOf(int id) const;
    void resolveLaunchers();
    QStringList steamFolders() const;

    CompositorSocket compositor;
    QHash<QString, game_facts::ProcessGame> games;
    QMap<int, View> views;
    QHash<QString, QStringList> launchers;
    QHash<QPair<QString, QString>, QStringList> windowLaunchers;
    QHash<QString, game_facts::Shortcut> shortcuts;
    // the windows program behind an app id, and the preview each program's icon is drawn from
    QHash<QString, QString> programs;
    QHash<QString, QString> programIcons;
    QString shortcutFolder;
    int changes = 0;
};
