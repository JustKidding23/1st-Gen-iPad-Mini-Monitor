/*
 * A virtual touchscreen (uinput) for the iPad, so KDE sees a real touchscreen ("iPad Monitor touchscreen"), and
 * mapping it onto the iPad's screen through KWin's input device D-Bus interface.
 *
 * Needs write access to /dev/uinput. Plasma desktops usually grant it to the logged-in user (KDE Connect ships a
 * udev rule for it); without it the host falls back to KWin's fake input touch events.
 */
#include <errno.h>
#include <fcntl.h>
#include <gio/gio.h>
#include <linux/uinput.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include "touchscreen.h"

#define DEVICE_NAME "iPad Monitor touchscreen"
#define SLOTS 10
#define RANGE 65535

static struct {
    int fd;
    int tracking[SLOTS];   /* tracking id per slot, -1 if no finger */
    int next_id;
    char *output;          /* KWin output to map to, e.g. "Virtual-iPad" */
    guint map_timer;
    int map_tries;
} ts = {.fd = -1};

static void emit(int type, int code, int value)
{
    struct input_event ev;
    memset(&ev, 0, sizeof ev);
    ev.type = type;
    ev.code = code;
    ev.value = value;
    if (write(ts.fd, &ev, sizeof ev) < 0) {
        /* nothing useful to do; the next frame will try again */
    }
}

static void abs_setup(int code, int min, int max, int res)
{
    struct uinput_abs_setup a;
    memset(&a, 0, sizeof a);
    a.code = code;
    a.absinfo.minimum = min;
    a.absinfo.maximum = max;
    a.absinfo.resolution = res;
    ioctl(ts.fd, UI_ABS_SETUP, &a);
}

gboolean touchscreen_open(void)
{
    if (ts.fd >= 0)
        return TRUE;
    ts.fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (ts.fd < 0)
        return FALSE;
    ioctl(ts.fd, UI_SET_EVBIT, EV_SYN);
    ioctl(ts.fd, UI_SET_EVBIT, EV_KEY);
    ioctl(ts.fd, UI_SET_KEYBIT, BTN_TOUCH);
    ioctl(ts.fd, UI_SET_EVBIT, EV_ABS);
    ioctl(ts.fd, UI_SET_PROPBIT, INPUT_PROP_DIRECT);   /* a touchscreen, not a touchpad */
    int codes[] = {ABS_X, ABS_Y, ABS_MT_SLOT, ABS_MT_TRACKING_ID, ABS_MT_POSITION_X, ABS_MT_POSITION_Y};
    for (size_t i = 0; i < G_N_ELEMENTS(codes); i++)
        ioctl(ts.fd, UI_SET_ABSBIT, codes[i]);
    /* resolution in units per mm: the iPad mini's screen is about 160 x 120 mm */
    abs_setup(ABS_X, 0, RANGE, RANGE / 160);
    abs_setup(ABS_Y, 0, RANGE, RANGE / 120);
    abs_setup(ABS_MT_POSITION_X, 0, RANGE, RANGE / 160);
    abs_setup(ABS_MT_POSITION_Y, 0, RANGE, RANGE / 120);
    abs_setup(ABS_MT_SLOT, 0, SLOTS - 1, 0);
    abs_setup(ABS_MT_TRACKING_ID, 0, 65535, 0);
    struct uinput_setup setup;
    memset(&setup, 0, sizeof setup);
    setup.id.bustype = BUS_VIRTUAL;
    setup.id.vendor = 0x05ac;    /* Apple */
    setup.id.product = 0x12ab;   /* iPad (as it shows on USB) */
    g_strlcpy(setup.name, DEVICE_NAME, sizeof setup.name);
    if (ioctl(ts.fd, UI_DEV_SETUP, &setup) < 0 || ioctl(ts.fd, UI_DEV_CREATE) < 0) {
        close(ts.fd);
        ts.fd = -1;
        return FALSE;
    }
    for (int i = 0; i < SLOTS; i++)
        ts.tracking[i] = -1;
    return TRUE;
}

void touchscreen_close(void)
{
    if (ts.map_timer) {
        g_source_remove(ts.map_timer);
        ts.map_timer = 0;
    }
    if (ts.fd < 0)
        return;
    ioctl(ts.fd, UI_DEV_DESTROY);
    close(ts.fd);
    ts.fd = -1;
}

gboolean touchscreen_active(void)
{
    return ts.fd >= 0;
}

