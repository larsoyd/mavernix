// a clear square as big as a dock icon, with a badge and its number at the top right

#pragma once

#include <QImage>
#include <QJsonObject>
#include <QQuickImageProvider>
#include <QString>

// looks is the theme's [dock.badge], what it leaves out is as on OS X 10.9
// a null picture for an empty label
QImage draw_dock_badge(const QString& label, const QJsonObject& looks, int side);

// asked for by a JSON object with the label and the looks
class DockBadgeProvider : public QQuickImageProvider
{
  public:
    DockBadgeProvider();
    QImage requestImage(const QString& address, QSize* size, const QSize& requested_size) override;
};
