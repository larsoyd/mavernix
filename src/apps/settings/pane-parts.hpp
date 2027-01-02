// Small parts that more than one pane is built from.

#pragma once

#include <QFont>
#include <QList>
#include <QFontMetrics>
#include <QGridLayout>
#include <QHash>
#include <QPair>
#include <QSize>
#include <QString>

#include <functional>

class QCheckBox;
class QDialog;
class QSlider;
class QWidget;

// labels ending where the controls begin, one axis for the whole pane
class PaneForm : public QGridLayout
{
  public:
    explicit PaneForm(QWidget* pane, int axis_px = 229);

    void addRow(const QString& label, QWidget* control);
    void addRow(QWidget* label, QWidget* control);
    void addCheck(QWidget* box);
    void addWide(QWidget* whole_row);
    void addDivider();
    void setRowVisible(QWidget* control, bool visible);
    const QList<QPair<QWidget*, QWidget*>>& labeledRows() const { return labeled_rows; }

  private:
    struct Row
    {
        QWidget* label;
        int gap_row;
        int gap_px;
    };

    void leaveRoom(int height_px);

    int axis;
    int next_row = 0;
    QHash<QWidget*, Row> rows;
    QList<QPair<QWidget*, QWidget*>> labeled_rows;
};

// kvantum asks 34 px for a tick box or radio button whose mark is 18
void keep_to_pitch(QWidget* box);

// A slider with a small word under each end ("Small" ... "Large").
// beside, when given, sits on the slider's line, its value for one
QWidget* with_end_words(QSlider* slider, const QString& low, const QString& high, QWidget* beside = nullptr);

// Calls `apply` with the slider's value as it moves, at most once every
// `every_ms` and always with where it stops: for a setting that is felt at
// once (volume, brightness), each step would be a command of its own.
void follow_slider(QSlider* slider, int every_ms, const std::function<void(int)>& apply);

// A slider over fixed `stops`, at the one nearest to `current`. It calls
// `write` with the stop it rests on: when let go, or a moment after a key
// moved it, so a setting the session must rewrite its files for is written
// once, not at every step.
QSlider* stops_slider(const QList<double>& stops, double current, const std::function<void(double)>& write);

// A checkbox with a line of smaller text under it that says what it means.
QWidget* with_note(QCheckBox* box, const QString& note);

// The same for any control, the note `indent_px` in from its left edge.
QWidget* with_note_under(QWidget* control, const QString& note, int indent_px);

// a sheet over the pane with a button that closes it, made once and opened again and again
QDialog* sheet_with(QWidget* pane, const QString& title, QWidget* inside);

// Broken at spaces into lines no wider than `widest`.
QString in_lines_of(const QString& text, const QFontMetrics& metrics, int widest);

QFont scaled_font(const QFont& font, double scale);

// A pane with a list and the chosen item's details beside it, inside the
// window's 20 px margin.
inline const QSize source_list_size(232, 361);
inline const QSize detail_box_size(391, 367);
inline constexpr int list_to_box_px = 5;
inline constexpr int box_margin_px = 18;
// A little narrower than the box: a line that fits to the pixel is cut off
// by the box's own frame.
inline constexpr int box_text_width_px = 391 - 2 * 18 - 12;
// The pane's text at the top is as wide as the pane (668 less the 20 px margins).
inline constexpr int intro_width_px = 628;
// Notes are 11 pt where the rest is 13 pt.
inline constexpr double small_words_scale = 11.0 / 13.0;
inline constexpr int pane_spacing_px = 14;
// labels stop 3 short of the controls and tick boxes stand 20 apart, as on OS X
inline constexpr int label_gap_px = 3;
inline constexpr int check_pitch_px = 20;
inline constexpr int row_gap_px = 8;
inline constexpr int divider_inset_px = 17;
inline constexpr int divider_room_px = 12;
