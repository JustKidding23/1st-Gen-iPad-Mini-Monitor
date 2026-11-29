#import "SceneView.h"
#import "MenuView.h"
#import <QuartzCore/QuartzCore.h>

static UIColor *hexColour(NSString *hex) {
    unsigned v = 0;
    [[NSScanner scannerWithString:[hex stringByReplacingOccurrencesOfString:@"#" withString:@""]] scanHexInt:&v];
    return [UIColor colorWithRed:((v >> 16) & 255) / 255.0 green:((v >> 8) & 255) / 255.0 blue:(v & 255) / 255.0 alpha:1];
}

#pragma mark - Library

@implementation PlantLibrary {
    NSDictionary *_meta;
    NSString *_root;
    NSMutableDictionary<NSString *, UIImage *> *_images;
}

+ (instancetype)shared {
    static PlantLibrary *lib;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ lib = [PlantLibrary new]; });
    return lib;
}

- (instancetype)init {
    if ((self = [super init])) {
        _root = [NSBundle.mainBundle.bundlePath stringByAppendingPathComponent:@"PixelArt"];
        NSData *d = [NSData dataWithContentsOfFile:[_root stringByAppendingPathComponent:@"pixel-art.json"]];
        _meta = d ? [NSJSONSerialization JSONObjectWithData:d options:0 error:nil] : @{};
        _images = [NSMutableDictionary dictionary];
        NSDictionary *plants = _meta[@"plants"];
        _speciesIDs = [plants.allKeys sortedArrayUsingComparator:^NSComparisonResult(NSString *a, NSString *b) {
            return [plants[a][@"name"] compare:plants[b][@"name"]];
        }];
        _potStyles = @[@"terracotta", @"ceramic", @"basket", @"hanging"];
    }
    return self;
}

- (NSDictionary *)species:(NSString *)sid { return _meta[@"plants"][sid]; }
- (NSDictionary *)pot:(NSString *)style colour:(NSString *)colour { return _meta[@"pots"][style][colour]; }
- (NSString *)ropeTile { return _meta[@"rope_tile"]; }

- (NSArray<NSString *> *)coloursForPot:(NSString *)style {
    // keep the order the generator wrote them in (JSON objects lose order, so sort by a fixed list)
    NSArray *order = @[@"natural", @"terracotta", @"white", @"whitewashed", @"sage", @"blush", @"sky", @"mustard",
                       @"dark", @"charcoal"];
    NSArray *keys = [_meta[@"pots"][style] allKeys];
    return [keys sortedArrayUsingComparator:^NSComparisonResult(NSString *a, NSString *b) {
        NSUInteger ia = [order indexOfObject:a], ib = [order indexOfObject:b];
        return ia < ib ? NSOrderedAscending : ia > ib ? NSOrderedDescending : NSOrderedSame;
    }];
}

+ (NSString *)potName:(NSString *)style {
    return @{@"terracotta": @"Terracotta", @"ceramic": @"Glazed ceramic", @"basket": @"Woven basket",
             @"hanging": @"Hanging planter"}[style] ?: style;
}

- (UIImage *)image:(NSString *)rel {
    if (!rel) return nil;
    UIImage *img = _images[rel];
    if (!img) {
        img = [UIImage imageWithContentsOfFile:[_root stringByAppendingPathComponent:rel]];
        if (img) _images[rel] = img;
    }
    return img;
}
@end

#pragma mark - Settings

@implementation SceneSettings

static NSString *const kSceneKey = @"scene";

+ (NSDictionary *)defaults {
    return @{@"count": @1, @"layout": @0, @"background": @1, @"labels": @1, @"sway": @1,
             @"slots": @[@{@"species": @"monstera", @"variegated": @NO, @"pot": @"terracotta", @"colour": @"natural",
                           @"daily": @NO},
                         @{@"species": @"pothos", @"variegated": @NO, @"pot": @"hanging", @"colour": @"white",
                           @"daily": @NO},
                         @{@"species": @"snake-plant", @"variegated": @NO, @"pot": @"ceramic", @"colour": @"sage",
                           @"daily": @NO}]};
}

