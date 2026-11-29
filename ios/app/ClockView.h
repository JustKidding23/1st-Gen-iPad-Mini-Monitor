// Draws a clock theme (docs/themes.md): background, art and a digital or analogue clock.
#import <UIKit/UIKit.h>

// One installed theme: @{@"id", @"name", @"style", @"path"}.
NSArray<NSDictionary *> *ClockThemes(void);
NSString *ClockUserThemesPath(void);

@interface ClockView : UIView
@property(nonatomic, readonly) NSString *themeID;
@property(nonatomic) NSInteger hours; // 12 or 24; 0 = what the theme says
// Used by the plant scene: where the clock goes (@{x, y, size} as in theme.json, replacing the theme's own
// layout), no theme art and no background (the scene draws those).
@property(nonatomic, copy) NSDictionary *placement;
@property(nonatomic) BOOL sceneMode;
- (BOOL)loadTheme:(NSDictionary *)theme;
- (void)setRunning:(BOOL)running; // ticks only while shown
@end
