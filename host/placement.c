/*
 * Where the iPad screen sits next to the main screen.
 *
 * KDE guesses a spot for a new screen and keeps one saved setting for both of the iPad's shapes, so a
 * portrait iPad can end up not touching the main screen. Instead, this file places it with
 * kscreen-doctor and remembers which edge of the main screen it touches, plus the offset along that
 * edge. The default is right of the main screen, tops lined up.
 *
 * Saved in ~/.config/ipad-monitor/placement as "<right|left|below|above> <offset>".
 */
#include <glib.h>
#include <json-glib/json-glib.h>
#include <stdio.h>
#include <string.h>

#include "placement.h"

#define DBG(...) do { if (g_getenv("IPM_DEBUG")) g_printerr("ipad-monitor: placement: " __VA_ARGS__); } while (0)

typedef struct {
    int x, y, w, h;
} Rect;

typedef struct {
    char name[64];
    Rect r;
} Screen;

static gchar *placement_file(void)
{
    return g_build_filename(g_get_user_config_dir(), "ipad-monitor", "placement", NULL);
}

static void load(char side[8], int *offset)
{
    strcpy(side, "right");
    *offset = 0;
    gchar *path = placement_file(), *text = NULL;
    if (g_file_get_contents(path, &text, NULL, NULL)) {
        char s[8];
        int o;
        if (sscanf(text, "%7s %d", s, &o) == 2 &&
            (!strcmp(s, "right") || !strcmp(s, "left") || !strcmp(s, "below") || !strcmp(s, "above"))) {
            strcpy(side, s);
            *offset = o;
        }
    }
    g_free(text);
    g_free(path);
}

static void save(const char *side, int offset)
{
    gchar *path = placement_file(), *dir = g_path_get_dirname(path);
    g_mkdir_with_parents(dir, 0755);
    gchar *text = g_strdup_printf("%s %d\n", side, offset);
    g_file_set_contents(path, text, -1, NULL);
    g_free(text);
    g_free(dir);
    g_free(path);
}

/* One screen from `kscreen-doctor -j`, in logical pixels (mode size / scale, swapped if turned). */
static gboolean output_rect(JsonObject *o, Rect *r)
{
    if (!json_object_has_member(o, "pos") || !json_object_has_member(o, "size"))
        return FALSE;
    JsonObject *pos = json_object_get_object_member(o, "pos");
    JsonObject *size = json_object_get_object_member(o, "size");
    double scale = json_object_has_member(o, "scale") ? json_object_get_double_member(o, "scale") : 1.0;
    if (scale <= 0)
        scale = 1.0;
    int w = (int)(json_object_get_int_member(size, "width") / scale + 0.5);
    int h = (int)(json_object_get_int_member(size, "height") / scale + 0.5);
    gint64 rot = json_object_has_member(o, "rotation") ? json_object_get_int_member(o, "rotation") : 1;
    if (rot == 2 || rot == 8) { /* turned left or right */
        int t = w;
        w = h;
        h = t;
    }
    r->x = (int)json_object_get_int_member(pos, "x");
    r->y = (int)json_object_get_int_member(pos, "y");
    r->w = w;
    r->h = h;
    return w > 0 && h > 0;
}

/* Finds the main screen (lowest priority number, not the iPad) and the iPad screen `name`.
 * `others` (may be NULL) gets every other screen that is on, the main one included. */
static gboolean read_layout(const char *name, Rect *main_r, Rect *ipad_r, gboolean *have_ipad, GArray *others)
{
    gchar *out = NULL;
    gint status = 0;
    char *argv[] = {"kscreen-doctor", "-j", NULL};
    if (!g_spawn_sync(NULL, argv, NULL, G_SPAWN_SEARCH_PATH | G_SPAWN_STDERR_TO_DEV_NULL, NULL, NULL, &out, NULL,
                      &status, NULL) ||
        status != 0) {
        DBG("kscreen-doctor -j failed (status %d)\n", status);
        g_free(out);
        return FALSE;
    }
    JsonParser *parser = json_parser_new();
    gboolean ok = json_parser_load_from_data(parser, out, -1, NULL);
    g_free(out);
    gchar *ipad_name = g_strconcat("Virtual-", name, NULL);
    gboolean have_main = FALSE;
    gint64 best = G_MAXINT64;
    *have_ipad = FALSE;
    JsonNode *root = ok ? json_parser_get_root(parser) : NULL;
    if (root && JSON_NODE_HOLDS_OBJECT(root) && json_object_has_member(json_node_get_object(root), "outputs")) {
        JsonArray *outs = json_object_get_array_member(json_node_get_object(root), "outputs");
        for (guint i = 0; i < json_array_get_length(outs); i++) {
            JsonObject *o = json_array_get_object_element(outs, i);
            const char *n = json_object_has_member(o, "name") ? json_object_get_string_member(o, "name") : "";
            /* KDE leaves "enabled" out for some virtual screens; only an explicit false means off. */
            if (json_object_has_member(o, "enabled") && !json_object_get_boolean_member(o, "enabled"))
                continue;
            Rect r;
            if (!output_rect(o, &r))
                continue;
            DBG("%s at %d,%d %dx%d\n", n, r.x, r.y, r.w, r.h);
            if (!strcmp(n, ipad_name)) {
                *ipad_r = r;
                *have_ipad = TRUE;
            } else if (!g_str_has_prefix(n, "Virtual-iPad")) {
                if (others) {
                    Screen sc = {.r = r};
                    g_strlcpy(sc.name, n, sizeof sc.name);
                    g_array_append_val(others, sc);
                }
                gint64 prio = json_object_has_member(o, "priority") ? json_object_get_int_member(o, "priority") : 99;
                if (prio < best) {
                    best = prio;
                    *main_r = r;
                    have_main = TRUE;
                }
            }
        }
    }
    g_free(ipad_name);
    g_object_unref(parser);
    return have_main;
}

