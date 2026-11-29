#import "ClockView.h"
#import <QuartzCore/QuartzCore.h>

NSString *ClockUserThemesPath(void) { return @"/var/mobile/Library/IPadMonitor/Themes"; }

// Themes in the app, then the user's own; a user theme with the same id replaces the built-in one.
NSArray<NSDictionary *> *ClockThemes(void) {
    NSMutableDictionary *byID = [NSMutableDictionary dictionary];
    NSArray *roots = @[[NSBundle.mainBundle.bundlePath stringByAppendingPathComponent:@"Themes"], ClockUserThemesPath()];
    for (NSString *root in roots) {
        for (NSString *tid in [NSFileManager.defaultManager contentsOfDirectoryAtPath:root error:nil]) {
            NSString *dir = [root stringByAppendingPathComponent:tid];
            NSData *data = [NSData dataWithContentsOfFile:[dir stringByAppendingPathComponent:@"theme.json"]];
            NSDictionary *t = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
            if (![t isKindOfClass:NSDictionary.class] || ![t[@"clock"] isKindOfClass:NSDictionary.class]) continue;
            byID[tid] = @{@"id": tid, @"name": [t[@"name"] description] ?: tid,
                          @"style": [t[@"style"] description] ?: @"", @"path": dir, @"json": t};
        }
    }
    return [byID.allValues sortedArrayUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) {
        return [a[@"name"] localizedCaseInsensitiveCompare:b[@"name"]];
    }];
}

static UIColor *colorFrom(id hex, UIColor *fallback) {
    if (![hex isKindOfClass:NSString.class] || [hex length] != 7 || ![hex hasPrefix:@"#"]) return fallback;
    unsigned v = 0;
    [[NSScanner scannerWithString:[hex substringFromIndex:1]] scanHexInt:&v];
    return [UIColor colorWithRed:((v >> 16) & 255) / 255.0 green:((v >> 8) & 255) / 255.0 blue:(v & 255) / 255.0 alpha:1];
}

static double num(id v, double fallback) { return [v respondsToSelector:@selector(doubleValue)] ? [v doubleValue] : fallback; }

@implementation ClockView {
    // (placement and sceneMode are set by the plant scene before loadTheme:)
    NSDictionary *_json;
    NSString *_dir;
    BOOL _pixelated, _analogue, _sweep, _twelve, _seconds;
    UIImageView *_bg;
    NSMutableArray<UIImageView *> *_art;
    // digital
    UILabel *_label;
    NSArray<UIImage *> *_glyphs; // 0-9 and ':'
    NSMutableArray<UIImageView *> *_digitViews;
    NSString *_text;
    // analogue
    UIImageView *_dial;
    NSMutableDictionary<NSString *, UIImageView *> *_hands;
    CADisplayLink *_link;
    NSTimer *_timer;
}

- (UIImage *)image:(id)name {
    if (![name isKindOfClass:NSString.class] || [name containsString:@"/"]) return nil;
    return [UIImage imageWithContentsOfFile:[_dir stringByAppendingPathComponent:name]];
}

- (UIImageView *)imageView:(UIImage *)img {
    UIImageView *v = [[UIImageView alloc] initWithImage:img];
    if (_pixelated) {
        v.layer.magnificationFilter = kCAFilterNearest;
        v.layer.minificationFilter = kCAFilterNearest;
    }
    [self addSubview:v];
    return v;
}

