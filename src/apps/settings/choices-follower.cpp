#include "choices-follower.hpp"

#include <QFileInfo>
#include <QFileSystemWatcher>

#include "choices.hpp"

void follow_choices(const Choices& choices, QObject* owner, const std::function<void()>& show)
{
    // the folder too, for a file replaced whole or not there yet
    const QString file = choices.userChoicesFile();
    auto* watcher = new QFileSystemWatcher(owner);
    watcher->addPath(QFileInfo(file).absolutePath());
    const auto follow = [watcher, file, show]() {
        if (QFileInfo::exists(file) && !watcher->files().contains(file))
        {
            watcher->addPath(file);
        }
        show();
    };
    follow();
    QObject::connect(watcher, &QFileSystemWatcher::fileChanged, owner, follow);
    QObject::connect(watcher, &QFileSystemWatcher::directoryChanged, owner, follow);
}
