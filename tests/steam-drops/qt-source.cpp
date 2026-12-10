// a qt6 window that drags its files on press like a file manager: qt-source SECONDS FILE...
#include <QApplication>
#include <QDrag>
#include <QMimeData>
#include <QTimer>
#include <QUrl>
#include <QWidget>
#include <cstdio>
#include <cstdlib>

class Source : public QWidget {
public:
    QList<QUrl> urls;

protected:
    void mousePressEvent(QMouseEvent *) override {
        auto *drag = new QDrag(this);
        auto *data = new QMimeData;
        data->setUrls(urls);
        drag->setMimeData(data);
        std::printf("[qt-source] drag begin files=%lld\n", static_cast<long long>(urls.size()));
        std::fflush(stdout);
        const Qt::DropAction result = drag->exec(Qt::CopyAction | Qt::MoveAction, Qt::CopyAction);
        std::printf("[qt-source] drag end result=%d\n", static_cast<int>(result));
        std::fflush(stdout);
    }
};

int main(int argc, char **argv) {
    QApplication app(argc, argv);
    Source window;
    for (int i = 2; i < argc; i++) window.urls << QUrl::fromLocalFile(QString::fromUtf8(argv[i]));
    window.resize(300, 200);
    window.setWindowTitle(QStringLiteral("qt-source"));
    window.show();
    QTimer::singleShot(1000 * std::atoi(argv[1]), &app, &QApplication::quit);
    return app.exec();
}
