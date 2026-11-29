#ifndef IPM_TRAY_H
#define IPM_TRAY_H
#include <glib.h>

/* A KDE system tray icon (StatusNotifierItem with a dbusmenu menu): a "Constant 60 fps" checkbox and the
 * connection status. Shown while an iPad is connected, tucked away otherwise. */
typedef void (*TrayToggled)(gboolean fps60);

void tray_start(TrayToggled toggled);
void tray_update(gboolean connected, gboolean fps60);

#endif
