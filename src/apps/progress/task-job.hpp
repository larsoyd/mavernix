#pragma once

#include <QAbstractListModel>
#include <QProcess>
#include <QStringList>

class LogLines : public QAbstractListModel
{
    Q_OBJECT

public:
    using QAbstractListModel::QAbstractListModel;

    int rowCount(const QModelIndex& parent = {}) const override;
    QVariant data(const QModelIndex& index, int role = Qt::DisplayRole) const override;
    QHash<int, QByteArray> roleNames() const override;
    void append(const QStringList& added, int keep);

private:
    QStringList rows;
};

// lines starting @status or @fraction drive the window, the rest is log
class TaskJob : public QObject
{
    Q_OBJECT
    Q_PROPERTY(QString status READ status NOTIFY statusChanged)
    Q_PROPERTY(double fraction READ fraction NOTIFY fractionChanged)
    Q_PROPERTY(QString state READ state NOTIFY stateChanged)
    Q_PROPERTY(int exitCode READ exitCode NOTIFY stateChanged)
    Q_PROPERTY(QAbstractItemModel* log READ log CONSTANT)

public:
    static constexpr int maxLines = 10000;

    explicit TaskJob(QObject* parent = nullptr);
    ~TaskJob() override;

    QString status() const { return status_text; }
    double fraction() const { return fraction_value; }
    QString state() const { return state_name; }
    int exitCode() const { return exit_code; }
    QAbstractItemModel* log() { return &log_lines; }

    void start(const QString& program, const QStringList& arguments);
    Q_INVOKABLE void stop();

signals:
    void statusChanged();
    void fractionChanged();
    void stateChanged();
    void finished();

private:
    void readOutput();
    void take(const QString& line, QStringList& plain);
    void end(const QString& state, int code);

    QProcess process;
    LogLines log_lines;
    QByteArray pending;
    QString status_text;
    double fraction_value = -1;
    QString state_name = QStringLiteral("idle");
    int exit_code = -1;
    bool stopping = false;
};
