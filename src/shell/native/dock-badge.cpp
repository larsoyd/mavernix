#include "dock-badge.hpp"

#include <QColor>
#include <QFont>
#include <QFontDatabase>
#include <QFontMetricsF>
#include <QJsonArray>
#include <QJsonDocument>
#include <QLinearGradient>
#include <QPainter>
#include <QPainterPath>
#include <QRadialGradient>
#include <QUrl>

#include <cmath>
#include <vector>

namespace
{
// all sizes are for an icon this wide
const double ICON_UNITS = 128.0;
// outlines are laid out this large and scaled down, so every size gets the same shapes
const double LAYOUT_SIZE = 1000.0;
const int LARGEST_SIDE = 2048;

const QJsonObject& usual_looks()
{
    static const QJsonObject looks = QJsonDocument::fromJson(R"({
        "height": 39, "min_width": 40, "padding": 10, "right": 6, "top": 2,
        "ring": { "color": "#ffffff", "width": 3 },
        "fill": { "gradient": ["#f01919", "#f01919", "#be0000"] },
        "outline": "#be000080",
        "shine": { "radius": 61.5, "from": 0.74, "gradient": ["#fad2d2a6", "#f05a5aa6"] },
        "shadows": [ { "color": "#0000004d", "blur": 1, "drop": 0 }, { "color": "#00000080", "blur": 3, "drop": 3 } ],
        "font": "Helvetica Neue", "font_size": 25, "text_widening": 0.6, "text_color": "#ffffff",
        "text_shadow": { "color": "#be000080", "blur": 1 }
    })")
                                         .object();
    return looks;
}

// a theme's "#rrggbb" or "#rrggbbaa"
QColor theme_colour(const QJsonValue& value)
{
    const QString text = value.toString();
    QColor colour(text.left(7));
    if (text.size() == 9)
    {
        colour.setAlpha(text.mid(7).toInt(nullptr, 16));
    }
    return colour.isValid() ? colour : QColor(Qt::transparent);
}

void set_stops(QGradient& gradient, const QJsonArray& colours, double from)
{
    if (from > 0)
    {
        gradient.setColorAt(0, theme_colour(colours.first()));
    }
    for (int i = 0; i < colours.size(); i++)
    {
        gradient.setColorAt(from + (1 - from) * i / qMax(1, int(colours.size()) - 1), theme_colour(colours[i]));
    }
}

QPainterPath pill_path(const QRectF& box)
{
    QPainterPath path;
    const double radius = qMin(box.width(), box.height()) / 2;
    path.addRoundedRect(box, radius, radius);
    return path;
}

// spreads a picture's cover as a Gaussian does, along one axis and then the other
void spread(std::vector<float>& cover, int side, double sigma)
{
    const int reach = int(std::ceil(sigma * 3));
    if (reach < 1)
    {
        return;
    }
    std::vector<float> kernel(size_t(2 * reach + 1));
    float total = 0;
    for (int i = -reach; i <= reach; i++)
    {
        kernel[size_t(i + reach)] = float(std::exp(-0.5 * i * i / (sigma * sigma)));
        total += kernel[size_t(i + reach)];
    }
    std::vector<float> across(cover.size());
    for (const int step : {1, side})
    {
        const int other = step == 1 ? side : 1;
        for (int line = 0; line < side; line++)
        {
            for (int at = 0; at < side; at++)
            {
                float sum = 0;
                for (int i = qMax(-reach, -at); i <= qMin(reach, side - 1 - at); i++)
                {
                    sum += kernel[size_t(i + reach)] * cover[size_t(line * other + (at + i) * step)];
                }
                across[size_t(line * other + at * step)] = sum / total;
            }
        }
        cover.swap(across);
    }
}

// a blur of b fades over about b to each side, a Gaussian of half that
void cast_shadow(QPainter& painter, const QPainterPath& shape, const QJsonObject& looks, int side, double unit)
{
    const QColor colour = theme_colour(looks["color"]);
    if (colour.alpha() == 0)
    {
        return;
    }
    QImage mask(side, side, QImage::Format_ARGB32_Premultiplied);
    mask.fill(Qt::transparent);
    QPainter drawer(&mask);
    drawer.setRenderHint(QPainter::Antialiasing);
    drawer.scale(unit, unit);
    drawer.translate(0, looks["drop"].toDouble());
    drawer.fillPath(shape, Qt::black);
    drawer.end();
    std::vector<float> cover(size_t(side) * size_t(side));
    for (int y = 0; y < side; y++)
    {
        const auto* row = reinterpret_cast<const QRgb*>(mask.constScanLine(y));
        for (int x = 0; x < side; x++)
        {
            cover[size_t(y * side + x)] = float(qAlpha(row[x]));
        }
    }
    spread(cover, side, looks["blur"].toDouble() / 2 * unit);
    for (int y = 0; y < side; y++)
    {
        auto* row = reinterpret_cast<QRgb*>(mask.scanLine(y));
        for (int x = 0; x < side; x++)
        {
            row[x] = qPremultiply(qRgba(colour.red(), colour.green(), colour.blue(),
                qRound(cover[size_t(y * side + x)] * float(colour.alphaF()))));
        }
    }
    painter.save();
    painter.resetTransform();
    painter.drawImage(0, 0, mask);
    painter.restore();
}

