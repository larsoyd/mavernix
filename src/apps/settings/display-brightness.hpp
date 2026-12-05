#pragma once

#include <QObject>
#include <QProcess>
#include <QTimer>
#include <functional>

class DisplayBrightness : public QObject
{
    Q_OBJECT

  public:
    enum State { Checking, Ready, Unsupported, MissingTool, PermissionDenied, Unavailable, Ambiguous };
    struct Options
    {
        QString sys = QStringLiteral("/sys");
        QString program = QStringLiteral("ddcutil");
        int timeout = 5000;
    };

    explicit DisplayBrightness(QObject* parent = nullptr);
    explicit DisplayBrightness(const Options& options, QObject* parent = nullptr);
    void select(const QString& screen);
    void setPercent(int percent);
    void flush();
    State state() const { return status; }
    int percent() const { return confirmed; }
    bool pending() const { return busy || wanted >= 0 || delay.isActive(); }

  signals:
    void changed();

  private:
    void discover();
    void read();
    void apply();
    void fail(State state);
    bool attached() const;
    void command(const QStringList& arguments, std::function<void(bool, const QByteArray&)> done);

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
    bool busy = false;
    QTimer delay;
};
