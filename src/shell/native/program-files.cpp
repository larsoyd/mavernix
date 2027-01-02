#include "program-files.hpp"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QMimeDatabase>
#include <QRegularExpression>
#include <QStandardPaths>
#include <QUrl>

#include "game-facts.hpp"

static QStringList application_folders()
{
    return QStandardPaths::standardLocations(QStandardPaths::ApplicationsLocation);
}

// an entry in a subfolder has its path with dashes for an id
static QString file_under(const QString& folder, const QString& id)
{
    const QString plain = folder + QLatin1Char('/') + id + QStringLiteral(".desktop");
    if (QFileInfo::exists(plain))
    {
        return plain;
    }
    for (qsizetype dash = id.indexOf(QLatin1Char('-')); dash > 0; dash = id.indexOf(QLatin1Char('-'), dash + 1))
    {
        const QString inside = folder + QLatin1Char('/') + id.left(dash);
        if (QFileInfo(inside).isDir())
        {
            const QString found = file_under(inside, id.mid(dash + 1));
            if (!found.isEmpty())
            {
                return found;
            }
        }
    }
    return {};
}

// the value of a key with the escapes every string in an entry has
static QString unescaped(QStringView value)
{
    QString plain;
    for (qsizetype at = 0; at < value.size(); at++)
    {
        if (value[at] != QLatin1Char('\\') || at + 1 == value.size())
        {
            plain += value[at];
            continue;
        }
        const QChar next = value[++at];
        plain += next == QLatin1Char('s') ? QLatin1Char(' ') : next == QLatin1Char('n') ? QLatin1Char('\n')
            : next == QLatin1Char('t') ? QLatin1Char('\t') : next == QLatin1Char('r') ? QLatin1Char('\r') : next;
    }
    return plain;
}

static const QRegularExpression& file_code()
{
    static const QRegularExpression code(QStringLiteral("(?<!%)(?:%%)*%([fFuU])"));
    return code;
}

// the kinds the user's own lists give a program or take from it
static void follow_lists(const QString& id, QStringList& kinds)
{
    QStringList folders = QStandardPaths::standardLocations(QStandardPaths::GenericConfigLocation);
    folders += application_folders();
    const QString name = id + QStringLiteral(".desktop");
    QStringList removed;
    for (const QString& folder : std::as_const(folders))
    {
        QFile list(folder + QStringLiteral("/mimeapps.list"));
        if (!list.open(QIODevice::ReadOnly))
        {
            continue;
        }
        bool takes_away = false;
        const QStringList lines = QString::fromUtf8(list.readAll()).split(QLatin1Char('\n'));
        for (const QString& line : lines)
        {
            if (line.startsWith(QLatin1Char('[')))
            {
                takes_away = line.startsWith(QStringLiteral("[Removed"));
                continue;
            }
            const qsizetype equals = line.indexOf(QLatin1Char('='));
            if (equals < 0 || !line.mid(equals + 1).trimmed().split(QLatin1Char(';')).contains(name))
            {
                continue;
            }
            const QString kind = line.left(equals).trimmed();
            if (takes_away)
            {
                removed.append(kind);
            }
            else if (!removed.contains(kind))
            {
                kinds.append(kind);
            }
        }
    }
    kinds.removeIf([&removed](const QString& kind) { return removed.contains(kind); });
}

ProgramFiles::ProgramFiles(QObject* parent) : QObject(parent) {}

ProgramFiles::Entry ProgramFiles::entryOf(const QString& id)
{
    Entry entry;
    for (const QString& folder : id.isEmpty() ? QStringList() : application_folders())
    {
        entry.path = file_under(folder, id);
        if (!entry.path.isEmpty())
        {
            break;
        }
    }
    QFile file(entry.path);
    if (entry.path.isEmpty() || !file.open(QIODevice::ReadOnly))
    {
        return entry;
    }
    bool main_group = false;
    const QStringList lines = QString::fromUtf8(file.readAll()).split(QLatin1Char('\n'));
    for (const QString& line : lines)
    {
        if (line.startsWith(QLatin1Char('[')))
        {
            main_group = line.trimmed() == QStringLiteral("[Desktop Entry]");
            continue;
        }
        const qsizetype equals = line.indexOf(QLatin1Char('='));
        if (!main_group || equals < 0)
        {
            continue;
        }
        const QStringView key = QStringView(line).left(equals).trimmed();
        const QString value = unescaped(QStringView(line).mid(equals + 1).trimmed());
        if (key == QLatin1String("Name"))
        {
            entry.name = value;
        }
        else if (key == QLatin1String("Icon"))
        {
            entry.icon = value;
        }
        else if (key == QLatin1String("Exec"))
        {
            entry.exec = game_facts::execWords(value);
        }
        else if (key == QLatin1String("MimeType"))
        {
            entry.kinds = value.split(QLatin1Char(';'), Qt::SkipEmptyParts);
        }
    }
    return entry;
}

