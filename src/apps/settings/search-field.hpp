#pragma once

#include <QLineEdit>
#include <QMargins>

class Choices;

// a tool bar search field, the theme's round field and magnifier
// with the blue focus ring while it has the keyboard
class SearchField : public QLineEdit
{
    Q_OBJECT

  public:
    explicit SearchField(const Choices& choices, QWidget* parent = nullptr);

  protected:
    void paintEvent(QPaintEvent* event) override;

  private:
    static int glassLeft(QSize glass_size);

    QString field_path;
    QMargins field_slice;
    QString glass_path;
};
