#include "server-frames.h"

#include <gdk/gdkwayland.h>
#include <gio/gdesktopappinfo.h>
#include <stdio.h>

#include "mavernix-frame-v1-client-protocol.h"

#define SSD_CLASS "mavernix-ssd"
#define DECISION "mavernix-ssd-decision"
#define FRAME "mavernix-ssd-frame"
#define OWN_LAYOUT "mavernix-ssd-own-layout"
#define COLLAPSED "mavernix-ssd-collapsed"

static struct mavernix_frame_manager_v1* frames;
static void (*window_realize)(GtkWidget*);
static GtkWidgetClass stock_bar;
static GHashTable* kept_apps;

static const char* app_id(void)
{
    GApplication* app = g_application_get_default();
    const char* id = app ? g_application_get_application_id(app) : NULL;
    return id ? id : g_get_prgname();
}

static gboolean entry_keeps(const char* id)
{
    gpointer cached;
    if (!id)
        return FALSE;
    if (g_hash_table_lookup_extended(kept_apps, id, NULL, &cached))
        return GPOINTER_TO_INT(cached);
    gchar* name = g_strconcat(id, ".desktop", NULL);
    GDesktopAppInfo* entry = g_desktop_app_info_new(name);
    gchar* value = entry ? g_desktop_app_info_get_string(entry, "X-Mavernix-ClientDecorations") : NULL;
    gboolean keep = g_strcmp0(value, "keep") == 0;
    g_hash_table_insert(kept_apps, g_strdup(id), GINT_TO_POINTER(keep));
    g_free(value);
    g_clear_object(&entry);
    g_free(name);
    return keep;
}

// a subclass that reads the pointer itself may need the drag we would hand to the frame
static gboolean bar_reads_pointer(GtkWidget* bar)
{
    GtkWidgetClass* own = GTK_WIDGET_GET_CLASS(bar);
    GtkWidgetClass* stock = g_type_class_peek(GTK_TYPE_HEADER_BAR);
    return own->button_press_event != stock->button_press_event ||
           own->button_release_event != stock->button_release_event ||
           own->motion_notify_event != stock->motion_notify_event ||
           g_signal_has_handler_pending(bar, g_signal_lookup("button-press-event", GTK_TYPE_WIDGET), 0, FALSE);
}

static const char* refusal(GtkWindow* window)
{
    if (g_strcmp0(g_getenv("MAVERNIX_SSD"), "0") == 0)
        return "opted-out-env";
    if (!gdk_wayland_display_prefers_ssd(gtk_widget_get_display(GTK_WIDGET(window))))
        return "compositor-wants-csd";
    if (gtk_window_get_window_type(window) != GTK_WINDOW_TOPLEVEL)
        return "popup";
    if (!gtk_window_get_decorated(window))
        return "undecorated";
    GdkWindowTypeHint hint = gtk_window_get_type_hint(window);
    if (hint != GDK_WINDOW_TYPE_HINT_NORMAL && hint != GDK_WINDOW_TYPE_HINT_DIALOG)
        return "type-hint";
    GtkWidget* bar = gtk_window_get_titlebar(window);
    if (!bar)
        return "no-titlebar";
    if (!GTK_IS_HEADER_BAR(bar))
        return "titlebar-not-header-bar";
    if (bar_reads_pointer(bar))
        return "bar-reads-pointer";
    if (entry_keeps(app_id()))
        return "opted-out-desktop-entry";
    return NULL;
}

static void report(GtkWindow* window, const char* reason)
{
    if (gtk_window_get_window_type(window) == GTK_WINDOW_POPUP)
        return;
    gchar* decision = g_strdup_printf("result=%s reason=%s", reason ? "kept" : "framed", reason ? reason : "none");
    if (g_strcmp0(g_object_get_data(G_OBJECT(window), DECISION), decision) == 0)
    {
        g_free(decision);
        return;
    }
    const char* title = gtk_window_get_title(window);
    fprintf(stderr, "[mavernix-ssd] app=%s window=%s type=%s %s\n", app_id() ? app_id() : "none",
        title && *title ? title : "none", G_OBJECT_TYPE_NAME(window), decision);
    g_object_set_data_full(G_OBJECT(window), DECISION, decision, g_free);
}

