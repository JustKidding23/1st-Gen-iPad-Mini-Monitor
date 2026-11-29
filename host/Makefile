# Builds the PC side. Needs: wayland, gstreamer (base, bad, va), libusbmuxd.
PKGS = wayland-client gstreamer-1.0 gstreamer-app-1.0 gstreamer-video-1.0 libusbmuxd-2.0 glib-2.0 json-glib-1.0 gio-2.0
CFLAGS ?= -O2 -g
CFLAGS += -Wall -Wextra -std=gnu11 $(shell pkg-config --cflags $(PKGS)) -I.
LDLIBS = $(shell pkg-config --libs $(PKGS))
PROTO = protocol/zkde-screencast-unstable-v1.xml

ipad-monitor-host: ipad-monitor-host.c placement.c placement.h tray.c tray.h zkde-screencast-unstable-v1-protocol.c zkde-screencast-unstable-v1-client-protocol.h protocol.h
	$(CC) $(CFLAGS) -o $@ ipad-monitor-host.c placement.c tray.c zkde-screencast-unstable-v1-protocol.c $(LDLIBS)

zkde-screencast-unstable-v1-client-protocol.h: $(PROTO)
	wayland-scanner client-header $< $@
zkde-screencast-unstable-v1-protocol.c: $(PROTO)
	wayland-scanner private-code $< $@

clean:
	rm -f ipad-monitor-host zkde-screencast-unstable-v1-*.[ch]
.PHONY: clean
