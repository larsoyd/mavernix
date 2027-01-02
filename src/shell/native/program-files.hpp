#pragma once

#include <QObject>
#include <QStringList>
#include <QVariantList>

// which programs can open a file, from their desktop entries, and the commands that do it
class ProgramFiles : public QObject
{
    Q_OBJECT

  public:
    explicit ProgramFiles(QObject* parent = nullptr);

    // whether its command has a place for files at all
    Q_INVOKABLE bool opensFiles(const QString& id) const;
    // whether it says it opens every one of these paths and web addresses
    Q_INVOKABLE bool takes(const QString& id, const QStringList& files) const;
    // one command for all files, or one for each when it takes them singly
    Q_INVOKABLE QVariantList commands(const QString& id, const QStringList& files) const;
    // the program's own launcher file, empty for none
    Q_INVOKABLE QString fileOf(const QString& id) const;
    // the program a launcher file stands for, empty for none installed
    Q_INVOKABLE QString idOfLauncher(const QString& path) const;

  private:
    struct Entry
    {
        QString path;
        QString name;
        QString icon;
        QStringList exec;
        QStringList kinds;
    };
    static Entry entryOf(const QString& id);
};
