// what a preview of one file shows, read on another thread

#pragma once

#include <QObject>
#include <QVariantMap>

#include <atomic>
#include <memory>

class FileLook : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString path READ path WRITE setPath NOTIFY pathChanged)
    // path, shows, type, bytes, modified, whole, then width and height, excerpt, items or page
    // a folder and a rendered file come twice, bytes and page are right once whole is true
    Q_PROPERTY(QVariantMap facts READ facts NOTIFY factsChanged)

  public:
    explicit FileLook(QObject* parent = nullptr);
    ~FileLook() override;

    QString path() const { return wanted; }
    void setPath(const QString& path);
    QVariantMap facts() const { return known; }

    // "30 bytes", "13 KB", "1.3 MB" or "4.38 GB"
    Q_INVOKABLE QString sizeText(double bytes) const;

  signals:
    void pathChanged();
    void factsChanged();

  private:
    QString wanted;
    QVariantMap known;
    // set for the reading under way once nobody waits for it
    std::shared_ptr<std::atomic_bool> dropped;
};
