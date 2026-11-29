/*
 * ipad-monitor-host: makes a KDE Plasma (Wayland) virtual screen and streams it to an iPad over USB.
 *
 *   screen   : KWin's zkde_screencast_unstable_v1 stream_virtual_output -> a PipeWire node
 *   encode   : GStreamer pipewiresrc -> VA-API H.264 (x264 if no VA-API encoder works)
 *   transport: usbmuxd -> TCP IPM_PORT on the iPad (see protocol.h)
 *
 * The screen exists only while the iPad is connected, and takes the size the iPad reports, so turning
 * the iPad rebuilds it in the new shape. Unplugging the iPad removes it, like unplugging a monitor.
 *
 * KWin only lets clients use the screencast protocol if their .desktop file lists it in
 * X-KDE-Wayland-Interfaces (see ipad-monitor-host.desktop.in).
 */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <gio/gio.h>
#include <glib-unix.h>
#include <gst/app/gstappsink.h>
#include <gst/gst.h>
#include <gst/video/video.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>
#include <usbmuxd.h>
#include <wayland-client.h>

#include "placement.h"
#include "protocol.h"
#include "touchscreen.h"
#include "tray.h"
#include "zkde-screencast-unstable-v1-client-protocol.h"
#include "fake-input-client-protocol.h"

static struct {
    const char *encoder; /* NULL = pick one */
    int bitrate;         /* kbps */
    int keepalive;       /* ms between repeats of an unchanged frame */
    gboolean verbose;
} opt = {NULL, 20000, 33, FALSE};

static struct {
    struct wl_display *display;
    struct zkde_screencast_unstable_v1 *screencast;
    uint32_t screencast_version;
    struct zkde_screencast_stream_unstable_v1 *stream;
    struct org_kde_kwin_fake_input *fake_input;   /* touch on the iPad -> mouse on the PC */
    int out_x, out_y, out_w, out_h;               /* the iPad screen on the desktop (0 width = unknown) */
    gboolean fake_touch_down[10];                 /* fallback touch through fake input: fingers down */
    uint32_t node;
    int width, height;      /* of the screen that exists now (0 = none) */
    int want_w, want_h;     /* what the iPad last asked for */
    guint retry;            /* timer that rebuilds the screen after an error */
    guint place_timer;      /* places a new screen, then saves where it is now and then */
    int place_tries;
    gboolean placed;
    gboolean clock_only;    /* the iPad asked for no screen (its clock-only mode) */
    gboolean locked;        /* the PC is locked: no picture is sent, so the iPad shows its clock */
    guint unlock_timer;     /* after unlocking: removes a kept screen if the iPad didn't come back */
    gboolean fps60;         /* the iPad's "constant 60 fps" setting */
    gint usb_devices;       /* iOS devices on USB, counted from usbmuxd events (any thread) */
    guint connect_timer;    /* retries the app while a device is attached */
    GMainLoop *loop;
    GstElement *pipeline, *encoder;

    GMutex lock; /* guards fd, configured */
    int fd;      /* connection to the iPad, -1 if none */
    gboolean configured;
    guint fd_watch;
    guint8 inbuf[256];
    size_t inlen;
    guint64 frames, bytes, encoded;
} st = {.fd = -1};

#define LOG(...) do { g_printerr("ipad-monitor: " __VA_ARGS__); g_printerr("\n"); } while (0)
#define VLOG(...) do { if (opt.verbose) LOG(__VA_ARGS__); } while (0)

/* ---------- iPad connection ---------- */

static gboolean send_all(int fd, const void *buf, size_t len)
{
    const guint8 *p = buf;
    while (len) {
        ssize_t n = send(fd, p, len, MSG_NOSIGNAL);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return FALSE;
        p += n;
        len -= (size_t)n;
    }
    return TRUE;
}

/* Caller holds st.lock. */
static gboolean send_msg_locked(guint8 type, const void *payload, guint32 len)
{
    guint8 hdr[IPM_HDR_LEN] = {type};
    guint32 be = htonl(len);
    memcpy(hdr + 1, &be, 4);
    return st.fd >= 0 && send_all(st.fd, hdr, sizeof hdr) && (!len || send_all(st.fd, payload, len));
}

static void request_keyframe(void)
{
    if (!st.encoder)
        return;
    /* An upstream event: it enters the encoder through its source pad. */
    GstPad *pad = gst_element_get_static_pad(st.encoder, "src");
    if (pad) {
        gst_pad_send_event(pad, gst_video_event_new_upstream_force_key_unit(GST_CLOCK_TIME_NONE, TRUE, 0));
        gst_object_unref(pad);
    }
}

