#include "smooth-labels.h"

#include <math.h>

#include <gdk/gdkwayland.h>

#include "fractional-scale-v1-client-protocol.h"
#include "label-screen.h"

#define KEPT_LINE "mavernix-smooth-line"
#define SCREEN_SCALE "mavernix-screen-scale"

static gboolean (*stock_draw)(GtkWidget*, cairo_t*);
static struct wp_fractional_scale_manager_v1* scales;

// the scale the compositor shows a window at in 120ths, 0 until it has said
typedef struct
{
    struct wp_fractional_scale_v1* asked;
    guint32 shown;
    GtkWidget* window;
} screen_scale_t;

static void on_preferred_scale(void* data, struct wp_fractional_scale_v1* asked, uint32_t scale)
{
    (void)asked;
    screen_scale_t* screen = data;
    if (screen->shown == scale)
        return;
    screen->shown = scale;
    gtk_widget_queue_draw(screen->window);
}

static const struct wp_fractional_scale_v1_listener scale_listener = {on_preferred_scale};

static void free_screen_scale(gpointer data)
{
    screen_scale_t* screen = data;
    wp_fractional_scale_v1_destroy(screen->asked);
    g_free(screen);
}

// gtk makes a new surface each time the window is shown, so the question goes with the old one
static gboolean on_unmap(GSignalInvocationHint* hint, guint count, const GValue* values, gpointer data)
{
    (void)hint;
    (void)count;
    (void)data;
    GtkWidget* widget = g_value_get_object(&values[0]);
    if (GTK_IS_WINDOW(widget))
        g_object_set_data(G_OBJECT(widget), SCREEN_SCALE, NULL);
    return TRUE;
}

// a picture the compositor shrinks or stretches would smear coloured fringes
static gboolean resampled(GtkWidget* widget, double scale)
{
    GtkWidget* window = gtk_widget_get_toplevel(widget);
    if (!scales || !GTK_IS_WINDOW(window) || !gtk_widget_get_mapped(window))
        return FALSE;
    screen_scale_t* screen = g_object_get_data(G_OBJECT(window), SCREEN_SCALE);
    if (!screen)
    {
        // a window kept off screen has no surface to ask about
        GdkWindow* shown = gtk_widget_get_window(window);
        struct wl_surface* surface =
            gdk_window_get_window_type(shown) == GDK_WINDOW_OFFSCREEN ? NULL : gdk_wayland_window_get_wl_surface(shown);
        if (!surface)
            return FALSE;
        screen = g_new0(screen_scale_t, 1);
        screen->window = window;
        screen->asked = wp_fractional_scale_manager_v1_get_fractional_scale(scales, surface);
        wp_fractional_scale_v1_add_listener(screen->asked, &scale_listener, screen);
        g_object_set_data_full(G_OBJECT(window), SCREEN_SCALE, screen, free_screen_scale);
    }
    return screen->shown && screen->shown != lround(scale * 120);
}

// a label's line as last drawn, good while its layout, scale and screen stay as they were
typedef struct
{
    smooth_label_line_t* line;
    PangoLayout* layout;
    guint serial;
    double scale;
    int subpixels, grown;
} kept_line_t;

static void free_kept_line(gpointer data)
{
    kept_line_t* kept = data;
    g_clear_pointer(&kept->line, smooth_label_line_free);
    g_clear_object(&kept->layout);
    g_free(kept);
}

static const smooth_label_line_t* line_of(GtkLabel* label, PangoLayout* layout, double scale, int subpixels,
                                          gboolean grown)
{
    kept_line_t* kept = g_object_get_data(G_OBJECT(label), KEPT_LINE);
    if (!kept)
    {
        kept = g_new0(kept_line_t, 1);
        g_object_set_data_full(G_OBJECT(label), KEPT_LINE, kept, free_kept_line);
    }
    // holding the layout keeps a new one from taking its address with the same serial
    if (kept->layout != layout || kept->serial != pango_layout_get_serial(layout) || kept->scale != scale ||
        kept->subpixels != subpixels || kept->grown != grown)
    {
        g_clear_pointer(&kept->line, smooth_label_line_free);
        g_set_object(&kept->layout, layout);
        kept->serial = pango_layout_get_serial(layout);
        kept->scale = scale;
        kept->subpixels = subpixels;
        kept->grown = grown;
        kept->line = smooth_label_line_new(layout, scale, subpixels, grown);
    }
    return kept->line;
}

static int screen_subpixels(GtkWidget* widget, double scale)
{
    if (resampled(widget, scale))
        return SMOOTH_LABEL_GREY;
    GdkWindow* window = gtk_widget_get_window(widget);
    GdkMonitor* monitor = window ? gdk_display_get_monitor_at_window(gtk_widget_get_display(widget), window) : NULL;
    return label_subpixels(monitor ? gdk_monitor_get_subpixel_layout(monitor) : GDK_SUBPIXEL_LAYOUT_UNKNOWN);
}

static smooth_label_color_t taken_color(GtkStyleContext* context, const char* property)
{
    GdkRGBA* color = NULL;
    gtk_style_context_get(context, gtk_style_context_get_state(context), property, &color, NULL);
    smooth_label_color_t taken = {color->red, color->green, color->blue, color->alpha};
    gdk_rgba_free(color);
    return taken;
}

