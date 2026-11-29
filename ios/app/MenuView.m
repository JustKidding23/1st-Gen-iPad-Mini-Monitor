#import "MenuView.h"
#import <CoreText/CoreText.h>
#import <QuartzCore/QuartzCore.h>

static UIColor *hex(unsigned v) {
    return [UIColor colorWithRed:((v >> 16) & 255) / 255.0 green:((v >> 8) & 255) / 255.0 blue:(v & 255) / 255.0 alpha:1];
}
#define PANEL hex(0xf7f5ec)
#define INK hex(0x3b3b3b)
#define GREEN hex(0x2e6b40)
#define GREEN_DARK hex(0x1d4a2a)
#define GREEN_PALE hex(0xdfeedd)

static const NSTimeInterval kAutoClose = 30;

void MenuRegisterFonts(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        for (NSString *name in @[@"Monocraft", @"Monocraft-Bold"]) {
            NSURL *url = [NSBundle.mainBundle URLForResource:name withExtension:@"ttf" subdirectory:@"fonts"];
            if (url) CTFontManagerRegisterFontsForURL((__bridge CFURLRef)url, kCTFontManagerScopeProcess, NULL);
        }
    });
}

UIFont *MenuFont(CGFloat size, BOOL bold) {
    MenuRegisterFonts();
    return [UIFont fontWithName:bold ? @"Monocraft-Bold" : @"Monocraft" size:size]
               ?: [UIFont fontWithName:@"Menlo-Regular" size:size];
}

static UIImage *icon(NSString *name) {
    return [UIImage imageWithContentsOfFile:[NSBundle.mainBundle pathForResource:name ofType:@"png" inDirectory:@"icons"]];
}

#pragma mark - Model

typedef NS_ENUM(NSInteger, MenuItemKind) { MenuItemPicker, MenuItemButton, MenuItemNote };

@implementation MenuItem {
@public
    MenuItemKind _kind;
    NSString *_title;
    NSArray<NSString *> *_values;
    NSInteger _index;
    void (^_changed)(NSInteger);
    void (^_action)(void);
}
+ (instancetype)picker:(NSString *)title values:(NSArray *)values index:(NSInteger)index changed:(void (^)(NSInteger))changed {
    MenuItem *m = [self new];
    m->_kind = MenuItemPicker;
    m->_title = title;
    m->_values = values.count ? values : @[@"-"];
    m->_index = MAX(0, MIN(index, (NSInteger)m->_values.count - 1));
    m->_changed = changed;
    return m;
}
+ (instancetype)button:(NSString *)title action:(void (^)(void))action {
    MenuItem *m = [self new];
    m->_kind = MenuItemButton;
    m->_title = title;
    m->_action = action;
    return m;
}
+ (instancetype)note:(NSString *)text {
    MenuItem *m = [self new];
    m->_kind = MenuItemNote;
    m->_title = text;
    return m;
}
@end

@implementation MenuTab {
@public
    NSString *_icon, *_title;
    NSArray<MenuItem *> *_items;
}
+ (instancetype)tab:(NSString *)icon title:(NSString *)title items:(NSArray *)items {
    MenuTab *t = [self new];
    t->_icon = icon;
    t->_title = title;
    t->_items = items;
    return t;
}
@end

#pragma mark - Pixel button

// A flat button with a 3-pixel dark green border, like a pixel-art UI block.
@interface PixelButton : UIButton
@end

