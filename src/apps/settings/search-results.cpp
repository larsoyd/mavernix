#include "search-results.hpp"

#include <QAbstractItemView>
#include <QLineEdit>
#include <QPainter>
#include <QScrollBar>
#include <QStandardItemModel>
#include <QStyledItemDelegate>

static const int pane_role = Qt::UserRole;
static const int row_role = Qt::UserRole + 1;
static const int where_role = Qt::UserRole + 2;
static const int list_width_px = 380;
static const int most_rows = 10;
static const int row_height_px = 20;
static const int row_inset_px = 8;
// between a setting and its pane's name
static const int least_gap_px = 16;

// the setting at the left, its pane at the right in the disabled text's colour
class ResultDelegate : public QStyledItemDelegate
{
  public:
    using QStyledItemDelegate::QStyledItemDelegate;

    QSize sizeHint(const QStyleOptionViewItem&, const QModelIndex&) const override
    {
        return {list_width_px / 2, row_height_px};
    }

    void paint(QPainter* painter, const QStyleOptionViewItem& option, const QModelIndex& index) const override
    {
        const bool chosen = option.state & QStyle::State_Selected;
        if (chosen)
        {
            painter->fillRect(option.rect, option.palette.highlight());
        }
        const QRect room = option.rect.adjusted(row_inset_px, 0, -row_inset_px, 0);
        const QString where = index.data(where_role).toString();
        const int where_width = where.isEmpty() ? 0 : option.fontMetrics.horizontalAdvance(where);
        painter->setFont(option.font);
        painter->setPen(option.palette.color(chosen ? QPalette::HighlightedText : QPalette::Text));
        const int title_width = room.width() - (where_width > 0 ? where_width + least_gap_px : 0);
        painter->drawText(QRect(room.topLeft(), QSize(title_width, room.height())), Qt::AlignVCenter,
            option.fontMetrics.elidedText(index.data().toString(), Qt::ElideRight, title_width));
        if (!chosen)
        {
            painter->setPen(option.palette.color(QPalette::Disabled, QPalette::Text));
        }
        painter->drawText(room, Qt::AlignVCenter | Qt::AlignRight, where);
    }
};

SearchResults::SearchResults(QLineEdit* field) : QCompleter(field), field(field), rows(new QStandardItemModel(this))
{
    setWidget(field);
    setModel(rows);
    setCompletionMode(QCompleter::UnfilteredPopupCompletion);
    setMaxVisibleItems(most_rows);
    popup()->setItemDelegate(new ResultDelegate(popup()));
    connect(this, qOverload<const QModelIndex&>(&QCompleter::activated), this, [this](const QModelIndex& index) {
        emit picked(index.data(pane_role).toString(), index.data(row_role).toString());
    });
}

bool SearchResults::hasPick() const
{
    return popup()->isVisible() && popup()->currentIndex().isValid();
}

void SearchResults::list(const QList<FoundSetting>& found, const QStringList& where)
{
    rows->clear();
    for (int at = 0; at < found.size(); at++)
    {
        auto* row = new QStandardItem(found[at].title);
        row->setData(found[at].pane, pane_role);
        row->setData(found[at].row, row_role);
        row->setData(where.value(at), where_role);
        rows->appendRow(row);
    }
    if (found.isEmpty())
    {
        popup()->hide();
        return;
    }
    // its right end under the field's
    complete(QRect(field->width() - list_width_px, 0, list_width_px, field->height()));
}