static gboolean converted(GtkWidget* window)
{
    return GTK_IS_WINDOW(window) && gtk_style_context_has_class(gtk_widget_get_style_context(window), SSD_CLASS);
}

static GtkWidget* framed_window_of(GtkWidget* bar)
{
    GtkWidget* window = GTK_IS_HEADER_BAR(bar) ? gtk_widget_get_parent(bar) : NULL;
    if (!converted(window) || gtk_window_get_titlebar(GTK_WINDOW(window)) != bar)
        return NULL;
    return window;
}

// a bar left with nothing but the title, which is on the frame now, would be an empty strip
static gboolean bar_empty(GtkWidget* bar, GtkWidget* leaving)
{
    gboolean empty = TRUE;
    GList* children = gtk_container_get_children(GTK_CONTAINER(bar));
    for (GList* child = children; child && empty; child = child->next)
        empty = child->data == leaving || !gtk_widget_get_visible(child->data);
    g_list_free(children);
    return empty;
}

static gboolean collapsed(GtkWidget* bar)
{
    return g_object_get_data(G_OBJECT(bar), COLLAPSED) && framed_window_of(bar);
}

// gtk keeps resetting the title box's child visibility, so the bar collapses through its size
static void bar_height(GtkWidget* bar, gint* minimum, gint* natural)
{
    if (collapsed(bar))
        *minimum = *natural = 0;
    else
        stock_bar.get_preferred_height(bar, minimum, natural);
}

static void bar_height_for_width(GtkWidget* bar, gint width, gint* minimum, gint* natural)
{
    if (collapsed(bar))
        *minimum = *natural = 0;
    else
        stock_bar.get_preferred_height_for_width(bar, width, minimum, natural);
}

static void bar_allocate(GtkWidget* bar, GtkAllocation* box)
{
    // gtk gives at least one pixel, which would still start a window drag on the content's top row
    if (collapsed(bar))
        gtk_widget_set_allocation(bar, &(GtkAllocation){box->x, box->y, box->width, 0});
    else
        stock_bar.size_allocate(bar, box);
}

static void update_join(GtkWidget* window)
{
    struct mavernix_frame_v1* frame = g_object_get_data(G_OBJECT(window), FRAME);
    if (!frames || !converted(window) || !gtk_widget_get_mapped(window))
        return;
    if (!frame)
    {
        struct wl_surface* surface = gdk_wayland_window_get_wl_surface(gtk_widget_get_window(window));
        if (!surface)
            return;
        frame = mavernix_frame_manager_v1_get_frame(frames, surface);
        g_object_set_data_full(G_OBJECT(window), FRAME, frame, (GDestroyNotify)mavernix_frame_v1_destroy);
    }
    mavernix_frame_v1_set_joined(frame, !collapsed(gtk_window_get_titlebar(GTK_WINDOW(window))));
}

// a child being taken out is still listed and visible while its parent-set runs
static void update_collapse(GtkWidget* bar, GtkWidget* leaving)
{
    GtkWidget* window = framed_window_of(bar);
    if (!window)
        return;
    g_object_set_data(G_OBJECT(bar), COLLAPSED, GINT_TO_POINTER(bar_empty(bar, leaving)));
    update_join(window);
}

static void keep_layout_off(GObject* bar, GParamSpec* spec, gpointer data)
{
    (void)spec;
    (void)data;
    if (framed_window_of(GTK_WIDGET(bar)) && g_strcmp0(gtk_header_bar_get_decoration_layout(GTK_HEADER_BAR(bar)), ""))
        gtk_header_bar_set_decoration_layout(GTK_HEADER_BAR(bar), "");
}

