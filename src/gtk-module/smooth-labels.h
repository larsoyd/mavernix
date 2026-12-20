#pragma once

#include <gtk/gtk.h>

// draws the labels the theme marks with smoothed text, all others stay the toolkit's
void smooth_labels_init(GdkDisplay* display);
