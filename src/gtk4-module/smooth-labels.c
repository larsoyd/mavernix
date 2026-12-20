// draws the labels a theme marks with smoothed text, all others stay the toolkit's
// a mark is two text shadows under the letters, too faint to see, holding the top and bottom colours

// the backgrounds behind a label can only be drawn through calls gtk 4 has deprecated
#define GDK_DISABLE_DEPRECATION_WARNINGS
#include <gtk/gtk.h>

#include <math.h>

#include "label-screen.h"

#define KEPT_LINE "mavernix-smooth-line"
#define SETTLING "mavernix-smooth-settling"
#define WATCHED "mavernix-smooth-watched"
#define FAINT .01
#define SETTLE_FRAMES 3
#define SETTLE_LIMIT (G_USEC_PER_SEC)

static void (*stock_snapshot)(GtkWidget*, GtkSnapshot*);
static GPtrArray* smooth_labels;

// a label's line as last drawn, good while its layout, scale and screen stay as they were
typedef struct
{
    smooth_label_line_t* line;
    PangoLayout* layout;
    guint serial;
    double scale;
    int subpixels;
} kept_line_t;

static void free_kept_line(gpointer data)
{
    kept_line_t* kept = data;
    g_clear_pointer(&kept->line, smooth_label_line_free);
    g_clear_object(&kept->layout);
    g_free(kept);
}

static const smooth_label_line_t* line_of(GtkLabel* label, double scale, int subpixels)
{
    PangoLayout* layout = gtk_label_get_layout(label);
    kept_line_t* kept = g_object_get_data(G_OBJECT(label), KEPT_LINE);
    if (!kept)
    {
        kept = g_new0(kept_line_t, 1);
        g_object_set_data_full(G_OBJECT(label), KEPT_LINE, kept, free_kept_line);
    }
    // holding the layout keeps a new one from taking its address with the same serial
    if (kept->layout != layout || kept->serial != pango_layout_get_serial(layout) || kept->scale != scale ||
        kept->subpixels != subpixels)
    {
        g_clear_pointer(&kept->line, smooth_label_line_free);
        g_set_object(&kept->layout, layout);
        kept->serial = pango_layout_get_serial(layout);
        kept->scale = scale;
        kept->subpixels = subpixels;
        kept->line = smooth_label_line_new(layout, scale, subpixels, TRUE);
    }
    return kept->line;
}

// the ground behind a label can change with no word to the label, as when a button's fades,
// so a label is drawn again each frame until that ground has stayed the same for a few
typedef struct
{
    guint tick;
    gint64 until;
    int steady;
    GBytes* ground;
} settling_t;

static void free_settling(gpointer data)
{
    settling_t* settling = data;
    g_clear_pointer(&settling->ground, g_bytes_unref);
    g_free(settling);
}

static gboolean on_settle_tick(GtkWidget* label, GdkFrameClock* clock, gpointer data)
{
    settling_t* settling = data;
    if (settling->steady < SETTLE_FRAMES && gdk_frame_clock_get_frame_time(clock) < settling->until)
    {
        gtk_widget_queue_draw(label);
        return G_SOURCE_CONTINUE;
    }
    settling->tick = 0;
    return G_SOURCE_REMOVE;
}

static void settle(GtkWidget* label)
{
    settling_t* settling = g_object_get_data(G_OBJECT(label), SETTLING);
    GdkFrameClock* clock = gtk_widget_get_frame_clock(label);
    if (!settling || !clock)
        return;
    settling->steady = 0;
    settling->until = gdk_frame_clock_get_frame_time(clock) + SETTLE_LIMIT;
    if (!settling->tick)
        settling->tick = gtk_widget_add_tick_callback(label, on_settle_tick, settling, NULL);
    gtk_widget_queue_draw(label);
}

static void forget_label(gpointer labels, GObject* label)
{
    g_ptr_array_remove_fast(labels, label);
}

