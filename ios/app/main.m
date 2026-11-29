// IPad Monitor: shows the picture the PC streams over USB.
// iPad mini 1, iOS 9.3.5, 32-bit. The PC connects through usbmuxd to IPM_PORT on loopback.
#import <AVFoundation/AVFoundation.h>
#import <CoreMedia/CoreMedia.h>
#import <UIKit/UIKit.h>
#import <UIKit/UIGestureRecognizerSubclass.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <unistd.h>

#include "../../host/protocol.h"
#import "ClockView.h"
#import "MenuView.h"
#import "SceneView.h"

// The lite build (scripts/build-ios.sh --lite): no plants, clocks or themes. When the PC isn't sending a picture
// the screen is black with the backlight turned down.
#ifdef IPM_LITE
static const BOOL kLite = YES;
#else
static const BOOL kLite = NO;
#endif

#pragma mark - Video view

@interface VideoView : UIView
@property(nonatomic, readonly) AVSampleBufferDisplayLayer *displayLayer;
@end

@implementation VideoView
+ (Class)layerClass { return [AVSampleBufferDisplayLayer class]; }
- (AVSampleBufferDisplayLayer *)displayLayer { return (AVSampleBufferDisplayLayer *)self.layer; }
@end

#pragma mark - H.264 Annex B -> CMSampleBuffer
// Adapted from rsmagulov/ipad-linux-monitor (MIT).

@interface H264Feeder : NSObject
- (instancetype)initWithLayer:(AVSampleBufferDisplayLayer *)layer;
- (BOOL)feedAnnexB:(const uint8_t *)data length:(size_t)len; // NO: needs a keyframe
- (void)reset;
@end

@implementation H264Feeder {
    AVSampleBufferDisplayLayer *_layer;
    CMVideoFormatDescriptionRef _format;
    NSData *_sps, *_pps;
    BOOL _waitingForIDR;
}

- (instancetype)initWithLayer:(AVSampleBufferDisplayLayer *)layer {
    if ((self = [super init])) {
        _layer = layer;
        _waitingForIDR = YES;
    }
    return self;
}

- (void)dealloc {
    if (_format) CFRelease(_format);
}

- (void)reset {
    _waitingForIDR = YES;
    [_layer flush];
}

static void forEachNAL(const uint8_t *d, size_t len, void (^block)(const uint8_t *nal, size_t n)) {
    size_t i = 0, start = SIZE_MAX;
    while (i + 3 <= len) {
        if (d[i] == 0 && d[i + 1] == 0 && d[i + 2] == 1) {
            if (start != SIZE_MAX) {
                size_t end = i;
                while (end > start && d[end - 1] == 0) end--;
                block(d + start, end - start);
            }
            i += 3;
            start = i;
        } else {
            i++;
        }
    }
    if (start != SIZE_MAX && start < len) block(d + start, len - start);
}

- (BOOL)feedAnnexB:(const uint8_t *)data length:(size_t)len {
    __block NSData *sps = nil, *pps = nil;
    __block BOOL idr = NO;
    uint8_t *mem = malloc(len + len / 4 + 4);
    if (!mem) return NO;
    __block size_t used = 0;
    forEachNAL(data, len, ^(const uint8_t *nal, size_t n) {
        if (n == 0) return;
        int type = nal[0] & 0x1f;
        if (type == 7) {
            sps = [NSData dataWithBytes:nal length:n];
        } else if (type == 8) {
            pps = [NSData dataWithBytes:nal length:n];
        } else if (type == 1 || type == 5) {
            if (type == 5) idr = YES;
            uint32_t be = htonl((uint32_t)n);
            memcpy(mem + used, &be, 4);
            memcpy(mem + used + 4, nal, n);
            used += 4 + n;
        }
    });

    if (sps && pps && (!_format || ![sps isEqualToData:_sps] || ![pps isEqualToData:_pps])) {
        const uint8_t *sets[2] = {sps.bytes, pps.bytes};
        size_t sizes[2] = {sps.length, pps.length};
        CMVideoFormatDescriptionRef fmt = NULL;
        if (CMVideoFormatDescriptionCreateFromH264ParameterSets(NULL, 2, sets, sizes, 4, &fmt) != noErr) {
            free(mem);
            return NO;
        }
        if (_format) CFRelease(_format);
        _format = fmt;
        _sps = sps;
        _pps = pps;
    }
    if (!used) {
        free(mem);
        return YES;
    }
    if (_waitingForIDR) {
        if (!idr || !_format) {
            free(mem);
            return NO;
        }
        _waitingForIDR = NO;
    }
    if (_layer.status == AVQueuedSampleBufferRenderingStatusFailed || !_layer.readyForMoreMediaData) {
        [self reset];
        free(mem);
        return NO;
    }
    CMBlockBufferRef block = NULL;
    if (CMBlockBufferCreateWithMemoryBlock(NULL, mem, used, kCFAllocatorMalloc, NULL, 0, used, 0, &block) != noErr) {
        free(mem);
        return NO;
    }
    CMSampleBufferRef sample = NULL;
    size_t sampleSize = used;
    OSStatus st = CMSampleBufferCreateReady(NULL, block, _format, 1, 0, NULL, 1, &sampleSize, &sample);
    CFRelease(block);
    if (st != noErr) return NO;
    CFArrayRef attachments = CMSampleBufferGetSampleAttachmentsArray(sample, YES);
    CFMutableDictionaryRef dict = (CFMutableDictionaryRef)CFArrayGetValueAtIndex(attachments, 0);
    CFDictionarySetValue(dict, kCMSampleAttachmentKey_DisplayImmediately, kCFBooleanTrue);
    [_layer enqueueSampleBuffer:sample];
    CFRelease(sample);
    return YES;
}
@end

#pragma mark - Connection from the PC

@protocol LinkDelegate
- (void)linkConnected;
- (void)linkDisconnected;
- (void)linkVideo:(NSData *)au;
- (void)linkSet60fps:(BOOL)on;
@end

@interface Link : NSObject
@property(nonatomic, weak) id<LinkDelegate> delegate;
- (void)start;
- (void)sendType:(uint8_t)type payload:(NSData *)payload;
@end

@implementation Link {
    int _client;
    NSLock *_sendLock;
}

- (instancetype)init {
    if ((self = [super init])) {
        _client = -1;
        _sendLock = [NSLock new];
    }
    return self;
}

static BOOL readAll(int fd, void *buf, size_t len) {
    uint8_t *p = buf;
    while (len) {
        ssize_t n = recv(fd, p, len, 0);
        if (n <= 0) return NO;
        p += n;
        len -= (size_t)n;
    }
    return YES;
}

