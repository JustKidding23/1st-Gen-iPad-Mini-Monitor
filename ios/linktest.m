#import <UIKit/UIKit.h>
#import <AVFoundation/AVFoundation.h>
@interface D:UIResponder<UIApplicationDelegate>
@end
@implementation D
-(BOOL)application:(UIApplication*)a didFinishLaunchingWithOptions:(NSDictionary*)o{ AVSampleBufferDisplayLayer*l=[AVSampleBufferDisplayLayer new]; [l flush]; return YES;}
@end
int main(int c,char**v){@autoreleasepool{return UIApplicationMain(c,v,nil,@"D");}}