// the theme gives the letters' top, bottom and shadow colours in properties a label never draws
static smooth_label_look_t look_of(GtkStyleContext* context, double scale)
{
    smooth_label_look_t look = {taken_color(context, "border-top-color"), taken_color(context, "border-bottom-color"),
                                taken_color(context, "outline-color"), (int)lround(scale)};
    return look;
}

static gboolean draw_smooth(GtkLabel* label, cairo_t* cr)
{
    GtkWidget* widget = GTK_WIDGET(label);
    int kind = 0;
    gtk_widget_style_get(widget, "mavernix-smooth", &kind, NULL);
    if (kind == 0 || GTK_IS_ACCEL_LABEL(label) || gtk_label_get_selectable(label) || gtk_label_get_angle(label) != 0)
        return FALSE;

    // mixed in place, so the pixels behind must be readable and one to one
    cairo_surface_t* target = cairo_get_target(cr);
    cairo_matrix_t matrix;
    cairo_get_matrix(cr, &matrix);
    if (cairo_get_group_target(cr) != target || cairo_surface_get_type(target) != CAIRO_SURFACE_TYPE_IMAGE ||
        matrix.xx != 1 || matrix.yy != 1 || matrix.xy != 0 || matrix.yx != 0)
        return FALSE;
    cairo_rectangle_list_t* clip = cairo_copy_clip_rectangle_list(cr);
    double scale, offset_x, offset_y;
    cairo_surface_get_device_scale(target, &scale, NULL);
    cairo_surface_get_device_offset(target, &offset_x, &offset_y);
    PangoLayout* layout = gtk_label_get_layout(label);
    const smooth_label_line_t* line = line_of(label, layout, scale, screen_subpixels(widget, scale), kind == 1);
    if (clip->status != CAIRO_STATUS_SUCCESS || !line)
    {
        cairo_rectangle_list_destroy(clip);
        return FALSE;
    }

    GtkStyleContext* context = gtk_widget_get_style_context(widget);
    GtkBorder margin;
    gtk_style_context_get_margin(context, gtk_style_context_get_state(context), &margin);
    GtkAllocation place;
    gtk_widget_get_allocation(widget, &place);
    int width = place.width - margin.left - margin.right, height = place.height - margin.top - margin.bottom;
    // no border is drawn, as the border's colours hold the letters'
    gtk_render_background(context, cr, margin.left, margin.top, width, height);

    int x, y;
    gtk_label_get_layout_offsets(label, &x, &y);
    PangoRectangle text;
    pango_layout_get_extents(layout, NULL, &text);
    double left = matrix.x0 + x - place.x + (double)text.x / PANGO_SCALE;
    double baseline = matrix.y0 + y - place.y + (double)pango_layout_get_baseline(layout) / PANGO_SCALE;
    smooth_label_look_t look = look_of(context, scale);
    for (int i = 0; i < clip->num_rectangles; i++)
    {
        const cairo_rectangle_t* part = &clip->rectangles[i];
        int x0 = lround((matrix.x0 + part->x) * scale + offset_x), y0 = lround((matrix.y0 + part->y) * scale + offset_y);
        cairo_rectangle_int_t box = {x0, y0, lround((matrix.x0 + part->x + part->width) * scale + offset_x) - x0,
                                     lround((matrix.y0 + part->y + part->height) * scale + offset_y) - y0};
        smooth_label_line_paint(line, target, lround(left * scale + offset_x), lround(baseline * scale + offset_y), &box,
                                &look);
    }
    cairo_rectangle_list_destroy(clip);
    return TRUE;
}

static gboolean draw_label(GtkWidget* widget, cairo_t* cr)
{
    return draw_smooth(GTK_LABEL(widget), cr) ? FALSE : stock_draw(widget, cr);
}

static void on_global(void* data, struct wl_registry* registry, uint32_t name, const char* interface, uint32_t version)
{
    (void)data;
    (void)version;
    if (!scales && g_strcmp0(interface, wp_fractional_scale_manager_v1_interface.name) == 0)
        scales = wl_registry_bind(registry, name, &wp_fractional_scale_manager_v1_interface, 1);
}

static void on_global_remove(void* data, struct wl_registry* registry, uint32_t name)
{
    (void)data;
    (void)registry;
    (void)name;
}

static const struct wl_registry_listener registry_listener = {on_global, on_global_remove};

void smooth_labels_init(GdkDisplay* display)
{
    if (g_strcmp0(g_getenv("MAVERNIX_SMOOTH_LABELS"), "0") == 0)
        return;
    if (GDK_IS_WAYLAND_DISPLAY(display))
    {
        struct wl_display* wayland = gdk_wayland_display_get_wl_display(display);
        struct wl_registry* registry = wl_display_get_registry(wayland);
        wl_registry_add_listener(registry, &registry_listener, NULL);
        wl_display_roundtrip(wayland);
        wl_registry_destroy(registry);
        g_signal_add_emission_hook(g_signal_lookup("unmap", GTK_TYPE_WIDGET), 0, on_unmap, NULL, NULL);
    }
    GtkWidgetClass* label_class = g_type_class_ref(GTK_TYPE_LABEL);
    gtk_widget_class_install_style_property(
        label_class, g_param_spec_int("mavernix-smooth", "Smooth text",
                                      "1 draws the label with smoothed text and widened stems, 2 without widening", 0,
                                      2, 0, G_PARAM_READABLE));
    stock_draw = label_class->draw;
    label_class->draw = draw_label;
}
