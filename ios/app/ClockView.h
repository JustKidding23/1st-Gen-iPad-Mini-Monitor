// Draws a clock theme (docs/themes.md): background, art and a digital or analogue clock.
#import <UIKit/UIKit.h>

// One installed theme: @{@"id", @"name", @"style", @"path"}.
NSArray<NSDictionary *> *ClockThemes(void);
NSString *ClockUserThemesPath(void);

@interface ClockView : UIView
@property(nonatomic, readonly) NSString *themeID;
@property(nonatomic) NSInteger hours; // 12 or 24; 0 = what the theme says
- (BOOL)loadTheme:(NSDictionary *)theme;
- (void)setRunning:(BOOL)running; // ticks only while shown
@end