static BOOL writeAll(int fd, const void *buf, size_t len) {
    const uint8_t *p = buf;
    while (len) {
        ssize_t n = send(fd, p, len, 0);
        if (n <= 0) return NO;
        p += n;
        len -= (size_t)n;
    }
    return YES;
}

- (void)sendType:(uint8_t)type payload:(NSData *)payload {
    [_sendLock lock];
    if (_client >= 0) {
        uint8_t hdr[IPM_HDR_LEN] = {type};
        uint32_t be = htonl((uint32_t)payload.length);
        memcpy(hdr + 1, &be, 4);
        if (writeAll(_client, hdr, sizeof hdr) && payload.length) writeAll(_client, payload.bytes, payload.length);
    }
    [_sendLock unlock];
}

- (void)start {
    [NSThread detachNewThreadSelector:@selector(serve) toTarget:self withObject:nil];
}

- (void)serve {
    int srv = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in addr = {.sin_len = sizeof addr, .sin_family = AF_INET, .sin_port = htons(IPM_PORT)};
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (bind(srv, (struct sockaddr *)&addr, sizeof addr) < 0 || listen(srv, 1) < 0) {
        NSLog(@"ipad-monitor: cannot listen on port %d", IPM_PORT);
        return;
    }
    for (;;) {
        int c = accept(srv, NULL, NULL);
        if (c < 0) continue;
        setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        setsockopt(c, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
        [_sendLock lock];
        _client = c;
        [_sendLock unlock];
        dispatch_async(dispatch_get_main_queue(), ^{ [self.delegate linkConnected]; });
        [self readFrom:c];
        [_sendLock lock];
        close(c);
        _client = -1;
        [_sendLock unlock];
        dispatch_async(dispatch_get_main_queue(), ^{ [self.delegate linkDisconnected]; });
    }
}

- (void)readFrom:(int)c {
    uint8_t hdr[IPM_HDR_LEN];
    while (readAll(c, hdr, sizeof hdr)) {
        // This thread never returns to a run loop, so without a pool here every frame stays in memory until iOS
        // kills the app (about 2 minutes at 20 Mbit/s).
        @autoreleasepool {
            uint32_t len;
            memcpy(&len, hdr + 1, 4);
            len = ntohl(len);
            if (len > IPM_MAX_PAYLOAD) return;
            NSMutableData *body = [NSMutableData dataWithLength:len];
            if (len && !readAll(c, body.mutableBytes, len)) return;
            if (hdr[0] == IPM_MSG_VIDEO) {
                dispatch_async(dispatch_get_main_queue(), ^{ [self.delegate linkVideo:body]; });
            } else if (hdr[0] == IPM_MSG_SET_60FPS && len >= 1) {
                BOOL on = ((const uint8_t *)body.bytes)[0] != 0;
                dispatch_async(dispatch_get_main_queue(), ^{ [self.delegate linkSet60fps:on]; });
            }
        }
    }
}
@end

#pragma mark - Touch input

// Over the PC picture: touch works like a mouse. Touch moves the cursor there; a tap clicks; moving while touching
// drags (left button held); holding still for about half a second right-clicks; two fingers scroll (the content
// follows the fingers). Three fingers are the settings gesture, so they cancel whatever was going on.
typedef NS_ENUM(NSInteger, TouchState) { TouchIdle, TouchPending, TouchDragging, TouchScrolling, TouchDone };

@interface TouchPad : UIView
@property(nonatomic, copy) void (^send)(uint8_t type, NSData *payload);
@property(nonatomic) BOOL touchscreen;   // YES: send every finger (the PC has a real touchscreen); NO: mouse
@end

@implementation TouchPad {
    NSMutableDictionary<NSValue *, NSNumber *> *_slots;   // finger -> 0..9 (touchscreen mode)
    BOOL _blocked;                                        // three fingers: ignore until all are lifted
    TouchState _state;
    CGPoint _start, _scrollLast;
    CGFloat _scrollRestX, _scrollRestY;
    NSTimer *_hold;
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) self.multipleTouchEnabled = YES;
    return self;
}

- (void)pointerAt:(CGPoint)p {
    CGSize s = self.bounds.size;
    uint16_t v[2] = {htons((uint16_t)(MAX(0, MIN(1, p.x / s.width)) * 65535)),
                     htons((uint16_t)(MAX(0, MIN(1, p.y / s.height)) * 65535))};
    self.send(IPM_MSG_POINTER, [NSData dataWithBytes:v length:sizeof v]);
}

- (void)button:(uint8_t)b pressed:(BOOL)down {
    uint8_t v[2] = {b, down ? 1 : 0};
    self.send(IPM_MSG_BUTTON, [NSData dataWithBytes:v length:sizeof v]);
}

- (void)scrollX:(CGFloat)dx y:(CGFloat)dy {
    // 24 points of finger travel = one wheel notch; sent in tenths of a notch
    _scrollRestX += -dx / 2.4;
    _scrollRestY += -dy / 2.4;
    int16_t tx = (int16_t)_scrollRestX, ty = (int16_t)_scrollRestY;
    if (!tx && !ty) return;
    _scrollRestX -= tx;
    _scrollRestY -= ty;
    int16_t v[2] = {(int16_t)htons((uint16_t)tx), (int16_t)htons((uint16_t)ty)};
    self.send(IPM_MSG_SCROLL, [NSData dataWithBytes:v length:sizeof v]);
}

static CGPoint centroid(NSSet<UITouch *> *touches, UIView *v) {
    CGPoint c = CGPointZero;
    for (UITouch *t in touches) {
        CGPoint p = [t locationInView:v];
        c.x += p.x / touches.count;
        c.y += p.y / touches.count;
    }
    return c;
}

- (NSSet<UITouch *> *)down:(UIEvent *)event {
    NSMutableSet *set = [NSMutableSet set];
    for (UITouch *t in [event touchesForView:self])
        if (t.phase != UITouchPhaseEnded && t.phase != UITouchPhaseCancelled) [set addObject:t];
    return set;
}

- (void)stopHold {
    [_hold invalidate];
    _hold = nil;
}

- (void)reset {
    [self stopHold];
    if (_state == TouchDragging) [self button:1 pressed:NO];
    _state = TouchIdle;
}

#pragma mark Touchscreen mode

