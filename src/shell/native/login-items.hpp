#pragma once

#include <QObject>

// whether a program opens at login, for the dock's menu, by its desktop entry's id
class LoginItems : public QObject
{
    Q_OBJECT

  public:
    using QObject::QObject;

    Q_INVOKABLE bool has(const QString& id) const;
    Q_INVOKABLE void set(const QString& id, bool on);
};