struct Words
{
    QPainterPath shapes;
    double width = 0;
    double height = 0;
};

Words words_for(const QString& label, const QJsonObject& looks, double most_width)
{
    const QString family = looks["font"].toString();
    QFont font(QFontDatabase::hasFamily(family) ? family : QStringLiteral("Helvetica"));
    font.setPixelSize(qRound(LAYOUT_SIZE));
    font.setHintingPreference(QFont::PreferNoHinting);
    font.setBold(looks["bold"].toBool());
    const double scale = looks["font_size"].toDouble() / LAYOUT_SIZE;
    const QFontMetricsF metrics(font);
    const QString shown = metrics.elidedText(label, Qt::ElideMiddle, most_width / scale);
    QPainterPath shapes;
    shapes.addText(0, 0, font, shown);
    Words words;
    words.shapes = QTransform::fromScale(scale, scale).map(shapes).simplified();
    const double widening = looks["text_widening"].toDouble();
    if (widening > 0)
    {
        // light letters on a dark ground look thinner than they are
        QPainterPathStroker stroker(QPen(Qt::black, widening));
        words.shapes = words.shapes.united(stroker.createStroke(words.shapes));
    }
    words.width = metrics.horizontalAdvance(shown) * scale;
    // figures stand on the line and reach as high as capitals
    words.height = metrics.capHeight() * scale;
    return words;
}
} // namespace

QImage draw_dock_badge(const QString& label, const QJsonObject& given, int side)
{
    if (label.isEmpty() || side < 1 || side > LARGEST_SIDE)
    {
        return {};
    }
    QJsonObject looks = usual_looks();
    for (auto it = given.begin(); it != given.end(); ++it)
    {
        looks[it.key()] = it.value();
    }
    const double unit = side / ICON_UNITS;
    const double height = looks["height"].toDouble(), padding = looks["padding"].toDouble();
    const double right = ICON_UNITS - looks["right"].toDouble();
    const Words words = words_for(label, looks, right - 2 * padding);
    const double width = qMax(looks["min_width"].toDouble(), std::floor(words.width + 0.5) + 2 * padding);
    const QRectF box(right - width, looks["top"].toDouble(), width, height);
    const QPainterPath whole = pill_path(box);

    QImage picture(side, side, QImage::Format_ARGB32_Premultiplied);
    picture.fill(Qt::transparent);
    QPainter painter(&picture);
    painter.setRenderHint(QPainter::Antialiasing);
    painter.scale(unit, unit);
    for (const QJsonValue& shadow : looks["shadows"].toArray())
    {
        cast_shadow(painter, whole, shadow.toObject(), side, unit);
    }
    const QJsonObject ring = looks["ring"].toObject();
    painter.fillPath(whole, theme_colour(ring["color"]));

    const double inset = ring["width"].toDouble();
    const QPainterPath inner = pill_path(box.adjusted(inset, inset, -inset, -inset));
    const QJsonObject fill = looks["fill"].toObject();
    if (fill.contains("gradient"))
    {
        QLinearGradient reds(box.topLeft(), box.bottomLeft());
        set_stops(reds, fill["gradient"].toArray(), 0);
        painter.fillPath(inner, reds);
    }
    else
    {
        painter.fillPath(inner, theme_colour(fill["color"]));
    }
    const QJsonObject shine = looks["shine"].toObject();
    const double radius = shine["radius"].toDouble();
    if (radius > 1)
    {
        const QPointF middle(box.center().x(), box.center().y() - radius);
        QRadialGradient glow(middle, radius);
        set_stops(glow, shine["gradient"].toArray(), shine["from"].toDouble());
        // cut a unit inside its rim
        QPainterPath round;
        round.addEllipse(middle, radius - 1, radius - 1);
        painter.fillPath(inner.intersected(round), glow);
    }
    painter.strokePath(inner, QPen(theme_colour(looks["outline"]), 1));

    const QPainterPath letters = words.shapes.translated(
        box.left() + std::floor((width - words.width) / 2), box.top() + std::floor((height + words.height) / 2));
    cast_shadow(painter, letters, looks["text_shadow"].toObject(), side, unit);
    painter.fillPath(letters, theme_colour(looks["text_color"]));
    return picture;
}

DockBadgeProvider::DockBadgeProvider() : QQuickImageProvider(QQuickImageProvider::Image) {}

QImage DockBadgeProvider::requestImage(const QString& address, QSize* size, const QSize& requested_size)
{
    const QJsonObject asked = QJsonDocument::fromJson(QUrl::fromPercentEncoding(address.toUtf8()).toUtf8()).object();
    const int side = qMax(requested_size.width(), requested_size.height());
    const QImage picture =
        draw_dock_badge(asked["label"].toString(), asked["looks"].toObject(), side > 0 ? side : int(ICON_UNITS));
    if (size != nullptr)
    {
        *size = picture.size();
    }
    return picture;
}
