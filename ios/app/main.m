// IPad Monitor: shows the picture the PC streams over USB.
// iPad mini 1, iOS 9.3.5, 32-bit. The PC connects through usbmuxd to IPM_PORT on loopback.
#import <AVFoundation/AVFoundation.h>
#import <CoreMedia/CoreMedia.h>
#import <UIKit/UIKit.h>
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
        uint32_t len;
        memcpy(&len, hdr + 1, 4);
        len = ntohl(len);
        if (len > IPM_MAX_PAYLOAD) return;
        NSMutableData *body = [NSMutableData dataWithLength:len];
        if (len && !readAll(c, body.mutableBytes, len)) return;
        if (hdr[0] == IPM_MSG_VIDEO) {
            dispatch_async(dispatch_get_main_queue(), ^{ [self.delegate linkVideo:body]; });
        }
    }
}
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
@end

@implementation RootController {
    VideoView *_video;
    UILabel *_waiting;
    H264Feeder *_feeder;
    Link *_link;
    CFTimeInterval _lastKeyRequest;
    ClockView *_clock;
    BOOL _streaming;  // the PC is sending a picture
    MenuView *_menu;
    ClockView *_previewClock; // the live preview inside the menu
}

static NSString *const kThemeKey = @"theme";
static NSString *const kHoursKey = @"hours";        // 12 (default) or 24
static NSString *const kClockTypeKey = @"clockType"; // 0 analogue (default), 1 digital
static NSString *const kClockOnlyKey = @"clockOnly"; // YES: the PC gets no screen, the clock stays up

static BOOL clockOnly(void) { return [NSUserDefaults.standardUserDefaults boolForKey:kClockOnlyKey]; }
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
    [root addSubview:_waiting];
    _clock = [ClockView new];
    _clock.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [root addSubview:_clock];
    self.view = root;
    [self loadSelectedTheme];
    _feeder = [[H264Feeder alloc] initWithLayer:_video.displayLayer];
    _link = [Link new];
    _link.delegate = self;
    [_link start];
}

- (void)viewDidLayoutSubviews {
    _video.frame = self.view.bounds;
    _waiting.frame = self.view.bounds;
    _clock.frame = self.view.bounds;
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
    NSDictionary *pick = [self selectedTheme];
    for (ClockView *c in @[_clock, _previewClock ?: _clock]) {
        c.hours = hoursSetting();
        if (pick) [c loadTheme:pick];
    }
    [self updateScreen];
}

// What the iPad shows: the PC picture while one arrives (and clock-only is off), otherwise the clock.
- (void)updateScreen {
    BOOL picture = _streaming && !clockOnly();
    _video.hidden = !picture;
    _clock.hidden = picture || !_clock.themeID;
    _waiting.hidden = picture || _clock.themeID != nil;
    [_clock setRunning:!_clock.hidden && !_menu];
}

#pragma mark Settings menu (hold three fingers for one second)

- (void)settingsGesture:(UILongPressGestureRecognizer *)g {
    if (g.state == UIGestureRecognizerStateBegan && !_menu) [self showSettings];
}

- (NSArray<MenuTab *> *)menuTabs {
    __weak RootController *me = self;
    NSUserDefaults *d = NSUserDefaults.standardUserDefaults;
    NSArray *themes = ClockThemes();
    NSMutableArray *names = [NSMutableArray array];
    NSInteger themeIndex = 0;
    for (NSUInteger i = 0; i < themes.count; i++) {
        [names addObject:themes[i][@"name"]];
        if ([themes[i][@"id"] isEqual:_clock.themeID]) themeIndex = (NSInteger)i;
    }
    (void)names;
    (void)themeIndex;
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
    MenuTab *plants = [MenuTab tab:@"leaf" title:@"Plants" items:@[
        [MenuItem note:@"Coming next: 15 houseplants in coloured sketch, pixel art and minimal styles, with pots, "
                        "variegation, layouts and plant of the day."],
    ]];
    MenuTab *colours = [MenuTab tab:@"palette" title:@"Colours" items:@[
        [MenuItem note:@"Coming next: background colours in whites, soft greens, warm and cool tones."],
    ]];
    MenuTab *screen = [MenuTab tab:@"screen" title:@"Screen" items:@[
        [MenuItem picker:@"Rotation" values:@[@"Turn with iPad", @"Landscape", @"Portrait"] index:rotationMode()
                 changed:^(NSInteger i) { [me setRotation:(RotationMode)i]; }],
        [MenuItem note:@"Coming next: brightness, dim on battery and night dimming."],
    ]];
    MenuTab *pc = [MenuTab tab:@"plug" title:@"PC" items:@[
        [MenuItem picker:@"Clock only" values:@[@"Off", @"On"] index:clockOnly() changed:^(NSInteger i) {
            [d setBool:i == 1 forKey:kClockOnlyKey];
            [me clockOnlyChanged];
        }],
        [MenuItem note:@"On: the PC stops using the iPad as a screen and the clock stays up."],
        [MenuItem button:@"Close app" action:^{ [me closeApp]; }],
        [MenuItem note:@"Closes the app so you can use the iPad. It comes back after a restart or when you "
                        "open Monitor again."],
    ]];
    return @[clock, plants, colours, screen, pc];
}

- (void)showSettings {
    _previewClock = [ClockView new];
    _previewClock.userInteractionEnabled = NO;
    _previewClock.hours = hoursSetting();
    if ([self selectedTheme]) [_previewClock loadTheme:[self selectedTheme]];
    [_previewClock setRunning:YES];
    _menu = [[MenuView alloc] initWithTabs:[self menuTabs] preview:_previewClock];
    __weak RootController *me = self;
    _menu.closed = ^{ [me menuClosed]; };
    _menu.shuffle = ^{ [me shuffle]; };
    _menu.frame = self.view.bounds;
    _menu.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    [self.view addSubview:_menu];
    [self updateScreen];
}

- (void)menuClosed {
    [_previewClock setRunning:NO];
    _previewClock = nil;
    _menu = nil;
    [self updateScreen];
}

// For now only the clock face; plants and colours join when they exist.
- (void)shuffle {
    // Nothing to shuffle until the plant scene exists; the theme is fixed to pixel art for now.
    [_menu reloadTabs:[self menuTabs]];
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

// Closes the app and tells the keeper to leave it closed until the iPad restarts.
- (void)closeApp {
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
    p[8] = clockOnly() ? IPM_HELLO_CLOCK_ONLY : 0;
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
    clearState(); // opened again: the keeper looks after it again
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [RootController new];
    [self.window makeKeyAndVisible];
    return YES;
}

// Home was pressed (or another app opened): the keeper brings the monitor back.
- (void)applicationDidEnterBackground:(UIApplication *)app { writeState(@"background"); }
- (void)applicationDidBecomeActive:(UIApplication *)app { clearState(); }
@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([AppDelegate class]));
    }
}
