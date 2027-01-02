// the user's file changes while the window is open: the dock and the shell write it too

#pragma once

#include <functional>

class Choices;
class QObject;

// calls show now and after each change of the file, as long as owner lives
void follow_choices(const Choices& choices, QObject* owner, const std::function<void()>& show);
