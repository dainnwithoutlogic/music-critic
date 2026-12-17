// Decode one continuous tab recording. Both tracks use the WebM presentation clock.
import {spawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {nearMono, tool} from './together.mjs';

const RATE = 44100, BPS = RATE * 4, JPEG_END = Buffer.from([255, 217]);
const MAX_BYTES = 384 * 1024 * 1024;
const round = v => +v.toFixed(3);

function makeWav(samples) {
  const out = Buffer.alloc(44 + samples.length);
  out.write('RIFF', 0);
  out.writeUInt32LE(out.length - 8, 4);
  out.write('WAVEfmt ', 8);
  out.writeUInt32LE(16, 16);
  out.writeUInt16LE(1, 20);
  out.writeUInt16LE(2, 22);
  out.writeUInt32LE(RATE, 24);
  out.writeUInt32LE(BPS, 28);
  out.writeUInt16LE(4, 32);
  out.writeUInt16LE(16, 34);
  out.write('data', 36);
  out.writeUInt32LE(samples.length, 40);
  samples.copy(out, 44);
  return out;
}

export class Timeline {
  pcm = [];
  bytes = 0;
  frames = [];
  imageBytes = 0;
  audible = false;
  picture = false;
  gaps = 0;
  get seconds() { return this.bytes / BPS; }
  get lastFrame() { return this.frames.at(-1)?.time ?? 0; }

  addAudio(buf) {
    if (!this.audible) {
      for (let i = this.bytes % 2; i + 1 < buf.length; i += 2) {
        if (Math.abs(buf.readInt16LE(i)) >= 48) { this.audible = true; break; }
      }
    }
    this.pcm.push({offset: this.bytes, buf});
    this.bytes += buf.length;
  }

  addFrame({time, luma}, jpeg) {
    if (time - this.lastFrame > 2) this.gaps++;
    this.frames.push({time, jpeg});
    this.picture ||= luma > 22;
    this.imageBytes += jpeg.length;
  }

  summary() {
    return {seconds: round(this.seconds), frames: this.frames.length,
      lastFrame: round(this.lastFrame), audible: this.audible, picture: this.picture,
      frameGapsOver2s: this.gaps, clock: 'sharing'};
  }

  clear() {
    this.pcm.length = this.frames.length = this.bytes = this.imageBytes = 0;
    this.audible = this.picture = false;
    this.gaps = 0;
  }

  // Use an exact sample interval. Frame timestamps come from showinfo, never chunk numbers.
  async present(repl, start, end, count, active, event = 'REPLAY') {
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 ||
        end <= start || end - start > 30.001 || end > this.seconds + .001 ||
        !Number.isInteger(count) || count < 0 || count > 16) {
      throw new RangeError('需要已收到的 0～30 秒区间、0～16 张画面');
    }
    const a = Math.round(start * RATE) * 4;
    const b = Math.min(Math.round(end * RATE) * 4, this.bytes - this.bytes % 4);
    if (b <= a) throw new RangeError('这段还没有声音数据');
    const buffers = [];
    for (const {offset, buf} of this.pcm) {
      if (offset >= b) break;
      if (offset + buf.length > a) buffers.push(buf.subarray(Math.max(a-offset, 0), b-offset));
    }
    const wav = makeWav(Buffer.concat(buffers, b-a));
    const choices = this.frames.filter(f => f.time >= start && f.time < end);
    const n = Math.min(count, choices.length);
    const selected = Array.from({length: n}, (_, i) => choices[n === 1
      ? Math.floor(choices.length / 2) : Math.round(i * (choices.length-1) / (n-1))]);
    if (!active()) return;
    repl.write({event, start: round(a/BPS), end: round(b/BPS), clock: 'sharing',
      nearMono: nearMono(wav, 44), frameSeconds: selected.map(f => round(f.time))});
    await repl.emitAudio('data:audio/wav;base64,' + wav.toString('base64'));
    for (const f of selected) {
      if (!active()) return;
      repl.write({frameSecond: round(f.time)});
      await repl.emitImage(f.jpeg);
    }
  }
}