- (BOOL)loadTheme:(NSDictionary *)theme {
    for (UIView *v in self.subviews.copy) [v removeFromSuperview];
    _json = theme[@"json"];
    _dir = theme[@"path"];
    _themeID = theme[@"id"];
    NSDictionary *clock = _json[@"clock"];
    _pixelated = [_json[@"pixelated"] boolValue];
    _analogue = [clock[@"type"] isEqual:@"analogue"];
    _sweep = [clock[@"sweep"] boolValue];
    _twelve = (_hours ?: num(clock[@"hours"], 24)) == 12;
    _seconds = [clock[@"seconds"] boolValue];
    self.backgroundColor = _sceneMode ? UIColor.clearColor : colorFrom(_json[@"background"], UIColor.whiteColor);
    _bg = [self image:_json[@"background_image"]] ? [self imageView:[self image:_json[@"background_image"]]] : nil;
    _bg.contentMode = UIViewContentModeScaleAspectFill;
    _bg.clipsToBounds = YES;

    _art = [NSMutableArray array]; // one view per art entry of the larger layout; layout picks which show
    NSUInteger n = MAX([_json[@"landscape"][@"art"] count], [_json[@"portrait"][@"art"] count]);
    for (NSUInteger i = 0; i < n; i++) [_art addObject:[self imageView:nil]];

    _label = nil;
    _glyphs = nil;
    _digitViews = [NSMutableArray array];
    _dial = nil;
    _hands = [NSMutableDictionary dictionary];
    if (_analogue) {
        _dial = [self imageView:[self image:clock[@"dial"]]];
        for (NSString *k in @[@"hour", @"minute", @"second"]) {
            UIImage *img = [self image:clock[k][@"image"]];
            if (img) _hands[k] = [self imageView:img];
        }
    } else if ([self image:clock[@"digits"]]) {
        UIImage *sheet = [self image:clock[@"digits"]];
        CGFloat cw = sheet.size.width / 11;
        NSMutableArray *g = [NSMutableArray array];
        for (int i = 0; i < 11; i++) {
            CGImageRef c = CGImageCreateWithImageInRect(sheet.CGImage, CGRectMake(i * cw, 0, cw, sheet.size.height));
            [g addObject:[UIImage imageWithCGImage:c]];
            CGImageRelease(c);
        }
        _glyphs = g;
    } else {
        _label = [UILabel new];
        _label.textAlignment = NSTextAlignmentCenter;
        _label.textColor = colorFrom(clock[@"color"], UIColor.blackColor);
        [self addSubview:_label];
    }
    _text = nil;
    [self setNeedsLayout];
    [self tick];
    return YES;
}

- (NSDictionary *)layout {
    BOOL portrait = self.bounds.size.height > self.bounds.size.width;
    NSDictionary *l = _json[portrait ? @"portrait" : @"landscape"];
    return [l isKindOfClass:NSDictionary.class] ? l : _json[@"landscape"];
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGSize s = self.bounds.size;
    CGFloat shortSide = MIN(s.width, s.height);
    BOOL portrait = s.height > s.width;
    if (_bg) {
        UIImage *p = portrait ? [self image:_json[@"background_image_portrait"]] : nil;
        _bg.image = p ?: [self image:_json[@"background_image"]];
        _bg.frame = self.bounds;
    }
    NSArray *art = _sceneMode ? @[] : [self layout][@"art"];
    for (NSUInteger i = 0; i < _art.count; i++) {
        UIImageView *v = _art[i];
        NSDictionary *a = i < art.count ? art[i] : nil;
        v.image = [self image:a[@"image"]];
        v.hidden = !v.image;
        if (!v.image) continue;
        CGFloat h = num(a[@"size"], 0.3) * shortSide, w = v.image.size.width * h / v.image.size.height;
        v.bounds = CGRectMake(0, 0, w, h);
        v.center = CGPointMake(num(a[@"x"], 0.5) * s.width, num(a[@"y"], 0.5) * s.height);
    }
    NSDictionary *c = _placement ?: [self layout][@"clock"];
    CGPoint centre = CGPointMake(num(c[@"x"], 0.5) * s.width, num(c[@"y"], 0.5) * s.height);
    CGFloat size = num(c[@"size"], 0.3) * shortSide;
    if (_analogue && _dial.image) {
        CGFloat k = size / _dial.image.size.height;
        _dial.bounds = CGRectMake(0, 0, _dial.image.size.width * k, size);
        _dial.center = centre;
        for (NSString *name in _hands) {
            UIImageView *h = _hands[name];
            NSArray *pivot = _json[@"clock"][name][@"pivot"];
            h.transform = CGAffineTransformIdentity;
            h.layer.anchorPoint = CGPointMake(num(pivot.firstObject, 0.5), num(pivot.lastObject, 0.9));
            h.bounds = CGRectMake(0, 0, h.image.size.width * k, h.image.size.height * k);
            h.center = centre;
        }
    } else if (_label) {
        UIFont *probe = [UIFont fontWithName:_json[@"clock"][@"font"] size:100] ?: [UIFont systemFontOfSize:100
                                                                                                    weight:UIFontWeightUltraLight];
        CGFloat pt = size / MAX(probe.capHeight, 1) * 100; // digits are about cap height
        _label.font = [probe fontWithSize:pt];
        _label.bounds = CGRectMake(0, 0, s.width, pt * 1.3);
        _label.center = centre;
    }
    _text = nil; // re-place digits
    [self tick];
}