static void screen_destroy(void);
static void touch_pointer(double nx, double ny);
static void touch_button(int button, int pressed);
static void touch_scroll(int dx, int dy);
static void refresh_rect(void);
static void touch_fingers(const IpmTouch *t, int n);
static const char *screen_name(void);
static void apply_frame_rate(void);
static int keepalive_ms(void);
static void screen_set_size(int w, int h);
static void screen_retry_later(void);
static gboolean place_now(gpointer data);
static gboolean on_usb_change(gpointer data);

/* keep_screen: leave the virtual screen up, so windows stay where they are (the PC was locked). */
static void drop_ipad(const char *why, gboolean keep_screen)
{
    g_mutex_lock(&st.lock);
    if (st.fd >= 0) {
        LOG("iPad disconnected (%s)", why);
        close(st.fd);
        st.fd = -1;
        st.configured = FALSE;
    }
    g_mutex_unlock(&st.lock);
    if (st.fd_watch) {
        g_source_remove(st.fd_watch);
        st.fd_watch = 0;
    }
    st.inlen = 0;
    st.want_w = st.want_h = 0;
    st.clock_only = FALSE;
    tray_update(FALSE, st.fps60);
    touchscreen_close();
    for (int s = 0; s < 10; s++)
        if (st.fake_input && st.fake_touch_down[s])
            org_kde_kwin_fake_input_touch_up(st.fake_input, s);
    memset(st.fake_touch_down, 0, sizeof st.fake_touch_down);
    if (!keep_screen)
        screen_destroy();
    g_idle_add(on_usb_change, NULL); /* reconnect if the iPad is still plugged in (app restarted) */
}

static void disconnect_ipad(const char *why)
{
    drop_ipad(why, FALSE);
}

static gboolean on_ipad_readable(gint fd, GIOCondition cond, gpointer data)
{
    (void)data;
    if (cond & (G_IO_HUP | G_IO_ERR)) {
        st.fd_watch = 0;
        disconnect_ipad("connection closed");
        return G_SOURCE_REMOVE;
    }
    ssize_t n = recv(fd, st.inbuf + st.inlen, sizeof st.inbuf - st.inlen, 0);
    if (n <= 0) {
        st.fd_watch = 0;
        disconnect_ipad(n == 0 ? "connection closed" : g_strerror(errno));
        return G_SOURCE_REMOVE;
    }
    st.inlen += (size_t)n;
    while (st.inlen >= IPM_HDR_LEN) {
        guint32 len;
        memcpy(&len, st.inbuf + 1, 4);
        len = ntohl(len);
        if (len > sizeof st.inbuf - IPM_HDR_LEN) {
            st.fd_watch = 0;
            disconnect_ipad("bad message from iPad");
            return G_SOURCE_REMOVE;
        }
        if (st.inlen < IPM_HDR_LEN + len)
            break;
        guint8 type = st.inbuf[0];
        if (type == IPM_MSG_HELLO && len >= 8) {
            guint32 w, h;
            memcpy(&w, st.inbuf + 5, 4);
            memcpy(&h, st.inbuf + 9, 4);
            w = ntohl(w);
            h = ntohl(h);
            gboolean clock_only = len >= 9 && (st.inbuf[13] & IPM_HELLO_CLOCK_ONLY);
            gboolean fps60 = len >= 9 && (st.inbuf[13] & IPM_HELLO_60FPS);
            if (fps60 != st.fps60) {
                st.fps60 = fps60;
                apply_frame_rate();
            }
            tray_update(TRUE, st.fps60);
            LOG("iPad screen is %ux%u%s", w, h, clock_only ? ", clock-only mode: no screen" : "");
            st.clock_only = clock_only;
            if (clock_only) {
                screen_destroy();
                st.want_w = st.want_h = 0;
            } else if (w >= 16 && h >= 16 && w <= 4096 && h <= 4096) {
                screen_set_size((int)w, (int)h);
            }
        } else if (type == IPM_MSG_POINTER && len >= 4) {
            guint16 x, y;
            memcpy(&x, st.inbuf + 5, 2);
            memcpy(&y, st.inbuf + 7, 2);
            touch_pointer(ntohs(x) / 65535.0, ntohs(y) / 65535.0);
        } else if (type == IPM_MSG_BUTTON && len >= 2) {
            touch_button(st.inbuf[5], st.inbuf[6]);
        } else if (type == IPM_MSG_SCROLL && len >= 4) {
            gint16 dx, dy;
            memcpy(&dx, st.inbuf + 5, 2);
            memcpy(&dy, st.inbuf + 7, 2);
            touch_scroll((gint16)ntohs((guint16)dx), (gint16)ntohs((guint16)dy));
        } else if (type == IPM_MSG_TOUCH && len >= 1 && len >= 1 + st.inbuf[5] * 6u) {
            IpmTouch t[10];
            int n = MIN(st.inbuf[5], 10);
            for (int i = 0; i < n; i++) {
                const guint8 *p = st.inbuf + 6 + i * 6;
                t[i].slot = p[0];
                t[i].down = p[1];
                t[i].x = (p[2] << 8) | p[3];
                t[i].y = (p[4] << 8) | p[5];
            }
            touch_fingers(t, n);
        } else if (type == IPM_MSG_KEYFRAME) {
            VLOG("iPad asked for a keyframe");
            request_keyframe();
        }
        memmove(st.inbuf, st.inbuf + IPM_HDR_LEN + len, st.inlen - IPM_HDR_LEN - len);
        st.inlen -= IPM_HDR_LEN + len;
    }
    return G_SOURCE_CONTINUE;
}

