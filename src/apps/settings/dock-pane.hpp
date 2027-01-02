// the dock's settings: a tab as short as the original's Dock pane, one for the
// icons and one for its looks, and two sheets for what is seldom changed

#pragma once

#include <QList>
#include <QVariantMap>
#include <QWidget>

class Choices;
class PaneForm;
class QCheckBox;
class QComboBox;
class QDialog;
class QRadioButton;
class QSlider;

class DockPane : public QWidget
{
    Q_OBJECT

  public:
    DockPane(Choices& choices, QWidget* parent = nullptr);

  private:
    QString word(const char* key, const char* fallback) const;
    // a box for a [dock] switch, which stands at at_first until the user picks
    QCheckBox* box(const QString& words, const char* key, bool at_first = false);
    // side by side, each writing its name as a [dock] key
    QList<QRadioButton*> buttons(const char* key, const QStringList& names, const QStringList& words);
    QWidget* dockTab();
    QWidget* iconsTab();
    QWidget* stacksTab();
    QWidget* lookTab();
    QDialog* positionSheet();
    QDialog* hidingSheet();
    // The user's or the config's, else the theme's for this screen.
    int currentIconSize() const;
    // The dock's settings as the user's file holds them now: the dock's own
    // menu and divider change them too, while this window is open.
    void showCurrent();
    // what stands under another choice, or is locked
    void showWhatCanBeChanged();

    Choices& choices;
    QVariantMap words;
    struct Box
    {
        QCheckBox* box;
        QString key;
        bool at_first;
    };
    QList<Box> boxes;
    QSlider* size = nullptr;
    QWidget* size_row = nullptr;
    QCheckBox* magnification = nullptr;
    QSlider* magnified_size = nullptr;
    QComboBox* minimize_effect = nullptr;
    // left, bottom and right
    QList<QRadioButton*> position_buttons;
    // start, middle and end
    QList<QRadioButton*> pinning_buttons;
    QCheckBox* side_outermost = nullptr;
    QWidget* side_shadow_row = nullptr;
    QCheckBox* reflections = nullptr;
    QWidget* reflection_row = nullptr;
    QCheckBox* size_locked = nullptr;
    QCheckBox* position_locked = nullptr;
};