gboolean placement_apply(const char *name)
{
    Rect m, ip;
    gboolean have_ipad;
    GArray *others = g_array_new(FALSE, FALSE, sizeof(Screen));
    if (!read_layout(name, &m, &ip, &have_ipad, others) || !have_ipad) {
        DBG("main or Virtual-%s not found\n", name);
        g_array_free(others, TRUE);
        return FALSE; /* not listed yet: the caller tries again shortly */
    }
    char side[8];
    int off;
    load(side, &off);
    int x, y;
    if (!strcmp(side, "left") || !strcmp(side, "right")) {
        off = CLAMP(off, 64 - ip.h, m.h - 64); /* keep at least 64 px of shared edge */
        x = !strcmp(side, "right") ? m.x + m.w : m.x - ip.w;
        y = m.y + off;
    } else {
        off = CLAMP(off, 64 - ip.w, m.w - 64);
        x = m.x + off;
        y = !strcmp(side, "below") ? m.y + m.h : m.y - ip.h;
    }
    if (ip.x == x && ip.y == y) {
        g_array_free(others, TRUE);
        return TRUE;
    }
    /* KDE takes no negative positions: for "left" or "above", move every screen over instead. */
    int dx = MAX(0, -x), dy = MAX(0, -y);
    GPtrArray *argv = g_ptr_array_new_with_free_func(g_free);
    g_ptr_array_add(argv, g_strdup("kscreen-doctor"));
    g_ptr_array_add(argv, g_strdup_printf("output.Virtual-%s.position.%d,%d", name, x + dx, y + dy));
    if (dx || dy)
        for (guint i = 0; i < others->len; i++) {
            Screen *sc = &g_array_index(others, Screen, i);
            g_ptr_array_add(argv, g_strdup_printf("output.%s.position.%d,%d", sc->name, sc->r.x + dx, sc->r.y + dy));
        }
    g_ptr_array_add(argv, NULL);
    gint status = 0;
    gboolean ok = g_spawn_sync(NULL, (gchar **)argv->pdata, NULL,
                               G_SPAWN_SEARCH_PATH | G_SPAWN_STDOUT_TO_DEV_NULL | G_SPAWN_STDERR_TO_DEV_NULL, NULL,
                               NULL, NULL, NULL, &status, NULL) &&
                  status == 0;
    g_printerr("ipad-monitor: placed the iPad screen %s%s the main screen (%d,%d)%s\n", side,
               (!strcmp(side, "left") || !strcmp(side, "right")) ? " of" : "", x + dx, y + dy,
               ok ? "" : ": kscreen-doctor failed");
    g_ptr_array_free(argv, TRUE);
    g_array_free(others, TRUE);
    return TRUE; /* tried: repeating would not help */
}

void placement_remember(const char *name)
{
    Rect m, ip;
    gboolean have_ipad;
    if (!read_layout(name, &m, &ip, &have_ipad, NULL) || !have_ipad)
        return;
    /* Only a spot where the screens share an edge counts; anything else is left as it was. */
    const char *side = NULL;
    int off = 0;
    gboolean rows = ip.y < m.y + m.h && ip.y + ip.h > m.y; /* overlap top to bottom */
    gboolean cols = ip.x < m.x + m.w && ip.x + ip.w > m.x; /* overlap left to right */
    if (rows && ip.x == m.x + m.w)
        side = "right", off = ip.y - m.y;
    else if (rows && ip.x + ip.w == m.x)
        side = "left", off = ip.y - m.y;
    else if (cols && ip.y == m.y + m.h)
        side = "below", off = ip.x - m.x;
    else if (cols && ip.y + ip.h == m.y)
        side = "above", off = ip.x - m.x;
    if (!side)
        return;
    char old_side[8];
    int old_off;
    load(old_side, &old_off);
    if (strcmp(old_side, side) || old_off != off) {
        save(side, off);
        g_printerr("ipad-monitor: remembered: %s%s the main screen, offset %d\n", side,
                   (!strcmp(side, "left") || !strcmp(side, "right")) ? " of" : "", off);
    }
}

gboolean placement_rect(const char *name, int *x, int *y, int *w, int *h)
{
    Rect m, ip;
    gboolean have_ipad;
    if (!read_layout(name, &m, &ip, &have_ipad, NULL) || !have_ipad)
        return FALSE;
    *x = ip.x, *y = ip.y, *w = ip.w, *h = ip.h;
    return TRUE;
}