static void prepare(GtkWindow* window, gboolean on)
{
    GtkStyleContext* style = gtk_widget_get_style_context(GTK_WIDGET(window));
    GtkWidget* bar = gtk_window_get_titlebar(window);
    if (on)
    {
        gtk_style_context_add_class(style, SSD_CLASS);
        gtk_style_context_remove_class(style, "csd");
        // the bar's own layout is often unset, so the lock and not the saved value says it was saved
        if (!g_signal_handler_find(bar, G_SIGNAL_MATCH_FUNC, 0, 0, NULL, keep_layout_off, NULL))
        {
            g_object_set_data_full(G_OBJECT(bar), OWN_LAYOUT,
                g_strdup(gtk_header_bar_get_decoration_layout(GTK_HEADER_BAR(bar))), g_free);
            g_signal_connect(bar, "notify::decoration-layout", G_CALLBACK(keep_layout_off), NULL);
        }
        gtk_header_bar_set_decoration_layout(GTK_HEADER_BAR(bar), "");
        update_collapse(bar, NULL);
    }
    else if (gtk_style_context_has_class(style, SSD_CLASS))
    {
        gtk_style_context_remove_class(style, SSD_CLASS);
        gtk_style_context_add_class(style, "csd");
        if (GTK_IS_HEADER_BAR(bar))
            gtk_header_bar_set_decoration_layout(GTK_HEADER_BAR(bar), g_object_get_data(G_OBJECT(bar), OWN_LAYOUT));
    }
}

static void framed_realize(GtkWidget* widget)
{
    GtkWindow* window = GTK_WINDOW(widget);
    const char* reason = refusal(window);
    if (GTK_IS_HEADER_BAR(gtk_window_get_titlebar(window)))
        prepare(window, reason == NULL);
    window_realize(widget);
    // gtk asked for a client side frame while realizing, this takes it back
    if (!reason)
        gdk_wayland_window_announce_ssd(gtk_widget_get_window(widget));
    report(window, reason);
}

static gboolean on_parent_set(GSignalInvocationHint* hint, guint count, const GValue* values, gpointer data)
{
    (void)hint;
    (void)data;
    GtkWidget* widget = g_value_get_object(&values[0]);
    GtkWidget* old_parent = count > 1 ? g_value_get_object(&values[1]) : NULL;
    GtkWidget* parent = gtk_widget_get_parent(widget);
    if (GTK_IS_HEADER_BAR(widget) && GTK_IS_WINDOW(parent))
    {
        const char* reason = refusal(GTK_WINDOW(parent));
        prepare(GTK_WINDOW(parent), reason == NULL);
        if (gtk_widget_get_realized(parent))
            report(GTK_WINDOW(parent), reason);
    }
    update_collapse(parent, NULL);
    update_collapse(old_parent, widget);
    return TRUE;
}

static gboolean on_visibility(GSignalInvocationHint* hint, guint count, const GValue* values, gpointer data)
{
    (void)hint;
    (void)count;
    (void)data;
    update_collapse(gtk_widget_get_parent(g_value_get_object(&values[0])), NULL);
    return TRUE;
}

static gboolean on_map(GSignalInvocationHint* hint, guint count, const GValue* values, gpointer data)
{
    (void)hint;
    (void)count;
    (void)data;
    GtkWidget* widget = g_value_get_object(&values[0]);
    if (GTK_IS_WINDOW(widget))
        update_join(widget);
    return TRUE;
}

// gtk makes a new surface each time the window is shown, so the frame object goes with the old one
static gboolean on_unmap(GSignalInvocationHint* hint, guint count, const GValue* values, gpointer data)
{
    (void)hint;
    (void)count;
    (void)data;
    GtkWidget* widget = g_value_get_object(&values[0]);
    if (GTK_IS_WINDOW(widget))
        g_object_set_data(G_OBJECT(widget), FRAME, NULL);
    return TRUE;
}