// Sends every finger on the screen now (IPM_MSG_TOUCH); a finger missing from the list has been lifted.
- (void)sendFingers:(UIEvent *)event {
    if (!_slots) _slots = [NSMutableDictionary dictionary];
    NSSet *down = [self down:event];
    if (down.count >= 3) _blocked = YES;   // the settings gesture: lift everything on the PC
    if (_blocked) {
        [_slots removeAllObjects];
        uint8_t none = 0;
        self.send(IPM_MSG_TOUCH, [NSData dataWithBytes:&none length:1]);
        if (down.count == 0) _blocked = NO;
        return;
    }
    for (NSValue *k in _slots.allKeys) {   // forget lifted fingers
        BOOL still = NO;
        for (UITouch *t in down)
            if ([k isEqual:[NSValue valueWithNonretainedObject:t]]) still = YES;
        if (!still) [_slots removeObjectForKey:k];
    }
    NSMutableData *msg = [NSMutableData dataWithLength:1];
    CGSize s = self.bounds.size;
    uint8_t n = 0;
    for (UITouch *t in down) {
        NSValue *k = [NSValue valueWithNonretainedObject:t];
        if (!_slots[k]) {
            for (int slot = 0; slot < 10; slot++)
                if (![_slots.allValues containsObject:@(slot)]) {
                    _slots[k] = @(slot);
                    break;
                }
        }
        if (!_slots[k]) continue;   // more than ten fingers
        CGPoint p = [t locationInView:self];
        uint16_t x = (uint16_t)(MAX(0, MIN(1, p.x / s.width)) * 65535);
        uint16_t y = (uint16_t)(MAX(0, MIN(1, p.y / s.height)) * 65535);
        uint8_t rec[6] = {(uint8_t)_slots[k].intValue, 1, x >> 8, x & 255, y >> 8, y & 255};
        [msg appendBytes:rec length:6];
        n++;
    }
    ((uint8_t *)msg.mutableBytes)[0] = n;
    self.send(IPM_MSG_TOUCH, msg);
}

#pragma mark Touch events

- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if (self.touchscreen) {
        [self sendFingers:event];
        return;
    }
    NSSet *down = [self down:event];
    if (down.count >= 3) {               // the settings gesture
        [self reset];
        _state = TouchDone;
    } else if (down.count == 2) {
        [self reset];
        _state = TouchScrolling;
        _scrollLast = centroid(down, self);
        _scrollRestX = _scrollRestY = 0;
    } else if (down.count == 1 && _state == TouchIdle) {
        _start = [touches.anyObject locationInView:self];
        [self pointerAt:_start];
        _state = TouchPending;
        _hold = [NSTimer scheduledTimerWithTimeInterval:0.55 target:self selector:@selector(held) userInfo:nil
                                                repeats:NO];
    }
}

- (void)held {
    _hold = nil;
    if (_state != TouchPending) return;
    [self button:3 pressed:YES];         // long press: right click
    [self button:3 pressed:NO];
    _state = TouchDone;
}

- (void)touchesMoved:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if (self.touchscreen) {
        [self sendFingers:event];
        return;
    }
    NSSet *down = [self down:event];
    if (_state == TouchScrolling && down.count >= 2) {
        CGPoint c = centroid(down, self);
        [self scrollX:c.x - _scrollLast.x y:c.y - _scrollLast.y];
        _scrollLast = c;
        return;
    }
    if (down.count != 1) return;
    CGPoint p = [down.anyObject locationInView:self];
    if (_state == TouchPending && hypot(p.x - _start.x, p.y - _start.y) > 8) {
        [self stopHold];
        [self button:1 pressed:YES];     // moved: start dragging from where the finger came down
        _state = TouchDragging;
    }
    if (_state == TouchDragging) [self pointerAt:p];
}

- (void)touchesEnded:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if (self.touchscreen) {
        [self sendFingers:event];
        return;
    }
    if ([self down:event].count > 0) return;   // wait for the last finger
    if (_state == TouchPending) {
        [self stopHold];
        [self button:1 pressed:YES];     // tap: click
        [self button:1 pressed:NO];
        _state = TouchIdle;
    }
    [self reset];
}

- (void)touchesCancelled:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if (self.touchscreen) {
        [_slots removeAllObjects];
        uint8_t none = 0;
        self.send(IPM_MSG_TOUCH, [NSData dataWithBytes:&none length:1]);
        return;
    }
    [self reset];
}
@end

#pragma mark - Activity

// Notes every touch without getting in the way of other gestures or views.
@interface ActivityRecognizer : UIGestureRecognizer
@property(nonatomic, copy) void (^touched)(void);
@end

@implementation ActivityRecognizer
- (instancetype)initWithTarget:(id)target action:(SEL)action {
    if ((self = [super initWithTarget:target action:action])) {
        self.cancelsTouchesInView = NO;
        self.delaysTouchesBegan = NO;
        self.delaysTouchesEnded = NO;
    }
    return self;
}
- (void)touchesBegan:(NSSet<UITouch *> *)touches withEvent:(UIEvent *)event {
    if (self.touched) self.touched();
    self.state = UIGestureRecognizerStateFailed;
}
- (BOOL)canPreventGestureRecognizer:(UIGestureRecognizer *)other { return NO; }
- (BOOL)canBePreventedByGestureRecognizer:(UIGestureRecognizer *)other { return NO; }
@end

#pragma mark - Keeper state

// The keeper (ios/keeper) reads this file: "background" = bring the app back now,
// "paused <boot time>" = leave it closed until the iPad restarts. No file = normal.
static NSString *const kStatePath = @"/var/mobile/Library/IPadMonitor/state";

static void writeState(NSString *state) {
    mkdir("/var/mobile/Library/IPadMonitor", 0755);
    [state writeToFile:kStatePath atomically:YES encoding:NSUTF8StringEncoding error:nil];
}

static void clearState(void) {
    [NSFileManager.defaultManager removeItemAtPath:kStatePath error:nil];
}

static long bootTime(void) {
    struct timeval tv = {0};
    size_t len = sizeof tv;
    return sysctlbyname("kern.boottime", &tv, &len, NULL, 0) == 0 ? (long)tv.tv_sec : 0;
}

#pragma mark - Settings

typedef NS_ENUM(NSInteger, RotationMode) { RotationAuto = 0, RotationLandscape = 1, RotationPortrait = 2 };
static NSString *const kRotationKey = @"rotation";

static RotationMode rotationMode(void) {
    return (RotationMode)[NSUserDefaults.standardUserDefaults integerForKey:kRotationKey];
}

#pragma mark - Screen

@interface RootController : UIViewController <LinkDelegate>
- (void)applyBrightness;
- (void)restoreNormalBrightness;
@end

