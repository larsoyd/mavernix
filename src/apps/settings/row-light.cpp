#include "row-light.hpp"

#include <QAbstractAnimation>
#include <QGridLayout>
#include <QPainter>
#include <QVariantAnimation>
#include <QWidget>

static const int light_ms = 2200;
static const double light_strength = 0.3;
static const int light_radius_px = 5;
// how far it reaches past the row, little up and down as boxes stand close
static const int light_beside_px = 5;
static const int light_above_px = 1;

// the theme's highlight behind what it lies on, as a marker's stroke
class RowLight : public QWidget
{
  public:
    RowLight(QWidget* over, const QRect& place) : QWidget(over)
    {
        setAttribute(Qt::WA_TransparentForMouseEvents);
        setGeometry(place);
        auto* glow = new QVariantAnimation(this);
        glow->setDuration(light_ms);
        glow->setStartValue(0.0);
        glow->setKeyValueAt(0.08, light_strength);
        glow->setKeyValueAt(0.65, light_strength);
        glow->setEndValue(0.0);
        QObject::connect(glow, &QVariantAnimation::valueChanged, this, [this](const QVariant& now) {
            strength = now.toDouble();
            update();
        });
        QObject::connect(glow, &QVariantAnimation::finished, this, &QWidget::deleteLater);
        glow->start(QAbstractAnimation::DeleteWhenStopped);
        show();
    }

  protected:
    void paintEvent(QPaintEvent*) override
    {
        QPainter painter(this);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.setOpacity(strength);
        painter.setPen(Qt::NoPen);
        painter.setBrush(palette().highlight());
        painter.drawRoundedRect(rect(), light_radius_px, light_radius_px);
    }

  private:
    double strength = 0.0;
};

// the widgets of its row in a grid, else itself
static QList<QWidget*> row_around(QWidget* found)
{
    auto* grid = found->parentWidget() != nullptr ? qobject_cast<QGridLayout*>(found->parentWidget()->layout()) : nullptr;
    const int index = grid != nullptr ? grid->indexOf(found) : -1;
    if (index < 0)
    {
        return {found};
    }
    int row = 0;
    int column = 0;
    int rows = 0;
    int columns = 0;
    grid->getItemPosition(index, &row, &column, &rows, &columns);
    QList<QWidget*> around;
    for (int at = 0; at < grid->columnCount(); at++)
    {
        QLayoutItem* item = grid->itemAtPosition(row, at);
        if (item != nullptr && item->widget() != nullptr && item->widget()->isVisible() && !around.contains(item->widget()))
        {
            around.append(item->widget());
        }
    }
    return around.isEmpty() ? QList<QWidget*>{found} : around;
}

static QWidget* control_in(const QList<QWidget*>& row)
{
    for (QWidget* part : row)
    {
        QList<QWidget*> inside = part->findChildren<QWidget*>();
        inside.prepend(part);
        for (QWidget* one : inside)
        {
            if ((one->focusPolicy() & Qt::TabFocus) && one->isEnabled() && one->isVisible())
            {
                return one;
            }
        }
    }
    return nullptr;
}

void light_row(QWidget* found)
{
    const QList<QWidget*> row = row_around(found);
    QRect place;
    for (const QWidget* part : row)
    {
        place |= part->geometry();
    }
    QWidget* over = found->parentWidget();
    const QRect lit = place.adjusted(-light_beside_px, -light_above_px, light_beside_px, light_above_px);
    new RowLight(over, lit & over->rect());
    if (QWidget* control = control_in(row))
    {
        control->setFocus(Qt::TabFocusReason);
    }
}