// older subclasses copied the stock pointer, ones that override it keep theirs
static void patch(GType type, gsize slot, gpointer stock, gpointer ours)
{
    GtkWidgetClass* klass = g_type_class_peek(type);
    if (klass && G_STRUCT_MEMBER(gpointer, klass, slot) == stock)
        G_STRUCT_MEMBER(gpointer, klass, slot) = ours;
    guint count;
    GType* children = g_type_children(type, &count);
    for (guint i = 0; i < count; i++)
        patch(children[i], slot, stock, ours);
    g_free(children);
}

static void on_global(void* data, struct wl_registry* registry, uint32_t name, const char* interface, uint32_t version)
{
    (void)data;
    (void)version;
    if (!frames && g_strcmp0(interface, mavernix_frame_manager_v1_interface.name) == 0)
        frames = wl_registry_bind(registry, name, &mavernix_frame_manager_v1_interface, 1);
}

static void on_global_remove(void* data, struct wl_registry* registry, uint32_t name)
{
    (void)data;
    (void)registry;
    (void)name;
}

static const struct wl_registry_listener registry_listener = {on_global, on_global_remove};

void server_frames_init(GdkDisplay* display)
{
    struct wl_display* wayland = gdk_wayland_display_get_wl_display(display);
    struct wl_registry* registry = wl_display_get_registry(wayland);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    wl_display_roundtrip(wayland);
    wl_registry_destroy(registry);
    kept_apps = g_hash_table_new_full(g_str_hash, g_str_equal, g_free, NULL);

    GtkWidgetClass* window_class = g_type_class_ref(GTK_TYPE_WINDOW);
    window_realize = window_class->realize;
    patch(GTK_TYPE_WINDOW, G_STRUCT_OFFSET(GtkWidgetClass, realize), window_realize, framed_realize);
    stock_bar = *(GtkWidgetClass*)g_type_class_ref(GTK_TYPE_HEADER_BAR);
    patch(GTK_TYPE_HEADER_BAR, G_STRUCT_OFFSET(GtkWidgetClass, get_preferred_height), stock_bar.get_preferred_height,
        bar_height);
    patch(GTK_TYPE_HEADER_BAR, G_STRUCT_OFFSET(GtkWidgetClass, get_preferred_height_for_width),
        stock_bar.get_preferred_height_for_width, bar_height_for_width);
    patch(GTK_TYPE_HEADER_BAR, G_STRUCT_OFFSET(GtkWidgetClass, size_allocate), stock_bar.size_allocate, bar_allocate);

    GtkCssProvider* css = gtk_css_provider_new();
    // no element names: a dialog's node is called dialog, not window
    gtk_css_provider_load_from_data(css,
        "." SSD_CLASS " decoration, ." SSD_CLASS " decoration:backdrop {"
        " margin: 0; border: none; padding: 0; box-shadow: none; border-radius: 0; }"
        "." SSD_CLASS " headerbar.titlebar { border-radius: 0; }"
        "." SSD_CLASS " headerbar.titlebar .title, ." SSD_CLASS " headerbar.titlebar .subtitle { opacity: 0; }",
        -1, NULL);
    gtk_style_context_add_provider_for_screen(
        gdk_display_get_default_screen(display), GTK_STYLE_PROVIDER(css), GTK_STYLE_PROVIDER_PRIORITY_USER + 1);
    g_object_unref(css);

    g_signal_add_emission_hook(g_signal_lookup("parent-set", GTK_TYPE_WIDGET), 0, on_parent_set, NULL, NULL);
    g_signal_add_emission_hook(g_signal_lookup("show", GTK_TYPE_WIDGET), 0, on_visibility, NULL, NULL);
    g_signal_add_emission_hook(g_signal_lookup("hide", GTK_TYPE_WIDGET), 0, on_visibility, NULL, NULL);
    g_signal_add_emission_hook(g_signal_lookup("map", GTK_TYPE_WIDGET), 0, on_map, NULL, NULL);
    g_signal_add_emission_hook(g_signal_lookup("unmap", GTK_TYPE_WIDGET), 0, on_unmap, NULL, NULL);
}
