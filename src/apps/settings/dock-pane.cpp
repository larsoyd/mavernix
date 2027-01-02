#include "dock-pane.hpp"

#include <QButtonGroup>
#include <QCheckBox>
#include <QComboBox>
#include <QDialog>
#include <QGuiApplication>
#include <QHBoxLayout>
#include <QPushButton>
#include <QRadioButton>
#include <QScreen>
#include <QSignalBlocker>
#include <QSlider>
#include <QTabWidget>
#include <QVBoxLayout>

#include "choices-follower.hpp"
#include "choices.hpp"
#include "pane-parts.hpp"

static const QString dock_table = QStringLiteral("dock");
static const QString blur_table = QStringLiteral("blur");
static const QStringList side_names = {QStringLiteral("left"), QStringLiteral("bottom"), QStringLiteral("right")};
static const QStringList pin_names = {QStringLiteral("start"), QStringLiteral("middle"), QStringLiteral("end")};
// where the controls of a tab and of a sheet begin
static const int tab_axis_px = 225;
static const int sheet_axis_px = 170;
static const int tab_margin_px = 12;
static const int beside_gap_px = 10;

static QWidget* in_a_row(const QList<QWidget*>& parts)
{
    auto* row = new QWidget;
    auto* line = new QHBoxLayout(row);
    line->setContentsMargins(0, 0, 0, 0);
    line->setSpacing(beside_gap_px);
    for (QWidget* part : parts)
    {
        keep_to_pitch(part);
        line->addWidget(part);
    }
    line->addStretch();
    return row;
}

template <typename Button> static QList<QWidget*> as_widgets(const QList<Button*>& buttons)
{
    return {buttons.begin(), buttons.end()};
}

static PaneForm* tab_form(QWidget* tab)
{
    auto* form = new PaneForm(tab, tab_axis_px);
    form->setContentsMargins(0, tab_margin_px, 0, tab_margin_px);
    return form;
}

DockPane::DockPane(Choices& choices, QWidget* parent) : QWidget(parent), choices(choices)
{
    words = choices.configTable(QStringLiteral("settings")).value(QStringLiteral("words")).toMap();

    auto* tabs = new QTabWidget;
    tabs->addTab(dockTab(), word("dock_tab", "Dock"));
    tabs->addTab(iconsTab(), word("dock_tab_icons", "Icons"));
    tabs->addTab(stacksTab(), word("dock_tab_stacks", "Stacks"));
    tabs->addTab(lookTab(), word("dock_tab_look", "Look"));
    auto* rows = new QVBoxLayout(this);
    rows->setContentsMargins(0, 0, 0, 0);
    rows->addWidget(tabs);

    follow_choices(choices, this, [this]() { showCurrent(); });
}

QString DockPane::word(const char* key, const char* fallback) const
{
    return words.value(QLatin1String(key), QString::fromUtf8(fallback)).toString();
}

QCheckBox* DockPane::box(const QString& words, const char* key, bool at_first)
{
    auto* made = new QCheckBox(words);
    const QString name = QLatin1String(key);
    connect(made, &QCheckBox::toggled, this, [this, name](bool on) {
        choices.set(dock_table, name, on);
        showWhatCanBeChanged();
    });
    boxes.append({made, name, at_first});
    return made;
}

QList<QRadioButton*> DockPane::buttons(const char* key, const QStringList& names, const QStringList& words)
{
    auto* group = new QButtonGroup(this);
    QList<QRadioButton*> made;
    for (int number = 0; number < names.size(); number++)
    {
        auto* button = new QRadioButton(words[number]);
        group->addButton(button, number);
        made.append(button);
        connect(button, &QRadioButton::clicked, this, [this, key = QLatin1String(key), name = names[number]]() {
            choices.set(dock_table, key, name);
            showWhatCanBeChanged();
        });
    }
    return made;
}

