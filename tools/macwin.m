// mac side helper for the game runner. the runner builds it into cache/tools/macwin on first use.
//   macwin list <folder>          one json line per window of a process whose binary is under <folder>, hidden ones too
//   macwin key <pid> <key> [ms]   hold <key> for [ms] (default 80) in that process only, other apps do not see it
//   macwin front                  pid of the app in front
//   macwin text <picture>         one json line per line of text found in the picture, top to bottom
// list needs the screen recording permission to see window titles, key needs the accessibility permission.
#import <Cocoa/Cocoa.h>
#import <Vision/Vision.h>
#import <libproc.h>

// mac virtual key codes (ansi layout)
static int key_code(const char *name) {
    static const struct { const char *name; int code; } keys[] = {
        {"enter", 36}, {"esc", 53}, {"space", 49}, {"tab", 48}, {"backspace", 51},
        {"up", 126}, {"down", 125}, {"left", 123}, {"right", 124},
        {"shift", 56}, {"ctrl", 59}, {"alt", 58}, {"tilde", 50},
        {"f1", 122}, {"f2", 120}, {"f3", 99}, {"f4", 118}, {"f5", 96}, {"f6", 97},
        {"f7", 98}, {"f8", 100}, {"f9", 101}, {"f10", 109}, {"f11", 103}, {"f12", 111},
        {"a", 0}, {"b", 11}, {"c", 8}, {"d", 2}, {"e", 14}, {"f", 3}, {"g", 5}, {"h", 4}, {"i", 34},
        {"j", 38}, {"k", 40}, {"l", 37}, {"m", 46}, {"n", 45}, {"o", 31}, {"p", 35}, {"q", 12}, {"r", 15},
        {"s", 1}, {"t", 17}, {"u", 32}, {"v", 9}, {"w", 13}, {"x", 7}, {"y", 16}, {"z", 6},
        {"0", 29}, {"1", 18}, {"2", 19}, {"3", 20}, {"4", 21}, {"5", 23}, {"6", 22}, {"7", 26}, {"8", 28}, {"9", 25},
    };
    for (size_t i = 0; i < sizeof(keys) / sizeof(*keys); i++) {
        if (!strcasecmp(name, keys[i].name)) {
            return keys[i].code;
        }
    }
    return -1;
}

// whether a program lies in a folder. the system reports programs by their real path, so a folder that was
// reached through a symlink has to be resolved first. "stack" does not contain "stack-old/wine".
static bool runs_from(const char *program, const char *folder) {
    // resolved once, the folder is the same for every window
    static char real[PATH_MAX];
    if (!*real && !realpath(folder, real)) {
        *real = 0;
        return false;
    }
    size_t length = strlen(real);
    return !strncmp(program, real, length) && program[length] == '/';
}

static int list_windows(const char *folder) {
    NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
        kCGWindowListOptionAll | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
    for (NSDictionary *w in windows) {
        pid_t pid = [w[(id)kCGWindowOwnerPID] intValue];
        char path[PROC_PIDPATHINFO_MAXSIZE] = "";
        if (proc_pidpath(pid, path, sizeof(path)) <= 0 || !runs_from(path, folder)) {
            continue;
        }
        CGRect r = CGRectZero;
        CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds], &r);
        NSDictionary *out = @{
            @"id": w[(id)kCGWindowNumber], @"pid": @(pid), @"layer": w[(id)kCGWindowLayer],
            @"owner": w[(id)kCGWindowOwnerName] ?: @"", @"title": w[(id)kCGWindowName] ?: @"",
            @"onscreen": @([w[(id)kCGWindowIsOnscreen] boolValue]),
            @"x": @((int)r.origin.x), @"y": @((int)r.origin.y), @"w": @((int)r.size.width), @"h": @((int)r.size.height),
        };
        NSData *json = [NSJSONSerialization dataWithJSONObject:out options:NSJSONWritingSortedKeys error:nil];
        printf("%s\n", [[NSString alloc] initWithData:json encoding:NSUTF8StringEncoding].UTF8String);
    }
    return 0;
}

static int press_key(pid_t pid, const char *name, int ms) {
    int code = key_code(name);
    if (code < 0) {
        fprintf(stderr, "macwin: unknown key %s\n", name);
        return 2;
    }
    for (int down = 1; down >= 0; down--) {
        CGEventRef e = CGEventCreateKeyboardEvent(NULL, (CGKeyCode)code, down);
        // without this the event carries whatever modifier keys are held on the real keyboard
        CGEventSetFlags(e, 0);
        CGEventPostToPid(pid, e);
        CFRelease(e);
        if (down) {
            usleep(ms * 1000);
        }
    }
    return 0;
}

static int read_text(NSString *picture) {
    VNImageRequestHandler *handler =
        [[VNImageRequestHandler alloc] initWithURL:[NSURL fileURLWithPath:picture] options:@{}];
    VNRecognizeTextRequest *request = [[VNRecognizeTextRequest alloc] init];
    request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
    // game menus are full of names, the language model would "fix" them
    request.usesLanguageCorrection = NO;
    NSError *error = nil;
    if (![handler performRequests:@[request] error:&error]) {
        fprintf(stderr, "macwin: %s\n", error.localizedDescription.UTF8String);
        return 1;
    }
    // vision measures from the bottom left in fractions of the picture, turn that into top left
    NSArray *found = [request.results sortedArrayUsingComparator:^(VNRecognizedTextObservation *a,
                                                                   VNRecognizedTextObservation *b) {
        return [@(CGRectGetMaxY(b.boundingBox)) compare:@(CGRectGetMaxY(a.boundingBox))];
    }];
    for (VNRecognizedTextObservation *o in found) {
        VNRecognizedText *best = [o topCandidates:1].firstObject;
        if (!best) {
            continue;
        }
        CGRect r = o.boundingBox;
        NSDictionary *out = @{
            @"text": best.string,
            @"x": @(round(r.origin.x * 1000) / 1000), @"y": @(round((1 - CGRectGetMaxY(r)) * 1000) / 1000),
            @"w": @(round(r.size.width * 1000) / 1000), @"h": @(round(r.size.height * 1000) / 1000),
        };
        NSData *json = [NSJSONSerialization dataWithJSONObject:out options:NSJSONWritingSortedKeys error:nil];
        printf("%s\n", [[NSString alloc] initWithData:json encoding:NSUTF8StringEncoding].UTF8String);
    }
    return 0;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc == 3 && !strcmp(argv[1], "list")) {
            return list_windows(argv[2]);
        }
        if (argc == 3 && !strcmp(argv[1], "text")) {
            return read_text(@(argv[2]));
        }
        if ((argc == 4 || argc == 5) && !strcmp(argv[1], "key")) {
            return press_key(atoi(argv[2]), argv[3], argc == 5 ? atoi(argv[4]) : 80);
        }
        if (argc == 2 && !strcmp(argv[1], "front")) {
            printf("%d\n", [NSWorkspace sharedWorkspace].frontmostApplication.processIdentifier);
            return 0;
        }
        fprintf(stderr, "usage: macwin list <folder> | key <pid> <key> [ms] | front | text <picture>\n");
        return 2;
    }
}