@implementation PixelButton
+ (instancetype)withTitle:(NSString *)title icon:(NSString *)iconName {
    PixelButton *b = [self buttonWithType:UIButtonTypeCustom];
    b.backgroundColor = UIColor.whiteColor;
    b.layer.borderColor = GREEN_DARK.CGColor;
    b.layer.borderWidth = 3;
    b.titleLabel.font = MenuFont(17, YES);
    [b setTitle:title forState:UIControlStateNormal];
    [b setTitleColor:GREEN_DARK forState:UIControlStateNormal];
    [b setTitleColor:GREEN forState:UIControlStateHighlighted];
    if (iconName) {
        [b setImage:icon(iconName) forState:UIControlStateNormal];
        b.imageView.layer.magnificationFilter = kCAFilterNearest;
        b.imageEdgeInsets = UIEdgeInsetsMake(0, 0, 0, 10);
    }
    return b;
}
- (void)setHighlighted:(BOOL)h {
    [super setHighlighted:h];
    self.backgroundColor = h ? GREEN_PALE : UIColor.whiteColor;
}
- (CGRect)imageRectForContentRect:(CGRect)r { // icons drawn 2x their 12 px, crisp
    CGRect t = [super titleRectForContentRect:r];
    CGFloat s = 24;
    CGFloat total = s + 10 + t.size.width;
    return CGRectMake(CGRectGetMidX(r) - total / 2, CGRectGetMidY(r) - s / 2, s, s);
}
- (CGRect)titleRectForContentRect:(CGRect)r {
    CGRect t = [super titleRectForContentRect:r];
    if (![self imageForState:UIControlStateNormal]) return CGRectMake(CGRectGetMidX(r) - t.size.width / 2, t.origin.y,
                                                                     t.size.width, t.size.height);
    CGFloat total = 24 + 10 + t.size.width;
    return CGRectMake(CGRectGetMidX(r) - total / 2 + 34, t.origin.y, t.size.width, t.size.height);
}
@end

#pragma mark - Menu

@implementation MenuView {
    NSArray<MenuTab *> *_tabs;
    NSInteger _tab;
    UIView *_panel, *_previewBox, *_preview;
    UILabel *_heading;
    NSMutableArray<UIButton *> *_tabButtons;
    UIScrollView *_content;
    PixelButton *_shuffleButton, *_doneButton;
    NSTimer *_idle;
}

- (instancetype)initWithTabs:(NSArray<MenuTab *> *)tabs preview:(UIView *)preview {
    if ((self = [super initWithFrame:CGRectZero])) {
        self.backgroundColor = PANEL;
        _previewBox = [UIView new];
        _previewBox.clipsToBounds = YES;
        [self addSubview:_previewBox];
        _preview = preview;
        [_previewBox addSubview:preview];
        // A tap on the preview (outside the panel) closes the menu.
        [_previewBox addGestureRecognizer:[[UITapGestureRecognizer alloc] initWithTarget:self action:@selector(close)]];

        _panel = [UIView new];
        _panel.backgroundColor = PANEL;
        _panel.layer.borderColor = GREEN_DARK.CGColor;
        _panel.layer.borderWidth = 4;
        [self addSubview:_panel];
        _heading = [UILabel new];
        _heading.font = MenuFont(22, YES);
        _heading.textColor = GREEN_DARK;
        [_panel addSubview:_heading];
        _content = [UIScrollView new];
        _content.alwaysBounceVertical = YES;
        [_panel addSubview:_content];
        _shuffleButton = [PixelButton withTitle:@"Shuffle" icon:@"shuffle"];
        [_shuffleButton addTarget:self action:@selector(shuffleTapped) forControlEvents:UIControlEventTouchUpInside];
        _doneButton = [PixelButton withTitle:@"Done" icon:@"done"];
        [_doneButton addTarget:self action:@selector(close) forControlEvents:UIControlEventTouchUpInside];
        [_panel addSubview:_shuffleButton];
        [_panel addSubview:_doneButton];
        [self reloadTabs:tabs];
        [self touched];
    }
    return self;
}

- (void)dealloc { [_idle invalidate]; }