// the rows of the original's pane
QWidget* DockPane::dockTab()
{
    const QVariantMap looks = choices.themeTable(dock_table);
    const int smallest = looks.value(QStringLiteral("smallest_icon_size"), 16).toInt();
    const int largest = looks.value(QStringLiteral("largest_icon_size"), 128).toInt();
    const auto size_slider = [this, smallest, largest](const char* key, int value) {
        // wide enough to be set finely
        const int slider_width = 208;
        auto* slider = new QSlider(Qt::Horizontal);
        slider->setObjectName(QLatin1String(key));
        slider->setRange(smallest, largest);
        slider->setValue(value);
        slider->setMinimumWidth(slider_width);
        connect(slider, &QSlider::valueChanged, this,
            [this, key = QLatin1String(key)](int now) { choices.set(dock_table, key, now); });
        return slider;
    };
    size = size_slider("icon_size", currentIconSize());
    const QVariant chosen_largest = choices.value(dock_table, QStringLiteral("largest_icon_size"));
    magnified_size = size_slider("largest_icon_size", chosen_largest.isValid() ? chosen_largest.toInt() : largest);
    magnification = box(word("dock_magnification", "Magnification:"), "magnification");

    minimize_effect = new QComboBox;
    minimize_effect->addItem(word("dock_effect_genie", "Genie effect"), QStringLiteral("genie"));
    minimize_effect->addItem(word("dock_effect_scale", "Scale effect"), QStringLiteral("scale"));
    minimize_effect->addItem(word("dock_effect_suck", "Suck effect"), QStringLiteral("suck"));
    connect(minimize_effect, &QComboBox::activated, this, [this](int index) {
        choices.set(dock_table, QStringLiteral("minimize_effect"), minimize_effect->itemData(index).toString());
    });

    const auto options = [this](QDialog* sheet) {
        auto* button = new QPushButton(word("dock_options", "Options…"));
        connect(button, &QPushButton::clicked, sheet, &QDialog::open);
        return button;
    };
    position_buttons = buttons("position", side_names,
        {word("dock_position_left", "Left"), word("dock_position_bottom", "Bottom"),
            word("dock_position_right", "Right")});
    QList<QWidget*> position_row = as_widgets(position_buttons);
    position_row.append(options(positionSheet()));

    auto* tab = new QWidget;
    PaneForm* form = tab_form(tab);
    size_row = with_end_words(size, word("dock_size_small", "Small"), word("dock_size_large", "Large"));
    form->addRow(word("dock_size", "Size:"), size_row);
    form->addRow(magnification,
        with_end_words(magnified_size, word("dock_magnification_min", "Min"), word("dock_magnification_max", "Max")));
    form->addRow(word("dock_position", "Position on screen:"), in_a_row(position_row));
    form->addRow(word("dock_minimize_effect", "Minimize windows using:"), minimize_effect);
    form->addCheck(box(
        word("dock_minimize_into_app_icon", "Minimize windows into application icon"), "minimize_into_app_icon"));
    form->addCheck(box(word("dock_launch_animation", "Animate opening applications"), "launch_animation", true));
    form->addCheck(box(word("dock_indicators", "Show indicator lights for open applications"), "indicators", true));
    form->addRow(QString(),
        in_a_row({box(word("dock_autohide", "Automatically hide and show the Dock"), "autohide"),
            options(hidingSheet())}));
    // the tabs are as high as the tallest, a shorter one keeps its rows at the top
    form->setRowStretch(form->rowCount(), 1);
    return tab;
}