@implementation RootController {
    VideoView *_video;
    UILabel *_waiting;
    H264Feeder *_feeder;
    Link *_link;
    CFTimeInterval _lastKeyRequest;
    SceneView *_scene;        // the clock screen: plants, pots, clock
    TouchPad *_touch;         // over the PC picture: touch works like a mouse
    BOOL _streaming;  // the PC is sending a picture
    MenuView *_menu;
    SceneView *_previewScene; // the live preview inside the menu
    UIView *_blackout;        // covers everything on battery when "Dim on battery" is Black
    CGFloat _normalBrightness; // the iPad's own brightness when the app started (used for the PC picture)
    CFTimeInterval _lastActivity; // last touch (or power change): on battery the screen turns off after a while
    NSTimer *_brightnessTimer;
}

static NSString *const kThemeKey = @"theme";
static NSString *const kHoursKey = @"hours";        // 12 (default) or 24
static NSString *const kClockTypeKey = @"clockType"; // 0 analogue (default), 1 digital
static NSString *const kClockOnlyKey = @"clockOnly"; // YES: the PC gets no screen, the clock stays up
static NSString *const kFps60Key = @"fps60";         // YES: the PC sends a steady 60 frames a second
static NSString *const kTouchModeKey = @"touchMode"; // 0 touchscreen (default), 1 like a mouse

static BOOL clockOnly(void) { return [NSUserDefaults.standardUserDefaults boolForKey:kClockOnlyKey]; }

// Brightness settings for the clock screen.
static NSString *const kBrightnessKey = @"brightness";   // 0 low, 1 medium, 2 high (default), 3 max
static NSString *const kBatteryDimKey = @"batteryDim";   // 0 off, 1 dim (default), 2 black
static NSString *const kNightKey = @"night";             // night dimming on/off (default off)
static NSString *const kNightStartKey = @"nightStart";   // hour, default 22
static NSString *const kNightEndKey = @"nightEnd";       // hour, default 7
static NSString *const kBatteryOffKey = @"batteryOff";   // on battery, screen off after 5/10/15 (default)/30 min/never

static NSInteger setting(NSString *key, NSInteger fallback) {
    id v = [NSUserDefaults.standardUserDefaults objectForKey:key];
    return v ? [v integerValue] : fallback;
}

static BOOL isNight(void) {
    if (!setting(kNightKey, 0)) return NO;
    NSInteger h = [NSCalendar.currentCalendar component:NSCalendarUnitHour fromDate:[NSDate date]];
    NSInteger a = setting(kNightStartKey, 22), b = setting(kNightEndKey, 7);
    return a == b ? NO : a < b ? (h >= a && h < b) : (h >= a || h < b);
}

static NSString *hourName(NSInteger h, BOOL twentyFour) {
    if (twentyFour) return [NSString stringWithFormat:@"%02ld:00", (long)h];
    return [NSString stringWithFormat:@"%ld %@", (long)(h % 12 ?: 12), h < 12 ? @"AM" : @"PM"];
}
static NSInteger hoursSetting(void) {
    return [NSUserDefaults.standardUserDefaults integerForKey:kHoursKey] == 24 ? 24 : 12;
}

- (void)loadView {
    UIView *root = [UIView new];
    root.backgroundColor = [UIColor whiteColor];
    root.multipleTouchEnabled = YES; // the settings gesture needs three fingers
    UILongPressGestureRecognizer *hold =
        [[UILongPressGestureRecognizer alloc] initWithTarget:self action:@selector(settingsGesture:)];
    hold.numberOfTouchesRequired = 3;
    hold.minimumPressDuration = 1.0;
    [root addGestureRecognizer:hold];
    _video = [VideoView new];
    _video.displayLayer.videoGravity = AVLayerVideoGravityResizeAspect;
    _video.backgroundColor = [UIColor blackColor];
    _video.hidden = YES;
    _video.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _waiting = [UILabel new];
    _waiting.text = @"Waiting for the PC";
    _waiting.font = MenuFont(26, NO);
    _waiting.textColor = [UIColor colorWithRed:0.18 green:0.42 blue:0.25 alpha:1];
    _waiting.textAlignment = NSTextAlignmentCenter;
    _waiting.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [root addSubview:_video];
    _touch = [TouchPad new];
    _touch.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _touch.hidden = YES;
    [root addSubview:_touch];
    [root addSubview:_waiting];
    if (kLite) {
        root.backgroundColor = UIColor.blackColor;
    } else {
        _scene = [SceneView new];
        _scene.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        [root addSubview:_scene];
    }
    self.view = root;
    [self loadSelectedTheme];
    // the iPad's normal brightness, remembered across launches so a dimmed screen is never mistaken for it
    id savedNormal = [NSUserDefaults.standardUserDefaults objectForKey:@"normalBrightness"];
    _normalBrightness = savedNormal ? [savedNormal doubleValue] : UIScreen.mainScreen.brightness;
    if (!savedNormal) [NSUserDefaults.standardUserDefaults setDouble:_normalBrightness forKey:@"normalBrightness"];
    UIDevice.currentDevice.batteryMonitoringEnabled = YES;
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(powerChanged)
                                               name:UIDeviceBatteryStateDidChangeNotification object:nil];
    _lastActivity = CACurrentMediaTime();
    // Any touch counts as activity (and wakes a screen that turned off on battery).
    ActivityRecognizer *activity = [[ActivityRecognizer alloc] initWithTarget:nil action:nil];
    __weak RootController *weakMe = self;
    activity.touched = ^{ [weakMe touched]; };
    [self.view addGestureRecognizer:activity];
    // re-check now and then, for night dimming starting and ending
    _brightnessTimer = [NSTimer scheduledTimerWithTimeInterval:30 target:self selector:@selector(applyBrightness)
                                                      userInfo:nil repeats:YES];
    _feeder = [[H264Feeder alloc] initWithLayer:_video.displayLayer];
    __weak RootController *weakSelf = self;
    _touch.send = ^(uint8_t type, NSData *payload) {
        RootController *me = weakSelf;
        if (me) [me->_link sendType:type payload:payload];
    };
    _link = [Link new];
    _link.delegate = self;
    [_link start];
}

- (void)viewDidLayoutSubviews {
    _video.frame = self.view.bounds;
    _waiting.frame = self.view.bounds;
    _scene.frame = self.view.bounds;
    _touch.frame = self.view.bounds;
    _menu.frame = self.view.bounds;
}