static bool has_place_for_files(const QStringList& exec)
{
    return std::any_of(exec.cbegin(), exec.cend(), [](const QString& word) { return word.contains(file_code()); });
}

bool ProgramFiles::opensFiles(const QString& id) const
{
    return has_place_for_files(entryOf(id).exec);
}

bool ProgramFiles::takes(const QString& id, const QStringList& files) const
{
    Entry entry = entryOf(id);
    if (files.isEmpty() || !has_place_for_files(entry.exec))
    {
        return false;
    }
    QStringList& kinds = entry.kinds;
    follow_lists(id, kinds);

    static const QMimeDatabase database;
    return std::all_of(files.cbegin(), files.cend(), [&kinds](const QString& file) {
        if (!file.startsWith(QLatin1Char('/')))
        {
            return kinds.contains(QStringLiteral("x-scheme-handler/") + QUrl(file).scheme());
        }
        const QMimeType kind = database.mimeTypeForFile(file);
        return std::any_of(kinds.cbegin(), kinds.cend(), [&kind](const QString& taken) { return kind.inherits(taken); });
    });
}

QVariantList ProgramFiles::commands(const QString& id, const QStringList& files) const
{
    const Entry entry = entryOf(id);
    if (files.isEmpty() || !has_place_for_files(entry.exec))
    {
        return {};
    }
    const auto address = [](const QString& file) {
        return file.startsWith(QLatin1Char('/')) ? QString::fromUtf8(QUrl::fromLocalFile(file).toEncoded()) : file;
    };
    const bool whole_list = std::any_of(entry.exec.cbegin(), entry.exec.cend(),
        [](const QString& word) { return word == QLatin1String("%F") || word == QLatin1String("%U"); });

    QVariantList made;
    for (qsizetype run = 0; run < (whole_list ? 1 : files.size()); run++)
    {
        QStringList command;
        for (const QString& word : entry.exec)
        {
            if (word == QLatin1String("%F"))
            {
                command += files;
                continue;
            }
            if (word == QLatin1String("%U"))
            {
                for (const QString& file : files)
                {
                    command.append(address(file));
                }
                continue;
            }
            if (word == QLatin1String("%i"))
            {
                command += entry.icon.isEmpty() ? QStringList() : QStringList{QStringLiteral("--icon"), entry.icon};
                continue;
            }
            QString filled;
            bool dropped = false;
            for (qsizetype at = 0; at < word.size(); at++)
            {
                if (word[at] != QLatin1Char('%') || at + 1 == word.size())
                {
                    filled += word[at];
                    continue;
                }
                switch (word[++at].toLatin1())
                {
                case '%':
                    filled += QLatin1Char('%');
                    break;
                case 'f':
                case 'F':
                    filled += files[run];
                    break;
                case 'u':
                case 'U':
                    filled += address(files[run]);
                    break;
                case 'c':
                    filled += entry.name;
                    break;
                case 'k':
                    filled += entry.path;
                    break;
                default:
                    // a retired code stands for nothing
                    dropped = word.size() == 2;
                }
            }
            if (!dropped)
            {
                command.append(filled);
            }
        }
        made.append(QVariant(command));
    }
    return made;
}

QString ProgramFiles::fileOf(const QString& id) const
{
    return entryOf(id).path;
}

QString ProgramFiles::idOfLauncher(const QString& path) const
{
    if (!path.endsWith(QStringLiteral(".desktop")))
    {
        return {};
    }
    for (const QString& folder : application_folders())
    {
        if (path.startsWith(folder + QLatin1Char('/')))
        {
            return path.mid(folder.size() + 1).chopped(8).replace(QLatin1Char('/'), QLatin1Char('-'));
        }
    }
    const QString id = QFileInfo(path).completeBaseName();
    return entryOf(id).path.isEmpty() ? QString() : id;
}
