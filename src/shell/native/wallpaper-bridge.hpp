#pragma once

#include <QDBusContext>
#include <QObject>
#include <QString>

class WallpaperBridge : public QObject, protected QDBusContext
{
    Q_OBJECT
    Q_CLASSINFO("D-Bus Interface", "org.kde.PlasmaShell")
    Q_PROPERTY(bool registered READ isRegistered CONSTANT)

  public:
    explicit WallpaperBridge(QObject* parent = nullptr);
    ~WallpaperBridge() override;
    bool isRegistered() const;

    // extracts a local image path from a writeConfig("Image", ...) call
    // returns empty when the script is not a supported wallpaper request
    static QString parseWallpaperScript(const QString& script);

  public slots:
    QString evaluateScript(const QString& script);

  signals:
    void wallpaperRequested(const QString& path);

  private:
    bool registered = false;
};
