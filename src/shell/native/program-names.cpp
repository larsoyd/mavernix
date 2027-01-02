#include "program-names.hpp"

#include <QRegularExpression>

namespace program_names
{
// letters and digits alone, without what a browser's toolkit adds to its tray items
static QString plain(QString name)
{
    static const QRegularExpression status_icon(QStringLiteral("_status_icon_\\d+$"));
    name.remove(status_icon);
    name.removeIf([](QChar sign) { return !sign.isLetterOrNumber(); });
    return name.toLower();
}

// "com.google.Chrome" is also "google Chrome"
static QString without_domain(const QString& id)
{
    return id.contains('.') ? id.section('.', 1) : id;
}

bool is_program(const QString& name, const QString& entry_id, const QString& window_class)
{
    const QString wanted = plain(name);
    return !wanted.isEmpty() && (wanted == plain(entry_id) || wanted == plain(entry_id.section('.', -1)) ||
                                    wanted == plain(window_class) || wanted == plain(without_domain(entry_id)) ||
                                    plain(without_domain(name)) == plain(entry_id));
}

int first_process(const QString& scope)
{
    static const QRegularExpression number(QStringLiteral("-(\\d+)\\.scope$"));
    return number.match(scope).captured(1).toInt();
}
} // namespace program_names