void touchscreen_update(const IpmTouch *touches, int n)
{
    if (ts.fd < 0)
        return;
    gboolean down[SLOTS] = {FALSE};
    for (int i = 0; i < n; i++) {
        int s = touches[i].slot;
        if (s < 0 || s >= SLOTS || !touches[i].down)
            continue;
        down[s] = TRUE;
        emit(EV_ABS, ABS_MT_SLOT, s);
        if (ts.tracking[s] < 0) {
            ts.tracking[s] = ts.next_id;
            ts.next_id = (ts.next_id + 1) & 0xffff;
            emit(EV_ABS, ABS_MT_TRACKING_ID, ts.tracking[s]);
        }
        emit(EV_ABS, ABS_MT_POSITION_X, touches[i].x);
        emit(EV_ABS, ABS_MT_POSITION_Y, touches[i].y);
    }
    gboolean any = FALSE;
    int first = -1;
    for (int s = 0; s < SLOTS; s++) {
        if (!down[s] && ts.tracking[s] >= 0) {   /* lifted */
            emit(EV_ABS, ABS_MT_SLOT, s);
            emit(EV_ABS, ABS_MT_TRACKING_ID, -1);
            ts.tracking[s] = -1;
        }
        if (down[s]) {
            any = TRUE;
            if (first < 0)
                first = s;
        }
    }
    for (int i = 0; i < n && first >= 0; i++)    /* single-touch fallback axes follow the first finger */
        if (touches[i].slot == first) {
            emit(EV_ABS, ABS_X, touches[i].x);
            emit(EV_ABS, ABS_Y, touches[i].y);
        }
    emit(EV_KEY, BTN_TOUCH, any ? 1 : 0);
    emit(EV_SYN, SYN_REPORT, 0);
}

/* ---------- mapping onto the iPad's screen (KWin's input device D-Bus interface) ---------- */

static gboolean try_map(gpointer data)
{
    (void)data;
    GDBusConnection *bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    gboolean done = FALSE;
    if (bus && ts.output) {
        GVariant *names = g_dbus_connection_call_sync(
            bus, "org.kde.KWin", "/org/kde/KWin/InputDevice", "org.freedesktop.DBus.Properties", "Get",
            g_variant_new("(ss)", "org.kde.KWin.InputDeviceManager", "devicesSysNames"), G_VARIANT_TYPE("(v)"),
            G_DBUS_CALL_FLAGS_NONE, 2000, NULL, NULL);
        if (names) {
            GVariant *v;
            g_variant_get(names, "(v)", &v);
            GVariantIter it;
            const char *sys;
            g_variant_iter_init(&it, v);
            while (!done && g_variant_iter_next(&it, "&s", &sys)) {
                gchar *path = g_strdup_printf("/org/kde/KWin/InputDevice/%s", sys);
                GVariant *nm = g_dbus_connection_call_sync(
                    bus, "org.kde.KWin", path, "org.freedesktop.DBus.Properties", "Get",
                    g_variant_new("(ss)", "org.kde.KWin.InputDevice", "name"), G_VARIANT_TYPE("(v)"),
                    G_DBUS_CALL_FLAGS_NONE, 2000, NULL, NULL);
                if (nm) {
                    GVariant *nv;
                    g_variant_get(nm, "(v)", &nv);
                    if (!g_strcmp0(g_variant_get_string(nv, NULL), DEVICE_NAME)) {
                        GError *err = NULL;
                        GVariant *r = g_dbus_connection_call_sync(
                            bus, "org.kde.KWin", path, "org.freedesktop.DBus.Properties", "Set",
                            g_variant_new("(ssv)", "org.kde.KWin.InputDevice", "outputName",
                                          g_variant_new_string(ts.output)),
                            NULL, G_DBUS_CALL_FLAGS_NONE, 2000, NULL, &err);
                        if (r) {
                            g_printerr("ipad-monitor: touchscreen mapped to %s\n", ts.output);
                            g_variant_unref(r);
                        } else {
                            g_printerr("ipad-monitor: couldn't map the touchscreen: %s\n", err ? err->message : "?");
                            g_clear_error(&err);
                        }
                        done = TRUE;
                    }
                    g_variant_unref(nv);
                    g_variant_unref(nm);
                }
                g_free(path);
            }
            g_variant_unref(v);
            g_variant_unref(names);
        }
    }
    if (bus)
        g_object_unref(bus);
    if (done || ++ts.map_tries >= 20) {
        ts.map_timer = 0;
        return G_SOURCE_REMOVE;
    }
    return G_SOURCE_CONTINUE;   /* KWin hasn't picked up the new device yet */
}

void touchscreen_map(const char *output)
{
    g_free(ts.output);
    ts.output = g_strdup(output);
    if (ts.fd < 0 || !output)
        return;
    ts.map_tries = 0;
    if (!ts.map_timer)
        ts.map_timer = g_timeout_add(250, try_map, NULL);
}
