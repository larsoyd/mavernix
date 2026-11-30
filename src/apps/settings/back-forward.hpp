#pragma once

#include <QColor>
#include <QPixmap>
#include <QWidget>

class Choices;

// back and forward as one capsule with a line between the halves
// drawn from the theme's app store pictures like the App Store does
class BackForward : public QWidget
{
    Q_OBJECT

  public:
    explicit BackForward(const Choices& choices, QWidget* parent = nullptr);

    void setUsable(bool back, bool forward);

  signals:
    void backChosen();
    void forwardChosen();

  protected:
    void paintEvent(QPaintEvent* event) override;
    void mousePressEvent(QMouseEvent* event) override;
    void mouseReleaseEvent(QMouseEvent* event) override;
    void changeEvent(QEvent* event) override;

  private:
    // a theme fill: a picture cut in nine, or a colour with a rounded border
    struct Fill
    {
        QPixmap picture;
        QMargins slice;
        QColor color;
        qreal radius = 0;
        QColor border;
        int border_width = 0;
    };

    Fill fill(const QString& key) const;
    QPixmap picture(const QString& path) const;
    void draw(QPainter& painter, const Fill& fill, const QRect& box) const;
    void drawTriangle(QPainter& painter, const QRect& half, bool left, bool dimmed) const;
    int halfAt(const QPoint& point) const;

    QVariantMap looks;
    QString theme_directory;
    bool back_usable = false;
    bool forward_usable = false;
    int pressed_half = -1;
};
