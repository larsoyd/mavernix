#include "login-items.hpp"

#include <QDebug>

#include "startup-entries.hpp"

static QString file_of(const QString& id)
{
    return id + QStringLiteral(".desktop");
}

bool LoginItems::has(const QString& id) const
{
    return starts_at_login(file_of(id));
}

void LoginItems::set(const QString& id, bool on)
{
    const QString problem = set_starts_at_login(file_of(id), on);
    qInfo().noquote() << QStringLiteral("[login-items] program=%1 on=%2 result=%3")
                             .arg(id, on ? QStringLiteral("true") : QStringLiteral("false"),
                                 problem.isEmpty() ? QStringLiteral("ok") : QStringLiteral("refused: ") + problem);
}