- (void)reloadTabs:(NSArray<MenuTab *> *)tabs {
    _tabs = tabs;
    _tab = MIN(_tab, (NSInteger)tabs.count - 1);
    for (UIButton *b in _tabButtons) [b removeFromSuperview];
    _tabButtons = [NSMutableArray array];
    for (NSUInteger i = 0; i < tabs.count; i++) {
        UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
        [b setImage:icon(tabs[i]->_icon) forState:UIControlStateNormal];
        b.imageView.layer.magnificationFilter = kCAFilterNearest;
        b.imageEdgeInsets = UIEdgeInsetsMake(8, 8, 8, 8);
        b.layer.borderColor = GREEN_DARK.CGColor;
        b.tag = (NSInteger)i;
        [b addTarget:self action:@selector(tabTapped:) forControlEvents:UIControlEventTouchUpInside];
        [_panel addSubview:b];
        [_tabButtons addObject:b];
    }
    [self showTab:_tab];
    [self setNeedsLayout];
}

- (void)tabTapped:(UIButton *)b { [self showTab:b.tag]; }

- (void)showTab:(NSInteger)i {
    _tab = i;
    for (UIButton *b in _tabButtons) {
        BOOL on = b.tag == i;
        b.backgroundColor = on ? GREEN_PALE : UIColor.clearColor;
        b.layer.borderWidth = on ? 3 : 0;
    }
    _heading.text = _tabs[i]->_title;
    [self buildContent];
}

// Rows for the open tab: title line, then "< value >" for pickers.
- (void)buildContent {
    for (UIView *v in _content.subviews.copy) [v removeFromSuperview];
    CGFloat w = _content.bounds.size.width ?: 300, y = 4;
    NSArray *items = _tabs[_tab]->_items;
    for (NSUInteger n = 0; n < items.count; n++) {
        MenuItem *m = items[n];
        if (m->_kind == MenuItemNote) {
            UILabel *l = [UILabel new];
            l.font = MenuFont(14, NO);
            l.textColor = INK;
            l.numberOfLines = 0;
            l.text = m->_title;
            CGSize s = [l sizeThatFits:CGSizeMake(w, CGFLOAT_MAX)];
            l.frame = CGRectMake(0, y, w, s.height);
            [_content addSubview:l];
            y += s.height + 16;
        } else if (m->_kind == MenuItemButton) {
            PixelButton *b = [PixelButton withTitle:m->_title icon:nil];
            b.frame = CGRectMake(0, y, w, 48);
            b.tag = (NSInteger)n;
            [b addTarget:self action:@selector(itemButton:) forControlEvents:UIControlEventTouchUpInside];
            [_content addSubview:b];
            y += 48 + 18;
        } else {
            UILabel *title = [UILabel new];
            title.font = MenuFont(15, NO);
            title.textColor = INK;
            title.text = m->_title;
            title.frame = CGRectMake(0, y, w, 20);
            [_content addSubview:title];
            y += 24;
            UIButton *left = [self arrow:@"left" item:n delta:-1], *right = [self arrow:@"right" item:n delta:1];
            left.frame = CGRectMake(0, y, 44, 44);
            right.frame = CGRectMake(w - 44, y, 44, 44);
            UILabel *value = [UILabel new];
            value.font = MenuFont(18, YES);
            value.textColor = GREEN;
            value.textAlignment = NSTextAlignmentCenter;
            value.adjustsFontSizeToFitWidth = YES;
            value.minimumScaleFactor = 0.6;
            value.text = m->_values[m->_index];
            value.frame = CGRectMake(48, y, w - 96, 44);
            value.tag = 1000 + (NSInteger)n;
            UIView *box = [[UIView alloc] initWithFrame:CGRectMake(44, y + 2, w - 88, 40)];
            box.backgroundColor = UIColor.whiteColor;
            box.layer.borderColor = GREEN_PALE.CGColor;
            box.layer.borderWidth = 3;
            [_content addSubview:box];
            [_content addSubview:left];
            [_content addSubview:right];
            [_content addSubview:value];
            y += 44 + 18;
        }
    }
    _content.contentSize = CGSizeMake(w, y);
}

