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
    IPM_MSG_KEYFRAME = 20, /* no payload: the decoder lost sync, send an IDR */
};

enum {
    IPM_HELLO_CLOCK_ONLY = 1, /* the iPad wants no screen: remove the virtual screen */
    IPM_HELLO_60FPS = 2,      /* send a steady 60 frames a second, even when nothing changes */
};

#endif
