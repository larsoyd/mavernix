#pragma once

#include <QDBusConnection>
#include <QDBusObjectPath>
#include <QDBusServiceWatcher>
#include <QMap>
#include <QObject>
#include <QSocketNotifier>
#include <QVariant>

#include <memory>

// which programs run, with a window or without, known by a unit of their own or a tray item
class ProgramLife : public QObject
{
    Q_OBJECT
    // counts the changes, for bindings that call find()
    Q_PROPERTY(int revision READ revision NOTIFY changed)

  public:
    explicit ProgramLife(QObject* parent = nullptr);
    ~ProgramLife() override;

    int revision() const { return changes; }

    // the program's processes as { pid, menu }, menu is its tray item's { service, path } or empty
    Q_INVOKABLE QVariantList find(const QString& entryId, const QString& windowClass, int revision) const;
    // asks a process found here to end, as a log out would
    Q_INVOKABLE bool end(int pid);

  signals:
    void changed();

  private slots:
    void unitCame(const QString& name, const QDBusObjectPath& path);
    void drop(const QString& key);
    void itemCame(const QString& item);

  private:
    struct Running
    {
        int pid = 0;
        QStringList names;
        QVariantMap menu;
        int handle = -1;
        std::shared_ptr<QSocketNotifier> ended;
    };

    void listUnits();
    void listItems();
    void askForProcess(const QString& unit, const QString& path, int triesLeft);
    void hold(const QString& key, int pid, const QStringList& names, const QVariantMap& menu);

    QDBusConnection bus;
    QDBusServiceWatcher services;
    // by unit or tray item
    QMap<QString, Running> programs;
    int changes = 0;
};