- (BOOL)prefersStatusBarHidden { return YES; }
- (UIInterfaceOrientationMask)supportedInterfaceOrientations {
    switch (rotationMode()) {
    case RotationLandscape: return UIInterfaceOrientationMaskLandscape;
    case RotationPortrait: return UIInterfaceOrientationMaskPortrait | UIInterfaceOrientationMaskPortraitUpsideDown;
    default: return UIInterfaceOrientationMaskAll;
    }
}

#pragma mark Clock

- (NSDictionary *)selectedTheme {
    NSArray *themes = ClockThemes();
    // Pixel art is the only theme for now (sketch and minimal are paused): the clock type picks between the
    // pixel analogue (default) and pixel digital clocks.
    NSString *want = [NSUserDefaults.standardUserDefaults integerForKey:kClockTypeKey] == 1 ? @"pixel-fern"
                                                                                           : @"pixel-analogue";
    for (NSDictionary *t in themes)
        if ([t[@"id"] isEqual:want]) return t;
    return themes.firstObject;
}

- (void)loadSelectedTheme {
    if (kLite) {
        [self updateScreen];
        return;
    }
    NSDictionary *pick = [self selectedTheme];
    for (SceneView *scene in @[_scene, _previewScene ?: _scene]) {
        scene.clock.hours = hoursSetting();
        if (pick) [scene.clock loadTheme:pick];
        [scene reload];
    }
    [self updateScreen];
}

// What the iPad shows: the PC picture while one arrives (and clock-only is off), otherwise the plant scene.
- (void)updateScreen {
    BOOL picture = _streaming && !clockOnly();
    _video.hidden = !picture;
    _touch.hidden = !picture;
    _touch.touchscreen = setting(kTouchModeKey, 0) == 0;
    _scene.hidden = picture || !_scene.clock.themeID;
    _waiting.hidden = kLite || picture || _scene.clock.themeID != nil;
    [_scene setRunning:!_scene.hidden && !_menu];
    [self applyBrightness];
}

// The PC picture keeps the iPad's own brightness. The clock screen uses the Brightness setting, dimmed at night
// and when the iPad is on battery (or blacked out, if chosen). With the menu open everything is at normal brightness.
- (void)applyBrightness {
    BOOL picture = _streaming && !clockOnly();
    UIDeviceBatteryState battery = UIDevice.currentDevice.batteryState;
    BOOL onBattery = battery == UIDeviceBatteryStateUnplugged;
    // On battery (not charging from a PC or a charger), turn the screen off after a while without a touch.
    NSArray *offMinutes = @[@5, @10, @15, @30, @0];
    double offAfter = [offMinutes[MIN(MAX(setting(kBatteryOffKey, 2), 0), 4)] doubleValue] * 60;
    BOOL timedOut = onBattery && !picture && !_menu && offAfter > 0 && CACurrentMediaTime() - _lastActivity > offAfter;
    CGFloat level = _normalBrightness;
    BOOL black = NO;
    if (kLite && !picture && !_menu) {
        level = 0;   // lite: a black screen, backlight as low as it goes
    } else if (!picture && !_menu) {
        level = [@[@0.2, @0.45, @0.72, @1.0][MIN(MAX(setting(kBrightnessKey, 2), 0), 3)] doubleValue];
        if (isNight()) level = MIN(level, 0.08);
        NSInteger dim = setting(kBatteryDimKey, 1);
        if (onBattery && dim == 1) level = MIN(level, 0.05);
        if ((onBattery && dim == 2) || timedOut) {
            level = 0;
            black = YES;
        }
    }
    if (fabs(UIScreen.mainScreen.brightness - level) > 0.01) UIScreen.mainScreen.brightness = level;
    if (black && !_blackout) {
        _blackout = [[UIView alloc] initWithFrame:self.view.bounds];
        _blackout.backgroundColor = UIColor.blackColor;
        _blackout.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        _blackout.userInteractionEnabled = NO;
        [self.view insertSubview:_blackout belowSubview:_menu ?: self.view.subviews.lastObject];
        [self.view bringSubviewToFront:_blackout];
    } else if (!black && _blackout) {
        [_blackout removeFromSuperview];
        _blackout = nil;
    }
}

#pragma mark Settings menu (hold three fingers for one second)

- (void)settingsGesture:(UILongPressGestureRecognizer *)g {
    if (g.state == UIGestureRecognizerStateBegan && !_menu) [self showSettings];
}

// Saves scene settings and redraws both scenes; `rebuild` also refreshes the menu (for choices that change
// which other choices exist, like the number of plants or the pot style).
- (void)sceneChanged:(NSDictionary *)settings rebuild:(BOOL)rebuild {
    [SceneSettings save:settings];
    [_scene reload];
    [_previewScene reload];
    if (rebuild) [_menu reloadTabs:[self menuTabs]];
}

- (void)reloadMenu { [_menu reloadTabs:[self menuTabs]]; }
- (void)sendHello { [self sendHelloWithSize:self.view.bounds.size]; }

- (NSArray<MenuTab *> *)liteMenuTabs {
    __weak RootController *me = self;
    NSUserDefaults *d = NSUserDefaults.standardUserDefaults;
    return @[
        [MenuTab tab:@"screen" title:@"Screen" items:@[
            [MenuItem picker:@"Rotation" values:@[@"Turn with iPad", @"Landscape", @"Portrait"] index:rotationMode()
                     changed:^(NSInteger i) { [me setRotation:(RotationMode)i]; }],
            [MenuItem note:@"Monitor Lite: when the PC isn't sending a picture the screen stays black."],
        ]],
        [MenuTab tab:@"plug" title:@"PC" items:@[
            [MenuItem picker:@"Screen off" values:@[@"Off", @"On"] index:clockOnly() changed:^(NSInteger i) {
                [d setBool:i == 1 forKey:kClockOnlyKey];
                [me clockOnlyChanged];
            }],
            [MenuItem note:@"On: the PC stops using the iPad as a screen and it stays black."],
            [MenuItem picker:@"Constant 60 fps" values:@[@"Off", @"On"] index:[d boolForKey:kFps60Key]
                     changed:^(NSInteger i) {
                [d setBool:i == 1 forKey:kFps60Key];
                [me sendHello];
            }],
            [MenuItem picker:@"Touch" values:@[@"Touchscreen", @"Like a mouse"] index:setting(kTouchModeKey, 0)
                     changed:^(NSInteger i) {
                [d setInteger:i forKey:kTouchModeKey];
                [me updateScreen];
            }],
            [MenuItem button:@"Close app" action:^{ [me closeApp]; }],
        ]],
    ];
}