- (UIButton *)arrow:(NSString *)name item:(NSUInteger)n delta:(NSInteger)d {
    UIButton *b = [UIButton buttonWithType:UIButtonTypeCustom];
    [b setImage:icon(name) forState:UIControlStateNormal];
    b.imageView.layer.magnificationFilter = kCAFilterNearest;
    b.imageEdgeInsets = UIEdgeInsetsMake(4, 4, 4, 4);
    b.tag = (NSInteger)n * 2 + (d > 0 ? 1 : 0);
    [b addTarget:self action:@selector(arrowTapped:) forControlEvents:UIControlEventTouchUpInside];
    return b;
}

- (void)arrowTapped:(UIButton *)b {
    MenuItem *m = _tabs[_tab]->_items[b.tag / 2];
    NSInteger count = (NSInteger)m->_values.count;
    m->_index = (m->_index + (b.tag % 2 ? 1 : -1) + count) % count; // wraps around
    UILabel *value = (UILabel *)[_content viewWithTag:1000 + b.tag / 2];
    value.text = m->_values[m->_index];
    if (m->_changed) m->_changed(m->_index);
}

- (void)itemButton:(UIButton *)b {
    MenuItem *m = _tabs[_tab]->_items[b.tag];
    if (m->_action) m->_action();
}

- (void)shuffleTapped {
    if (self.shuffle) self.shuffle();
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGSize s = self.bounds.size;
    BOOL portrait = s.height > s.width;
    // Landscape: panel on the left. Portrait: panel along the bottom.
    CGRect panel = portrait ? CGRectMake(0, s.height - 400, s.width, 400) : CGRectMake(0, 0, 340, s.height);
    _panel.frame = CGRectInset(panel, -4, -4); // the outer border sits off screen, only the inner edge shows
    _previewBox.frame = portrait ? CGRectMake(0, 0, s.width, s.height - 400) : CGRectMake(340, 0, s.width - 340, s.height);
    // The preview is a full-size clock screen, scaled down to fit the space beside the panel.
    CGFloat k = MIN(_previewBox.bounds.size.width / s.width, _previewBox.bounds.size.height / s.height);
    _preview.transform = CGAffineTransformIdentity;
    _preview.frame = CGRectMake(0, 0, s.width, s.height);
    _preview.transform = CGAffineTransformMakeScale(k, k);
    _preview.center = CGPointMake(_previewBox.bounds.size.width / 2, _previewBox.bounds.size.height / 2);

    CGFloat pad = 20, x = 4 + pad, top = 4 + pad, inner = panel.size.width - 2 * pad;
    CGFloat tabSize = 52, gap = (inner - tabSize * _tabButtons.count) / MAX(1, (NSInteger)_tabButtons.count - 1);
    for (NSUInteger i = 0; i < _tabButtons.count; i++)
        _tabButtons[i].frame = CGRectMake(x + i * (tabSize + gap), top, tabSize, tabSize);
    _heading.frame = CGRectMake(x, top + tabSize + 14, inner, 28);
    CGFloat bottom = 4 + panel.size.height - pad;
    CGFloat bw = (inner - 12) / 2;
    _shuffleButton.frame = CGRectMake(x, bottom - 50, bw, 50);
    _doneButton.frame = CGRectMake(x + bw + 12, bottom - 50, bw, 50);
    CGFloat contentTop = top + tabSize + 54;
    CGRect content = CGRectMake(x, contentTop, inner, bottom - 66 - contentTop);
    if (!CGRectEqualToRect(content, _content.frame)) {
        _content.frame = content;
        [self buildContent];
    }
}

// Any touch restarts the 30 s idle timer.
- (UIView *)hitTest:(CGPoint)p withEvent:(UIEvent *)e {
    UIView *v = [super hitTest:p withEvent:e];
    if (v) [self touched];
    return v;
}

- (void)touched {
    [_idle invalidate];
    _idle = [NSTimer scheduledTimerWithTimeInterval:kAutoClose target:self selector:@selector(close) userInfo:nil
                                            repeats:NO];
}

- (void)close {
    [_idle invalidate];
    _idle = nil;
    if (!self.superview) return;
    [self removeFromSuperview];
    if (self.closed) self.closed();
}
@end
