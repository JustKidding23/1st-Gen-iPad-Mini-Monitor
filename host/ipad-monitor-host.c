/*
 * ipad-monitor-host: makes a KDE Plasma (Wayland) virtual screen and streams it to an iPad over USB.
 *
 *   screen   : KWin's zkde_screencast_unstable_v1 stream_virtual_output -> a PipeWire node
 *   encode   : GStreamer pipewiresrc -> VA-API H.264 (x264 if no VA-API encoder works)
 *   transport: usbmuxd -> TCP IPM_PORT on the iPad (see protocol.h)
 *
 * KWin only lets clients use the screencast protocol if their .desktop file lists it in
 * X-KDE-Wayland-Interfaces (see ipad-monitor-host.desktop.in).
 */
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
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

#include "protocol.h"
#include "zkde-screencast-unstable-v1-client-protocol.h"

static struct {
    int width, height;
    const char *encoder; /* NULL = pick one */
    int bitrate;         /* kbps */
    gboolean verbose;
} opt = {1024, 768, NULL, 12000, FALSE};

static struct {
    struct wl_display *display;
    struct zkde_screencast_unstable_v1 *screencast;
    uint32_t screencast_version;
    struct zkde_screencast_stream_unstable_v1 *stream;
    uint32_t node;
    GMainLoop *loop;
    GstElement *pipeline, *encoder;

    GMutex lock; /* guards fd, configured */
    int fd;      /* connection to the iPad, -1 if none */
    gboolean configured;
    guint fd_watch;
    guint8 inbuf[64];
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

static void disconnect_ipad(const char *why)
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
            LOG("iPad says hello: screen %ux%u", ntohl(w), ntohl(h));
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
    if (st.fd >= 0)
        return G_SOURCE_CONTINUE;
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
    request_keyframe();
    return G_SOURCE_CONTINUE;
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
            guint32 cfg[2] = {htonl((guint32)opt.width), htonl((guint32)opt.height)};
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
        g_main_loop_quit(st.loop);
    }
    return G_SOURCE_CONTINUE;
}

/* Encoder settings: no B-frames (they add delay), one reference frame, a keyframe every 5 s. */
static gchar *encoder_args(const char *name)
{
    if (strcmp(name, "vah264lpenc") == 0) /* Intel low-power: constant quality only */
        return g_strdup("rate-control=cqp qpi=24 qpp=26 b-frames=0 ref-frames=1 key-int-max=300 target-usage=7");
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
            "pipewiresrc path=%u do-timestamp=true keepalive-time=1000 ! "
            "%s ! %s name=enc %s ! "
            "video/x-h264,profile=main,stream-format=byte-stream,alignment=au ! "
            "appsink name=sink sync=false drop=true max-buffers=2 emit-signals=false",
            st.node, va ? "vapostproc ! video/x-raw(memory:VAMemory),format=NV12" : "videoconvert ! video/x-raw,format=I420",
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
    g_main_loop_quit(st.loop);
}

static void stream_created(void *data, struct zkde_screencast_stream_unstable_v1 *s, uint32_t node)
{
    (void)data;
    (void)s;
    st.node = node;
    LOG("virtual screen %dx%d ready (PipeWire node %u)", opt.width, opt.height, node);
    if (!start_pipeline()) {
        LOG("no H.264 encoder worked");
        g_main_loop_quit(st.loop);
    }
}

static void stream_failed(void *data, struct zkde_screencast_stream_unstable_v1 *s, const char *error)
{
    (void)data;
    (void)s;
    LOG("KWin could not make the virtual screen: %s", error);
    g_main_loop_quit(st.loop);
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
    if (strcmp(iface, zkde_screencast_unstable_v1_interface.name) == 0) {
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
        {"width", 0, 0, G_OPTION_ARG_INT, &opt.width, "Screen width in pixels (default 1024)", "W"},
        {"height", 0, 0, G_OPTION_ARG_INT, &opt.height, "Screen height in pixels (default 768)", "H"},
        {"encoder", 0, 0, G_OPTION_ARG_STRING, &opt.encoder, "GStreamer H.264 encoder to use", "NAME"},
        {"bitrate", 0, 0, G_OPTION_ARG_INT, &opt.bitrate, "Bitrate in kbit/s (default 12000)", "KBPS"},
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

    wl_fixed_t scale = wl_fixed_from_double(1.0);
    const uint32_t pointer = ZKDE_SCREENCAST_UNSTABLE_V1_POINTER_EMBEDDED;
    if (st.screencast_version >= 4)
        st.stream = zkde_screencast_unstable_v1_stream_virtual_output_with_description(
            st.screencast, "iPad", "iPad mini", opt.width, opt.height, scale, pointer);
    else
        st.stream = zkde_screencast_unstable_v1_stream_virtual_output(st.screencast, "iPad", opt.width, opt.height,
                                                                      scale, pointer);
    zkde_screencast_stream_unstable_v1_add_listener(st.stream, &stream_listener, NULL);
    wl_display_flush(st.display);

    st.loop = g_main_loop_new(NULL, FALSE);
    g_unix_fd_add(wl_display_get_fd(st.display), G_IO_IN | G_IO_HUP | G_IO_ERR, on_wayland, NULL);
    g_unix_signal_add(SIGINT, on_signal, NULL);
    g_unix_signal_add(SIGTERM, on_signal, NULL);
    g_timeout_add_seconds(1, try_connect_ipad, NULL);
    g_timeout_add_seconds(5, report_stats, NULL);
    g_main_loop_run(st.loop);

    disconnect_ipad("exiting");
    if (st.pipeline) {
        gst_element_set_state(st.pipeline, GST_STATE_NULL);
        gst_object_unref(st.pipeline);
    }
    if (st.stream)
        zkde_screencast_stream_unstable_v1_close(st.stream);
    wl_display_flush(st.display);
    wl_display_disconnect(st.display);
    return 0;
}
