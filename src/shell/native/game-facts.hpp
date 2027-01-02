#pragma once

#include <QByteArray>
#include <QString>
#include <QStringList>

namespace game_facts
{
struct ProcessGame
{
    QString steamId;
    QString name;
};

QString steamIdOfAppId(const QString& appId);
ProcessGame gameOfEnvironment(const QByteArray& environment);
QStringList steamLibraries(const QString& libraryFolders);
QString manifestName(const QString& manifest);
QString clientIconOf(const QStringList& cachedFiles);
QString lutrisIcon(const QString& gameName);
QStringList entryIdsOfCgroup(const QByteArray& cgroup);

struct Shortcut
{
    QString path;
    QString name;
    QString icon;
    QString windowClass;
    // the file name of each word of its command
    QStringList programs;
    QStringList types;
    QStringList categories;
};

QStringList execWords(const QString& line);

QString launchedShortcut(const QByteArray& environment, qint64 pid, const QStringList& installedFolders);
Shortcut shortcutOf(const QString& path, const QString& contents);
QList<Shortcut> shortcutsFor(const QString& appId, const QList<Shortcut>& shortcuts);

QString programOfMaps(const QString& appId, const QByteArray& maps);
bool opensWindowsPrograms(const Shortcut& entry);
bool isTerminal(const Shortcut& entry);
// runs the programs of others, so its own name says nothing
bool isInterpreter(const QString& program);
// the id of the installed entry that names a program, empty for an interpreter
QString entryOfProgram(const QString& program, const QList<Shortcut>& entries);
}
