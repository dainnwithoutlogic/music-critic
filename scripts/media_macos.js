// Read-only macOS Now Playing snapshots for a single selected application.
// No Apple events, transport commands, artwork, audio, or browsing of other players.
ObjC.import('Foundation');
ObjC.bindFunction('getppid', ['int', []]);

function run(argv) {
    const bundle = argv[0];
    const owner = Number(argv[1]);
    const framework = $.NSBundle.bundleWithPath('/System/Library/PrivateFrameworks/MediaRemote.framework');
    if (!bundle || !owner || !framework.load) throw Error('Now Playing unavailable');
    const request = $.NSClassFromString('MRNowPlayingRequest');
    if (!request || request.isNil()) throw Error('Now Playing unavailable');
    const output = $.NSFileHandle.fileHandleWithStandardOutput;
    function selected() {
        const path = request.localNowPlayingPlayerPath;
        if (!path || path.isNil()) return false;
        const client = path.client;
        return client && !client.isNil() && ObjC.unwrap(client.bundleIdentifier) === bundle;
    }
    function readPlayer() {
        if (!selected()) return {state: 'Missing'};
        const item = request.localNowPlayingItem;
        if (!item || item.isNil()) return {state: 'Missing'};
        const info = item.nowPlayingInfo;
        if (!info || info.isNil() || !selected()) return {state: 'Missing'};
        function field(name) {
            const value = info.objectForKey('kMRMediaRemoteNowPlayingInfo' + name);
            return value && !value.isNil() ? ObjC.unwrap(value) : null;
        }
        const title = field('Title');
        const rate = field('PlaybackRate');
        if (!title || !Number.isFinite(rate)) return {state: 'Missing'};
        if (field('IsAdvertisement')) return {state: 'Ad', bundle};
        const length = field('Duration');
        const duration = Number.isFinite(length) && length > 0 ? length : null;
        const elapsed = field('ElapsedTime');
        const stamp = field('Timestamp');
        let position = Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : null;
        if (position !== null && rate > 0 && stamp instanceof Date) {
            position += Math.max(0, (Date.now() - stamp.getTime()) / 1000) * rate;
        }
        if (duration && position !== null) position = Math.min(duration, position);
        return {state: rate > 0 ? 'Playing' : 'Paused', bundle, title,
            artist: field('Artist') || '', duration, position, rate,
            id: String(field('ContentItemIdentifier') || '')};
    }
    while ($.getppid() === owner) {
        const line = JSON.stringify(readPlayer()) + '\n';
        output.writeData($(line).dataUsingEncoding($.NSUTF8StringEncoding));
        $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.2));
    }
}