static void note_ground(GtkWidget* label, GBytes* ground)
{
    settling_t* settling = g_object_get_data(G_OBJECT(label), SETTLING);
    if (!settling)
    {
        settling = g_new0(settling_t, 1);
        g_object_set_data_full(G_OBJECT(label), SETTLING, settling, free_settling);
        g_ptr_array_add(smooth_labels, label);
        g_object_weak_ref(G_OBJECT(label), forget_label, smooth_labels);
    }
    settling->steady = settling->ground && g_bytes_equal(settling->ground, ground) ? settling->steady + 1 : 0;
    g_clear_pointer(&settling->ground, g_bytes_unref);
    settling->ground = g_bytes_ref(ground);
}

static gboolean on_state_changed(GSignalInvocationHint* hint, guint count, const GValue* values, gpointer data)
{
    (void)hint;
    (void)count;
    (void)data;
    GtkWidget* changed = g_value_get_object(&values[0]);
    for (guint i = 0; i < smooth_labels->len; i++)
    {
        GtkWidget* label = smooth_labels->pdata[i];
        if (label == changed || gtk_widget_is_ancestor(label, changed))
            settle(label);
    }
    return TRUE;
}

static void on_screen_changed(GdkSurface* surface)
{
    for (guint i = 0; i < smooth_labels->len; i++)
    {
        GtkNative* native = gtk_widget_get_native(smooth_labels->pdata[i]);
        if (native && gtk_native_get_surface(native) == surface)
            gtk_widget_queue_draw(smooth_labels->pdata[i]);
    }
}

static void watch_screen(GdkSurface* surface)
{
    if (g_object_get_data(G_OBJECT(surface), WATCHED))
        return;
    g_object_set_data(G_OBJECT(surface), WATCHED, surface);
    g_signal_connect(surface, "notify::scale", G_CALLBACK(on_screen_changed), NULL);
}

// coloured edges smear unless the window's pixels are shown one to one
static int screen_subpixels(GdkSurface* surface, double scale)
{
    if (scale != floor(scale))
        return SMOOTH_LABEL_GREY;
    GdkMonitor* monitor = gdk_display_get_monitor_at_surface(gdk_surface_get_display(surface), surface);
    return label_subpixels(gdk_monitor_get_subpixel_layout(monitor));
}

typedef struct
{
    GdkRGBA color;
    float x, y;
} run_t;

// the text runs a node draws, in order, FALSE when it draws anything else
static gboolean text_runs(GskRenderNode* node, float x, float y, GArray* runs)
{
    switch (gsk_render_node_get_node_type(node))
    {
    case GSK_DEBUG_NODE:
        return text_runs(gsk_debug_node_get_child(node), x, y, runs);
    case GSK_CONTAINER_NODE:
        for (guint i = 0; i < gsk_container_node_get_n_children(node); i++)
            if (!text_runs(gsk_container_node_get_child(node, i), x, y, runs))
                return FALSE;
        return TRUE;
    case GSK_TRANSFORM_NODE:
    {
        GskTransform* moved = gsk_transform_node_get_transform(node);
        float dx, dy;
        if (gsk_transform_get_category(moved) < GSK_TRANSFORM_CATEGORY_2D_TRANSLATE)
            return FALSE;
        gsk_transform_to_translate(moved, &dx, &dy);
        return text_runs(gsk_transform_node_get_child(node), x + dx, y + dy, runs);
    }
    case GSK_TEXT_NODE:
    {
        const graphene_point_t* start = gsk_text_node_get_offset(node);
        run_t run = {*gsk_text_node_get_color(node), x + start->x, y + start->y};
        g_array_append_val(runs, run);
        return TRUE;
    }
    default:
        return FALSE;
    }
}

static gboolean is_mark(const run_t* run, const run_t* letters)
{
    return run->color.alpha > 0 && run->color.alpha < FAINT && run->x == letters->x && run->y == letters->y;
}

