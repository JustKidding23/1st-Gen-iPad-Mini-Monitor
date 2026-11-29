#ifndef IPM_TOUCHSCREEN_H
#define IPM_TOUCHSCREEN_H
#include <glib.h>

typedef struct {
    int slot;      /* finger 0-9 */
    int down;      /* 1 touching, 0 lifted */
    int x, y;      /* 0..65535 across the iPad's screen */
} IpmTouch;

gboolean touchscreen_open(void);                       /* FALSE: no access to /dev/uinput */
void touchscreen_close(void);
gboolean touchscreen_active(void);
void touchscreen_update(const IpmTouch *touches, int n); /* the full set of fingers right now */
void touchscreen_map(const char *output);              /* KWin output name, e.g. "Virtual-iPad" */

#endif