static gboolean try_connect_ipad(gpointer data)
{
    (void)data;
    if (st.fd >= 0 || st.locked || g_atomic_int_get(&st.usb_devices) <= 0) {
        st.connect_timer = 0; /* connected, locked, or nothing plugged in: wait for the next usbmuxd event */
        return G_SOURCE_REMOVE;
    }
    usbmuxd_device_info_t *list = NULL;
    int n = usbmuxd_get_device_list(&list);
    int fd = -1;
    for (int i = 0; i < n && fd < 0; i++)
        if (list[i].conn_type == CONNECTION_TYPE_USB)
            fd = usbmuxd_connect(list[i].handle, IPM_PORT);
    if (n >= 0)
        usbmuxd_device_list_free(&list);
    if (fd < 0)
        return G_SOURCE_CONTINUE;

    /* libusbmuxd hands the socket out non-blocking; frames are written with blocking sends. */
    g_unix_set_fd_nonblocking(fd, FALSE, NULL);
    int one = 1;
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    g_mutex_lock(&st.lock);
    st.fd = fd;
    st.configured = FALSE;
    g_mutex_unlock(&st.lock);
    st.fd_watch = g_unix_fd_add(fd, G_IO_IN | G_IO_HUP | G_IO_ERR, on_ipad_readable, NULL);
    LOG("iPad connected over USB");
    if (touchscreen_open())
        LOG("touchscreen ready (KDE: System Settings -> Touchscreen)");
    else
        LOG("can't create a touchscreen (no access to /dev/uinput): using KWin's fake input for touch");
    request_keyframe();
    st.connect_timer = 0;
    return G_SOURCE_REMOVE;
}

/* Main thread: something was plugged in or out, or a connection ended. Retry once a second while an
 * iOS device is attached (the app may still be starting); otherwise do nothing until the next event. */
static gboolean on_usb_change(gpointer data)
{
    (void)data;
    if (st.fd < 0 && st.stream && g_atomic_int_get(&st.usb_devices) <= 0)
        screen_destroy(); /* unplugged while locked */
    if (st.fd < 0 && !st.locked && g_atomic_int_get(&st.usb_devices) > 0 && !st.connect_timer) {
        st.connect_timer = g_timeout_add_seconds(1, try_connect_ipad, NULL);
        try_connect_ipad(NULL);
    }
    return G_SOURCE_REMOVE;
}

/* libusbmuxd's own thread. */
static void on_usbmuxd_event(const usbmuxd_event_t *ev, void *data)
{
    (void)data;
    if (ev->device.conn_type != CONNECTION_TYPE_USB)
        return;
    if (ev->event == UE_DEVICE_ADD)
        g_atomic_int_inc(&st.usb_devices);
    else if (ev->event == UE_DEVICE_REMOVE && g_atomic_int_get(&st.usb_devices) > 0)
        g_atomic_int_add(&st.usb_devices, -1);
    g_idle_add(on_usb_change, NULL);
}

/* ---------- lock screen ---------- */

