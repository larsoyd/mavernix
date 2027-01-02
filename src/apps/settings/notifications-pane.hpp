// how long a notification's banner stays, and its item in the menu bar

#pragma once

#include <QWidget>

class Choices;

class NotificationsPane : public QWidget
{
    Q_OBJECT

  public:
    NotificationsPane(Choices& choices, QWidget* parent = nullptr);
};
