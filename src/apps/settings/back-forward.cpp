#include "back-forward.hpp"

#include <QEvent>
#include <QFile>
#include <QMouseEvent>
#include <QPainter>
#include <QPainterPath>
#include <qdrawutil.h>

#include "choices.hpp"

BackForward::BackForward(const Choices& choices, QWidget* parent)
    : QWidget(parent)
    , looks(choices.themeTable(QStringLiteral("app_store")))
    , theme_directory(choices.themeDirectory())
{
    const QVariantList size = looks.value(QStringLiteral("back_forward_size"), QVariantList{56, 24}).toList();
    setFixedSize(size.value(0).toInt(), size.value(1).toInt());
}

void BackForward::setUsable(bool back, bool forward)
{
    back_usable = back;
    forward_usable = forward;
    update();
}

QPixmap BackForward::picture(const QString& path) const
{
    if (path.isEmpty())
        return {};
    const QString file = theme_directory + QLatin1Char('/') + path;
    const QString sharp = QString(file).replace(QLatin1String(".png"), QLatin1String("@2x.png"));
    if (devicePixelRatioF() > 1 && QFile::exists(sharp))
    {
        QPixmap doubled(sharp);
        doubled.setDevicePixelRatio(2);
        return doubled;
    }
    return QPixmap(file);
}

BackForward::Fill BackForward::fill(const QString& key) const
{
    const QVariantMap table = looks.value(key).toMap();
    Fill result;
    result.picture = picture(table.value(QStringLiteral("image")).toString());
    const QVariantList slice = table.value(QStringLiteral("slice")).toList();
    if (slice.size() == 4)
        result.slice = QMargins(slice[3].toInt(), slice[0].toInt(), slice[1].toInt(), slice[2].toInt());
    result.color = QColor(table.value(QStringLiteral("color")).toString());
    result.radius = table.value(QStringLiteral("radius")).toDouble();
    const QVariantMap border = table.value(QStringLiteral("border")).toMap();
    result.border = QColor(border.value(QStringLiteral("color")).toString());
    result.border_width = border.value(QStringLiteral("width")).toInt();
    return result;
}

void BackForward::draw(QPainter& painter, const Fill& fill, const QRect& box) const
{
    if (!fill.picture.isNull())
    {
        qDrawBorderPixmap(&painter, box, fill.slice, fill.picture);
        return;
    }
    QPainterPath shape;
    shape.addRoundedRect(QRectF(box), fill.radius, fill.radius);
    if (fill.border.isValid() && fill.border_width > 0)
    {
        painter.fillPath(shape, fill.border);
        shape = QPainterPath();
        const qreal inset = fill.border_width;
        shape.addRoundedRect(QRectF(box).adjusted(inset, inset, -inset, -inset), qMax(0.0, fill.radius - inset),
            qMax(0.0, fill.radius - inset));
    }
    if (fill.color.isValid())
        painter.fillPath(shape, fill.color);
}

void BackForward::paintEvent(QPaintEvent*)
{
    QPainter painter(this);
    const bool active = isActiveWindow();
    const int back_width = width() / 2;
    const QRect halves[2] = {QRect(0, 0, back_width, height()), QRect(back_width, 0, width() - back_width, height())};
    const bool usable[2] = {back_usable, forward_usable};

    // each half cuts its part out of one capsule as wide as the pair, so the ends stay round
    const Fill resting = fill(active ? QStringLiteral("back_forward") : QStringLiteral("back_forward_inactive"));
    const Fill capsule = resting.picture.isNull() && !resting.color.isValid() ? fill(QStringLiteral("back_forward")) : resting;
    for (int half = 0; half < 2; ++half)
    {
        painter.save();
        painter.setClipRect(halves[half]);
        const Fill pressed = fill(QStringLiteral("back_forward_pressed"));
        const bool down = half == pressed_half && (!pressed.picture.isNull() || pressed.color.isValid());
        draw(painter, down ? pressed : capsule, rect());
        painter.restore();
    }

    // the line between the halves stays off the capsule's own border
    const QVariantList inset = looks.value(QStringLiteral("back_forward_separator_inset"), QVariantList{1, 1}).toList();
    const int line_width = looks.value(QStringLiteral("back_forward_separator_width"), 1).toInt();
    Fill line = fill(QStringLiteral("back_forward_separator_inactive"));
    if (active || (line.picture.isNull() && !line.color.isValid()))
        line = fill(QStringLiteral("back_forward_separator"));
    const QRect seam(back_width - line_width / 2, inset.value(0).toInt(), line_width,
        height() - inset.value(0).toInt() - inset.value(1).toInt());
    if (!line.picture.isNull())
        painter.drawPixmap(seam, line.picture);
    else
        painter.fillRect(seam, line.color);

    const QString glyphs[2] = {QStringLiteral("back_glyph"), QStringLiteral("forward_glyph")};
    for (int half = 0; half < 2; ++half)
    {
        const bool dimmed = !usable[half] || !active;
        QPixmap glyph = picture(looks.value(glyphs[half] + (dimmed ? QStringLiteral("_disabled") : QString())).toString());
        if (glyph.isNull())
            glyph = picture(looks.value(glyphs[half]).toString());
        if (!glyph.isNull())
        {
            const QSize size = glyph.deviceIndependentSize().toSize();
            const QPoint corner(halves[half].x() + (halves[half].width() - size.width()) / 2,
                (height() - size.height()) / 2);
            painter.drawPixmap(QRect(corner, size), glyph);
            continue;
        }
        drawTriangle(painter, halves[half], half == 0, dimmed);
    }
}

void BackForward::drawTriangle(QPainter& painter, const QRect& half, bool left, bool dimmed) const
{
    const QColor ink(looks.value(QStringLiteral("arrow_color"), QStringLiteral("#000000")).toString());
    const int across = 5;
    const QPointF middle = QRectF(half).center();
    const qreal tip = left ? middle.x() - across / 2.0 : middle.x() + across / 2.0;
    const qreal base = left ? tip + across : tip - across;
    QPainterPath shape;
    shape.moveTo(tip, middle.y());
    shape.lineTo(base, middle.y() - across);
    shape.lineTo(base, middle.y() + across);
    shape.closeSubpath();
    painter.save();
    painter.setRenderHint(QPainter::Antialiasing);
    painter.setOpacity(dimmed ? 0.35 : 1.0);
    painter.fillPath(shape, ink);
    painter.restore();
}

int BackForward::halfAt(const QPoint& point) const
{
    if (!rect().contains(point))
        return -1;
    return point.x() < width() / 2 ? 0 : 1;
}

void BackForward::mousePressEvent(QMouseEvent* event)
{
    const int half = halfAt(event->position().toPoint());
    const bool usable = half == 0 ? back_usable : half == 1 && forward_usable;
    if (event->button() != Qt::LeftButton || !usable)
        return;
    pressed_half = half;
    update();
}

void BackForward::mouseReleaseEvent(QMouseEvent* event)
{
    const int half = pressed_half;
    pressed_half = -1;
    update();
    if (event->button() != Qt::LeftButton || half < 0 || halfAt(event->position().toPoint()) != half)
        return;
    if (half == 0)
        emit backChosen();
    else
        emit forwardChosen();
}

void BackForward::changeEvent(QEvent* event)
{
    if (event->type() == QEvent::ActivationChange)
        update();
    QWidget::changeEvent(event);
}
