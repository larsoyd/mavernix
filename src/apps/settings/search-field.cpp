#include "search-field.hpp"

#include <QApplication>
#include <QFile>
#include <QPainter>
#include <QPainterPath>
#include <qdrawutil.h>

#include "choices.hpp"

// 10.9.5's field in a tool bar, and room around it for the ring
static constexpr QSize FIELD_SIZE(165, 23);
static constexpr int RING_ROOM = 2;
// AppKit's focus colour, and how much of it covers each row from 2 outside the border to 2 inside
static const QColor RING_COLOUR(0x5b, 0x9c, 0xd9);
static constexpr qreal RING_COVER[] = {0.3, 0.55, 0.85, 0.6, 0.32};

static QPixmap themePicture(const QString& file, qreal ratio)
{
    const QString sharp = QString(file).replace(QLatin1String(".png"), QLatin1String("@2x.png"));
    if (ratio > 1 && QFile::exists(sharp))
    {
        QPixmap doubled(sharp);
        doubled.setDevicePixelRatio(2);
        return doubled;
    }
    return QPixmap(file);
}

// a plain magnifying glass when the theme has no picture of one
static QPixmap drawnGlass(const QColor& colour, qreal ratio)
{
    const int side = 16;
    QPixmap glass(QSize(side, side) * ratio);
    glass.setDevicePixelRatio(ratio);
    glass.fill(Qt::transparent);
    QPainter painter(&glass);
    painter.setRenderHint(QPainter::Antialiasing);
    painter.setPen(QPen(colour, 1.5, Qt::SolidLine, Qt::RoundCap));
    painter.drawEllipse(QRectF(3.5, 3.5, 7, 7));
    painter.drawLine(QPointF(9.5, 9.5), QPointF(12.5, 12.5));
    return glass;
}

SearchField::SearchField(const Choices& choices, QWidget* parent)
    : QLineEdit(parent)
{
    const QVariantMap looks = choices.themeTable(QStringLiteral("app_store"));
    const QVariantMap fill = looks.value(QStringLiteral("search_field")).toMap();
    const QString folder = choices.themeDirectory() + QLatin1Char('/');
    const QString field_file = fill.value(QStringLiteral("image")).toString();
    const QString glass_file = looks.value(QStringLiteral("search_icon")).toString();
    if (!field_file.isEmpty())
        field_path = folder + field_file;
    if (!glass_file.isEmpty())
        glass_path = folder + glass_file;
    const QSize glass_size = glass_path.isEmpty() ? QSize(16, 16) : QPixmap(glass_path).size();
    const QVariantList slice = fill.value(QStringLiteral("slice")).toList();
    if (slice.size() == 4)
        field_slice = QMargins(slice[3].toInt(), slice[0].toInt(), slice[1].toInt(), slice[2].toInt());

    setFixedSize(FIELD_SIZE + QSize(2 * RING_ROOM, 2 * RING_ROOM));
    setFrame(false);
    // despite its name this keeps the style's focus ring off everywhere, the field draws its own
    setAttribute(Qt::WA_MacShowFocusRect, false);
    setStyleSheet(QStringLiteral("QLineEdit { background: transparent; border: none; }"));
    // text from just past the magnifier to half the field's height before its right end
    const int end = FIELD_SIZE.height() / 2;
    const int start = glassLeft(glass_size) - RING_ROOM + glass_size.width() + 4;
    setTextMargins(RING_ROOM + start, RING_ROOM, RING_ROOM + end, RING_ROOM);
}

int SearchField::glassLeft(QSize glass_size)
{
    return RING_ROOM + (FIELD_SIZE.height() - glass_size.width()) / 2 + 2;
}

void SearchField::paintEvent(QPaintEvent* event)
{
    const QRect inner = rect().adjusted(RING_ROOM, RING_ROOM, -RING_ROOM, -RING_ROOM);
    {
        QPainter painter(this);
        const QPixmap field = field_path.isEmpty() ? QPixmap() : themePicture(field_path, devicePixelRatioF());
        const QPixmap glass = glass_path.isEmpty()
            ? drawnGlass(QApplication::palette(this).color(QPalette::PlaceholderText), devicePixelRatioF())
            : themePicture(glass_path, devicePixelRatioF());
        if (!field.isNull())
            qDrawBorderPixmap(&painter, inner, field_slice, field);
        else
        {
            QPainterPath shape;
            shape.addRoundedRect(QRectF(inner).adjusted(0.5, 0.5, -0.5, -0.5), inner.height() / 2.0, inner.height() / 2.0);
            painter.setRenderHint(QPainter::Antialiasing);
            // the style sheet clears the widget's own base, the program's palette keeps it
            const QPalette colours = QApplication::palette(this);
            painter.fillPath(shape, colours.base());
            painter.strokePath(shape, QPen(colours.mid(), 1));
        }
        const QSize size = glass.deviceIndependentSize().toSize();
        painter.drawPixmap(QRect(QPoint(glassLeft(size), inner.top() + (inner.height() - size.height()) / 2), size), glass);
    }
    QLineEdit::paintEvent(event);
    if (!hasFocus())
        return;
    QPainter painter(this);
    painter.setRenderHint(QPainter::Antialiasing);
    const QRectF border = QRectF(inner).adjusted(0.5, 0.5, -0.5, -0.5);
    for (int step = 0; step < 5; ++step)
    {
        const qreal out = RING_ROOM - step;
        QPainterPath line;
        const QRectF ring = border.adjusted(-out, -out, out, out);
        line.addRoundedRect(ring, ring.height() / 2, ring.height() / 2);
        QColor colour = RING_COLOUR;
        colour.setAlphaF(RING_COVER[step]);
        painter.strokePath(line, QPen(colour, 1));
    }
}