+ (NSMutableDictionary *)load {
    NSMutableDictionary *s = [[self defaults] mutableCopy];
    NSDictionary *saved = [NSUserDefaults.standardUserDefaults dictionaryForKey:kSceneKey];
    [s addEntriesFromDictionary:saved ?: @{}];
    NSMutableArray *slots = [NSMutableArray array];
    for (NSUInteger i = 0; i < 3; i++) {
        NSMutableDictionary *slot = [[self defaults][@"slots"][i] mutableCopy];
        NSArray *savedSlots = saved[@"slots"];
        if (i < savedSlots.count) [slot addEntriesFromDictionary:savedSlots[i]];
        [slots addObject:slot];
    }
    s[@"slots"] = slots;
    return s;
}

+ (void)save:(NSDictionary *)settings {
    [NSUserDefaults.standardUserDefaults setObject:settings forKey:kSceneKey];
}

+ (NSArray<NSString *> *)layoutNamesForCount:(NSInteger)count {
    if (count <= 1) return @[@"Plant left", @"Plant right", @"Plant below"];
    if (count == 2) return @[@"Either side", @"Both left", @"Pair below"];
    return @[@"Shelf below", @"Around the clock"];
}

+ (NSArray<NSArray *> *)backgrounds {
    return @[@[@"White", @"#ffffff"], @[@"Cream", @"#f7f5ec"], @[@"Paper", @"#f2ecdf"], @[@"Sage", @"#e3ebdc"],
             @[@"Mint", @"#e2f1e7"], @[@"Pale leaf", @"#edf5df"], @[@"Blush", @"#f8e6e4"], @[@"Peach", @"#fbe8d8"],
             @[@"Clay", @"#f3dcd0"], @[@"Pale blue", @"#e2edf5"], @[@"Lavender", @"#ece7f4"], @[@"Mist", @"#eceeee"]];
}

+ (NSMutableDictionary *)shuffled {
    PlantLibrary *lib = PlantLibrary.shared;
    NSMutableDictionary *s = [self load];
    NSInteger count = 1 + arc4random_uniform(3);
    s[@"count"] = @(count);
    s[@"layout"] = @(arc4random_uniform((uint32_t)[self layoutNamesForCount:count].count));
    s[@"background"] = @(arc4random_uniform((uint32_t)[self backgrounds].count));
    NSMutableArray *pool = [lib.speciesIDs mutableCopy];
    for (NSMutableDictionary *slot in s[@"slots"]) {
        NSString *sid = pool[arc4random_uniform((uint32_t)pool.count)];
        [pool removeObject:sid];
        slot[@"species"] = sid;
        slot[@"variegated"] = @([lib species:sid][@"variegated"] != [NSNull null] && arc4random_uniform(2));
        NSString *pot = lib.potStyles[arc4random_uniform(arc4random_uniform(4) ? 3 : 4)]; // hanging less often
        slot[@"pot"] = pot;
        NSArray *colours = [lib coloursForPot:pot];
        slot[@"colour"] = colours[arc4random_uniform((uint32_t)colours.count)];
    }
    return s;
}
@end

#pragma mark - Layouts

// Each layout, landscape and portrait: the clock (x, y, analogue size, digital size) and plant slots
// (x, y of the soil point as fractions of the screen, and a size where 1.0 = pixel scale 3 on the iPad mini).
typedef struct { CGFloat x, y, a, d; } ClockSpot;
typedef struct { CGFloat x, y, size; } Slot;
typedef struct { ClockSpot clock; Slot slots[3]; BOOL shelf; } Layout;