- (NSArray<MenuTab *> *)menuTabs {
    if (kLite) return [self liteMenuTabs];
    __weak RootController *me = self;
    NSUserDefaults *d = NSUserDefaults.standardUserDefaults;
    NSMutableDictionary *st = [SceneSettings load];
    PlantLibrary *lib = PlantLibrary.shared;

    MenuTab *clock = [MenuTab tab:@"clock" title:@"Clock" items:@[
        [MenuItem picker:@"Clock type" values:@[@"Analogue", @"Digital"] index:[d integerForKey:kClockTypeKey]
                 changed:^(NSInteger i) {
            [d setInteger:i forKey:kClockTypeKey];
            [me loadSelectedTheme];
        }],
        [MenuItem picker:@"Time format" values:@[@"12-hour", @"24-hour"] index:hoursSetting() == 24
                 changed:^(NSInteger i) {
            [d setInteger:i ? 24 : 12 forKey:kHoursKey];
            [me loadSelectedTheme];
        }],
    ]];

    NSInteger count = MIN(MAX([st[@"count"] integerValue], 1), 3);
    NSMutableArray *plantItems = [NSMutableArray array];
    [plantItems addObject:[MenuItem picker:@"Number of plants" values:@[@"1", @"2", @"3"] index:count - 1
                                   changed:^(NSInteger i) {
        st[@"count"] = @(i + 1);
        st[@"layout"] = @0;
        [me sceneChanged:st rebuild:YES];
    }]];
    [plantItems addObject:[MenuItem picker:@"Layout" values:[SceneSettings layoutNamesForCount:count]
                                     index:[st[@"layout"] integerValue] changed:^(NSInteger i) {
        st[@"layout"] = @(i);
        [me sceneChanged:st rebuild:NO];
    }]];
    NSMutableArray *names = [NSMutableArray array];
    for (NSString *sid in lib.speciesIDs) [names addObject:[lib species:sid][@"name"]];
    for (NSUInteger n = 0; n < (NSUInteger)count; n++) {
        NSMutableDictionary *slot = st[@"slots"][n];
        NSDictionary *sp = [lib species:slot[@"species"]];
        [plantItems addObject:[MenuItem note:[NSString stringWithFormat:@"- Plant %lu -", (unsigned long)n + 1]]];
        NSUInteger si = [lib.speciesIDs indexOfObject:slot[@"species"]];
        [plantItems addObject:[MenuItem picker:@"Plant" values:names index:si == NSNotFound ? 0 : (NSInteger)si
                                       changed:^(NSInteger i) {
            slot[@"species"] = lib.speciesIDs[i];
            [me sceneChanged:st rebuild:YES];
        }]];
        if (sp[@"variegated"] != [NSNull null]) {
            NSString *cultivar = [NSString stringWithFormat:@"'%@'", sp[@"variegated"]];
            [plantItems addObject:[MenuItem picker:@"Variegation" values:@[@"Plain", cultivar]
                                             index:[slot[@"variegated"] boolValue] changed:^(NSInteger i) {
                slot[@"variegated"] = @(i == 1);
                [me sceneChanged:st rebuild:NO];
            }]];
        }
        NSMutableArray *potNames = [NSMutableArray array];
        for (NSString *p in lib.potStyles) [potNames addObject:[PlantLibrary potName:p]];
        NSUInteger pi = [lib.potStyles indexOfObject:slot[@"pot"]];
        [plantItems addObject:[MenuItem picker:@"Pot" values:potNames index:pi == NSNotFound ? 0 : (NSInteger)pi
                                       changed:^(NSInteger i) {
            slot[@"pot"] = lib.potStyles[i];
            slot[@"colour"] = [lib coloursForPot:lib.potStyles[i]].firstObject;
            [me sceneChanged:st rebuild:YES];
        }]];
        NSArray *colours = [lib coloursForPot:slot[@"pot"]];
        NSMutableArray *colourNames = [NSMutableArray array], *colourHex = [NSMutableArray array];
        for (NSString *c in colours) {
            [colourNames addObject:c.capitalizedString];
            [colourHex addObject:[lib pot:slot[@"pot"] colour:c][@"hex"] ?: @"#cccccc"];
        }
        NSUInteger ci = [colours indexOfObject:slot[@"colour"]];
        [plantItems addObject:[MenuItem picker:@"Pot colour" values:colourNames swatches:colourHex
                                         index:ci == NSNotFound ? 0 : (NSInteger)ci changed:^(NSInteger i) {
            slot[@"colour"] = colours[i];
            [me sceneChanged:st rebuild:NO];
        }]];
        [plantItems addObject:[MenuItem picker:@"Plant of the day" values:@[@"Off", @"On"]
                                         index:[slot[@"daily"] boolValue] changed:^(NSInteger i) {
            slot[@"daily"] = @(i == 1);
            [me sceneChanged:st rebuild:NO];
        }]];
    }
    MenuTab *plants = [MenuTab tab:@"leaf" title:@"Plants" items:plantItems];

    NSMutableArray *bgNames = [NSMutableArray array], *bgHex = [NSMutableArray array];
    for (NSArray *b in SceneSettings.backgrounds) {
        [bgNames addObject:b[0]];
        [bgHex addObject:b[1]];
    }
    MenuTab *colours = [MenuTab tab:@"palette" title:@"Colours" items:@[
        [MenuItem picker:@"Background" values:bgNames swatches:bgHex index:[st[@"background"] integerValue]
                 changed:^(NSInteger i) {
            st[@"background"] = @(i);
            [me sceneChanged:st rebuild:NO];
        }],
    ]];
    MenuTab *screen = [MenuTab tab:@"screen" title:@"Screen" items:@[
        [MenuItem picker:@"Rotation" values:@[@"Turn with iPad", @"Landscape", @"Portrait"] index:rotationMode()
                 changed:^(NSInteger i) { [me setRotation:(RotationMode)i]; }],
        [MenuItem picker:@"Plant labels" values:@[@"None", @"Names", @"Names + care tip"]
                   index:[st[@"labels"] integerValue] changed:^(NSInteger i) {
            st[@"labels"] = @(i);
            [me sceneChanged:st rebuild:NO];
        }],
        [MenuItem picker:@"Gentle sway" values:@[@"Off", @"On"] index:[st[@"sway"] boolValue] changed:^(NSInteger i) {
            st[@"sway"] = @(i == 1);
            [me sceneChanged:st rebuild:NO];
        }],
    ]];
    NSMutableArray *screenItems = [screen.items mutableCopy];
    [screenItems insertObject:[MenuItem picker:@"Brightness" values:@[@"Low", @"Medium", @"High", @"Max"]
                                         index:setting(kBrightnessKey, 2) changed:^(NSInteger i) {
        [d setInteger:i forKey:kBrightnessKey];
        [me applyBrightness];
    }] atIndex:1];
    [screenItems insertObject:[MenuItem picker:@"Dim on battery" values:@[@"Off", @"Dim", @"Black"]
                                         index:setting(kBatteryDimKey, 1) changed:^(NSInteger i) {
        [d setInteger:i forKey:kBatteryDimKey];
        [me applyBrightness];
    }] atIndex:2];
    [screenItems insertObject:[MenuItem picker:@"Off on battery after" values:@[@"5 min", @"10 min", @"15 min",
                                                                             @"30 min", @"Never"]
                                         index:setting(kBatteryOffKey, 2) changed:^(NSInteger i) {
        [d setInteger:i forKey:kBatteryOffKey];
        [me applyBrightness];
    }] atIndex:3];
    [screenItems insertObject:[MenuItem picker:@"Night dimming" values:@[@"Off", @"On"] index:setting(kNightKey, 0)
                                       changed:^(NSInteger i) {
        [d setBool:i == 1 forKey:kNightKey];
        [me applyBrightness];
        [me reloadMenu];
    }] atIndex:4];
    if (setting(kNightKey, 0)) {
        NSMutableArray *hours = [NSMutableArray array];
        for (NSInteger h = 0; h < 24; h++) [hours addObject:hourName(h, hoursSetting() == 24)];
        [screenItems insertObject:[MenuItem picker:@"Night starts" values:hours index:setting(kNightStartKey, 22)
                                           changed:^(NSInteger i) {
            [d setInteger:i forKey:kNightStartKey];
            [me applyBrightness];
        }] atIndex:5];
        [screenItems insertObject:[MenuItem picker:@"Night ends" values:hours index:setting(kNightEndKey, 7)
                                           changed:^(NSInteger i) {
            [d setInteger:i forKey:kNightEndKey];
            [me applyBrightness];
        }] atIndex:6];
    }
    [screenItems addObject:[MenuItem note:@"Brightness is for the clock screen; the PC picture keeps the iPad's own "
                                           "brightness. On battery means the iPad isn't charging, for example when "
                                           "the PC's USB port turns off with the PC; on a charger it stays on. A tap "
                                           "wakes a screen that turned off."]];
    screen = [MenuTab tab:@"screen" title:@"Screen" items:screenItems];
    MenuTab *pc = [MenuTab tab:@"plug" title:@"PC" items:@[
        [MenuItem picker:@"Clock only" values:@[@"Off", @"On"] index:clockOnly() changed:^(NSInteger i) {
            [d setBool:i == 1 forKey:kClockOnlyKey];
            [me clockOnlyChanged];
        }],
        [MenuItem note:@"On: the PC stops using the iPad as a screen and the clock stays up."],
        [MenuItem picker:@"Constant 60 fps" values:@[@"Off", @"On"] index:[d boolForKey:kFps60Key]
                 changed:^(NSInteger i) {
            [d setBool:i == 1 forKey:kFps60Key];
            [me sendHello];
        }],
        [MenuItem note:@"On: the PC sends 60 frames a second all the time. Off: only when something changes, "
                        "which uses less of the PC. Also in the iPad Monitor tray icon on the PC."],
        [MenuItem picker:@"Touch" values:@[@"Touchscreen", @"Like a mouse"] index:setting(kTouchModeKey, 0)
             changed:^(NSInteger i) {
        [d setInteger:i forKey:kTouchModeKey];
        [me updateScreen];
    }],
        [MenuItem note:@"Touchscreen: the PC sees a real touchscreen (KDE: System Settings, Touchscreen). Like a "
                        "mouse: tap clicks, drag drags, hold right-clicks, two fingers scroll."],
        [MenuItem button:@"Close app" action:^{ [me closeApp]; }],
        [MenuItem note:@"Closes the app so you can use the iPad. It comes back after a restart or when you "
                        "open Monitor again."],
    ]];
    return @[clock, plants, colours, screen, pc];
}

