#pragma once

#include <QString>

// whose name it is, as units, tray items and desktop entries each write it their way
namespace program_names
{
bool is_program(const QString& name, const QString& entry_id, const QString& window_class);

// the process in front of a scope's suffix, "app-discord-1080033.scope", 0 for none
int first_process(const QString& scope);
} // namespace program_names