- (void)setPlacement:(NSDictionary *)placement {
    _placement = [placement copy];
    [self setNeedsLayout];
}

- (void)setRunning:(BOOL)running {
    [_timer invalidate];
    [_link invalidate];
    _timer = nil;
    _link = nil;
    if (!running) return;
    if (_analogue && _sweep) {
        _link = [CADisplayLink displayLinkWithTarget:self selector:@selector(tick)];
        _link.frameInterval = 2; // 30 updates a second is smooth enough for a second hand
        [_link addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    } else {
        _timer = [NSTimer timerWithTimeInterval:0.25 target:self selector:@selector(tick) userInfo:nil repeats:YES];
        [NSRunLoop.mainRunLoop addTimer:_timer forMode:NSRunLoopCommonModes];
    }
    [self tick];
}

- (void)tick {
    NSDate *now = [NSDate date];
    NSDateComponents *t = [NSCalendar.currentCalendar components:NSCalendarUnitHour | NSCalendarUnitMinute |
                                                                 NSCalendarUnitSecond fromDate:now];
    double frac = now.timeIntervalSince1970 - floor(now.timeIntervalSince1970);
    if (_analogue) {
        double sec = t.second + (_sweep ? frac : 0);
        double minute = t.minute + sec / 60, hour = (t.hour % 12) + minute / 60;
        NSDictionary *angles = @{@"hour": @(hour / 12), @"minute": @(minute / 60), @"second": @(sec / 60)};
        for (NSString *name in _hands)
            _hands[name].transform = CGAffineTransformMakeRotation([angles[name] doubleValue] * 2 * M_PI);
        return;
    }
    NSInteger h = _twelve ? (t.hour % 12 ?: 12) : t.hour;
    NSString *text = _twelve ? [NSString stringWithFormat:@"%ld:%02ld", (long)h, (long)t.minute]
                             : [NSString stringWithFormat:@"%02ld:%02ld", (long)h, (long)t.minute];
    if (_seconds) text = [text stringByAppendingFormat:@":%02ld", (long)t.second];
    if ([text isEqualToString:_text]) return;
    _text = text;
    if (_label) {
        _label.text = text;
        return;
    }
    if (!_glyphs) return;
    for (UIView *v in _digitViews) [v removeFromSuperview];
    [_digitViews removeAllObjects];
    NSDictionary *c = _placement ?: [self layout][@"clock"];
    CGSize s = self.bounds.size;
    CGFloat height = num(c[@"size"], 0.3) * MIN(s.width, s.height);
    CGFloat k = height / _glyphs[0].size.height, cellW = _glyphs[0].size.width * k;
    CGFloat x = num(c[@"x"], 0.5) * s.width - cellW * text.length / 2, y = num(c[@"y"], 0.5) * s.height - height / 2;
    for (NSUInteger i = 0; i < text.length; i++) {
        unichar ch = [text characterAtIndex:i];
        NSUInteger idx = ch == ':' ? 10 : (NSUInteger)(ch - '0');
        UIImageView *v = [self imageView:_glyphs[idx]];
        v.frame = CGRectMake(x + i * cellW, y, cellW, height);
        [_digitViews addObject:v];
    }
}
@end
