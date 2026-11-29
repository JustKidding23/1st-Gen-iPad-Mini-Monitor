/*
 * KDE system tray icon: org.kde.StatusNotifierItem plus a com.canonical.dbusmenu menu, over GDBus.
 * Menu: "Constant 60 fps" (checkbox), a separator, and a greyed-out status line.
 * The item is Active while an iPad is connected and Passive (tucked into the tray's hidden items) otherwise.
 */
#include <gio/gio.h>
#include <unistd.h>

#include "tray.h"

static const char *sni_xml =
    "<node><interface name='org.kde.StatusNotifierItem'>"
    "<property name='Category' type='s' access='read'/>"
    "<property name='Id' type='s' access='read'/>"
    "<property name='Title' type='s' access='read'/>"
    "<property name='Status' type='s' access='read'/>"
    "<property name='IconName' type='s' access='read'/>"
    "<property name='ToolTip' type='(sa(iiay)ss)' access='read'/>"
    "<property name='ItemIsMenu' type='b' access='read'/>"
    "<property name='Menu' type='o' access='read'/>"
    "<method name='Activate'><arg type='i' direction='in'/><arg type='i' direction='in'/></method>"
    "<method name='SecondaryActivate'><arg type='i' direction='in'/><arg type='i' direction='in'/></method>"
    "<method name='ContextMenu'><arg type='i' direction='in'/><arg type='i' direction='in'/></method>"
    "<method name='Scroll'><arg type='i' direction='in'/><arg type='s' direction='in'/></method>"
    "<signal name='NewStatus'><arg type='s'/></signal>"
    "<signal name='NewToolTip'/>"
    "</interface></node>";

static const char *menu_xml =
    "<node><interface name='com.canonical.dbusmenu'>"
    "<property name='Version' type='u' access='read'/>"
    "<property name='TextDirection' type='s' access='read'/>"
    "<property name='Status' type='s' access='read'/>"
    "<method name='GetLayout'><arg type='i' direction='in'/><arg type='i' direction='in'/>"
    "<arg type='as' direction='in'/><arg type='u' direction='out'/><arg type='(ia{sv}av)' direction='out'/></method>"
    "<method name='GetGroupProperties'><arg type='ai' direction='in'/><arg type='as' direction='in'/>"
    "<arg type='a(ia{sv})' direction='out'/></method>"
    "<method name='GetProperty'><arg type='i' direction='in'/><arg type='s' direction='in'/>"
    "<arg type='v' direction='out'/></method>"
    "<method name='Event'><arg type='i' direction='in'/><arg type='s' direction='in'/><arg type='v' direction='in'/>"
    "<arg type='u' direction='in'/></method>"
    "<method name='EventGroup'><arg type='a(isvu)' direction='in'/><arg type='ai' direction='out'/></method>"
    "<method name='AboutToShow'><arg type='i' direction='in'/><arg type='b' direction='out'/></method>"
    "<method name='AboutToShowGroup'><arg type='ai' direction='in'/><arg type='ai' direction='out'/>"
    "<arg type='ai' direction='out'/></method>"
    "<signal name='LayoutUpdated'><arg type='u'/><arg type='i'/></signal>"
    "<signal name='ItemsPropertiesUpdated'><arg type='a(ia{sv})'/><arg type='a(ias)'/></signal>"
    "</interface></node>";

enum { ITEM_ROOT = 0, ITEM_FPS = 1, ITEM_SEP = 2, ITEM_STATUS = 3 };

static struct {
    GDBusConnection *bus;
    GDBusNodeInfo *sni_info, *menu_info;
    char *service;
    TrayToggled toggled;
    gboolean connected, fps60;
    guint revision;
} tr;

static GVariant *item_props(int id)
{
    GVariantBuilder b;
    g_variant_builder_init(&b, G_VARIANT_TYPE("a{sv}"));
    if (id == ITEM_ROOT) {
        g_variant_builder_add(&b, "{sv}", "children-display", g_variant_new_string("submenu"));
    } else if (id == ITEM_FPS) {
        g_variant_builder_add(&b, "{sv}", "label", g_variant_new_string("Constant 60 fps"));
        g_variant_builder_add(&b, "{sv}", "toggle-type", g_variant_new_string("checkmark"));
        g_variant_builder_add(&b, "{sv}", "toggle-state", g_variant_new_int32(tr.fps60 ? 1 : 0));
        g_variant_builder_add(&b, "{sv}", "enabled", g_variant_new_boolean(tr.connected));
    } else if (id == ITEM_SEP) {
        g_variant_builder_add(&b, "{sv}", "type", g_variant_new_string("separator"));
    } else if (id == ITEM_STATUS) {
        g_variant_builder_add(&b, "{sv}", "label",
                              g_variant_new_string(tr.connected ? "iPad connected" : "No iPad connected"));
        g_variant_builder_add(&b, "{sv}", "enabled", g_variant_new_boolean(FALSE));
    }
    return g_variant_builder_end(&b);
}

