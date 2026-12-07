#include "task-job.hpp"

#include <csignal>
#include <unistd.h>

int LogLines::rowCount(const QModelIndex& parent) const
{
    return parent.isValid() ? 0 : int(rows.size());
}

QVariant LogLines::data(const QModelIndex& index, int role) const
{
    if (!index.isValid() || index.row() >= rows.size() || role != Qt::DisplayRole)
    {
        return {};
    }
    return rows.at(index.row());
}

QHash<int, QByteArray> LogLines::roleNames() const
{
    return {{Qt::DisplayRole, "line"}};
}

void LogLines::append(const QStringList& added, int keep)
{
    const QStringList kept = added.mid(qMax(0, int(added.size()) - keep));
    const int over = int(rows.size() + kept.size()) - keep;
    if (over > 0)
    {
        beginRemoveRows({}, 0, over - 1);
        rows.remove(0, over);
        endRemoveRows();
    }
    if (!kept.isEmpty())
    {
        beginInsertRows({}, int(rows.size()), int(rows.size() + kept.size()) - 1);
        rows += kept;
        endInsertRows();
    }
}

TaskJob::TaskJob(QObject* parent) : QObject(parent)
{
    // its own group, so a stop reaches what the command started too
    process.setChildProcessModifier([] { setpgid(0, 0); });
    process.setProcessChannelMode(QProcess::MergedChannels);
    connect(&process, &QProcess::readyReadStandardOutput, this, &TaskJob::readOutput);
    connect(&process, &QProcess::finished, this, [this](int code, QProcess::ExitStatus how) {
        readOutput();
        if (!pending.isEmpty())
        {
            pending += '\n';
            readOutput();
        }
        if (stopping)
        {
            end(QStringLiteral("stopped"), 128 + SIGTERM);
        }
        else if (how == QProcess::CrashExit)
        {
            end(QStringLiteral("failed"), 128 + SIGKILL);
        }
        else
        {
            end(code == 0 ? QStringLiteral("done") : QStringLiteral("failed"), code);
        }
    });
    connect(&process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart)
        {
            log_lines.append({QStringLiteral("could not start %1: %2").arg(process.program(), process.errorString())},
                             maxLines);
            end(QStringLiteral("failed"), 127);
        }
    });
}

TaskJob::~TaskJob()
{
    stop();
    process.waitForFinished(3000);
}

void TaskJob::start(const QString& program, const QStringList& arguments)
{
    state_name = QStringLiteral("running");
    emit stateChanged();
    process.start(program, arguments);
}

void TaskJob::stop()
{
    if (process.state() == QProcess::NotRunning)
    {
        return;
    }
    stopping = true;
    ::kill(-pid_t(process.processId()), SIGTERM);
}

void TaskJob::readOutput()
{
    pending += process.readAllStandardOutput();
    const qsizetype last = pending.lastIndexOf('\n');
    if (last < 0)
    {
        return;
    }
    QStringList plain;
    for (const QByteArray& raw : pending.left(last).split('\n'))
    {
        QString line = QString::fromUtf8(raw);
        while (line.endsWith(QLatin1Char('\r')))
        {
            line.chop(1);
        }
        take(line, plain);
    }
    pending.remove(0, last + 1);
    log_lines.append(plain, maxLines);
}

void TaskJob::take(const QString& line, QStringList& plain)
{
    static const QString status_mark = QStringLiteral("@status ");
    static const QString fraction_mark = QStringLiteral("@fraction ");
    if (line.startsWith(status_mark))
    {
        status_text = line.mid(status_mark.size()).trimmed();
        emit statusChanged();
        return;
    }
    if (line.startsWith(fraction_mark))
    {
        bool ok = false;
        const double value = line.mid(fraction_mark.size()).trimmed().toDouble(&ok);
        if (ok && value >= 0 && value <= 1)
        {
            fraction_value = value;
            emit fractionChanged();
            return;
        }
    }
    plain << line;
}

void TaskJob::end(const QString& state, int code)
{
    if (state_name != QLatin1String("running"))
    {
        return;
    }
    exit_code = code;
    state_name = state;
    emit stateChanged();
    emit finished();
}
