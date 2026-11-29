// Test app: a full-screen page with an animated bar and a frame counter.
// Proves the 32-bit build, install and launch work on the iPad mini 1 (iOS 9.3.5).
#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>

@interface TestView : UIView
@end

@implementation TestView {
    CADisplayLink *_link;
    UIView *_bar;
    UILabel *_title, *_info;
    CFTimeInterval _start, _last;
    int _frames;
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = [UIColor whiteColor];
        UIColor *green = [UIColor colorWithRed:0.18 green:0.42 blue:0.25 alpha:1];
        _title = [UILabel new];
        _title.text = @"1st Gen IPad Mini Monitor";
        _title.font = [UIFont systemFontOfSize:40 weight:UIFontWeightLight];
        _title.textColor = green;
        _title.textAlignment = NSTextAlignmentCenter;
        _info = [UILabel new];
        _info.font = [UIFont monospacedDigitSystemFontOfSize:20 weight:UIFontWeightRegular];
        _info.textColor = [UIColor grayColor];
        _info.textAlignment = NSTextAlignmentCenter;
        _bar = [UIView new];
        _bar.backgroundColor = green;
        [self addSubview:_title];
        [self addSubview:_info];
        [self addSubview:_bar];
        _link = [CADisplayLink displayLinkWithTarget:self selector:@selector(tick:)];
        [_link addToRunLoop:[NSRunLoop mainRunLoop] forMode:NSRunLoopCommonModes];
    }
    return self;
}

- (void)layoutSubviews {
    CGRect b = self.bounds;
    _title.frame = CGRectMake(0, b.size.height / 2 - 70, b.size.width, 60);
    _info.frame = CGRectMake(0, b.size.height / 2 + 10, b.size.width, 30);
}

- (void)tick:(CADisplayLink *)link {
    if (_start == 0) _start = _last = link.timestamp;
    _frames++;
    CGRect b = self.bounds;
    CGFloat w = 120, t = fmod(link.timestamp - _start, 2.0) / 2.0;
    _bar.frame = CGRectMake(t * (b.size.width + w) - w, b.size.height - 40, w, 12);
    if (link.timestamp - _last >= 1.0) {
        CGFloat s = UIScreen.mainScreen.scale;
        _info.text = [NSString stringWithFormat:@"%.0f x %.0f px   %d fps   iOS %@", b.size.width * s,
                      b.size.height * s, _frames, UIDevice.currentDevice.systemVersion];
        _frames = 0;
        _last = link.timestamp;
    }
}
@end

@interface RootController : UIViewController
@end

@implementation RootController
- (void)loadView { self.view = [TestView new]; }
- (BOOL)prefersStatusBarHidden { return YES; }
- (UIInterfaceOrientationMask)supportedInterfaceOrientations { return UIInterfaceOrientationMaskAll; }
@end

@interface AppDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow *window;
@end

@implementation AppDelegate
- (BOOL)application:(UIApplication *)app didFinishLaunchingWithOptions:(NSDictionary *)options {
    app.idleTimerDisabled = YES;
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [RootController new];
    [self.window makeKeyAndVisible];
    return YES;
}
@end

int main(int argc, char *argv[]) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass([AppDelegate class]));
    }
}
