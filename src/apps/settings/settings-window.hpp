// The settings window: an overview of the panes (overview.hpp) and one pane
// at a time, with back and forward and a search field, and the View and
// Window menus a Mac's System Preferences has. The config's [settings] panes
// and [settings.words] say which panes there are.

#pragma once

#include <QMainWindow>
#include <QMap>
#include <QPointer>
#include <QString>
#include <QStringList>
#include <QVariantMap>

#include "settings-index.hpp"

class Choices;
class Overview;
class SearchResults;
class QAction;
class QLineEdit;
class QPixmap;
class QVariantAnimation;
class QStackedWidget;
class BackForward;

class SettingsWindow : public QMainWindow
{
    Q_OBJECT

  public:
    explicit SettingsWindow(Choices& choices);

    // Does nothing for a name the window has no pane for.
    void showPane(const QString& name);
    // the pane with the row that reads so lit, in its tab or sheet
    void showSetting(const QString& pane, const QString& row);
    QStringList paneNames() const;
    // null before it is made
    QWidget* paneNamed(const QString& name) const;
    // the label, button or tab of a made pane that reads so, its lines as one, else null
    QWidget* rowOf(const QString& pane, const QString& row) const;
    // panes are made when first shown, the checks below look only at those made
    void makeEveryPane();
    // a line for each pane whose controls need more room than the fixed window gives
    // it shows every pane in turn to lay it out
    QStringList tooWide();
    // misaligned row labels or broken mnemonic/double-space text in any pane
    QStringList layoutIssues();
    void showOverview();
    int panesMade() const;
    // the shown pane's name, or "overview"
    QString shownPlace() const;

  protected:
    // A pane that grows or shrinks while shown (a row appearing later) refits the window.
    bool eventFilter(QObject* watched, QEvent* event) override;
    void showEvent(QShowEvent* event) override;

  private:
    // The window takes the shown page's height.
    void fitHeight();
    void keepOwnHeight();
    // With [animation.settings_page] "resize", a change of page grows or
    // shrinks the window to the new page, as a Mac's System Preferences
    // does, while the page left behind fades out over it.
    void changePage(const QPixmap& leftPage, int leftHeight);
    void endTransition();
    // Null for a name this program does not know.
    QWidget* makePane(const QString& name);
    // a pane is made only when first shown, so opening the window runs none of their reads
    void makePaneOnce(const QString& name);
    QWidget* makeKeyboardPane();
    void makeMenus(const QVariantMap& words);

    // Restore Defaults… on a pane, and Reset All Settings… under the
    // overview: each asks first (pane-resets.hpp lists what a pane takes
    // back), then makes the panes anew, so they show the desktop's values.
    void restoreDefaults(const QString& name);
    void resetAll();
    void searchFor(const QString& text);
    void remakePane(const QString& name);
    bool askFirst(const QString& question, const QString& note, const QString& button);
    QString word(const char* key, const char* fallback) const;

    Choices& choices;
    QString program_name;
    // [animation.settings_page]: { kind: "resize" | "none", duration_ms }.
    QVariantMap page_motion;
    QVariantAnimation* resizing = nullptr;
    // While pages change: pictures of both over the real pages.
    QPointer<QWidget> transition;
    QStackedWidget* pages = nullptr;
    QMap<QString, int> pane_pages;
    // as the config groups them
    QStringList pane_order;
    QMap<QString, QString> pane_titles;
    // panes made so far, each remade after a reset
    QMap<QString, QPointer<QWidget>> pane_widgets;
    // [settings.words].
    QVariantMap words;

    // "" is the overview.
    void visit(const QString& name);
    // Back (-1) or forward (1).
    void stepInHistory(int by);
    void showPlace();

    Overview* overview = nullptr;
    BackForward* back_forward = nullptr;
    QAction* back_action = nullptr;
    QAction* forward_action = nullptr;
    QLineEdit* search = nullptr;
    SearchResults* results = nullptr;
    // what is listed under the search field, a find without a row is a pane
    QList<FoundSetting> found;
    QStringList history;
    int history_place = -1;
};