QWidget* DockPane::iconsTab()
{
    const QVariant chosen_hold = choices.value(dock_table, QStringLiteral("menu_hold_ms"));
    auto* hold = stops_slider({200, 350, 500, 700, 1000, 1500}, chosen_hold.isValid() ? chosen_hold.toDouble() : 500,
        [this](double value) { choices.set(dock_table, QStringLiteral("menu_hold_ms"), qRound(value)); });
    hold->setObjectName(QStringLiteral("menu_hold_ms"));
    size_locked = box(word("dock_lock_size", "Size"), "lock_size");
    position_locked = box(word("dock_lock_position", "Position"), "lock_position");

    auto* tab = new QWidget;
    PaneForm* form = tab_form(tab);
    form->addRow(word("dock_clicking", "Clicking:"),
        in_a_row({box(
            word("dock_click_minimizes", "Click the front program's icon to minimize its window"), "click_minimizes")}));
    form->addCheck(box(word("dock_single_program", "Hide all other programs when one is clicked"), "single_program"));
    form->addRow(word("dock_scrolling", "Scrolling:"),
        in_a_row({box(word("dock_scroll_opens", "Scroll on an icon to open it"), "scroll_opens")}));
    form->addRow(word("dock_hold", "Hold for the menu:"),
        with_end_words(hold, word("dock_hold_short", "Short"), word("dock_hold_long", "Long")));
    form->addRow(word("dock_hidden", "Hidden programs:"),
        in_a_row({box(word("dock_dim_hidden", "Show their icons dimmed"), "dim_hidden")}));
    form->addRow(word("dock_attention", "Attention:"),
        in_a_row({box(word("dock_attention_bounce", "Bounce the icon of a program that wants it"), "attention_bounce", true)}));
    form->addDivider();
    form->addRow(word("dock_dragging", "While dragging files:"),
        in_a_row({box(word("dock_space_springs", "Space opens the icon under the pointer"), "space_springs", true)}));
    form->addCheck(box(
        word("dock_spring_every_icon", "Open every icon they rest on, not only folders"), "spring_every_icon"));
    form->addDivider();
    form->addRow(word("dock_lock", "Lock:"),
        in_a_row({size_locked, box(word("dock_lock_contents", "Contents"), "lock_contents"), position_locked}));
    form->setRowStretch(form->rowCount(), 1);
    return tab;
}

QWidget* DockPane::stacksTab()
{
    auto* tab = new QWidget;
    PaneForm* form = tab_form(tab);
    form->addRow(word("dock_open_folders", "Open folders:"),
        in_a_row({box(word("dock_mark_pointed", "Mark the item under the pointer"), "mark_pointed")}));
    form->setRowStretch(form->rowCount(), 1);
    return tab;
}

// Effects the original didn't have, or had otherwise; all off at first.
// The compositor follows at once (the shell restarts for them).
QWidget* DockPane::lookTab()
{
    reflections = box(word("dock_window_reflections", "Reflect windows in the Dock's glass"), "window_reflections");
    // How strongly windows show in the glass ([dock] window_reflection_opacity); the shell follows.
    const QVariant chosen_reflection = choices.value(dock_table, QStringLiteral("window_reflection_opacity"));
    auto* reflection_strength = stops_slider({0.15, 0.25, 0.35, 0.45, 0.55, 0.65, 0.75},
        chosen_reflection.isValid() ? chosen_reflection.toDouble() : 0.35,
        [this](double value) { choices.set(dock_table, QStringLiteral("window_reflection_opacity"), value); });
    reflection_strength->setObjectName(QStringLiteral("window_reflection_opacity"));
    reflection_row = with_end_words(
        reflection_strength, word("dock_reflection_faint", "Faint"), word("dock_reflection_strong", "Strong"));

    auto* dock_blur = new QCheckBox(word("dock_blur", "Blur behind the Dock"));
    dock_blur->setChecked(choices.value(blur_table, QStringLiteral("dock_shelf")).toBool());
    connect(dock_blur, &QCheckBox::toggled, this,
        [this](bool on) { choices.set(blur_table, QStringLiteral("dock_shelf"), on); });
    // How far both blurs reach ([blur] offset); the theme's until chosen.
    const QVariant chosen_blur = choices.value(blur_table, QStringLiteral("offset"));
    const double blur_reach = chosen_blur.isValid()
                                  ? chosen_blur.toDouble()
                                  : choices.themeTable(blur_table).value(QStringLiteral("offset"), 1.7).toDouble();
    auto* blur_row = with_end_words(stops_slider({0.5, 1.0, 1.7, 2.5, 3.5, 5.0, 7.0}, blur_reach,
                                        [this](double value) { choices.set(blur_table, QStringLiteral("offset"), value); }),
        word("blur_light", "Light"), word("blur_strong", "Strong"));
    // the menu bar's blur box is in the Desktop pane
    const auto show_blur_row = [this, blur_row, dock_blur]() {
        blur_row->setEnabled(
            dock_blur->isChecked() || choices.value(blur_table, QStringLiteral("menu_bar")).toBool());
    };
    show_blur_row();
    connect(dock_blur, &QCheckBox::toggled, blur_row, show_blur_row);

    auto* tab = new QWidget;
    PaneForm* form = tab_form(tab);
    form->addRow(word("dock_motion", "Motion:"),
        in_a_row({box(word("dock_slow_motion", "Hold Shift for slow motion"), "slow_motion")}));
    form->addDivider();
    form->addRow(word("dock_glass", "Glass:"), in_a_row({reflections}));
    form->addRow(word("dock_reflection_strength", "Reflections:"), reflection_row);
    form->addCheck(dock_blur);
    form->addRow(word("dock_blur_amount", "Blur, menu bar too:"), blur_row);
    // Only where the desktop lets that surface blur ([blur] panel and dock,
    // Sea Lion's); elsewhere the boxes would change nothing.
    const bool panel_can_blur = choices.value(blur_table, QStringLiteral("panel")).toBool();
    const bool dock_can_blur = choices.value(blur_table, dock_table).toBool();
    form->setRowVisible(dock_blur, dock_can_blur);
    form->setRowVisible(blur_row, panel_can_blur || dock_can_blur);
    form->setRowStretch(form->rowCount(), 1);
    return tab;
}