static gboolean unlock_timeout(gpointer data)
{
    (void)data;
    st.unlock_timer = 0;
    if (st.fd < 0 && st.stream)
        screen_destroy(); /* the iPad didn't come back: don't leave an invisible screen on the desktop */
    return G_SOURCE_REMOVE;
}

static void set_locked(gboolean locked)
{
    if (locked == st.locked)
        return;
    st.locked = locked;
    LOG("PC %s", locked ? "locked: the iPad shows its clock" : "unlocked");
    if (st.unlock_timer) {
        g_source_remove(st.unlock_timer);
        st.unlock_timer = 0;
    }
    if (locked) {
        if (st.fd >= 0)
            drop_ipad("PC locked", TRUE); /* with no connection the iPad app shows the clock */
    } else {
        on_usb_change(NULL);
        st.unlock_timer = g_timeout_add_seconds(10, unlock_timeout, NULL);
    }
}

static void on_lock_signal(GDBusConnection *bus, const char *sender, const char *path, const char *iface,
                           const char *signal, GVariant *params, gpointer data)
{
    (void)bus; (void)sender; (void)path; (void)iface; (void)signal; (void)data;
    if (g_variant_is_of_type(params, G_VARIANT_TYPE("(b)"))) {
        gboolean active;
        g_variant_get(params, "(b)", &active);
        set_locked(active);
    }
}

static void lock_watch(void)
{
    GDBusConnection *bus = g_bus_get_sync(G_BUS_TYPE_SESSION, NULL, NULL);
    if (!bus) {
        LOG("no session bus: the clock won't come on when the PC is locked");
        return;
    }
    g_dbus_connection_signal_subscribe(bus, "org.freedesktop.ScreenSaver", "org.freedesktop.ScreenSaver",
                                       "ActiveChanged", "/org/freedesktop/ScreenSaver", NULL,
                                       G_DBUS_SIGNAL_FLAGS_NONE, on_lock_signal, NULL, NULL);
    GVariant *r = g_dbus_connection_call_sync(bus, "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                                              "org.freedesktop.ScreenSaver", "GetActive", NULL, G_VARIANT_TYPE("(b)"),
                                              G_DBUS_CALL_FLAGS_NO_AUTO_START, 2000, NULL, NULL);
    if (r) {
        gboolean active;
        g_variant_get(r, "(b)", &active);
        st.locked = active;
        g_variant_unref(r);
    }
}

/* ---------- touch input (KDE fake input) ---------- */

#define BTN_LEFT 0x110
#define BTN_RIGHT 0x111

static void refresh_rect(void)
{
    if (!st.stream || !placement_rect(screen_name(), &st.out_x, &st.out_y, &st.out_w, &st.out_h))
        st.out_w = st.out_h = 0;
}

/* Moves the cursor to a point on the iPad's screen (fractions of its width and height). */
static void touch_pointer(double nx, double ny)
{
    if (!st.fake_input || !st.stream)
        return;
    if (st.out_w <= 0)
        refresh_rect();
    if (st.out_w <= 0)
        return;
    double x = st.out_x + CLAMP(nx, 0, 1) * (st.out_w - 1), y = st.out_y + CLAMP(ny, 0, 1) * (st.out_h - 1);
    org_kde_kwin_fake_input_pointer_motion_absolute(st.fake_input, wl_fixed_from_double(x), wl_fixed_from_double(y));
    wl_display_flush(st.display);
}

static void touch_button(int button, int pressed)
{
    if (!st.fake_input)
        return;
    org_kde_kwin_fake_input_button(st.fake_input, button == 3 ? BTN_RIGHT : BTN_LEFT, pressed ? 1 : 0);
    wl_display_flush(st.display);
}

/* Scroll amounts arrive in tenths of a wheel notch; KWin counts 15 per notch. */
static void touch_scroll(int dx, int dy)
{
    if (!st.fake_input)
        return;
    if (dy)
        org_kde_kwin_fake_input_axis(st.fake_input, 0, wl_fixed_from_double(dy * 1.5));
    if (dx)
        org_kde_kwin_fake_input_axis(st.fake_input, 1, wl_fixed_from_double(dx * 1.5));
    wl_display_flush(st.display);
}

