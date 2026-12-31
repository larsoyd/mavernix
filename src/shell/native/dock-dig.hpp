// tells the compositor's dock-dig plugin which screen the dock is on
// and hears from it when the pointer digs at a screen's bottom edge

#pragma once

#include <QObject>
#include <QString>

#include "compositor-socket.hpp"

class DockDig : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString output READ output WRITE setOutput NOTIFY outputChanged)
    // bottom, left or right, the edge dug at to reveal the dock
    Q_PROPERTY(QString edge READ edge WRITE setEdge NOTIFY edgeChanged)
    // whether the compositor can hand the dock to another screen as it is
    Q_PROPERTY(bool carries READ carries NOTIFY carriesChanged)

  public:
    explicit DockDig(QObject* parent = nullptr);

    QString output() const { return outputName; }
    void setOutput(const QString& name);
    QString edge() const { return edgeName; }
    void setEdge(const QString& name);
    bool carries() const { return canCarry; }

    // the toolkit reports the new screen on the dock's windows, only a refusal is told here
    Q_INVOKABLE void carry(const QString& output);
    // what was carried is not seen before this
    Q_INVOKABLE void unveil();

  signals:
    void outputChanged();
    void edgeChanged();
    void carriesChanged();
    void carryRefused();
    void dug(const QString& output, const QString& kind);

  private:
    void send();

    CompositorSocket compositor;
    QString outputName;
    QString edgeName = QStringLiteral("bottom");
    bool canCarry = false;
};