static Layout layoutFor(NSInteger count, NSInteger index, BOOL portrait) {
    static const Layout one[3][2] = {
        {{{0.64, 0.47, 0.6, 0.16}, {{0.24, 0.72, 1.0}}, NO}, {{0.5, 0.26, 0.52, 0.12}, {{0.5, 0.8, 1.0}}, NO}},
        {{{0.36, 0.47, 0.6, 0.16}, {{0.76, 0.72, 1.0}}, NO}, {{0.5, 0.26, 0.52, 0.12}, {{0.5, 0.8, 1.0}}, NO}},
        {{{0.5, 0.3, 0.42, 0.13}, {{0.5, 0.76, 0.9}}, NO}, {{0.5, 0.26, 0.52, 0.12}, {{0.5, 0.8, 1.0}}, NO}},
    };
    static const Layout two[3][2] = {
        {{{0.5, 0.42, 0.5, 0.13}, {{0.16, 0.74, 0.85}, {0.84, 0.74, 0.85}}, NO},
         {{0.5, 0.3, 0.55, 0.11}, {{0.27, 0.8, 0.85}, {0.73, 0.8, 0.85}}, NO}},
        {{{0.7, 0.47, 0.55, 0.14}, {{0.14, 0.74, 0.8}, {0.37, 0.77, 0.8}}, NO},
         {{0.5, 0.3, 0.55, 0.11}, {{0.27, 0.8, 0.85}, {0.73, 0.8, 0.85}}, NO}},
        {{{0.5, 0.28, 0.42, 0.12}, {{0.33, 0.78, 0.8}, {0.67, 0.78, 0.8}}, NO},
         {{0.5, 0.3, 0.55, 0.11}, {{0.27, 0.8, 0.85}, {0.73, 0.8, 0.85}}, NO}},
    };
    static const Layout three[2][2] = {
        {{{0.5, 0.27, 0.4, 0.12}, {{0.22, 0.78, 0.7}, {0.5, 0.78, 0.7}, {0.78, 0.78, 0.7}}, YES},
         {{0.5, 0.26, 0.5, 0.1}, {{0.19, 0.82, 0.6}, {0.5, 0.82, 0.6}, {0.81, 0.82, 0.6}}, YES}},
        {{{0.5, 0.33, 0.4, 0.12}, {{0.13, 0.72, 0.75}, {0.87, 0.72, 0.75}, {0.5, 0.79, 0.6}}, NO},
         {{0.5, 0.25, 0.46, 0.1}, {{0.2, 0.72, 0.7}, {0.8, 0.72, 0.7}, {0.5, 0.83, 0.6}}, NO}},
    };
    int p = portrait ? 1 : 0;
    if (count <= 1) return one[MIN(MAX(index, 0), 2)][p];
    if (count == 2) return two[MIN(MAX(index, 0), 2)][p];
    return three[MIN(MAX(index, 0), 1)][p];
}

#pragma mark - Scene

@interface PlantSlotView : UIView
@property(nonatomic) NSMutableArray<UIView *> *swaying;   // the plant layers that sway
@end
@implementation PlantSlotView
@end

@implementation SceneView {
    NSMutableDictionary *_settings;
    UIView *_shelf;
    NSMutableArray<UIView *> *_parts;   // slot views, labels, shelf: rebuilt on layout
    NSTimer *_swayTimer;
    BOOL _running;
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        _parts = [NSMutableArray array];
        _clock = [ClockView new];
        _clock.sceneMode = YES;
        _clock.userInteractionEnabled = NO;
        [self addSubview:_clock];
        [self reload];
    }
    return self;
}

- (void)reload {
    [self reloadWithSettings:[SceneSettings load]];
}

- (void)reloadWithSettings:(NSDictionary *)settings {
    _settings = [settings mutableCopy];
    NSArray *bg = SceneSettings.backgrounds;
    NSInteger b = MIN(MAX([_settings[@"background"] integerValue], 0), (NSInteger)bg.count - 1);
    self.backgroundColor = hexColour(bg[b][1]);
    [self setNeedsLayout];
}