static GVariant *layout(void)
{
    GVariantBuilder kids;
    g_variant_builder_init(&kids, G_VARIANT_TYPE("av"));
    for (int id = ITEM_FPS; id <= ITEM_STATUS; id++)
        g_variant_builder_add(&kids, "v", g_variant_new("(i@a{sv}@av)", id, item_props(id), g_variant_new("av", NULL)));
    return g_variant_new("(i@a{sv}av)", ITEM_ROOT, item_props(ITEM_ROOT), &kids);
}

static void menu_call(GDBusConnection *c, const char *sender, const char *path, const char *iface, const char *method,
                      GVariant *params, GDBusMethodInvocation *inv, gpointer data)
{
    (void)c; (void)sender; (void)path; (void)iface; (void)data;
    if (!g_strcmp0(method, "GetLayout")) {
        g_dbus_method_invocation_return_value(inv, g_variant_new("(u@(ia{sv}av))", tr.revision, layout()));
    } else if (!g_strcmp0(method, "GetGroupProperties")) {
        GVariantIter *ids;
        g_variant_get(params, "(aias)", &ids, NULL);
        GVariantBuilder b;
        g_variant_builder_init(&b, G_VARIANT_TYPE("a(ia{sv})"));
        gint32 id;
        while (g_variant_iter_next(ids, "i", &id))
            g_variant_builder_add(&b, "(i@a{sv})", id, item_props(id));
        g_variant_iter_free(ids);
        g_dbus_method_invocation_return_value(inv, g_variant_new("(a(ia{sv}))", &b));
    } else if (!g_strcmp0(method, "GetProperty")) {
        gint32 id;
        const char *name;
        g_variant_get(params, "(i&s)", &id, &name);
        GVariant *props = item_props(id), *v = g_variant_lookup_value(props, name, NULL);
        g_variant_unref(g_variant_ref_sink(props));
        g_dbus_method_invocation_return_value(inv, g_variant_new("(v)", v ? v : g_variant_new_string("")));
    } else if (!g_strcmp0(method, "Event") || !g_strcmp0(method, "EventGroup")) {
        gint32 id = -1;
        const char *ev = "";
        if (!g_strcmp0(method, "Event")) {
            g_variant_get(params, "(i&svu)", &id, &ev, NULL, NULL);
        } else {
            GVariantIter *it;
            g_variant_get(params, "(a(isvu))", &it);
            gint32 i;
            const char *e;
            while (g_variant_iter_next(it, "(i&svu)", &i, &e, NULL, NULL))
                if (!g_strcmp0(e, "clicked")) { id = i; ev = "clicked"; }
            g_variant_iter_free(it);
        }
        if (id == ITEM_FPS && !g_strcmp0(ev, "clicked") && tr.connected && tr.toggled)
            tr.toggled(!tr.fps60);
        if (!g_strcmp0(method, "Event"))
            g_dbus_method_invocation_return_value(inv, NULL);
        else
            g_dbus_method_invocation_return_value(inv, g_variant_new("(ai)", NULL));
    } else if (!g_strcmp0(method, "AboutToShow")) {
        g_dbus_method_invocation_return_value(inv, g_variant_new("(b)", FALSE));
    } else if (!g_strcmp0(method, "AboutToShowGroup")) {
        g_dbus_method_invocation_return_value(inv, g_variant_new("(aiai)", NULL, NULL));
    } else {
        g_dbus_method_invocation_return_value(inv, NULL);
    }
}

static GVariant *menu_prop(GDBusConnection *c, const char *sender, const char *path, const char *iface,
                           const char *name, GError **err, gpointer data)
{
    (void)c; (void)sender; (void)path; (void)iface; (void)err; (void)data;
    if (!g_strcmp0(name, "Version")) return g_variant_new_uint32(3);
    if (!g_strcmp0(name, "TextDirection")) return g_variant_new_string("ltr");
    return g_variant_new_string("normal");
}

