// the numbers and progress programs send for their dock icons, by the Unity launcher's signal
// a number goes with its program's connection to the session bus

#pragma once

#include <QDBusContext>
#include <QDBusServiceWatcher>
#include <QMap>
#include <QObject>
#include <QStringList>
#include <QVariantMap>

class LauncherCounts : public QObject, protected QDBusContext
{
    Q_OBJECT
    // counts the changes, for bindings that call the functions below
    Q_PROPERTY(int revision READ revision NOTIFY changed)
    // the file a restarted shell reads the counts back from, as few programs repeat them
    Q_PROPERTY(QString keptIn READ keptIn WRITE setKeptIn NOTIFY keptInChanged)

  public:
    explicit LauncherCounts(QObject* parent = nullptr);
    ~LauncherCounts() override;

    int revision() const;
    QString keptIn() const;
    void setKeptIn(const QString& file);

    // the desktop entry ids that have a count or a mark, or had one
    Q_INVOKABLE QStringList programs(int revision) const;
    // what the program wants on its icon: a number, a dot for a mark without one, or ""
    Q_INVOKABLE QString label(const QString& program, int revision) const;
    // whether the program counts for itself, so that no label means nothing to show
    Q_INVOKABLE bool tellsCounts(const QString& program, int revision) const;
    // how far it has come with something, from 0 to 1, or -1 while it shows none
    Q_INVOKABLE double progress(const QString& program, int revision) const;

  signals:
    void changed();
    void keptInChanged();

  private slots:
    void update(const QString& address, const QVariantMap& properties);

  private:
    struct Entry
    {
        QString sender;
        qlonglong count = 0;
        bool visible = false;
        bool urgent = false;
        bool told = false;
        double progress = 0;
        bool progressing = false;

        bool operator==(const Entry& other) const;
    };

    void forget(const QString& sender);
    void noteChange();
    void keep() const;
    void takeBack();

    QMap<QString, Entry> entries;
    QDBusServiceWatcher senders;
    QString file;
    bool named = false;
    int changes = 0;
};