- (void)setRunning:(BOOL)running {
    _running = running;
    [_clock setRunning:running];
    [_swayTimer invalidate];
    _swayTimer = nil;
    if (running && [_settings[@"sway"] boolValue]) [self scheduleSway];
}

// Plant of the day: the same pick all day, different per slot, never a species already in the scene.
- (NSString *)speciesForSlot:(NSUInteger)i count:(NSUInteger)count {
    NSDictionary *slot = _settings[@"slots"][i];
    if (![slot[@"daily"] boolValue]) return slot[@"species"];
    NSArray *ids = PlantLibrary.shared.speciesIDs;
    NSMutableSet *taken = [NSMutableSet set];
    for (NSUInteger j = 0; j < count; j++)
        if (j != i && ![_settings[@"slots"][j][@"daily"] boolValue]) [taken addObject:_settings[@"slots"][j][@"species"]];
    long day = (long)floor(([NSDate date].timeIntervalSince1970 + NSTimeZone.localTimeZone.secondsFromGMT) / 86400);
    uint32_t h = (uint32_t)(day * 2654435761u) ^ (uint32_t)(i * 40503u + 17);
    for (NSUInteger k = 0; k < ids.count; k++) {
        NSString *sid = ids[(h + k * 7) % ids.count];
        if (![taken containsObject:sid]) return sid;
    }
    return slot[@"species"];
}

static UIImageView *pixelView(UIImage *img, CGFloat x, CGFloat y, CGFloat s) {
    UIImageView *v = [[UIImageView alloc] initWithImage:img];
    v.layer.magnificationFilter = kCAFilterNearest;
    v.layer.minificationFilter = kCAFilterNearest;
    v.frame = CGRectMake(round(x * s), round(y * s), img.size.width * s, img.size.height * s);
    return v;
}

