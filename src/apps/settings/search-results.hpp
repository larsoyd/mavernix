// the list under the search field: panes and settings that hold what is typed

#pragma once

#include <QCompleter>
#include <QList>

#include "settings-index.hpp"

class QLineEdit;
class QStandardItemModel;

class SearchResults : public QCompleter
{
    Q_OBJECT

  public:
    explicit SearchResults(QLineEdit* field);

    // a find without a row is a pane. where names each find's pane, "" for none
    void list(const QList<FoundSetting>& found, const QStringList& where);
    // whether a row is picked with the keys or the pointer
    bool hasPick() const;

  signals:
    void picked(const QString& pane, const QString& row);

  private:
    QLineEdit* field;
    QStandardItemModel* rows;
};
