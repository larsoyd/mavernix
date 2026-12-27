#include "defaults-pane.hpp"

#include <QComboBox>
#include <QFileInfo>
#include <QLabel>
#include <QProcess>
#include <QStandardPaths>
#include <QVBoxLayout>

#include <algorithm>

#include "choices.hpp"
#include "installed-programs.hpp"
#include "pane-parts.hpp"

// A group of MIME types one program is chosen for ("pictures"). The first
// type is the one asked which programs are registered; a web address opens
// as "x-scheme-handler/https".
struct KindGroup
{
    const char* name;
    const char* title;
    QStringList kinds;
};

static const QList<KindGroup>& kind_groups()
{
    static const QList<KindGroup> groups = {
        {"web",
            "Web browser:", {"x-scheme-handler/https", "x-scheme-handler/http", "text/html", "application/xhtml+xml"}},
        {"mail", "Email:", {"x-scheme-handler/mailto"}},
        {"folders", "Folders:", {"inode/directory"}},
        {"text", "Text files:", {"text/plain"}},
        {"images", "Pictures:",
            {"image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp", "image/tiff", "image/svg+xml"}},
        {"documents", "PDF documents:", {"application/pdf"}},
        {"video", "Video:",
            {"video/mp4", "video/x-matroska", "video/webm", "video/quicktime", "video/x-msvideo", "video/mpeg"}},
        {"music", "Music:", {"audio/mpeg", "audio/flac", "audio/ogg", "audio/x-wav", "audio/mp4", "audio/opus"}},
    };
    return groups;
}

static const QString commands_table = QStringLiteral("commands");
static const QString terminal_name = QStringLiteral("terminal");
static const int widest_command_px = 220;

static QString word_of(const Choices& choices, const QString& key, const QString& fallback)
{
    const QVariantMap words = choices.configTable(QStringLiteral("settings")).value(QStringLiteral("words")).toMap();
    return words.value(key, fallback).toString();
}

static QString as_command_line(QStringList run)
{
    for (QString& part : run)
    {
        if (part.contains(QLatin1Char(' ')))
        {
            part = QLatin1Char('"') + part + QLatin1Char('"');
        }
    }
    return run.join(QLatin1Char(' '));
}

// the user's own icon for the program while it still exists, as the dock shows it
static QIcon shown_icon(const Choices& choices, const InstalledProgram& program)
{
    const QString id = program.id.chopped(QLatin1String(".desktop").size());
    const QString choice = choices.value(QStringLiteral("app_icons"), id).toString();
    // qt says it has an icon of no name
    if (!choice.isEmpty() && QIcon::hasThemeIcon(choice))
    {
        return QIcon::fromTheme(choice);
    }
    return QFileInfo(choice).isFile() ? QIcon(choice) : program.icon;
}

DefaultsPane::DefaultsPane(Choices& choices, QWidget* parent) : QWidget(parent), choices(choices)
{
    const auto word = [&choices](const QString& key, const QString& fallback) {
        return word_of(choices, key, fallback);
    };

    auto* rows = new QVBoxLayout(this);
    rows->setSpacing(14);

    auto* intro = new QLabel(word(QStringLiteral("defaults_intro"),
        QStringLiteral("Choose the program that opens each kind of file or web address.")));
    intro->setWordWrap(true);
    intro->setAlignment(Qt::AlignHCenter);
    rows->addWidget(intro);

    // Said under the choices when a choice could not be kept.
    auto* problem_label = new QLabel;
    problem_label->setWordWrap(true);
    problem_label->setAlignment(Qt::AlignHCenter);

    auto* form = new PaneForm(nullptr);

    QList<QComboBox*> lists;
    for (const KindGroup& group : kind_groups())
    {
        const QString name = QLatin1String(group.name);
        const QStringList kinds = group.kinds;
        const QString title = word(QStringLiteral("defaults_") + name, QLatin1String(group.title));

        auto* list = new QComboBox;
        list->setObjectName(name);
        const QList<InstalledProgram> programs = programs_for_kind(kinds.first());
        const QString usual = usual_program_id(kinds.first());
        if (programs.isEmpty())
        {
            list->addItem(word(QStringLiteral("defaults_none_installed"), QStringLiteral("None installed")));
            list->setEnabled(false);
        }
        else
        {
            // If none of them is the usual one yet, the list says so
            // instead of showing the first program as if it had been chosen.
            const auto is_usual = [&usual](const InstalledProgram& program) {
                return program.id == usual || program.hidden_twins.contains(usual);
            };
            if (std::none_of(programs.begin(), programs.end(), is_usual))
            {
                list->addItem(word(QStringLiteral("defaults_not_set"), QStringLiteral("Not set")), QString());
            }
            for (const InstalledProgram& program : programs)
            {
                list->addItem(shown_icon(choices, program), program.name, program.id);
                if (is_usual(program))
                {
                    list->setCurrentIndex(list->count() - 1);
                }
            }
        }

        connect(list, &QComboBox::activated, this, [list, kinds, problem_label](int index) {
            const QString id = list->itemData(index).toString();
            if (id.isEmpty())
            {
                return;
            }
            problem_label->setText(make_usual_program(id, kinds));
        });
        form->addRow(title, list);
        lists.append(list);
    }

    terminals = new QComboBox;
    terminals->setObjectName(terminal_name);
    listTerminals();
    connect(terminals, &QComboBox::activated, this, [this, problem_label](int index) {
        const QStringList run = terminals->itemData(index).toStringList();
        if (run.isEmpty())
        {
            return;
        }
        // the whole entry is written, its key stays as it was
        QVariantMap command = this->choices.value(commands_table, terminal_name).toMap();
        command.insert(QStringLiteral("run"), run);
        problem_label->setText(this->choices.set(commands_table, terminal_name, command));
    });
    form->addRow(word(QStringLiteral("defaults_terminal"), QStringLiteral("Terminal:")), terminals);
    lists.append(terminals);

    // The lists are of one width, the widest one's, so that they line up.
    int widest_px = 0;
    for (const QComboBox* list : lists)
    {
        widest_px = std::max(widest_px, list->sizeHint().width());
    }
    for (QComboBox* list : lists)
    {
        list->setMinimumWidth(widest_px);
    }

    rows->addLayout(form);
    rows->addWidget(problem_label);
}

void DefaultsPane::showEvent(QShowEvent* event)
{
    listTerminals();
    QWidget::showEvent(event);
}

void DefaultsPane::listTerminals()
{
    const QStringList run =
        choices.value(commands_table, terminal_name).toMap().value(QStringLiteral("run")).toStringList();
    terminals->clear();
    for (const InstalledProgram& program : installed_terminals())
    {
        terminals->addItem(shown_icon(choices, program), program.name, QProcess::splitCommand(program.command));
    }

    int chosen = terminals->findData(run);
    if (chosen < 0)
    {
        // a command of the user's own stays in the list, to be picked again
        const bool runs = !run.isEmpty() && !QStandardPaths::findExecutable(run.first()).isEmpty();
        const QString name = runs ? terminals->fontMetrics().elidedText(as_command_line(run), Qt::ElideRight, widest_command_px)
                                  : word_of(choices, QStringLiteral("defaults_not_set"), QStringLiteral("Not set"));
        terminals->insertItem(0, name, runs ? run : QStringList());
        chosen = 0;
    }
    terminals->setCurrentIndex(chosen);
}