// The browser sends pieces of one container, not individually decodable videos.
// The decoder remains alive between REPL calls. Keep neither raw WebM nor files.
export function decode(timeline, update, fail, audioOnly = false) {
  const child = spawn(tool('ffmpeg'), [
    '-hide_banner', '-nostdin', '-nostats', '-loglevel', 'info', '-xerror',
    '-protocol_whitelist', 'pipe', '-f', 'webm', '-analyzeduration', '1000000',
    '-probesize', '1048576', '-i', 'pipe:0',
    '-map', '0:a:0', '-af', 'aresample=44100:async=1000:first_pts=0',
    '-ac', '2', '-ar', String(RATE), '-f', 's16le', 'pipe:1',
    ...(audioOnly ? [] : ['-map', '0:v:0', '-vf',
    "select='isnan(prev_selected_t)+gte(t-prev_selected_t,0.105)'," +
    "scale='min(iw,768)':'min(ih,512)':force_original_aspect_ratio=decrease:force_divisible_by=2," +
    'format=yuv420p,showinfo',
    '-fps_mode', 'passthrough', '-threads', '2', '-c:v', 'mjpeg', '-q:v', '4',
    '-f', 'image2pipe', 'pipe:3'])
  ], {windowsHide: true, stdio: ['pipe', 'pipe', 'pipe', 'pipe']});

  let tail = Buffer.alloc(0), ended = false, killed = false;
  const stamps = [], images = [];
  function flush() {
    if (killed) return;
    while (stamps.length && images.length) timeline.addFrame(stamps.shift(), images.shift());
    if (stamps.length > 200 || images.length > 200 || tail.length > 4 * 1024 * 1024) {
      fail('无法核对画面时间，已停止共享。');
    } else if (timeline.bytes + timeline.imageBytes > MAX_BYTES || timeline.seconds > 905) {
      fail('达到本次陪看的容量上限，已停止。');
    } else update();
  }
  const lines = createInterface({input: child.stderr});
  lines.on('line', line => {
    if (killed || !line.includes('showinfo')) return;
    const pts = line.match(/\bpts_time:\s*([-\d.e+]+)/);
    if (!pts || !Number.isFinite(+pts[1])) return;
    stamps.push({time: Math.max(0, +pts[1]), luma: +(line.match(/mean:\[\s*(\d+)/)?.[1] ?? 0)});
    flush();
  });
  child.stdio[3].on('data', buf => {
    if (killed) return;
    tail = Buffer.concat([tail, buf]);
    let i;
    while ((i = tail.indexOf(JPEG_END)) >= 0) {
      images.push(Buffer.from(tail.subarray(0, i+2)));
      tail = tail.subarray(i+2);
    }
    flush();
  });
  child.stdout.on('data', buf => {
    if (!killed) { timeline.addAudio(buf); flush(); }
  });
  child.on('error', () => fail('无法运行 FFmpeg。'));
  for (const io of child.stdio) io.on('error', () => {
    if (!killed) fail('音画数据流异常，已停止。');
  });
  const done = new Promise(resolve => child.once('close', code => {
    const ok = code === 0 && ended && !tail.length && !images.length && !stamps.length;
    if (!ok && !killed) fail('音画解码失败或中途断流，不能当作看完。');
    resolve(ok);
  }));
  return {
    write: buf => new Promise((resolve, reject) =>
      child.stdin.write(buf, err => err ? reject(err) : resolve())),
    finish() { ended = true; child.stdin.end(); return done; },
    destroy() {
      killed = true;
      tail = Buffer.alloc(0);
      images.length = stamps.length = 0;
      if (child.exitCode === null) {
        child.stdin.destroy();
        child.kill();
      }
      return done;
    }
  };
}