static smooth_label_color_t taken_color(const GdkRGBA* color, double alpha)
{
    smooth_label_color_t taken = {color->red, color->green, color->blue, alpha};
    return taken;
}

// the toolkit draws a light line if any, then the two marks, then the letters
static gboolean marked_look(GskRenderNode* stock, double scale, run_t* letters, smooth_label_look_t* look)
{
    g_autoptr(GArray) runs = g_array_new(FALSE, FALSE, sizeof(run_t));
    if (!text_runs(stock, 0, 0, runs) || runs->len < 3 || runs->len > 4)
        return FALSE;
    const run_t* found = &g_array_index(runs, run_t, 0);
    const run_t* last = &found[runs->len - 1];
    if (!is_mark(&found[runs->len - 3], last) || !is_mark(&found[runs->len - 2], last) ||
        (runs->len == 4 && found[0].x != last->x))
        return FALSE;
    *letters = *last;
    look->top = taken_color(&found[runs->len - 3].color, last->color.alpha);
    look->bottom = taken_color(&found[runs->len - 2].color, last->color.alpha);
    look->shadow = runs->len == 4 ? taken_color(&found[0].color, found[0].color.alpha) : (smooth_label_color_t){0};
    look->drop = runs->len == 4 ? (int)lround((found[0].y - last->y) * scale) : 0;
    return TRUE;
}

static gboolean moved_only(GtkWidget* widget, GtkWidget* native, double* x, double* y)
{
    graphene_matrix_t place;
    double xx, yx, xy, yy;
    return gtk_widget_get_opacity(widget) == 1 && gtk_widget_compute_transform(widget, native, &place) &&
           graphene_matrix_to_2d(&place, &xx, &yx, &xy, &yy, x, y) && xx == 1 && yy == 1 && xy == 0 && yx == 0;
}

// backgrounds from the window down to the label, FALSE if one is turned or faded
static gboolean append_ground(GtkWidget* widget, GtkWidget* native, GtkSnapshot* ground)
{
    double x, y;
    GtkWidget* parent = gtk_widget_get_parent(widget);
    if (!moved_only(widget, native, &x, &y) || (widget != native && (!parent || !append_ground(parent, native, ground))))
        return FALSE;
    GtkStyleContext* context = gtk_widget_get_style_context(widget);
    GtkBorder padding, border;
    gtk_style_context_get_padding(context, &padding);
    gtk_style_context_get_border(context, &border);
    double left = x - padding.left - border.left, top = y - padding.top - border.top;
    double width = gtk_widget_get_width(widget) + padding.left + border.left + padding.right + border.right;
    double height = gtk_widget_get_height(widget) + padding.top + border.top + padding.bottom + border.bottom;
    gtk_snapshot_render_background(ground, context, left, top, width, height);
    return TRUE;
}

