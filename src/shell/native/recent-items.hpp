// Reads and watches recently used local documents from recently-used.xbel
// for the Apple menu's Recent Items submenu.

#pragma once

#include <QDateTime>
#include <QFileSystemWatcher>
#include <QObject>
#include <QVariantList>

class RecentItems : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QVariantList documents READ documents NOTIFY documentsChanged)

  public:
    explicit RecentItems(QObject* parent = nullptr);

    QVariantList documents() const;
    // the documents last opened by a program, which goes by any of these names (its id, name or command)
    Q_INVOKABLE QVariantList documentsOf(const QStringList& names) const;
    Q_INVOKABLE void clearDocuments();

  signals:
    void documentsChanged();

  private:
    struct Bookmark
    {
        QString path;
        QString name;
        QDateTime when;
        // what the programs that opened it go by, in lower case
        QStringList programs;
    };

    void watchTargets();
    void reload();
    // the newest of them, as maps for a menu
    static QVariantList listed(const QList<Bookmark>& bookmarks);

    QString xbelPath;
    // newest first, each path once
    QList<Bookmark> bookmarks;
    QVariantList recentDocs;
    QFileSystemWatcher watcher;
};