- (void)showSettings {
    UIView *preview;
    if (kLite) {
        preview = [UIView new];
        preview.backgroundColor = UIColor.blackColor;
    } else {
        _previewScene = [SceneView new];
        _previewScene.userInteractionEnabled = NO;
        _previewScene.clock.hours = hoursSetting();
        if ([self selectedTheme]) [_previewScene.clock loadTheme:[self selectedTheme]];
        [_previewScene setRunning:YES];
        preview = _previewScene;
    }
    _menu = [[MenuView alloc] initWithTabs:[self menuTabs] preview:preview];
    __weak RootController *me = self;
    _menu.closed = ^{ [me menuClosed]; };
    if (!kLite) _menu.shuffle = ^{ [me shuffle]; };
    _menu.frame = self.view.bounds;
    _menu.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [self.view addSubview:_menu];
    [self updateScreen];
}

- (void)menuClosed {
    [_previewScene setRunning:NO];
    _menu = nil;
    [self applyBrightness];
    _previewScene = nil;
    _menu = nil;
    [self updateScreen];
}

// A random combination of everything in the scene (plants, pots, colours, layout).
- (void)shuffle {
    [self sceneChanged:[SceneSettings shuffled] rebuild:YES];
}

- (void)setRotation:(RotationMode)mode {
    [NSUserDefaults.standardUserDefaults setInteger:mode forKey:kRotationKey];
    UIInterfaceOrientation now = UIApplication.sharedApplication.statusBarOrientation;
    UIInterfaceOrientation want = now;
    if (mode == RotationLandscape && !UIInterfaceOrientationIsLandscape(now))
        want = UIInterfaceOrientationLandscapeLeft;
    else if (mode == RotationPortrait && !UIInterfaceOrientationIsPortrait(now))
        want = UIInterfaceOrientationPortrait;
    if (want != now) // iOS only re-checks the allowed orientations when the device "turns"
        [UIDevice.currentDevice setValue:@(want) forKey:@"orientation"];
    [UIViewController attemptRotationToDeviceOrientation];
}

- (void)clockOnlyChanged {
    [self sendHelloWithSize:self.view.bounds.size]; // tells the PC to remove or bring back its screen
    if (clockOnly()) [_feeder reset];
    [self updateScreen];
}

- (void)touched {
    BOOL wasOff = _blackout != nil;
    _lastActivity = CACurrentMediaTime();
    if (wasOff) [self applyBrightness];
}

