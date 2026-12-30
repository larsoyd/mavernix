#include "desktop-pane.hpp"

#include <QCheckBox>
#include <QLabel>
#include <QLineEdit>
#include <QSlider>

#include "choices.hpp"
#include "pane-parts.hpp"
#include "picture-chooser.hpp"

// The field for the desktop's name is as wide as a short name needs.
static const int name_field_width_px = 200;

DesktopPane::DesktopPane(Choices& choices, QWidget* parent) : QWidget(parent)
{
    const QVariantMap words = choices.configTable(QStringLiteral("settings")).value(QStringLiteral("words")).toMap();

    auto* form = new PaneForm(this);
    // The pictures take the pane's whole width, under their label: beside a
    // label they would not fit the window.
    form->addWide(new QLabel(words.value(QStringLiteral("desktop_picture"), QStringLiteral("Picture:")).toString()));
    form->addWide(new PictureChooser(choices));
    form->addDivider();

    auto* translucent = new QCheckBox(
        words.value(QStringLiteral("translucent_menu_bar"), QStringLiteral("Translucent menu bar")).toString());
    translucent->setObjectName(QStringLiteral("translucent_menu_bar"));
    const QVariant translucency = choices.value(QStringLiteral("panel"), QStringLiteral("translucent_menu_bar"));
    translucent->setChecked(translucency.toBool());
    connect(translucent, &QCheckBox::toggled, this,
        [&choices](bool on) { choices.set(QStringLiteral("panel"), QStringLiteral("translucent_menu_bar"), on); });
    form->addCheck(translucent);

    // Only a translucent menu bar shows it.
    auto* menu_bar_blur =
        new QCheckBox(words.value(QStringLiteral("menu_bar_blur"), QStringLiteral("Blur menu bar")).toString());
    menu_bar_blur->setChecked(choices.value(QStringLiteral("blur"), QStringLiteral("menu_bar")).toBool());
    connect(menu_bar_blur, &QCheckBox::toggled, this,
        [&choices](bool on) { choices.set(QStringLiteral("blur"), QStringLiteral("menu_bar"), on); });
    form->addCheck(menu_bar_blur);
    // only where the desktop lets the menu bar blur
    form->setRowVisible(menu_bar_blur, choices.value(QStringLiteral("blur"), QStringLiteral("panel")).toBool());

    // How much of the desktop shows through the translucent menu bar ([blur]
    // panel_opacity); the theme's, else opaque, until chosen.
    const QVariant chosen_opacity = choices.value(QStringLiteral("blur"), QStringLiteral("panel_opacity"));
    const double opacity =
        chosen_opacity.isValid()
            ? chosen_opacity.toDouble()
            : choices.themeTable(QStringLiteral("blur")).value(QStringLiteral("panel_opacity"), 1.0).toDouble();
    auto* transparency = stops_slider({1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3}, opacity,
        [&choices](double value) { choices.set(QStringLiteral("blur"), QStringLiteral("panel_opacity"), value); });
    auto* transparency_row = with_end_words(transparency,
        words.value(QStringLiteral("menu_bar_transparency_low"), QStringLiteral("Opaque")).toString(),
        words.value(QStringLiteral("menu_bar_transparency_high"), QStringLiteral("Clear")).toString());
    transparency_row->setEnabled(translucent->isChecked());
    connect(translucent, &QCheckBox::toggled, transparency_row, &QWidget::setEnabled);
    form->addRow(words.value(QStringLiteral("menu_bar_transparency"), QStringLiteral("Transparency:")).toString(),
        transparency_row);

    // the black line under the menu bar, from none to Mavericks' solid line
    const QVariant chosen_line = choices.value(QStringLiteral("panel"), QStringLiteral("line_strength"));
    auto* line = stops_slider({0.0, 0.25, 0.5, 0.75, 1.0}, chosen_line.isValid() ? chosen_line.toDouble() : 1.0,
        [&choices](double value) { choices.set(QStringLiteral("panel"), QStringLiteral("line_strength"), value); });
    line->setObjectName(QStringLiteral("menu_bar_line"));
    form->addRow(words.value(QStringLiteral("menu_bar_line"), QStringLiteral("Menu bar line:")).toString(),
        with_end_words(line, words.value(QStringLiteral("menu_bar_line_low"), QStringLiteral("None")).toString(),
                                 words.value(QStringLiteral("menu_bar_line_high"), QStringLiteral("Mavericks")).toString()));

    // The files of the Desktop folder as icons; the shell follows at once.
    auto* files = new QCheckBox(
        words.value(QStringLiteral("desktop_show_files"), QStringLiteral("Show the files of the Desktop folder"))
            .toString());
    files->setChecked(choices.value(QStringLiteral("desktop_files"), QStringLiteral("show")).toBool());
    connect(files, &QCheckBox::toggled, this,
        [&choices](bool on) { choices.set(QStringLiteral("desktop_files"), QStringLiteral("show"), on); });
    form->addCheck(files);
    // on until unticked, as the shell takes a config without the choice
    const QVariant hides = choices.value(QStringLiteral("desktop_files"), QStringLiteral("hide_with_windows"));
    auto* hide = new QCheckBox(
        words.value(QStringLiteral("desktop_hide_with_windows"), QStringLiteral("Hide icons while a window is open"))
            .toString());
    hide->setChecked(!hides.isValid() || hides.toBool());
    connect(hide, &QCheckBox::toggled, this, [&choices](bool on) {
        choices.set(QStringLiteral("desktop_files"), QStringLiteral("hide_with_windows"), on);
    });
    // the grid is one of the view options' arrangements, the old switch counts until one is chosen
    const QVariant arrangement = choices.value(QStringLiteral("desktop_files"), QStringLiteral("arrange_by"));
    auto* snap = new QCheckBox(
        words.value(QStringLiteral("desktop_snap_to_grid"), QStringLiteral("Snap icons to grid")).toString());
    snap->setChecked(arrangement.isValid()
            ? arrangement.toString() == QLatin1String("grid")
            : choices.value(QStringLiteral("desktop_files"), QStringLiteral("snap_to_grid")).toBool());
    connect(snap, &QCheckBox::toggled, this, [&choices](bool on) {
        choices.set(QStringLiteral("desktop_files"), QStringLiteral("arrange_by"),
            on ? QStringLiteral("grid") : QStringLiteral("none"));
    });
    auto* deselect = new QCheckBox(
        words.value(QStringLiteral("desktop_deselect_after_opening"), QStringLiteral("Deselect icons after opening"))
            .toString());
    deselect->setChecked(choices.value(QStringLiteral("desktop_files"), QStringLiteral("deselect_after_opening")).toBool());
    connect(deselect, &QCheckBox::toggled, this, [&choices](bool on) {
        choices.set(QStringLiteral("desktop_files"), QStringLiteral("deselect_after_opening"), on);
    });
    for (QCheckBox* box : {hide, snap, deselect})
    {
        box->setEnabled(files->isChecked());
        connect(files, &QCheckBox::toggled, box, &QWidget::setEnabled);
        form->addCheck(box);
    }

    // The name the menu bar shows while no window is active, over the
    // desktop's own first menu ([desktop_menus] name). A desktop without
    // those menus has no name to change.
    const QVariant name = choices.value(QStringLiteral("desktop_menus"), QStringLiteral("name"));
    if (!name.isValid())
    {
        return;
    }
    auto* name_field = new QLineEdit(name.toString());
    name_field->setFixedWidth(name_field_width_px);
    form->addRow(words.value(QStringLiteral("desktop_name"), QStringLiteral("Name in the menu bar:")).toString(),
        with_note_under(name_field,
            words
                .value(QStringLiteral("desktop_name_note"),
                    QStringLiteral("Shown at the top left while no window is active."))
                .toString(),
            0));
    connect(name_field, &QLineEdit::editingFinished, this, [&choices, name_field]() {
        const QString wanted = name_field->text().trimmed();
        const QString current = choices.value(QStringLiteral("desktop_menus"), QStringLiteral("name")).toString();
        // An empty name would leave the menu bar without a place to open the
        // desktop's first menu from; the field goes back instead.
        if (wanted.isEmpty())
        {
            name_field->setText(current);
            return;
        }
        if (wanted != current)
        {
            choices.set(QStringLiteral("desktop_menus"), QStringLiteral("name"), wanted);
        }
    });
}
