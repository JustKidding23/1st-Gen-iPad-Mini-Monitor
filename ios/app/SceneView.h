// The clock screen as a plant scene (docs/menu-design.md): 1 to 3 potted plants in pixel art, placed by a
// ready-made layout, with the clock, a background colour, names and care tips, plant of the day and a gentle sway.
#import <UIKit/UIKit.h>
#import "ClockView.h"

// The pixel art library (themes/pixel/pixel-art.json, bundled as PixelArt/).
@interface PlantLibrary : NSObject
+ (instancetype)shared;
@property(nonatomic, readonly) NSArray<NSString *> *speciesIDs;   // sorted by name
- (NSDictionary *)species:(NSString *)sid;                         // name, latin, tip, variegated, images
@property(nonatomic, readonly) NSArray<NSString *> *potStyles;     // terracotta, ceramic, basket, hanging
- (NSArray<NSString *> *)coloursForPot:(NSString *)style;
+ (NSString *)potName:(NSString *)style;
- (NSDictionary *)pot:(NSString *)style colour:(NSString *)colour;   // file, lip, soil[, ropes]
@property(nonatomic, readonly) NSString *ropeTile;
- (UIImage *)image:(NSString *)relativePath;
@end

// Scene settings, stored in NSUserDefaults under "scene".
@interface SceneSettings : NSObject
+ (NSMutableDictionary *)load;                 // count, layout, background, labels, sway, slots[3]
+ (void)save:(NSDictionary *)settings;
+ (NSArray<NSString *> *)layoutNamesForCount:(NSInteger)count;
+ (NSArray<NSArray *> *)backgrounds;           // @[name, hex]
+ (NSMutableDictionary *)shuffled;             // a random combination
@end

@interface SceneView : UIView
@property(nonatomic, readonly) ClockView *clock;
- (void)reload;                                // re-reads the settings
- (void)reloadWithSettings:(NSDictionary *)settings;   // for previews/snapshots: these instead of the saved ones
- (void)setRunning:(BOOL)running;              // clock ticking and the occasional sway
@end