- (void)powerChanged {
    _lastActivity = CACurrentMediaTime();   // the timeout starts when the power goes away
    [self applyBrightness];
}

- (void)restoreNormalBrightness {
    UIScreen.mainScreen.brightness = _normalBrightness;
    [_blackout removeFromSuperview];
    _blackout = nil;
}

// Closes the app and tells the keeper to leave it closed until the iPad restarts.
- (void)closeApp {
    [self restoreNormalBrightness];
    [NSUserDefaults.standardUserDefaults synchronize];
    writeState([NSString stringWithFormat:@"paused %ld", bootTime()]);
    exit(0);
}

#pragma mark Connection

// Tells the PC the screen size as the iPad is held now (the PC rebuilds its screen to match), and
// whether to have a screen at all (clock-only mode).
- (void)sendHelloWithSize:(CGSize)s {
    CGFloat k = UIScreen.mainScreen.scale;
    uint8_t p[9];
    uint32_t w = htonl((uint32_t)(s.width * k)), h = htonl((uint32_t)(s.height * k));
    memcpy(p, &w, 4);
    memcpy(p + 4, &h, 4);
    p[8] = (clockOnly() ? IPM_HELLO_CLOCK_ONLY : 0) |
           ([NSUserDefaults.standardUserDefaults boolForKey:kFps60Key] ? IPM_HELLO_60FPS : 0);
    [_link sendType:IPM_MSG_HELLO payload:[NSData dataWithBytes:p length:sizeof p]];
}

- (void)linkConnected {
    [_feeder reset];
    [self sendHelloWithSize:self.view.bounds.size];
}

- (void)viewWillTransitionToSize:(CGSize)size
       withTransitionCoordinator:(id<UIViewControllerTransitionCoordinator>)coordinator {
    [super viewWillTransitionToSize:size withTransitionCoordinator:coordinator];
    [self sendHelloWithSize:size];
}

// The PC's tray icon changed the 60 fps setting: save it and confirm with a new HELLO.
- (void)linkSet60fps:(BOOL)on {
    [NSUserDefaults.standardUserDefaults setBool:on forKey:kFps60Key];
    [self sendHelloWithSize:self.view.bounds.size];
    [self reloadMenu];
}

- (void)linkDisconnected {
    _streaming = NO;
    [_feeder reset];
    [self updateScreen];
}

- (void)linkVideo:(NSData *)au {
    if (clockOnly()) return;
    if ([_feeder feedAnnexB:au.bytes length:au.length]) {
        if (!_streaming) {
            _streaming = YES;
            [self updateScreen];
        }
        return;
    }
    CFTimeInterval now = CACurrentMediaTime();
    if (now - _lastKeyRequest > 0.5) {
        _lastKeyRequest = now;
        [_link sendType:IPM_MSG_KEYFRAME payload:nil];
    }
}
@end

#pragma mark - App

@interface AppDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation AppDelegate
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)options {
    app.idleTimerDisabled = YES;
    MenuRegisterFonts(); // Monocraft is also the digital clock's font
    [NSTimer scheduledTimerWithTimeInterval:1 target:self selector:@selector(checkSnapshotRequest) userInfo:nil
                                    repeats:YES];
    clearState(); // opened again: the keeper looks after it again
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [RootController new];
    [self.window makeKeyAndVisible];
    return YES;
}

// Debug: when /var/mobile/Library/IPadMonitor/snap-request exists, save a picture of the screen to snap.png
// next to it (for checking layouts over SSH). The PC picture itself doesn't show up in these snapshots.
- (void)checkSnapshotRequest {
    NSString *dir = @"/var/mobile/Library/IPadMonitor";
    NSString *req = [dir stringByAppendingPathComponent:@"snap-request"];
    if (![NSFileManager.defaultManager fileExistsAtPath:req]) return;
    // The request may hold JSON: {"size": [w, h], "scene": {scene settings}, "clockType": 0|1} to render a test
    // scene off screen instead of the screen itself.
    NSData *data = [NSData dataWithContentsOfFile:req];
    [NSFileManager.defaultManager removeItemAtPath:req error:nil];
    NSDictionary *spec = data.length ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
    UIImage *img;
    if ([spec isKindOfClass:NSDictionary.class]) {
        CGSize size = CGSizeMake([spec[@"size"][0] doubleValue] ?: 1024, [spec[@"size"][1] doubleValue] ?: 768);
        SceneView *scene = [[SceneView alloc] initWithFrame:CGRectMake(0, 0, size.width, size.height)];
        if (spec[@"clockType"]) [NSUserDefaults.standardUserDefaults setInteger:[spec[@"clockType"] integerValue]
                                                                         forKey:@"clockType"];
        NSString *theme = [NSUserDefaults.standardUserDefaults integerForKey:@"clockType"] == 1 ? @"pixel-fern"
                                                                                                : @"pixel-analogue";
        for (NSDictionary *t in ClockThemes())
            if ([t[@"id"] isEqual:theme]) [scene.clock loadTheme:t];
        NSMutableDictionary *st = [SceneSettings load];
        [st addEntriesFromDictionary:spec[@"scene"] ?: @{}];
        [scene reloadWithSettings:st];
        [scene layoutIfNeeded];
        [scene.clock layoutIfNeeded];
        UIGraphicsBeginImageContextWithOptions(size, YES, 1);
        [scene.layer renderInContext:UIGraphicsGetCurrentContext()];
        img = UIGraphicsGetImageFromCurrentImageContext();
        UIGraphicsEndImageContext();
    } else {
        UIGraphicsBeginImageContextWithOptions(self.window.bounds.size, YES, 1);
        [self.window drawViewHierarchyInRect:self.window.bounds afterScreenUpdates:YES];
        img = UIGraphicsGetImageFromCurrentImageContext();
        UIGraphicsEndImageContext();
    }
    [UIImagePNGRepresentation(img) writeToFile:[dir stringByAppendingPathComponent:@"snap.png"] atomically:YES];
}

// Home was pressed (or another app opened): the keeper brings the monitor back.
- (void)applicationDidEnterBackground:(UIApplication *)app { writeState(@"background"); }
- (void)applicationDidBecomeActive:(UIApplication *)app {
    clearState();
    [(RootController *)self.window.rootViewController applyBrightness];
}
// Leaving the app (Home, another app): put the iPad's own brightness back.
- (void)applicationWillResignActive:(UIApplication *)app {
    [(RootController *)self.window.rootViewController restoreNormalBrightness];
}
@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([AppDelegate class]));
    }
}