static void sni_call(GDBusConnection *c, const char *sender, const char *path, const char *iface, const char *method,
                     GVariant *params, GDBusMethodInvocation *inv, gpointer data)
{
    (void)c; (void)sender; (void)path; (void)iface; (void)method; (void)params; (void)data;
    g_dbus_method_invocation_return_value(inv, NULL);   // everything happens in the menu
}

static GVariant *sni_prop(GDBusConnection *c, const char *sender, const char *path, const char *iface, const char *name,
                          GError **err, gpointer data)
{
    (void)c; (void)sender; (void)path; (void)iface; (void)err; (void)data;
    if (!g_strcmp0(name, "Category")) return g_variant_new_string("Hardware");
    if (!g_strcmp0(name, "Id")) return g_variant_new_string("ipad-monitor");
    if (!g_strcmp0(name, "Title")) return g_variant_new_string("iPad Monitor");
    if (!g_strcmp0(name, "Status")) return g_variant_new_string(tr.connected ? "Active" : "Passive");
    if (!g_strcmp0(name, "IconName")) return g_variant_new_string("video-display");
    if (!g_strcmp0(name, "ItemIsMenu")) return g_variant_new_boolean(TRUE);
    if (!g_strcmp0(name, "Menu")) return g_variant_new_object_path("/MenuBar");
    if (!g_strcmp0(name, "ToolTip"))
        return g_variant_new("(sa(iiay)ss)", "video-display", NULL, "iPad Monitor",
                             tr.connected ? (tr.fps60 ? "Connected, constant 60 fps" : "Connected") : "No iPad connected");
    return NULL;
}

static void register_with_watcher(void)
{
    g_dbus_connection_call(tr.bus, "org.kde.StatusNotifierWatcher", "/StatusNotifierWatcher",
                           "org.kde.StatusNotifierWatcher", "RegisterStatusNotifierItem",
                           g_variant_new("(s)", tr.service), NULL, G_DBUS_CALL_FLAGS_NONE, -1, NULL, NULL, NULL);
}

static void watcher_appeared(GDBusConnection *c, const char *name, const char *owner, gpointer data)
{
    (void)c; (void)name; (void)owner; (void)data;
    register_with_watcher();   // also after plasmashell restarts
}

void tray_start(TrayToggled toggled)
{
    tr.toggled = toggled;
    tr.bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    if (!tr.bus)
        return;
    tr.sni_info = g_dbus_node_info_new_for_xml(sni_xml, NULL);
    tr.menu_info = g_dbus_node_info_new_for_xml(menu_xml, NULL);
    static const GDBusInterfaceVTable sni_vt = {sni_call, sni_prop, NULL, {0}};
    static const GDBusInterfaceVTable menu_vt = {menu_call, menu_prop, NULL, {0}};
    g_dbus_connection_register_object(tr.bus, "/StatusNotifierItem", tr.sni_info->interfaces[0], &sni_vt, NULL, NULL,
                                      NULL);
    g_dbus_connection_register_object(tr.bus, "/MenuBar", tr.menu_info->interfaces[0], &menu_vt, NULL, NULL, NULL);
    tr.service = g_strdup_printf("org.kde.StatusNotifierItem-%d-1", getpid());
    g_bus_own_name_on_connection(tr.bus, tr.service, G_BUS_NAME_OWNER_FLAGS_NONE, NULL, NULL, NULL, NULL);
    g_bus_watch_name_on_connection(tr.bus, "org.kde.StatusNotifierWatcher", G_BUS_NAME_WATCHER_FLAGS_NONE,
                                   watcher_appeared, NULL, NULL, NULL);
}

void tray_update(gboolean connected, gboolean fps60)
{
    if (!tr.bus || (connected == tr.connected && fps60 == tr.fps60))
        return;
    gboolean status_changed = connected != tr.connected;
    tr.connected = connected;
    tr.fps60 = fps60;
    tr.revision++;
    g_dbus_connection_emit_signal(tr.bus, NULL, "/MenuBar", "com.canonical.dbusmenu", "LayoutUpdated",
                                  g_variant_new("(ui)", tr.revision, 0), NULL);
    g_dbus_connection_emit_signal(tr.bus, NULL, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewToolTip",
                                  NULL, NULL);
    if (status_changed)
        g_dbus_connection_emit_signal(tr.bus, NULL, "/StatusNotifierItem", "org.kde.StatusNotifierItem", "NewStatus",
                                      g_variant_new("(s)", connected ? "Active" : "Passive"), NULL);
}
