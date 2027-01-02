#include "thumbnails.hpp"

#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QProcess>
#include <QQuickTextureFactory>
#include <QRunnable>
#include <QStandardPaths>
#include <QThreadPool>
#include <QUrl>

static QString cache_folder(const char* kind)
{
    return QStandardPaths::writableLocation(QStandardPaths::GenericCacheLocation) + QStringLiteral("/thumbnails/")
        + QLatin1String(kind);
}

// a thumbnail counts only for the version of the file it was made from
static QImage current(const QString& path, qint64 mtime)
{
    const QImage picture(path);
    return picture.text(QStringLiteral("Thumb::MTime")) == QString::number(mtime) ? picture : QImage();
}

static void mark_failed(const QString& mark, const QUrl& url, qint64 mtime)
{
    QDir().mkpath(QFileInfo(mark).path());
    QImage nothing(1, 1, QImage::Format_ARGB32);
    nothing.fill(Qt::transparent);
    nothing.setText(QStringLiteral("Thumb::URI"), QString::fromUtf8(url.toEncoded()));
    nothing.setText(QStringLiteral("Thumb::MTime"), QString::number(mtime));
    nothing.save(mark, "PNG");
}

static QString cache_name(const QUrl& url)
{
    return QString::fromLatin1(QCryptographicHash::hash(url.toEncoded(), QCryptographicHash::Md5).toHex()) + ".png";
}

QString thumbnail_file(const QString& file, bool large)
{
    return cache_folder(large ? "xx-large/" : "large/")
        + cache_name(QUrl::fromLocalFile(QFileInfo(file).absoluteFilePath()));
}

QImage thumbnail_for(const QString& file, QString* error, int timeout_ms, bool large)
{
    const QFileInfo info(file);
    const QUrl url = QUrl::fromLocalFile(info.absoluteFilePath());
    const qint64 mtime = info.lastModified().toSecsSinceEpoch();
    const QString target = thumbnail_file(file, large);
    const QString mark = cache_folder(large ? "fail/mavernix-large/" : "fail/mavernix/") + cache_name(url);

    if (QImage found = current(target, mtime); !found.isNull())
    {
        return found;
    }
    if (!current(mark, mtime).isNull())
    {
        *error = QStringLiteral("no preview before");
        return {};
    }
    QDir().mkpath(QFileInfo(target).path());
    QFile::setPermissions(cache_folder(""), QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner);
    QProcess helper;
    helper.setStandardInputFile(QProcess::nullDevice());
    helper.setProcessChannelMode(QProcess::ForwardedErrorChannel);
    const QStringList size = large ? QStringList{QStringLiteral("1024")} : QStringList();
    helper.start(QStringLiteral("mavernix-thumbnail"), QStringList{info.absoluteFilePath(), target} + size);
    // a helper still running is killed with its QProcess
    if (!helper.waitForStarted(timeout_ms))
    {
        *error = QStringLiteral("cannot start mavernix-thumbnail: %1").arg(helper.errorString());
    }
    else if (!helper.waitForFinished(timeout_ms))
    {
        *error = QStringLiteral("timeout after %1 ms").arg(timeout_ms);
    }
    else if (QImage made = current(target, mtime); !made.isNull())
    {
        return made;
    }
    else
    {
        *error = QStringLiteral("none made, exit %1").arg(helper.exitCode());
    }
    qWarning("[thumbnail] file=%s refused=%s", qPrintable(file), qPrintable(*error));
    mark_failed(mark, url, mtime);
    return {};
}

namespace
{
class ThumbnailResponse : public QQuickImageResponse, public QRunnable
{
  public:
    ThumbnailResponse(const QString& file, const QSize& requested, bool large) :
        file(file), requested(requested), large(large)
    {
        setAutoDelete(false);
    }

    void run() override
    {
        picture = thumbnail_for(file, &failure, 12000, large);
        if (!picture.isNull() && requested.isValid())
        {
            picture = picture.scaled(requested, Qt::KeepAspectRatio, Qt::SmoothTransformation);
        }
        emit finished();
    }

    QQuickTextureFactory* textureFactory() const override
    {
        return QQuickTextureFactory::textureFactoryForImage(picture);
    }

    QString errorString() const override { return picture.isNull() ? failure : QString(); }

  private:
    QString file;
    QSize requested;
    bool large;
    QImage picture;
    QString failure;
};
}

QQuickImageResponse* ThumbnailProvider::requestImageResponse(const QString& id, const QSize& requested)
{
    static const QString mark = QStringLiteral("?large");
    const bool large = id.endsWith(mark);
    const QString path = QUrl::fromPercentEncoding(id.chopped(large ? mark.size() : 0).toUtf8());
    auto* response = new ThumbnailResponse(path, requested, large);
    QThreadPool::globalInstance()->start(response);
    return response;
}
