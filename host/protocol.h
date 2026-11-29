/*
 * Wire protocol between the PC (ipad-monitor-host) and the iPad app.
 *
 * The iPad app listens on IPM_PORT on its loopback interface; the PC connects to it over the
 * USB cable through usbmuxd. Plain TCP.
 *
 * Every message: [u8 type][u32 big-endian payload length][payload].
 * Message layout follows rsmagulov/ipad-linux-monitor (MIT), reduced to what this project uses.
 */
#ifndef IPM_PROTOCOL_H
#define IPM_PROTOCOL_H

#define IPM_PORT 27190
#define IPM_HDR_LEN 5
#define IPM_MAX_PAYLOAD (8u << 20)

enum {
    /* PC -> iPad */
    IPM_MSG_CONFIG = 1, /* u32 width, u32 height: pixels of the picture that follows */
    IPM_MSG_VIDEO = 2,  /* one H.264 access unit, Annex B */
    IPM_MSG_SET_60FPS = 3, /* u8 on: the constant-60-fps setting was changed on the PC (tray icon) */

    /* iPad -> PC */
    IPM_MSG_HELLO = 16,    /* u32 width, u32 height: the iPad's screen pixels as it is held now;
                              then optionally u8 flags (IPM_HELLO_*) */
    IPM_MSG_POINTER = 17,  /* u16 x, u16 y: move the cursor here (0..65535 across the iPad's screen) */
    IPM_MSG_BUTTON = 18,   /* u8 button (1 left, 3 right), u8 pressed (1) or released (0) */
    IPM_MSG_SCROLL = 19,   /* i16 dx, i16 dy: scroll, in tenths of a mouse-wheel notch (dy > 0 scrolls down) */
    IPM_MSG_KEYFRAME = 20, /* no payload: the decoder lost sync, send an IDR */
    IPM_MSG_TOUCH = 21,    /* u8 n, then n x (u8 finger 0-9, u8 down, u16 x, u16 y): every finger on the screen now
                              (touchscreen mode; a finger missing from the list was lifted) */
};

enum {
    IPM_HELLO_CLOCK_ONLY = 1, /* the iPad wants no screen: remove the virtual screen */
    IPM_HELLO_60FPS = 2,      /* send a steady 60 frames a second, even when nothing changes */
};

#endif