QDialog* DockPane::positionSheet()
{
    pinning_buttons = buttons("pinning", pin_names,
        {word("dock_pinning_start", "Start"), word("dock_pinning_middle", "Middle"), word("dock_pinning_end", "End")});
    side_outermost = new QCheckBox(word("dock_side_outermost", "Put a side dock on the outermost display"));
    connect(side_outermost, &QCheckBox::clicked, this, [this](bool on) {
        choices.set(dock_table, QStringLiteral("side_screen"),
            on ? QStringLiteral("outermost") : QStringLiteral("main"));
    });
    // our own, the flat side glass leaves icons bare on the original
    const QVariant chosen_shadow = choices.value(dock_table, QStringLiteral("side_icon_shadow"));
    auto* side_shadow = stops_slider({0, 0.1, 0.16, 0.22, 0.28, 0.34, 0.4},
        chosen_shadow.isValid() ? chosen_shadow.toDouble() : 0.22,
        [this](double value) { choices.set(dock_table, QStringLiteral("side_icon_shadow"), value); });
    side_shadow->setObjectName(QStringLiteral("side_icon_shadow"));
    side_shadow_row =
        with_end_words(side_shadow, word("dock_side_shadow_none", "None"), word("dock_side_shadow_strong", "Strong"));

    auto* inside = new QWidget;
    auto* form = new PaneForm(inside, sheet_axis_px);
    form->addRow(word("dock_pinning", "Along the edge:"), in_a_row(as_widgets(pinning_buttons)));
    form->addRow(word("dock_on_a_side", "On the left or right:"), in_a_row({side_outermost}));
    form->addRow(word("dock_side_shadow", "Side icon shadow:"), side_shadow_row);
    form->setRowVisible(side_shadow_row,
        choices.themeTable(dock_table).value(QStringLiteral("side")).toMap().contains(QStringLiteral("icon_shadow")));
    return sheet_with(this, word("dock_position_options", "Position Options"), inside);
}

QDialog* DockPane::hidingSheet()
{
    const QVariantMap motion =
        choices.themeTable(QStringLiteral("animation")).value(QStringLiteral("dock_hide")).toMap();
    const QVariant chosen_wait = choices.value(dock_table, QStringLiteral("autohide_delay_ms"));
    auto* wait = stops_slider({0, 150, 300, 500, 800, 1200},
        (chosen_wait.isValid() ? chosen_wait : motion.value(QStringLiteral("show_delay_ms"), 150)).toDouble(),
        [this](double value) { choices.set(dock_table, QStringLiteral("autohide_delay_ms"), qRound(value)); });
    wait->setObjectName(QStringLiteral("autohide_delay_ms"));
    // how many times the theme's own length, none at all for the fastest
    const QVariant chosen_time = choices.value(dock_table, QStringLiteral("autohide_time"));
    auto* slide = stops_slider({3, 1.75, 1, 0.5, 0}, chosen_time.isValid() ? chosen_time.toDouble() : 1,
        [this](double value) { choices.set(dock_table, QStringLiteral("autohide_time"), value); });
    slide->setObjectName(QStringLiteral("autohide_time"));

    auto* inside = new QWidget;
    auto* form = new PaneForm(inside, sheet_axis_px);
    form->addRow(word("dock_hide_wait", "Wait before showing:"),
        with_end_words(wait, word("dock_hide_wait_none", "None"), word("dock_hide_wait_long", "Long")));
    form->addRow(word("dock_hide_slide", "Slide:"),
        with_end_words(slide, word("dock_hide_slide_slow", "Slow"), word("dock_hide_slide_fast", "Fast")));
    return sheet_with(this, word("dock_hiding_options", "Hiding Options"), inside);
}