/* Touchscreen mode: a real virtual touchscreen if we can make one, otherwise KWin's fake input touch events. */
static void touch_fingers(const IpmTouch *t, int n)
{
    if (touchscreen_active()) {
        touchscreen_update(t, n);
        return;
    }
    if (!st.fake_input || !st.stream)
        return;
    if (st.out_w <= 0)
        refresh_rect();
    if (st.out_w <= 0)
        return;
    gboolean down[10] = {FALSE};
    for (int i = 0; i < n; i++) {
        int s = t[i].slot;
        if (s < 0 || s >= 10 || !t[i].down)
            continue;
        down[s] = TRUE;
        wl_fixed_t x = wl_fixed_from_double(st.out_x + t[i].x / 65535.0 * (st.out_w - 1));
        wl_fixed_t y = wl_fixed_from_double(st.out_y + t[i].y / 65535.0 * (st.out_h - 1));
        if (st.fake_touch_down[s])
            org_kde_kwin_fake_input_touch_motion(st.fake_input, s, x, y);
        else
            org_kde_kwin_fake_input_touch_down(st.fake_input, s, x, y);
    }
    for (int s = 0; s < 10; s++) {
        if (st.fake_touch_down[s] && !down[s])
            org_kde_kwin_fake_input_touch_up(st.fake_input, s);
        st.fake_touch_down[s] = down[s];
    }
    org_kde_kwin_fake_input_touch_frame(st.fake_input);
    wl_display_flush(st.display);
}

/* ---------- frame rate ---------- */

/* Constant 60 fps repeats the last frame every 16 ms even when nothing changes; otherwise every opt.keepalive ms. */
static int keepalive_ms(void)
{
    return st.fps60 ? 16 : opt.keepalive;
}

static void apply_frame_rate(void)
{
    LOG("constant 60 fps %s", st.fps60 ? "on" : "off");
    if (!st.pipeline)
        return;
    GstElement *src = gst_bin_get_by_name(GST_BIN(st.pipeline), "src");
    if (src) {
        g_object_set(src, "keepalive-time", keepalive_ms(), NULL);
        gst_object_unref(src);
    }
}

/* The tray checkbox was clicked: tell the iPad, which saves it and answers with a new HELLO. */
static void tray_toggled(gboolean fps60)
{
    guint8 on = fps60 ? 1 : 0;
    g_mutex_lock(&st.lock);
    send_msg_locked(IPM_MSG_SET_60FPS, &on, 1);
    g_mutex_unlock(&st.lock);
}

/* ---------- encoded frames ---------- */

static GstFlowReturn on_sample(GstAppSink *sink, gpointer data)
{
    (void)data;
    GstSample *sample = gst_app_sink_pull_sample(sink);
    if (!sample)
        return GST_FLOW_OK;
    GstBuffer *buf = gst_sample_get_buffer(sample);
    GstMapInfo map;
    if (buf && gst_buffer_map(buf, &map, GST_MAP_READ)) {
        gboolean key = !GST_BUFFER_FLAG_IS_SET(buf, GST_BUFFER_FLAG_DELTA_UNIT);
        g_mutex_lock(&st.lock);
        st.encoded++;
        if (st.fd >= 0 && !st.configured && key) {
            guint32 cfg[2] = {htonl((guint32)st.width), htonl((guint32)st.height)};
            st.configured = send_msg_locked(IPM_MSG_CONFIG, cfg, sizeof cfg);
        }
        if (st.fd >= 0 && st.configured) {
            if (!send_msg_locked(IPM_MSG_VIDEO, map.data, (guint32)map.size)) {
                /* The read watch on the main loop notices the broken socket and cleans up. */
                shutdown(st.fd, SHUT_RDWR);
                st.configured = FALSE;
            } else {
                st.frames++;
                st.bytes += map.size;
            }
        }
        g_mutex_unlock(&st.lock);
        gst_buffer_unmap(buf, &map);
    }
    gst_sample_unref(sample);
    return GST_FLOW_OK;
}

static gboolean report_stats(gpointer data)
{
    (void)data;
    g_mutex_lock(&st.lock);
    if (st.encoded)
        VLOG("last 5 s: %" G_GUINT64_FORMAT " frames encoded, %" G_GUINT64_FORMAT " sent, %.1f Mbit/s",
             st.encoded, st.frames, st.bytes * 8 / 5.0 / 1e6);
    st.frames = st.bytes = st.encoded = 0;
    g_mutex_unlock(&st.lock);
    return G_SOURCE_CONTINUE;
}

