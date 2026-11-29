#ifndef IPM_PLACEMENT_H
#define IPM_PLACEMENT_H
#include <glib.h>

/* `name` is the virtual screen's name without KWin's "Virtual-" prefix. */
gboolean placement_apply(const char *name); /* FALSE: KDE doesn't list the screen yet */
void placement_remember(const char *name);  /* saves where it is if it touches the main screen */
/* Where the screen is on the desktop, in logical pixels (for touch input). FALSE if KDE doesn't list it. */
gboolean placement_rect(const char *name, int *x, int *y, int *w, int *h);

#endif
