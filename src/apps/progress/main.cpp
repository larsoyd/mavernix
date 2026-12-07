#include <QFile>
#include <QFontDatabase>
#include <QGuiApplication>
#include <QIcon>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQuickImageProvider>
#include <QSocketNotifier>

#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <unistd.h>

#include "task-job.hpp"

static const char usage[] =
    "usage: mavernix-progress [--title TITLE] [--icon NAME] [--close-when-done] -- COMMAND [ARGUMENT...]\n";

static QVariantMap read_settings()
{
    const QString path = qEnvironmentVariable("DESKTOP_SHELL_SETTINGS");
    if (path.isEmpty())
    {
        std::fprintf(stderr, "mavernix-progress: DESKTOP_SHELL_SETTINGS is not set. The program is meant to be "
                             "started inside the desktop session, which sets it (start-desktop).\n");
        std::exit(1);
    }
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly))
    {
        std::fprintf(stderr, "mavernix-progress: cannot read the settings file %s\n", qPrintable(path));
        std::exit(1);
    }
    return QJsonDocument::fromJson(file.readAll()).object().toVariantMap();
}

static int ending_pipe[2];

static int watch_ending_signals()
{
    if (::pipe2(ending_pipe, O_CLOEXEC | O_NONBLOCK) != 0)
    {
        std::perror("mavernix-progress: pipe2");
        std::exit(1);
    }
    struct sigaction action = {};
    action.sa_handler = [](int) {
        const char byte = 1;
        [[maybe_unused]] const ssize_t written = ::write(ending_pipe[1], &byte, 1);
    };
    for (const int number : {SIGTERM, SIGINT, SIGHUP})
    {
        ::sigaction(number, &action, nullptr);
    }
    return ending_pipe[0];
}

// "image://theme-icon/NAME": NAME from the icon theme, on the main thread where QIcon may be used
class ThemeIconProvider : public QQuickImageProvider
{
  public:
    ThemeIconProvider() : QQuickImageProvider(QQuickImageProvider::Pixmap) {}

    QPixmap requestPixmap(const QString& name, QSize* size, const QSize& requested_size) override
    {
        const QSize wanted = requested_size.isEmpty() ? QSize(128, 128) : requested_size;
        const QPixmap drawn = QIcon::fromTheme(name).pixmap(wanted);
        if (size != nullptr)
        {
            *size = drawn.size();
        }
        return drawn;
    }
};

int main(int argc, char** argv)
{
    QGuiApplication application(argc, argv);
    QGuiApplication::setDesktopFileName(QStringLiteral("mavernix-progress"));

    QVariantMap request{{QStringLiteral("title"), QString()},
                        {QStringLiteral("icon"), QStringLiteral("utilities-terminal")},
                        {QStringLiteral("closeWhenDone"), false}};
    QStringList command;
    const QStringList arguments = application.arguments().mid(1);
    for (qsizetype at = 0; at < arguments.size(); ++at)
    {
        const QString& argument = arguments.at(at);
        if (argument == QLatin1String("--"))
        {
            command = arguments.mid(at + 1);
            break;
        }
        if (argument == QLatin1String("--close-when-done"))
        {
            request[QStringLiteral("closeWhenDone")] = true;
        }
        else if ((argument == QLatin1String("--title") || argument == QLatin1String("--icon")) && at + 1 < arguments.size())
        {
            request[argument.mid(2)] = arguments.at(++at);
        }
        else
        {
            std::fputs(usage, stderr);
            return 2;
        }
    }
    if (command.isEmpty())
    {
        std::fputs(usage, stderr);
        return 2;
    }
    if (request.value(QStringLiteral("title")).toString().isEmpty())
    {
        request[QStringLiteral("title")] = command.first();
    }

    const QVariantMap settings = read_settings();
    const QStringList families = QFontDatabase::families();
    request[QStringLiteral("logFamily")] =
        families.contains(QStringLiteral("Menlo")) ? QStringLiteral("Menlo")
                                                   : QFontDatabase::systemFont(QFontDatabase::FixedFont).family();

    TaskJob task;
    QObject::connect(&task, &TaskJob::finished, [&task]() {
        std::fprintf(stderr, "[progress] state=%s exit=%d\n", qPrintable(task.state()), task.exitCode());
    });

    const QString qml_directory = qEnvironmentVariable("MAVERNIX_PROGRESS_QML", QStringLiteral(QML_DIRECTORY));
    QQmlApplicationEngine engine;
    engine.addImageProvider(QStringLiteral("theme-icon"), new ThemeIconProvider);
    engine.rootContext()->setContextProperty(QStringLiteral("settings"), settings);
    engine.rootContext()->setContextProperty(QStringLiteral("request"), request);
    engine.rootContext()->setContextProperty(QStringLiteral("task"), &task);
    engine.load(qml_directory + QStringLiteral("/Main.qml"));
    if (engine.rootObjects().isEmpty())
    {
        std::fprintf(stderr, "mavernix-progress: could not load %s/Main.qml (messages above)\n", qPrintable(qml_directory));
        return 1;
    }

    // quit asks the window to close, which stops a running command first
    QSocketNotifier ending(watch_ending_signals(), QSocketNotifier::Read);
    QObject::connect(&ending, &QSocketNotifier::activated, &application, [&application]() {
        char byte;
        while (::read(ending_pipe[0], &byte, 1) > 0)
        {
        }
        application.quit();
    });

    task.start(command.first(), command.mid(1));
    application.exec();
    return task.exitCode() < 0 ? 1 : task.exitCode();
}