static gboolean on_bus(GstBus *bus, GstMessage *msg, gpointer data)
{
    (void)bus;
    (void)data;
    if (GST_MESSAGE_TYPE(msg) == GST_MESSAGE_ERROR) {
        GError *err = NULL;
        gchar *dbg = NULL;
        gst_message_parse_error(msg, &err, &dbg);
        LOG("video error: %s (%s)", err->message, dbg ? dbg : "");
        g_clear_error(&err);
        g_free(dbg);
        screen_destroy();
        screen_retry_later();
    }
    return G_SOURCE_CONTINUE;
}

/* Encoder settings: no B-frames (they add delay), one reference frame, a keyframe every 5 s. */
static gchar *encoder_args(const char *name)
{
    if (strcmp(name, "vah264lpenc") == 0) /* Intel low-power: constant quality only */
        return g_strdup("rate-control=cqp qpi=20 qpp=22 b-frames=0 ref-frames=1 key-int-max=300 target-usage=7");
    if (g_str_has_prefix(name, "vah264"))
        return g_strdup_printf("rate-control=cbr bitrate=%d b-frames=0 ref-frames=1 key-int-max=300 target-usage=7",
                               opt.bitrate);
    return g_strdup_printf("bitrate=%d tune=zerolatency speed-preset=ultrafast bframes=0 key-int-max=300", opt.bitrate);
}

