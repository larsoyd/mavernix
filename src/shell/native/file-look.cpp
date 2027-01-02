#include "file-look.hpp"

#include "thumbnails.hpp"

#include <QDateTime>
#include <QDir>
#include <QDirIterator>
#include <QFile>
#include <QFileInfo>
#include <QImageReader>
#include <QMimeDatabase>
#include <QPointer>
#include <QStringDecoder>
#include <QThreadPool>

static constexpr qint64 MOST_TEXT = 16384;

static QString excerpt_of(const QString& path)
{
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
    {
        return {};
    }
    const QByteArray bytes = file.read(MOST_TEXT);
    // a decoder keeps a letter cut in two to itself, which at the end of a file is no letter
    QStringDecoder utf8(QStringDecoder::Utf8);
    QString text = utf8(bytes);
    if (utf8.hasError() || (file.atEnd() && QString::fromUtf8(bytes).size() != text.size()))
    {
        text = QString::fromLatin1(bytes);
    }
    return text.replace(QLatin1String("\r\n"), QLatin1String("\n"));
}

static qint64 bytes_in(const QString& folder, const std::atomic_bool& dropped)
{
    qint64 bytes = 0;
    QDirIterator inside(folder, QDir::AllEntries | QDir::Hidden | QDir::System | QDir::NoDotAndDotDot,
                        QDirIterator::Subdirectories);
    while (inside.hasNext() && !dropped)
    {
        inside.next();
        const QFileInfo file = inside.fileInfo();
        if (!file.isSymLink() && file.isFile())
        {
            bytes += file.size();
        }
    }
    return bytes;
}

static QVariantMap facts_of(const QString& path)
{
    const QFileInfo file(path);
    if (!file.exists())
    {
        return {};
    }
    const QMimeType type = QMimeDatabase().mimeTypeForFile(file);
    QVariantMap facts{{QStringLiteral("path"), path},
                      {QStringLiteral("type"), type.comment()},
                      {QStringLiteral("bytes"), file.size()},
                      {QStringLiteral("modified"), file.lastModified()},
                      {QStringLiteral("whole"), !file.isDir()}};
    if (file.isDir())
    {
        facts.insert(QStringLiteral("shows"), QStringLiteral("folder"));
        facts.insert(QStringLiteral("items"), QDir(path).entryList(QDir::AllEntries | QDir::NoDotAndDotDot).size());
        return facts;
    }
    const QSize size = type.name().startsWith(QLatin1String("image/")) ? QImageReader(path).size() : QSize();
    if (size.isValid())
    {
        facts.insert(QStringLiteral("shows"), QStringLiteral("picture"));
        facts.insert(QStringLiteral("width"), size.width());
        facts.insert(QStringLiteral("height"), size.height());
    }
    else if (type.inherits(QStringLiteral("text/plain")))
    {
        facts.insert(QStringLiteral("shows"), QStringLiteral("text"));
        facts.insert(QStringLiteral("excerpt"), excerpt_of(path));
    }
    else
    {
        facts.insert(QStringLiteral("shows"), QStringLiteral("rendered"));
        facts.insert(QStringLiteral("whole"), false);
    }
    return facts;
}

FileLook::FileLook(QObject* parent) : QObject(parent) {}

FileLook::~FileLook()
{
    if (dropped)
    {
        *dropped = true;
    }
}

void FileLook::setPath(const QString& path)
{
    if (path == wanted)
    {
        return;
    }
    wanted = path;
    emit pathChanged();
    if (dropped)
    {
        *dropped = true;
        dropped.reset();
    }
    if (!known.isEmpty())
    {
        known.clear();
        emit factsChanged();
    }
    if (path.isEmpty())
    {
        return;
    }
    dropped = std::make_shared<std::atomic_bool>(false);
    const auto tell = [look = QPointer<FileLook>(this), mark = dropped](const QVariantMap& facts) {
        QMetaObject::invokeMethod(qApp, [look, mark, facts] {
            if (look != nullptr && !*mark)
            {
                look->known = facts;
                emit look->factsChanged();
            }
        });
    };
    QThreadPool::globalInstance()->start([path, tell, mark = dropped] {
        QVariantMap facts = facts_of(path);
        tell(facts);
        const QString shows = facts.value(QStringLiteral("shows")).toString();
        if (shows == QLatin1String("folder"))
        {
            facts.insert(QStringLiteral("bytes"), bytes_in(path, *mark));
        }
        else if (shows == QLatin1String("rendered"))
        {
            QString error;
            facts.insert(QStringLiteral("page"), !thumbnail_for(path, &error, 12000, true).isNull());
        }
        facts.insert(QStringLiteral("whole"), true);
        if (shows == QLatin1String("folder") || shows == QLatin1String("rendered"))
        {
            tell(facts);
        }
    });
}

QString FileLook::sizeText(double bytes) const
{
    if (bytes < 1000)
    {
        return bytes < 1 ? QStringLiteral("Zero bytes")
            : bytes < 2 ? QStringLiteral("1 byte") : QStringLiteral("%1 bytes").arg(qint64(bytes));
    }
    static const QStringList units{QStringLiteral("KB"), QStringLiteral("MB"), QStringLiteral("GB"), QStringLiteral("TB")};
    int unit = 0;
    for (bytes /= 1000; bytes >= 1000 && unit < units.size() - 1; bytes /= 1000)
    {
        unit += 1;
    }
    // no place behind the point for KB, one for MB, two from GB on, and no zeros at the end
    QString number = QString::number(bytes, 'f', qMin(unit, 2));
    if (number.contains(QLatin1Char('.')))
    {
        while (number.endsWith(QLatin1Char('0')))
        {
            number.chop(1);
        }
        if (number.endsWith(QLatin1Char('.')))
        {
            number.chop(1);
        }
    }
    return number + QLatin1Char(' ') + units.at(unit);
}
