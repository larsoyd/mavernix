#pragma once

#include <QObject>
#include <QTimer>
#include <QVariantMap>

#include "compositor-socket.hpp"
#include "xmenu-properties.hpp"

class ActiveWindow : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString appId READ appId NOTIFY changed)
    Q_PROPERTY(int windowId READ currentWindowId NOTIFY changed)
    // the compositor picks the window, instead of it being the focused one
    Q_PROPERTY(bool held READ isHeld NOTIFY changed)
    // empty follows the active output, a name stays with that output's window
    Q_PROPERTY(QString output READ outputName WRITE setOutputName NOTIFY changed)
    Q_PROPERTY(bool activeOutput READ isActiveOutput NOTIFY changed)
    // the output under the pointer, empty while the compositor has not said
    Q_PROPERTY(QString pointerOutput READ pointerOutput NOTIFY pointerMoved)
    Q_PROPERTY(QString menuService READ menuService NOTIFY changed)
    Q_PROPERTY(QString menuPath READ menuPath NOTIFY changed)
    Q_PROPERTY(QVariantMap menuAddress READ menuAddress NOTIFY changed)

  public:
    explicit ActiveWindow(QObject* parent = nullptr);
    QString appId() const;
    int currentWindowId() const;
    bool isHeld() const;
    QString outputName() const;
    void setOutputName(const QString& name);
    bool isActiveOutput() const;
    QString pointerOutput() const;
    QString menuService() const;
    QString menuPath() const;
    QVariantMap menuAddress() const;
    Q_INVOKABLE void focusWindow();
    Q_INVOKABLE void closeWindow();

  signals:
    void changed();
    void pointerMoved();

  private:
    void startWatching();
    void takeWindow(const QJsonValue& window);
    void takeFocused();
    void followMenuWindow(const QJsonObject& event);
    void applyMenuEvent();
    void askForMenuAddress();
    void setMenuAddress(const QVariantMap& address);
    void setPointerOutput(const QString& name);

    CompositorSocket compositor;
    XMenuProperties xproperties;
    int windowId = -1;
    uint xwindow = 0;
    uint generation = 0;
    QString currentAppId;
    QVariantMap currentAddress;
    QTimer askAgain;
    bool asking = false;
    bool held = false;
    QString output;
    QString pointed;
    QJsonObject menuEvent;
};
