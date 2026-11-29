// The settings menu (docs/menu-design.md): a panel of icon tabs with arrow pickers on the left
// (bottom in portrait), and a live preview filling the rest of the screen. Light, plant themed, pixel art.
#import <UIKit/UIKit.h>

@interface MenuItem : NSObject
// A picker: "< value >". `changed` is called with the new index.
+ (instancetype)picker:(NSString *)title values:(NSArray<NSString *> *)values index:(NSInteger)index
               changed:(void (^)(NSInteger index))changed;
// A picker whose dropdown is a grid of colour swatches (one "#rrggbb" per value).
+ (instancetype)picker:(NSString *)title values:(NSArray<NSString *> *)values swatches:(NSArray<NSString *> *)swatches
                 index:(NSInteger)index changed:(void (^)(NSInteger index))changed;
// A button that does something, e.g. "Close app".
+ (instancetype)button:(NSString *)title action:(void (^)(void))action;
// A line of small text.
+ (instancetype)note:(NSString *)text;
@end

@interface MenuTab : NSObject
+ (instancetype)tab:(NSString *)icon title:(NSString *)title items:(NSArray<MenuItem *> *)items;
@property(nonatomic, readonly) NSArray<MenuItem *> *items;
@end

@interface MenuView : UIView
- (instancetype)initWithTabs:(NSArray<MenuTab *> *)tabs preview:(UIView *)preview;
@property(nonatomic, copy) void (^closed)(void);   // after Done, a tap on the preview, or 30 s idle
@property(nonatomic, copy) void (^shuffle)(void);
- (void)reloadTabs:(NSArray<MenuTab *> *)tabs;      // keeps the open tab
- (void)close;
@end

// Registers the bundled fonts (Monocraft) once.
void MenuRegisterFonts(void);
UIFont *MenuFont(CGFloat size, BOOL bold);
