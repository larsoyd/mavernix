#pragma once

#include <QHash>
#include <QList>
#include <QObject>
#include <QTimer>
#include <functional>
#include <memory>

class QThread;

struct DdcDisplay
{
    bool supported = false;
    int bus = -1;
    QString connector;
    QByteArray edid;
};

struct DdcJob
{
    enum Kind { Detect, Redetect, Read, Write };
    Kind kind = Detect;
    quint64 id = 0;
    int bus = -1;
    int value = 0;
};

struct DdcResult
{
    quint64 id = 0;
    int status = 0;
    int current = -1;
    int maximum = 0;
    QList<DdcDisplay> displays;
};

class DdcWorker : public QObject
{
    Q_OBJECT

  public:
    explicit DdcWorker(const QString& library);
    ~DdcWorker() override;
    void run(const DdcJob& job);

  signals:
    void done(const DdcResult& result);

  private:
    struct Api;
    bool load();
    int detect(bool again, QList<DdcDisplay>& displays);
    int read(int bus, int& current, int& maximum);
    int write(int bus, int value);

    QString path;
    std::unique_ptr<Api> api;
};

class DisplayBrightness : public QObject
{
    Q_OBJECT

  public:
    enum State { Checking, Ready, Unsupported, MissingTool, PermissionDenied, Unavailable, Ambiguous };
    struct Options
    {
        QString sys = QStringLiteral("/sys");
        QString library = QStringLiteral("libddcutil.so.5");
        int timeout = 5000;
    };

    explicit DisplayBrightness(QObject* parent = nullptr);
    explicit DisplayBrightness(const Options& options, QObject* parent = nullptr);
    ~DisplayBrightness() override;
    void select(const QString& screen);
    void retry();
    void setPercent(int percent);
    State state() const { return status; }
    int percent() const { return confirmed; }
    bool pending() const { return writing || verifying || wanted >= 0 || pace.isActive(); }

  signals:
    void changed();
    void requested(const DdcJob& job);

  private:
    void identify();
    void detect(bool again);
    void match(bool fresh);
    void read();
    void readAhead();
    void send();
    void wrote(quint64 started, int percent, int value, int code);
    void verify();
    void confirm(int target, int current, int largest);
    void fail(State state, int code = 0);
    void failWith(int code);
    bool attached() const;
    void run(DdcJob job, std::function<void(const DdcResult&)> done);
    void finished(const DdcResult& result);
    void abandon();
    int raw(int percent) const;
    int percentOf(int current, int largest) const;

    Options options;
    State status = Unsupported;
    QString screen;
    QString connector;
    QString ddc_link;
    QString backlight;
    QByteArray edid;
    int bus = -1;
    int maximum = 0;
    int confirmed = -1;
    int wanted = -1;
    int expected = -1;
    quint64 generation = 0;
    bool writing = false;
    bool verifying = false;
    bool detected = false;
    bool redetect = false;
    QList<DdcDisplay> found;
    QHash<int, QPair<int, int>> known;
    QTimer pace;
    QThread* thread = nullptr;
    DdcWorker* worker = nullptr;
    quint64 next_job = 0;
    QHash<quint64, std::function<void(const DdcResult&)>> waiting;
};