// Column of the first visible pixel in an image's top row (where a hanger rope leaves the image).
static NSInteger topRowX(UIImage *img) {
    CGImageRef cg = img.CGImage;
    size_t w = CGImageGetWidth(cg);
    uint8_t *buf = calloc(w * 4, 1);
    CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
    CGContextRef ctx = CGBitmapContextCreate(buf, w, 1, 8, w * 4, cs, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
    CGContextDrawImage(ctx, CGRectMake(0, -(CGFloat)(CGImageGetHeight(cg) - 1), w, CGImageGetHeight(cg)), cg);
    NSInteger found = 0;
    for (size_t x = 0; x < w; x++)
        if (buf[x * 4 + 3] > 0) { found = (NSInteger)x; break; }
    CGContextRelease(ctx);
    CGColorSpaceRelease(cs);
    free(buf);
    return found;
}

// The shelf as pixel art, `w` pixels wide. Rows 0-5: the top board seen slightly from above (pots stand on row 4);
// 6-8: the front edge; below: two brackets and a soft shadow on the wall. Subtle on purpose.
static UIImage *shelfImage(NSInteger w) {
    NSInteger h = 16;
    UIGraphicsBeginImageContextWithOptions(CGSizeMake(w, h), NO, 1);
    CGContextRef c = UIGraphicsGetCurrentContext();
    void (^fill)(NSString *, CGFloat, CGFloat, CGFloat, CGFloat) = ^(NSString *hex, CGFloat x, CGFloat y, CGFloat ww,
                                                                     CGFloat hh) {
        [hexColour(hex) setFill];
        CGContextFillRect(c, CGRectMake(x, y, ww, hh));
    };
    for (NSInteger i = 0; i < 5; i++) {   // the shadow on the wall, fading out downwards
        [[UIColor colorWithWhite:0 alpha:0.09 - i * 0.017] setFill];
        CGContextFillRect(c, CGRectMake(2, 9 + i, w - 3, 1));
    }
    fill(@"#b88d5e", 1, 0, w - 2, 1);      // back edge of the top board, seen slightly from above
    fill(@"#d6ab7a", 0, 1, w, 2);          // top board, lit
    fill(@"#cfa372", 0, 3, w, 2);
    fill(@"#e2bb8c", 0, 5, w, 1);          // the front corner catches the light
    fill(@"#a87b4e", 0, 6, w, 1);          // front edge
    fill(@"#9a6f45", 0, 7, w, 1);
    fill(@"#7a5534", 0, 8, w, 1);          // underside shadow line
    fill(@"#7a5534", 0, 1, 1, 8);          // ends of the board
    fill(@"#c49868", 1, 1, 1, 5);
    fill(@"#7a5534", w - 1, 1, 1, 8);
    for (NSNumber *f in @[@0.12, @0.88]) { // brackets
        CGFloat bx = round(w * f.doubleValue);
        fill(@"#8a6440", bx, 9, 2, 6);
        fill(@"#a0764c", bx, 9, 1, 6);
        for (NSInteger k = 0; k < 4; k++) fill(@"#8a6440", bx + (f.doubleValue < 0.5 ? 2 + k : -1 - k), 9 + k, 1, 1);
    }
    UIImage *img = UIGraphicsGetImageFromCurrentImageContext();
    UIGraphicsEndImageContext();
    return img;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    for (UIView *v in _parts) [v removeFromSuperview];
    [_parts removeAllObjects];
    CGSize S = self.bounds.size;
    if (S.width < 10) return;
    BOOL portrait = S.height > S.width;
    NSInteger count = MIN(MAX([_settings[@"count"] integerValue], 1), 3);
    Layout L = layoutFor(count, [_settings[@"layout"] integerValue], portrait);
    CGFloat shortSide = MIN(S.width, S.height);
    PlantLibrary *lib = PlantLibrary.shared;
    CGFloat shelfY = 0, shelfMinX = CGFLOAT_MAX, shelfMaxX = 0, shelfS = 3;
    // the clock's area, so hanging planters don't end up on top of it
    BOOL digitalClock = [NSUserDefaults.standardUserDefaults integerForKey:@"clockType"] == 1;
    CGFloat cs = (digitalClock ? L.clock.d : L.clock.a) * shortSide;
    CGRect clockRect = digitalClock ? CGRectMake(L.clock.x * S.width - cs * 1.6, L.clock.y * S.height - cs * 0.6, cs * 3.2,
                                                 cs * 1.2)
                                    : CGRectMake(L.clock.x * S.width - cs / 2, L.clock.y * S.height - cs / 2, cs, cs);

    for (NSUInteger i = 0; i < (NSUInteger)count; i++) {
        NSDictionary *slot = _settings[@"slots"][i];
        NSString *sid = [self speciesForSlot:i count:(NSUInteger)count];
        NSDictionary *sp = [lib species:sid];
        if (!sp) continue;
        NSString *potStyle = slot[@"pot"];
        NSArray *colours = [lib coloursForPot:potStyle];
        NSString *colour = [colours containsObject:slot[@"colour"]] ? slot[@"colour"] : colours.firstObject;
        NSDictionary *pot = [lib pot:potStyle colour:colour];
        BOOL hanging = [potStyle isEqual:@"hanging"];
        BOOL variegated = [slot[@"variegated"] boolValue] && sp[@"variegated"] != [NSNull null];
        NSString *key = variegated ? @"variegated" : @"plain";
        if (hanging && sp[@"images"][[key stringByAppendingString:@"-hanging"]])
            key = [key stringByAppendingString:@"-hanging"];
        NSDictionary *im = sp[@"images"][key];
        CGFloat s = MAX(1, round(L.slots[i].size * 3 * shortSide / 768));
        UIImage *plant = [lib image:im[@"file"]], *potImg = [lib image:pot[@"file"]], *lip = [lib image:pot[@"lip"]];
        CGFloat soilX = [im[@"soil"][0] doubleValue], soilY = [im[@"soil"][1] doubleValue];
        CGFloat potSX = [pot[@"soil"][0] doubleValue], potSY = [pot[@"soil"][1] doubleValue];
        // where the soil point goes on screen; hanging planters are lifted towards the top
        CGFloat x = round(L.slots[i].x * S.width), y = round(L.slots[i].y * S.height);
        if (hanging) {
            // lift hanging planters towards the top, but not into the clock: then they hang just below it
            CGFloat lifted = round(MAX((soilY + 34) * s, y - 0.3 * S.height));
            CGFloat halfW = 26 * s;
            CGRect plantRect = CGRectMake(x - halfW, lifted - soilY * s, 2 * halfW, (soilY + 40) * s);
            if (CGRectIntersectsRect(plantRect, clockRect))
                lifted = MIN(y, round(CGRectGetMaxY(clockRect) + (soilY + 6) * s));
            y = lifted;
        }

        PlantSlotView *slotView = [[PlantSlotView alloc] initWithFrame:CGRectMake(x, y, 1, 1)];
        slotView.swaying = [NSMutableArray array];
        NSDictionary *ropes = hanging ? im[@"ropes"] : nil;
        if (ropes) {   // back ropes and the hanger up to the top of the screen
            UIImage *back = [lib image:ropes[@"back"]], *tile = [lib image:lib.ropeTile];
            CGFloat rx = -[ropes[@"soil"][0] doubleValue], ry = -[ropes[@"soil"][1] doubleValue];
            NSInteger hx = topRowX(back) - 1;
            NSInteger reps = (NSInteger)ceil((y + ry * s) / (tile.size.height * s)) + 1;
            if (reps > 0 && tile) {
                UIGraphicsBeginImageContextWithOptions(CGSizeMake(tile.size.width, tile.size.height * reps), NO, 1);
                for (NSInteger k = 0; k < reps; k++) [tile drawAtPoint:CGPointMake(0, k * tile.size.height)];
                UIImage *column = UIGraphicsGetImageFromCurrentImageContext();
                UIGraphicsEndImageContext();
                [slotView addSubview:pixelView(column, rx + hx, ry - tile.size.height * reps, s)];
            }
            [slotView addSubview:pixelView(back, rx, ry, s)];
        }
        [slotView addSubview:pixelView(potImg, -potSX, -potSY, s)];
        UIImageView *plantView = pixelView(plant, -soilX, -soilY, s);
        [slotView addSubview:plantView];
        [slotView.swaying addObject:plantView];
        [slotView addSubview:pixelView(lip, -potSX, -potSY, s)];
        if (ropes) {
            CGFloat rx = -[ropes[@"soil"][0] doubleValue], ry = -[ropes[@"soil"][1] doubleValue];
            [slotView addSubview:pixelView([lib image:ropes[@"front"]], rx, ry, s)];
        }
        if (im[@"hang"]) {
            UIImageView *hang = pixelView([lib image:im[@"hang"]], -soilX, -soilY + plant.size.height, s);
            [slotView addSubview:hang];
            [slotView.swaying addObject:hang];
        }
        [self insertSubview:slotView belowSubview:_clock];
        [_parts addObject:slotView];

        CGFloat potBottom = y + (([pot[@"bottom"] doubleValue] ?: potImg.size.height) - potSY) * s;
        CGFloat lowest = potBottom;   // labels go below everything, including hanging leaves
        if (im[@"hang"]) lowest = MAX(lowest, y + (plant.size.height - soilY + [lib image:im[@"hang"]].size.height) * s);
        if (!hanging) {
            shelfY = MAX(shelfY, potBottom);
            shelfMinX = MIN(shelfMinX, x - 34 * s);
            shelfMaxX = MAX(shelfMaxX, x + 34 * s);
            shelfS = s;
        }
        NSInteger labels = [_settings[@"labels"] integerValue];   // 0 none, 1 names, 2 names + care tip
        if (labels > 0) {
            NSString *name = sp[@"name"];
            if (variegated) name = [name stringByAppendingFormat:@" '%@'", sp[@"variegated"]];
            NSMutableAttributedString *text = [[NSMutableAttributedString alloc]
                initWithString:name attributes:@{NSFontAttributeName: MenuFont(15, YES),
                                                 NSForegroundColorAttributeName: hexColour(@"#2e4f36")}];
            [text appendAttributedString:[[NSAttributedString alloc]
                initWithString:[@"\n" stringByAppendingString:sp[@"latin"]]
                    attributes:@{NSFontAttributeName: MenuFont(12, NO),
                                 NSForegroundColorAttributeName: hexColour(@"#7a7a72")}]];
            if (labels > 1)
                [text appendAttributedString:[[NSAttributedString alloc]
                    initWithString:[@"\n" stringByAppendingString:sp[@"tip"]]
                        attributes:@{NSFontAttributeName: MenuFont(11, NO),
                                     NSForegroundColorAttributeName: hexColour(@"#5f6f60")}]];
            UILabel *label = [UILabel new];
            label.numberOfLines = 0;
            label.textAlignment = NSTextAlignmentCenter;
            label.attributedText = text;
            CGFloat w = MIN(240, S.width / count - 12);
            CGSize fit = [label sizeThatFits:CGSizeMake(w, CGFLOAT_MAX)];
            CGFloat top = (L.shelf && !hanging ? MAX(lowest, potBottom + 13 * s) : lowest) + 6;
            label.frame = CGRectMake(x - w / 2, MIN(top, S.height - fit.height - 6), w, fit.height);
            [self insertSubview:label belowSubview:_clock];
            [_parts addObject:label];
        }
    }
    if (L.shelf && shelfY > 0) {   // a wall shelf: lit top board, front edge, brackets, a soft shadow on the wall
        CGFloat s = shelfS;
        CGFloat left = MAX(8, shelfMinX), right = MIN(S.width - 8, shelfMaxX);
        UIImage *shelf = shelfImage((NSInteger)round((right - left) / s));
        UIImageView *v = pixelView(shelf, 0, 0, s);
        v.frame = CGRectMake(round(left), round(shelfY - 4 * s), shelf.size.width * s, shelf.size.height * s);
        [self insertSubview:v atIndex:0];
        [_parts addObject:v];
    }
    _clock.frame = self.bounds;
    BOOL digital = [NSUserDefaults.standardUserDefaults integerForKey:@"clockType"] == 1;
    _clock.placement = @{@"x": @(L.clock.x), @"y": @(L.clock.y), @"size": @(digital ? L.clock.d : L.clock.a)};
}

#pragma mark Sway

// Now and then (about once a minute) one plant's leaves drift a pixel and settle.
- (void)scheduleSway {
    NSTimeInterval wait = 45 + arc4random_uniform(30);
    _swayTimer = [NSTimer scheduledTimerWithTimeInterval:wait target:self selector:@selector(sway) userInfo:nil
                                                 repeats:NO];
}

- (void)sway {
    NSMutableArray *slots = [NSMutableArray array];
    for (UIView *v in _parts)
        if ([v isKindOfClass:PlantSlotView.class]) [slots addObject:v];
    if (slots.count) {
        PlantSlotView *slot = slots[arc4random_uniform((uint32_t)slots.count)];
        UIImageView *first = (UIImageView *)slot.swaying.firstObject;
        CGFloat s = first.image ? first.bounds.size.width / first.image.size.width : 3;
        for (UIView *v in slot.swaying) {
            CAKeyframeAnimation *a = [CAKeyframeAnimation animationWithKeyPath:@"transform.translation.x"];
            a.values = @[@0, @(s), @(s), @0, @(-s), @0];   // whole pixels only, so the art stays crisp
            a.keyTimes = @[@0, @0.15, @0.4, @0.55, @0.8, @1];
            a.calculationMode = kCAAnimationDiscrete;
            a.duration = 2.6;
            [v.layer addAnimation:a forKey:@"sway"];
        }
    }
    if (_running && [_settings[@"sway"] boolValue]) [self scheduleSway];
}
@end
