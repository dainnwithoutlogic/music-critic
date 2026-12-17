// Audio-only ScreenCaptureKit client, macOS 13+. No microphone or video output.
// Stdout is a readiness byte followed by 48 kHz stereo signed 16-bit LE PCM.
#import <Foundation/Foundation.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreMedia/CoreMedia.h>
#import <AudioToolbox/AudioToolbox.h>
#import <unistd.h>
#import <math.h>
#import <stdatomic.h>

static atomic_bool ready;
static dispatch_source_t timer;

static void fail(NSString *message) {
    fprintf(stderr, "%s\n", message.UTF8String);
    exit(2);
}

static int16_t pcm(float value) {
    if (!isfinite(value)) return 0;
    return (int16_t)lrintf(fminf(32767, fmaxf(-32768, value * 32768)));
}

static BOOL interleave(const AudioBufferList *list, size_t frames, int16_t *out) {
    if (list->mNumberBuffers != 1 && list->mNumberBuffers != 2) return NO;
    BOOL planar = list->mNumberBuffers == 2;
    const AudioBuffer *a = &list->mBuffers[0], *b = &list->mBuffers[planar ? 1 : 0];
    size_t stride = planar ? 1 : 2;
    if (!a->mData || !b->mData || a->mNumberChannels != stride || b->mNumberChannels != stride ||
        MIN(a->mDataByteSize, b->mDataByteSize) < frames * stride * sizeof(float)) return NO;
    const float *l = a->mData, *r = (const float *)b->mData + (planar ? 0 : 1);
    for (size_t i = 0; i < frames; i++) {
        out[2*i] = pcm(l[i*stride]);
        out[2*i+1] = pcm(r[i*stride]);
    }
    return YES;
}

// Exercise both layouts without touching TCC, a display, or any audio device.
static int testPCM(void) {
    float left[] = {-1, .5f}, right[] = {1, -.25f}, both[] = {-1, 1, .5f, -.25f};
    int16_t expected[] = {-32768, 32767, 16384, -8192}, dst[4] = {0};
    AudioBufferList *list = calloc(1, sizeof(AudioBufferList) + sizeof(AudioBuffer));
    list->mNumberBuffers = 2;
    list->mBuffers[0] = (AudioBuffer){1, sizeof(left), left};
    list->mBuffers[1] = (AudioBuffer){1, sizeof(right), right};
    BOOL ok = interleave(list, 2, dst) && !memcmp(dst, expected, sizeof(dst));
    list->mNumberBuffers = 1;
    list->mBuffers[0] = (AudioBuffer){2, sizeof(both), both};
    ok = ok && interleave(list, 2, dst) && !memcmp(dst, expected, sizeof(dst));
    ok = ok && !interleave(list, 3, dst);
    free(list);
    return ok ? 0 : 1;
}

@interface Output : NSObject <SCStreamOutput, SCStreamDelegate>
@end

@implementation Output
- (void)stream:(SCStream *)stream didStopWithError:(NSError *)error {
    fail(error.localizedDescription);
}

- (void)stream:(SCStream *)stream didOutputSampleBuffer:(CMSampleBufferRef)sample
        ofType:(SCStreamOutputType)type {
    if (!atomic_load(&ready) || type != SCStreamOutputTypeAudio || !CMSampleBufferDataIsReady(sample)) return;
    CMItemCount n = CMSampleBufferGetNumSamples(sample);
    if (n <= 0) return;
    const AudioStreamBasicDescription *fmt =
        CMAudioFormatDescriptionGetStreamBasicDescription(CMSampleBufferGetFormatDescription(sample));
    if (!fmt || fmt->mSampleRate != 48000 || fmt->mChannelsPerFrame != 2 ||
        fmt->mFormatID != kAudioFormatLinearPCM || fmt->mBitsPerChannel != 32 ||
        !(fmt->mFormatFlags & kAudioFormatFlagIsFloat)) fail(@"不支持的系统音频格式。");

    @autoreleasepool {
        size_t size = sizeof(AudioBufferList) + sizeof(AudioBuffer);
        AudioBufferList *list = calloc(1, size);
        CMBlockBufferRef block = NULL;
        OSStatus err = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sample, NULL, list, size, NULL, NULL, 0, &block);
        NSMutableData *data = [NSMutableData dataWithLength:4 * n];
        BOOL ok = err == noErr && interleave(list, n, data.mutableBytes);
        if (block) CFRelease(block);
        free(list);
        if (!ok) fail(@"无法解码系统回录音频。");
        if (fwrite(data.bytes, 1, data.length, stdout) != data.length) exit(0);
    }
}
@end

static SCStream *stream;
static Output *consumer;

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc == 2 && !strcmp(argv[1], "--self-test")) return testPCM();
        if (argc == 2 && !strcmp(argv[1], "--probe")) {
            puts(CGPreflightScreenCaptureAccess() ? "granted" : "unconfirmed");
            return 0;
        }
        if (argc != 2 || strcmp(argv[1], "--capture")) return 2;
        setvbuf(stdout, NULL, _IONBF, 0);
        pid_t parent = getppid();
        dispatch_queue_t main = dispatch_get_main_queue();
        timer = dispatch_source_create(DISPATCH_SOURCE_TYPE_TIMER, 0, 0, main);
        dispatch_source_set_timer(timer, dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), NSEC_PER_SEC, 0);
        dispatch_source_set_event_handler(timer, ^{
            if (getppid() != parent || getppid() == 1) exit(0);
        });
        dispatch_resume(timer);
        // A display scopes the filter. Only the audio callback is registered.
        [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
            completionHandler:^(SCShareableContent *content, NSError *error) {
            SCDisplay *display = content.displays.firstObject;
            if (error || !display) fail(error.localizedDescription ?: @"未找到可用显示器。");
            SCContentFilter *filter = [[SCContentFilter alloc] initWithDisplay:display excludingWindows:@[]];
            SCStreamConfiguration *config = [SCStreamConfiguration new];
            config.capturesAudio = YES;
            config.excludesCurrentProcessAudio = YES;
            config.sampleRate = 48000;
            config.channelCount = 2;
            config.width = config.height = 2;
            config.minimumFrameInterval = CMTimeMake(1, 1);
            consumer = [Output new];
            stream = [[SCStream alloc] initWithFilter:filter configuration:config delegate:consumer];
            dispatch_queue_t queue = dispatch_queue_create("music-critic.audio", DISPATCH_QUEUE_SERIAL);
            NSError *failure = nil;
            if (![stream addStreamOutput:consumer type:SCStreamOutputTypeAudio
                       sampleHandlerQueue:queue error:&failure]) fail(failure.localizedDescription);
            [stream startCaptureWithCompletionHandler:^(NSError *startError) {
                if (startError) fail(startError.localizedDescription);
                fputc('R', stdout);
                atomic_store(&ready, true);
            }];
        }];
        dispatch_main();
    }
}
