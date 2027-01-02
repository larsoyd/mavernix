#include "recent-items.hpp"

#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QMimeDatabase>
#include <QMimeType>
#include <QSaveFile>
#include <QSet>
#include <QStandardPaths>
#include <QUrl>
#include <QXmlStreamReader>

#include <algorithm>

RecentItems::RecentItems(QObject* parent) : QObject(parent)
{
    const QString dataHome = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation);
    if (!dataHome.isEmpty())
    {
        xbelPath = dataHome + QStringLiteral("/recently-used.xbel");
    }

    connect(&watcher, &QFileSystemWatcher::fileChanged, this, [this]() {
        watchTargets();
        reload();
    });
    connect(&watcher, &QFileSystemWatcher::directoryChanged, this, [this]() {
        watchTargets();
        reload();
    });

    watchTargets();
    reload();
}

QVariantList RecentItems::documents() const
{
    return recentDocs;
}

void RecentItems::watchTargets()
{
    if (xbelPath.isEmpty())
    {
        return;
    }
    const QString dirPath = QFileInfo(xbelPath).absolutePath();
    if (QFileInfo::exists(dirPath) && !watcher.directories().contains(dirPath))
    {
        watcher.addPath(dirPath);
    }
    if (QFileInfo::exists(xbelPath) && !watcher.files().contains(xbelPath))
    {
        watcher.addPath(xbelPath);
    }
}

// the program of a recorded command such as 'geany %u', past env and its settings
static QString program_of(QString command)
{
    command.remove(QLatin1Char('\'')).remove(QLatin1Char('"'));
    for (const QString& word : command.split(QLatin1Char(' '), Qt::SkipEmptyParts))
    {
        if (word != QLatin1String("env") && !word.contains(QLatin1Char('=')))
        {
            return QFileInfo(word).fileName();
        }
    }
    return {};
}

void RecentItems::reload()
{
    QFile file(xbelPath);
    QList<Bookmark> items;
    if (!xbelPath.isEmpty() && file.open(QIODevice::ReadOnly))
    {
        QXmlStreamReader xml(&file);
        // whether the programs that follow belong to the last one taken
        bool taken = false;
        while (!xml.atEnd())
        {
            if (xml.readNext() != QXmlStreamReader::StartElement)
            {
                continue;
            }
            if (taken && xml.name() == QLatin1String("application"))
            {
                const QXmlStreamAttributes attrs = xml.attributes();
                items.last().programs << attrs.value(QLatin1String("name")).toString().toLower()
                                      << program_of(attrs.value(QLatin1String("exec")).toString()).toLower();
            }
            if (xml.name() == QLatin1String("bookmark"))
            {
                taken = false;
                const QXmlStreamAttributes attrs = xml.attributes();
                const QUrl url(attrs.value(QLatin1String("href")).toString());
                if (!url.isLocalFile())
                {
                    continue;
                }
                const QString local = url.toLocalFile();
                if (local.contains(QLatin1String("/Trash/")) || !QFileInfo::exists(local))
                {
                    continue;
                }
                taken = true;
                QString stamp = attrs.value(QLatin1String("modified")).toString();
                if (stamp.isEmpty())
                {
                    stamp = attrs.value(QLatin1String("visited")).toString();
                }
                if (stamp.isEmpty())
                {
                    stamp = attrs.value(QLatin1String("added")).toString();
                }
                const QDateTime parsed = QDateTime::fromString(stamp, Qt::ISODateWithMs);
                items.append({local, QFileInfo(local).fileName(),
                    parsed.isValid() ? parsed : QDateTime::fromMSecsSinceEpoch(0), {}});
            }
        }
    }

    std::sort(items.begin(), items.end(), [](const Bookmark& a, const Bookmark& b) { return a.when > b.when; });

    bookmarks.clear();
    QSet<QString> seen;
    for (const Bookmark& item : items)
    {
        if (!seen.contains(item.path))
        {
            seen.insert(item.path);
            bookmarks.append(item);
        }
    }

    const QVariantList newest = listed(bookmarks);
    if (newest != recentDocs)
    {
        recentDocs = newest;
        emit documentsChanged();
    }
}

QVariantList RecentItems::documentsOf(const QStringList& names) const
{
    QList<Bookmark> opened;
    for (const Bookmark& item : bookmarks)
    {
        if (std::any_of(names.cbegin(), names.cend(),
                [&item](const QString& name) { return !name.isEmpty() && item.programs.contains(name.toLower()); }))
        {
            opened.append(item);
        }
    }
    return listed(opened);
}

QVariantList RecentItems::listed(const QList<Bookmark>& bookmarks)
{
    static const QMimeDatabase mimeDb;
    QVariantList result;
    for (const Bookmark& item : bookmarks)
    {
        const QFileInfo info(item.path);
        const bool isFolder = info.isDir();
        const QMimeType kind = mimeDb.mimeTypeForFile(info.fileName(), QMimeDatabase::MatchExtension);
        result.append(QVariantMap{
            {QStringLiteral("name"), item.name.isEmpty() ? item.path : item.name},
            {QStringLiteral("path"), item.path},
            {QStringLiteral("icon"), isFolder ? QStringLiteral("folder") : kind.iconName()},
            {QStringLiteral("genericIcon"), isFolder ? QStringLiteral("folder") : kind.genericIconName()},
            {QStringLiteral("isFolder"), isFolder},
        });
        if (result.size() >= 10)
        {
            break;
        }
    }
    return result;
}

void RecentItems::clearDocuments()
{
    if (xbelPath.isEmpty())
    {
        return;
    }
    const QString dirPath = QFileInfo(xbelPath).absolutePath();
    QDir().mkpath(dirPath);

    QSaveFile out(xbelPath);
    if (out.open(QIODevice::WriteOnly | QIODevice::Text))
    {
        out.write("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
                  "<xbel version=\"1.0\"\n"
                  "      xmlns:bookmark=\"http://www.freedesktop.org/standards/desktop-bookmarks\"\n"
                  "      xmlns:mime=\"http://www.freedesktop.org/standards/shared-mime-info\"/>\n");
        out.commit();
    }
    bookmarks.clear();
    recentDocs.clear();
    emit documentsChanged();
}
