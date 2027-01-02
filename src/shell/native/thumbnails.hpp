// previews from the freedesktop thumbnail cache, made by mavernix-thumbnail when missing

#pragma once

#include <QImage>
#include <QQuickAsyncImageProvider>
#include <QString>

// a file without one is marked in the fail folder and not asked about until it changes
// 256 pixels at most, or 1024 for a large one
QImage thumbnail_for(const QString& file, QString* error, int timeout_ms = 12000, bool large = false);

// where thumbnail_for keeps the preview of file
QString thumbnail_file(const QString& file, bool large = false);

// image://thumbnail/ENCODED_PATH, with ?large behind it for a large one
class ThumbnailProvider : public QQuickAsyncImageProvider
{
  public:
    QQuickImageResponse* requestImageResponse(const QString& id, const QSize& requested) override;
};
