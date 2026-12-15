#include "toolbar-groups.h"

#include <gtk/gtk.h>

#define SEG_FIRST "mavernix-seg-first"
#define SEG_MIDDLE "mavernix-seg-middle"
#define SEG_LAST "mavernix-seg-last"
#define FOCUS_VISIBLE "mavernix-focus-visible"
#define FOCUS_WATCHED "mavernix-focus-watched"

static void set_segment_class(GtkWidget* widget, const char* name, gboolean on)
{
    GtkStyleContext* ctx = gtk_widget_get_style_context(widget);
    gboolean has = gtk_style_context_has_class(ctx, name);
    if (on && !has)
        gtk_style_context_add_class(ctx, name);
    else if (!on && has)
        gtk_style_context_remove_class(ctx, name);
}

static void sync_focus_visible(GtkWindow* window)
{
    set_segment_class(GTK_WIDGET(window), FOCUS_VISIBLE, gtk_window_get_focus_visible(window));
}

static void on_focus_visible_notify(GObject* obj, GParamSpec* pspec, gpointer data)
{
    (void)pspec;
    (void)data;
    sync_focus_visible(GTK_WINDOW(obj));
}

static void watch_window_focus(GtkWindow* window)
{
    if (!g_object_get_data(G_OBJECT(window), FOCUS_WATCHED))
    {
        g_object_set_data(G_OBJECT(window), FOCUS_WATCHED, GINT_TO_POINTER(1));
        g_signal_connect(window, "notify::focus-visible", G_CALLBACK(on_focus_visible_notify), NULL);
    }
    sync_focus_visible(window);
}

static void clear_segment(GtkWidget* widget)
{
    set_segment_class(widget, SEG_FIRST, FALSE);
    set_segment_class(widget, SEG_MIDDLE, FALSE);
    set_segment_class(widget, SEG_LAST, FALSE);
}

static void flush_run(GPtrArray* run)
{
    if (run->len == 1)
    {
        clear_segment(g_ptr_array_index(run, 0));
    }
    else if (run->len > 1)
    {
        for (guint i = 0; i < run->len; i++)
        {
            GtkWidget* item = g_ptr_array_index(run, i);
            set_segment_class(item, SEG_FIRST, i == 0);
            set_segment_class(item, SEG_MIDDLE, i > 0 && i + 1 < run->len);
            set_segment_class(item, SEG_LAST, i + 1 == run->len);
        }
    }
    g_ptr_array_set_size(run, 0);
}

static void update_toolbar(GtkToolbar* toolbar, GtkWidget* leaving)
{
    GtkWidget* widget = GTK_WIDGET(toolbar);
    GtkStyleContext* ctx = gtk_widget_get_style_context(widget);
    gboolean horizontal = gtk_orientable_get_orientation(GTK_ORIENTABLE(toolbar)) == GTK_ORIENTATION_HORIZONTAL;
    gboolean eligible = horizontal && !gtk_style_context_has_class(ctx, "inline-toolbar") &&
                        !gtk_style_context_has_class(ctx, "osd");
    GList* children = gtk_container_get_children(GTK_CONTAINER(toolbar));
    GPtrArray* run = g_ptr_array_new();
    for (GList* node = children; node; node = node->next)
    {
        GtkWidget* item = GTK_WIDGET(node->data);
        if (item == leaving || !gtk_widget_get_visible(item))
            continue;
        if (eligible && GTK_IS_TOOL_BUTTON(item))
        {
            g_ptr_array_add(run, item);
        }
        else
        {
            flush_run(run);
            if (GTK_IS_TOOL_BUTTON(item))
                clear_segment(item);
        }
    }
    flush_run(run);
    g_ptr_array_free(run, TRUE);
    g_list_free(children);
}

static gboolean on_toolbar_or_item(GSignalInvocationHint* hint, guint n_params, const GValue* params, gpointer data)
{
    (void)hint;
    (void)data;
    if (n_params < 1)
        return TRUE;
    GObject* obj = g_value_get_object(&params[0]);
    if (GTK_IS_WINDOW(obj))
    {
        watch_window_focus(GTK_WINDOW(obj));
    }
    else if (GTK_IS_TOOLBAR(obj))
    {
        update_toolbar(GTK_TOOLBAR(obj), NULL);
    }
    else if (GTK_IS_TOOL_ITEM(obj))
    {
        GtkWidget* item = GTK_WIDGET(obj);
        GtkWidget* parent = gtk_widget_get_parent(item);
        if (GTK_IS_TOOLBAR(parent))
            update_toolbar(GTK_TOOLBAR(parent), NULL);
        else if (n_params >= 2 && G_VALUE_HOLDS_OBJECT(&params[1]))
        {
            // parent-set passes the old parent while gtk_widget_unparent still lists the child
            GObject* prev = g_value_get_object(&params[1]);
            if (GTK_IS_TOOLBAR(prev))
                update_toolbar(GTK_TOOLBAR(prev), item);
        }
    }
    return TRUE;
}

void toolbar_groups_init(void)
{
    g_type_class_ref(GTK_TYPE_TOOLBAR);
    g_type_class_ref(GTK_TYPE_TOOL_ITEM);
    const gchar* signals[] = {"parent-set", "show", "hide", "map"};
    for (guint i = 0; i < G_N_ELEMENTS(signals); i++)
        g_signal_add_emission_hook(g_signal_lookup(signals[i], GTK_TYPE_WIDGET), 0, on_toolbar_or_item, NULL, NULL);
}