static gboolean start_pipeline(void)
{
    const char *candidates[] = {"vah264lpenc", "vah264enc", "x264enc"};
    for (size_t i = 0; i < G_N_ELEMENTS(candidates); i++) {
        const char *enc = opt.encoder ? opt.encoder : candidates[i];
        GstElementFactory *f = gst_element_factory_find(enc);
        if (!f) {
            if (opt.encoder)
                break;
            continue;
        }
        gst_object_unref(f);
        gboolean va = g_str_has_prefix(enc, "vah264");
        gchar *args = encoder_args(enc);
        gchar *desc = g_strdup_printf(
            /* KWin may send no new frame when only the cursor leaves the screen, so a short
             * keepalive is what clears the cursor from the iPad quickly. */
            "pipewiresrc name=src path=%u do-timestamp=true keepalive-time=%d ! "
            "%s ! %s name=enc %s ! "
            "video/x-h264,profile=main,stream-format=byte-stream,alignment=au ! "
            "appsink name=sink sync=false drop=true max-buffers=2 emit-signals=false",
            st.node, keepalive_ms(), va ? "vapostproc ! video/x-raw(memory:VAMemory),format=NV12" : "videoconvert ! video/x-raw,format=I420",
            enc, args);
        g_free(args);
        VLOG("pipeline: %s", desc);
        GError *err = NULL;
        GstElement *p = gst_parse_launch(desc, &err);
        g_free(desc);
        if (!p || err) { /* a pipeline with an error is only partly built */
            LOG("%s: %s", enc, err ? err->message : "failed");
            if (p)
                gst_object_unref(p);
            g_clear_error(&err);
            if (opt.encoder)
                break;
            continue;
        }
        if (gst_element_set_state(p, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE) {
            LOG("%s: could not start", enc);
            gst_element_set_state(p, GST_STATE_NULL);
            gst_object_unref(p);
            if (opt.encoder)
                break;
            continue;
        }
        st.pipeline = p;
        st.encoder = gst_bin_get_by_name(GST_BIN(p), "enc");
        GstElement *sink = gst_bin_get_by_name(GST_BIN(p), "sink");
        GstAppSinkCallbacks cb = {.new_sample = on_sample};
        gst_app_sink_set_callbacks(GST_APP_SINK(sink), &cb, NULL, NULL);
        gst_object_unref(sink);
        GstBus *bus = gst_element_get_bus(p);
        gst_bus_add_watch(bus, on_bus, NULL);
        gst_object_unref(bus);
        LOG("encoding with %s", enc);
        return TRUE;
    }
    return FALSE;
}

/* ---------- KWin virtual screen ---------- */

static void stream_closed(void *data, struct zkde_screencast_stream_unstable_v1 *s)
{
    (void)data;
    (void)s;
    LOG("KWin closed the virtual screen");
    screen_destroy();
    screen_retry_later();
}

static void stream_created(void *data, struct zkde_screencast_stream_unstable_v1 *s, uint32_t node)
{
    (void)data;
    (void)s;
    st.node = node;
    LOG("virtual screen %dx%d ready (PipeWire node %u)", st.width, st.height, node);
    gchar *out = g_strconcat("Virtual-", screen_name(), NULL);
    touchscreen_map(out);   // the touchscreen follows the screen (its name changes with rotation)
    g_free(out);
    st.place_tries = 0;
    if (!st.place_timer)
        st.place_timer = g_timeout_add(300, place_now, NULL);
    if (!start_pipeline()) {
        LOG("no H.264 encoder worked");
        screen_destroy();
        screen_retry_later();
    }
}

static void stream_failed(void *data, struct zkde_screencast_stream_unstable_v1 *s, const char *error)
{
    (void)data;
    (void)s;
    LOG("KWin could not make the virtual screen: %s", error);
    screen_destroy();
    screen_retry_later();
}

static void stream_serial(void *data, struct zkde_screencast_stream_unstable_v1 *s, uint32_t hi, uint32_t lo)
{
    (void)data; (void)s; (void)hi; (void)lo;
}

static const struct zkde_screencast_stream_unstable_v1_listener stream_listener = {
    .closed = stream_closed, .created = stream_created, .failed = stream_failed, .serial = stream_serial,
};

static void registry_global(void *data, struct wl_registry *reg, uint32_t name, const char *iface, uint32_t version)
{
    (void)data;
    if (strcmp(iface, org_kde_kwin_fake_input_interface.name) == 0) {
        st.fake_input = wl_registry_bind(reg, name, &org_kde_kwin_fake_input_interface, version < 4 ? version : 4);
        org_kde_kwin_fake_input_authenticate(st.fake_input, "iPad Monitor", "Touch on the iPad moves the mouse");
    } else if (strcmp(iface, zkde_screencast_unstable_v1_interface.name) == 0) {
        /* Version 6 replaces "created" with "serial"; 5 keeps the node id, which pipewiresrc takes. */
        st.screencast_version = version < 5 ? version : 5;
        st.screencast = wl_registry_bind(reg, name, &zkde_screencast_unstable_v1_interface, st.screencast_version);
    }
}

static void registry_remove(void *data, struct wl_registry *reg, uint32_t name)
{
    (void)data; (void)reg; (void)name;
}

static const struct wl_registry_listener registry_listener = {registry_global, registry_remove};

/* Landscape and portrait get their own names, so KDE keeps a separate saved setting for each. */
static const char *screen_name(void)
{
    return st.height > st.width ? "iPad-portrait" : "iPad";
}

static gboolean remember_now(gpointer data)
{
    (void)data;
    placement_remember(screen_name());
    refresh_rect();   // the owner may have moved the screen
    return G_SOURCE_CONTINUE;
}

static gboolean place_now(gpointer data)
{
    (void)data;
    if (placement_apply(screen_name()) || ++st.place_tries >= 20) {
        refresh_rect();
        st.placed = st.place_tries < 20;
        st.place_timer = st.placed ? g_timeout_add_seconds(15, remember_now, NULL) : 0;
        return G_SOURCE_REMOVE;
    }
    return G_SOURCE_CONTINUE;
}

static void screen_destroy(void)
{
    if (st.place_timer) {
        g_source_remove(st.place_timer);
        st.place_timer = 0;
    }
    if (st.stream && st.placed)
        placement_remember(screen_name());
    st.placed = FALSE;
    if (st.pipeline) {
        gst_element_set_state(st.pipeline, GST_STATE_NULL);
        gst_object_unref(st.pipeline);
        st.pipeline = NULL;
    }
    if (st.encoder) {
        gst_object_unref(st.encoder);
        st.encoder = NULL;
    }
    if (st.stream) {
        zkde_screencast_stream_unstable_v1_close(st.stream);
        wl_display_flush(st.display);
        st.stream = NULL;
        LOG("virtual screen removed");
    }
    st.node = 0;
    st.width = st.height = 0;
    st.out_w = st.out_h = 0;
    g_mutex_lock(&st.lock);
    st.configured = FALSE;
    g_mutex_unlock(&st.lock);
}

static void screen_set_size(int w, int h)
{
    st.want_w = w;
    st.want_h = h;
    if (st.stream && st.width == w && st.height == h) {
        if (st.node) { /* kept while the PC was locked: the touchscreen is new, so map it again */
            gchar *out = g_strconcat("Virtual-", screen_name(), NULL);
            touchscreen_map(out);
            g_free(out);
        }
        request_keyframe();
        return;
    }
    screen_destroy();
    st.width = w;
    st.height = h;
    wl_fixed_t scale = wl_fixed_from_double(1.0);
    const uint32_t pointer = ZKDE_SCREENCAST_UNSTABLE_V1_POINTER_EMBEDDED;
    if (st.screencast_version >= 4)
        st.stream = zkde_screencast_unstable_v1_stream_virtual_output_with_description(
            st.screencast, screen_name(), "iPad mini", w, h, scale, pointer);
    else
        st.stream = zkde_screencast_unstable_v1_stream_virtual_output(st.screencast, screen_name(), w, h, scale,
                                                                      pointer);
    zkde_screencast_stream_unstable_v1_add_listener(st.stream, &stream_listener, NULL);
    wl_display_flush(st.display);
}

static gboolean screen_retry(gpointer data)
{
    (void)data;
    st.retry = 0;
    if (st.fd >= 0 && st.want_w && !st.stream)
        screen_set_size(st.want_w, st.want_h);
    return G_SOURCE_REMOVE;
}

static void screen_retry_later(void)
{
    if (!st.retry)
        st.retry = g_timeout_add_seconds(2, screen_retry, NULL);
}

static gboolean on_wayland(gint fd, GIOCondition cond, gpointer data)
{
    (void)fd;
    (void)data;
    if ((cond & (G_IO_HUP | G_IO_ERR)) || wl_display_dispatch(st.display) < 0) {
        LOG("lost the connection to KWin");
        g_main_loop_quit(st.loop);
        return G_SOURCE_REMOVE;
    }
    wl_display_flush(st.display);
    return G_SOURCE_CONTINUE;
}

static gboolean on_signal(gpointer data)
{
    (void)data;
    g_main_loop_quit(st.loop);
    return G_SOURCE_REMOVE;
}

int main(int argc, char **argv)
{
    GOptionEntry entries[] = {
        {"encoder", 0, 0, G_OPTION_ARG_STRING, &opt.encoder, "GStreamer H.264 encoder to use", "NAME"},
        {"bitrate", 0, 0, G_OPTION_ARG_INT, &opt.bitrate, "Bitrate in kbit/s (default 20000)", "KBPS"},
        {"keepalive", 0, 0, G_OPTION_ARG_INT, &opt.keepalive, "Repeat an unchanged frame every MS (default 33)", "MS"},
        {"verbose", 'v', 0, G_OPTION_ARG_NONE, &opt.verbose, "Log more", NULL},
        {NULL},
    };
    GError *err = NULL;
    GOptionContext *ctx = g_option_context_new("- use an iPad as a second screen");
    g_option_context_add_main_entries(ctx, entries, NULL);
    g_option_context_add_group(ctx, gst_init_get_option_group());
    if (!g_option_context_parse(ctx, &argc, &argv, &err)) {
        LOG("%s", err->message);
        return 2;
    }
    g_option_context_free(ctx);
    signal(SIGPIPE, SIG_IGN);

    st.display = wl_display_connect(NULL);
    if (!st.display) {
        LOG("cannot connect to the Wayland session (is this KDE Plasma on Wayland?)");
        return 1;
    }
    struct wl_registry *reg = wl_display_get_registry(st.display);
    wl_registry_add_listener(reg, &registry_listener, NULL);
    wl_display_roundtrip(st.display);
    if (!st.screencast || st.screencast_version < 2) {
        LOG("KWin did not offer its screencast protocol. Is the .desktop file installed with the right Exec path?");
        return 1;
    }
    tray_start(tray_toggled);
    if (!st.fake_input)
        LOG("KWin did not offer fake input: touch on the iPad won't work (check the .desktop file)");
    lock_watch();
    LOG("waiting for the iPad");

    st.loop = g_main_loop_new(NULL, FALSE);
    g_unix_fd_add(wl_display_get_fd(st.display), G_IO_IN | G_IO_HUP | G_IO_ERR, on_wayland, NULL);
    g_unix_signal_add(SIGINT, on_signal, NULL);
    g_unix_signal_add(SIGTERM, on_signal, NULL);
    usbmuxd_subscription_context_t usb_sub = NULL;
    if (usbmuxd_events_subscribe(&usb_sub, on_usbmuxd_event, NULL) != 0)
        LOG("cannot watch USB for the iPad (is usbmuxd installed?)");
    g_timeout_add_seconds(5, report_stats, NULL);
    g_main_loop_run(st.loop);

    if (usb_sub)
        usbmuxd_events_unsubscribe(usb_sub);
    disconnect_ipad("exiting");
    wl_display_flush(st.display);
    wl_display_disconnect(st.display);
    return 0;
}
