#pragma once

#include <gtk/gtk.h>

// gives windows whose title bar is a GtkHeaderBar the desktop's frame, the bar stays below it
void server_frames_init(GdkDisplay* display);