// the letters over their ground as a picture, NULL to leave them to the toolkit
static GskRenderNode* smooth_node(GtkLabel* label, GskRenderNode* stock)
{
    GtkWidget* widget = GTK_WIDGET(label);
    GtkNative* native = gtk_widget_get_native(widget);
    GskRenderer* renderer = native ? gtk_native_get_renderer(native) : NULL;
    GdkSurface* surface = native ? gtk_native_get_surface(native) : NULL;
    if (!renderer || !surface || gtk_label_get_selectable(label))
        return NULL;
    double scale = gdk_surface_get_scale(surface);
    run_t letters;
    smooth_label_look_t look;
    const smooth_label_line_t* line = NULL;
    if (marked_look(stock, scale, &letters, &look))
        line = line_of(label, scale, screen_subpixels(surface, scale));
    if (!line)
        return NULL;

    // the window's own corner in its surface, then the label's in whole pixels of that surface
    double x, y, edge_x, edge_y;
    gtk_native_get_surface_transform(native, &edge_x, &edge_y);
    g_autoptr(GtkSnapshot) ground = gtk_snapshot_new();
    gtk_snapshot_scale(ground, scale, scale);
    if (!moved_only(widget, GTK_WIDGET(native), &x, &y))
        return NULL;
    int left = floor((x + edge_x) * scale), top = floor((y + edge_y) * scale);
    int width = ceil((x + edge_x + gtk_widget_get_width(widget)) * scale) - left;
    int height = ceil((y + edge_y + gtk_widget_get_height(widget)) * scale) - top + MAX(look.drop, 0);
    gtk_snapshot_translate(ground, &GRAPHENE_POINT_INIT(edge_x - left / scale, edge_y - top / scale));
    if (!append_ground(widget, GTK_WIDGET(native), ground))
        return NULL;

    cairo_surface_t* picture = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, width, height);
    guchar* pixels = cairo_image_surface_get_data(picture);
    gsize size = (gsize)cairo_image_surface_get_stride(picture) * height;
    g_autoptr(GskRenderNode) behind = gtk_snapshot_free_to_node(g_steal_pointer(&ground));
    if (behind)
    {
        g_autoptr(GdkTexture) drawn = gsk_renderer_render_texture(renderer, behind, &GRAPHENE_RECT_INIT(0, 0, width, height));
        gdk_texture_download(drawn, pixels, cairo_image_surface_get_stride(picture));
        cairo_surface_mark_dirty(picture);
    }
    g_autoptr(GBytes) before = g_bytes_new(pixels, size);
    note_ground(widget, before);
    watch_screen(surface);

    smooth_label_line_paint(line, picture, lround((x + edge_x + letters.x) * scale) - left,
                            lround((y + edge_y + letters.y) * scale) - top, NULL, &look);
    // only what the letters changed is kept, so the ground itself stays the toolkit's
    const guint32* was = g_bytes_get_data(before, NULL);
    guint32* now = (guint32*)pixels;
    for (gsize i = 0; i < size / 4; i++)
        if (now[i] == was[i])
            now[i] = 0;
    g_autoptr(GBytes) mixed = g_bytes_new(pixels, size);
    g_autoptr(GdkTexture) letters_picture =
        gdk_memory_texture_new(width, height, GDK_MEMORY_DEFAULT, mixed, cairo_image_surface_get_stride(picture));
    cairo_surface_destroy(picture);
    return gsk_texture_node_new(letters_picture, &GRAPHENE_RECT_INIT(left / scale - x - edge_x, top / scale - y - edge_y,
                                                                    width / scale, height / scale));
}

static void snapshot_label(GtkWidget* widget, GtkSnapshot* snapshot)
{
    g_autoptr(GtkSnapshot) own = gtk_snapshot_new();
    stock_snapshot(widget, own);
    g_autoptr(GskRenderNode) stock = gtk_snapshot_free_to_node(g_steal_pointer(&own));
    if (!stock)
        return;
    g_autoptr(GskRenderNode) smooth = smooth_node(GTK_LABEL(widget), stock);
    gtk_snapshot_append_node(snapshot, smooth ? smooth : stock);
}

G_MODULE_EXPORT void g_io_module_load(GIOModule* module)
{
    if (g_strcmp0(g_getenv("MAVERNIX_SMOOTH_LABELS"), "0") == 0)
        return;
    // kept, as a module that adds no input method is otherwise let go
    g_type_module_use(G_TYPE_MODULE(module));
    smooth_labels = g_ptr_array_new();
    GtkWidgetClass* label_class = g_type_class_ref(GTK_TYPE_LABEL);
    stock_snapshot = label_class->snapshot;
    label_class->snapshot = snapshot_label;
    g_signal_add_emission_hook(g_signal_lookup("state-flags-changed", GTK_TYPE_WIDGET), 0, on_state_changed, NULL, NULL);
}

G_MODULE_EXPORT void g_io_module_unload(GIOModule* module)
{
    (void)module;
}