void DockPane::showCurrent()
{
    // Shown without being written back.
    for (const Box& one : boxes)
    {
        const QSignalBlocker blocker(one.box);
        const QVariant now = choices.current(dock_table, one.key);
        one.box->setChecked(now.isValid() ? now.toBool() : one.at_first);
    }
    const QSignalBlocker size_blocker(size);
    const QSignalBlocker magnified_size_blocker(magnified_size);
    size->setValue(currentIconSize());
    const QVariant chosen_largest = choices.current(dock_table, QStringLiteral("largest_icon_size"));
    if (chosen_largest.isValid())
    {
        magnified_size->setValue(chosen_largest.toInt());
    }

    const auto tick = [this](const QList<QRadioButton*>& buttons, const QStringList& names, const char* key, int middle) {
        const int at = int(names.indexOf(choices.current(dock_table, QLatin1String(key)).toString()));
        buttons.value(at < 0 ? middle : at)->setChecked(true);
    };
    tick(position_buttons, side_names, "position", 1);
    tick(pinning_buttons, pin_names, "pinning", 1);
    side_outermost->setChecked(
        choices.current(dock_table, QStringLiteral("side_screen")).toString() == QStringLiteral("outermost"));

    const QVariant chosen_effect = choices.current(dock_table, QStringLiteral("minimize_effect"));
    const QVariantMap theme_effect =
        choices.themeTable(QStringLiteral("animation")).value(QStringLiteral("minimize")).toMap();
    minimize_effect->setCurrentIndex(minimize_effect->findData(
        chosen_effect.isValid() ? chosen_effect.toString() : theme_effect.value(QStringLiteral("kind")).toString()));
    showWhatCanBeChanged();
}

void DockPane::showWhatCanBeChanged()
{
    const bool on_a_side = !position_buttons[side_names.indexOf(QStringLiteral("bottom"))]->isChecked();
    const QString why = word("dock_locked", "Locked under Icons");
    size_row->setEnabled(!size_locked->isChecked());
    size_row->setToolTip(size_locked->isChecked() ? why : QString());
    for (QRadioButton* button : position_buttons + pinning_buttons)
    {
        button->setEnabled(!position_locked->isChecked());
        button->setToolTip(position_locked->isChecked() ? why : QString());
    }
    side_outermost->setEnabled(on_a_side && !position_locked->isChecked());
    side_shadow_row->setEnabled(on_a_side);
    magnified_size->setEnabled(magnification->isChecked());
    reflection_row->setEnabled(reflections->isChecked());
}

int DockPane::currentIconSize() const
{
    const QVariant chosen = choices.current(dock_table, QStringLiteral("icon_size"));
    if (chosen.isValid())
    {
        return chosen.toInt();
    }

    // The theme's size, or its smaller one on a low screen: the dock's own
    // rule (src/shell/DockLayout.js, iconSize).
    const QVariantMap looks = choices.themeTable(dock_table);
    const int screen_height = QGuiApplication::primaryScreen()->size().height();
    if (looks.contains(QStringLiteral("compact_icon_size")) &&
        screen_height <= looks.value(QStringLiteral("compact_up_to_height")).toInt())
    {
        return looks.value(QStringLiteral("compact_icon_size")).toInt();
    }

    return looks.value(QStringLiteral("icon_size")).toInt();
}
