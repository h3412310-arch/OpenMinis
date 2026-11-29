#import <Foundation/Foundation.h>
#import <objc/runtime.h>

static NSString *const kOldGroup = @"group.com.openminis.app";
static NSString *const kNewGroup = @"group.CHANGE.ME";   // ← 改成你描述文件里的组

static NSString *mapGroup(NSString *gid) {
    return [gid isEqualToString:kOldGroup] ? kNewGroup : gid;
}

static NSURL *(*orig_containerURL)(id, SEL, NSString *);
static id (*orig_initWithSuiteName)(id, SEL, NSString *);

static NSURL *hook_containerURL(id self, SEL _cmd, NSString *gid) {
    NSURL *u = orig_containerURL(self, _cmd, mapGroup(gid));
    if (u) return u;
    NSFileManager *fm = [NSFileManager defaultManager];
    NSURL *lib = [[fm URLsForDirectory:NSLibraryDirectory inDomains:NSUserDomainMask] firstObject];
    NSString *name = gid.length ? gid : @"default";
    NSURL *dir = [[lib URLByAppendingPathComponent:@"AppGroupFallback" isDirectory:YES]
                   URLByAppendingPathComponent:name isDirectory:YES];
    [fm createDirectoryAtURL:dir withIntermediateDirectories:YES attributes:nil error:nil];
    return dir;
}

static id hook_initWithSuiteName(id self, SEL _cmd, NSString *suite) {
    return orig_initWithSuiteName(self, _cmd, mapGroup(suite));
}

// 分享：自签版注册 minisss，避免唤起原版
static NSString *const kOldScheme = @"minis";
static NSString *const kNewScheme = @"minisss";

static NSURL *swapScheme(NSURL *u, NSString *from, NSString *to) {
    if (![u.scheme isEqualToString:from]) return u;
    NSURLComponents *c = [NSURLComponents componentsWithURL:u resolvingAgainstBaseURL:NO];
    c.scheme = to;
    return c.URL ?: u;
}

static void (*orig_openURLOpts)(id, SEL, NSURL *, NSDictionary *, id);
static BOOL (*orig_openURL)(id, SEL, NSURL *);
static NSURL *(*orig_ctxURL)(id, SEL);

static void hook_openURLOpts(id self, SEL _cmd, NSURL *u, NSDictionary *o, id h) {
    orig_openURLOpts(self, _cmd, swapScheme(u, kOldScheme, kNewScheme), o, h);
}
static BOOL hook_openURL(id self, SEL _cmd, NSURL *u) {
    return orig_openURL(self, _cmd, swapScheme(u, kOldScheme, kNewScheme));
}
static NSURL *hook_ctxURL(id self, SEL _cmd) {
    return swapScheme(orig_ctxURL(self, _cmd), kNewScheme, kOldScheme);
}

static void hookURLs(void) {
    Class app = objc_getClass("UIApplication");
    BOOL isExtension = [[[NSBundle mainBundle] bundlePath] hasSuffix:@".appex"];
    if (isExtension && app) {
        Method a = class_getInstanceMethod(app, @selector(openURL:options:completionHandler:));
        if (a) orig_openURLOpts = (void *)method_setImplementation(a, (IMP)hook_openURLOpts);
        Method b = class_getInstanceMethod(app, @selector(openURL:));
        if (b) orig_openURL = (void *)method_setImplementation(b, (IMP)hook_openURL);
    }
    Class ctx = objc_getClass("UIOpenURLContext");
    if (!isExtension && ctx) {
        Method c = class_getInstanceMethod(ctx, @selector(URL));
        if (c) orig_ctxURL = (void *)method_setImplementation(c, (IMP)hook_ctxURL);
    }
}

// 备份恢复：选单个文件强制复制模式，避开书签解析失败
static id (*orig_pickerInit)(id, SEL, NSArray *, BOOL);

static id hook_pickerInit(id self, SEL _cmd, NSArray *types, BOOL asCopy) {
    BOOL folder = NO;
    for (id t in types) {
        if ([[t description] containsString:@"public.folder"] || [[t description] containsString:@"public.directory"]) folder = YES;
    }
    return orig_pickerInit(self, _cmd, types, folder ? asCopy : YES);
}

static void hookPicker(void) {
    Class c = objc_getClass("UIDocumentPickerViewController");
    if (!c) return;
    Method m = class_getInstanceMethod(c, @selector(initForOpeningContentTypes:asCopy:));
    if (m) orig_pickerInit = (void *)method_setImplementation(m, (IMP)hook_pickerInit);
}

__attribute__((constructor)) static void minis_group_fix_init(void) {
    hookURLs();
    if (![[[NSBundle mainBundle] bundlePath] hasSuffix:@".appex"]) hookPicker();
    Method m = class_getInstanceMethod([NSFileManager class],
                                       @selector(containerURLForSecurityApplicationGroupIdentifier:));
    if (m) orig_containerURL = (void *)method_setImplementation(m, (IMP)hook_containerURL);
    Method d = class_getInstanceMethod([NSUserDefaults class], @selector(initWithSuiteName:));
    if (d) orig_initWithSuiteName = (void *)method_setImplementation(d, (IMP)hook_initWithSuiteName);
}
