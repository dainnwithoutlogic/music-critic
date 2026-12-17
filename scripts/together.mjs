// Small bridge for the persistent Node REPL. Python keeps capturing between calls.
import {spawn, execFile} from 'node:child_process';
import {createInterface} from 'node:readline';
import {existsSync} from 'node:fs';
import {readFile, writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {promisify} from 'node:util';

// The persistent Node REPL does not inherit a shell's activated virtualenv.
export function pythonCommand() {
  if (process.env.MUSIC_CRITIC_PYTHON) return process.env.MUSIC_CRITIC_PYTHON;
  const windows = process.platform === 'win32';
  const candidates = windows ? ['Scripts/python.exe'] : ['bin/python3', 'bin/python'];
  for (const relative of candidates) {
    const path = fileURLToPath(new URL('../.venv/' + relative, import.meta.url));
    if (existsSync(path)) return path;
  }
  return windows ? 'python' : 'python3';
}

export function tool(name) {
  if (name === 'python') return pythonCommand();
  const executable = process.platform === 'win32' ? 'Scripts/' + name + '.exe' : 'bin/' + name;
  const local = fileURLToPath(new URL('../.venv/' + executable, import.meta.url));
  return existsSync(local) ? local : name;
}

// Check only decoded stereo PCM from this module or listen.py. A stereo
// container can carry two identical channels when OS mono output is on.
export function nearMono(wav, start) {
  if (wav.length < 44 || wav.readUInt16LE(22) !== 2 || wav.readUInt16LE(34) !== 16) return false;
  let diff = 0, power = 0;
  for (let i = start; i + 3 < wav.length; i += 4 * 53) {
    const left = wav.readInt16LE(i), right = wav.readInt16LE(i + 2);
    power += left ** 2 + right ** 2;
    diff += (left - right) ** 2;
  }
  return power > 0 && diff < power * 1e-6;
}

// Decode only the requested interval, including across live chunk boundaries.
// A PCM WAV from a pipe has unknown lengths. Supply the actual sizes for readers
// that don't support streaming headers. No playback device or temporary files.
export async function hear(repl, file, start = 0, end = start + 30) {
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 ||
      end <= start || end - start > 45.001) throw new RangeError('每段需在 0～45 秒内，结束时间大于开始时间');
  const {stdout: wav} = await promisify(execFile)(tool('ffmpeg'), [
    '-v', 'error', '-nostdin', '-protocol_whitelist', 'file,pipe', '-ss', String(start),
    '-i', file, '-t', String(end - start), '-map', '0:a:0', '-ac', '2', '-ar', '44100',
    '-c:a', 'pcm_s16le', '-bitexact', '-f', 'wav', 'pipe:1'
  ], {encoding: 'buffer', windowsHide: true, timeout: 30000, maxBuffer: 9 * 1024 * 1024});
  const pcm = wav.indexOf('data', 36) + 8;
  if (pcm < 44 || pcm >= wav.length) throw new Error('该时间段没有可听音频');
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.writeUInt32LE(wav.length - pcm, pcm - 4);
  repl.write({start, end: +(start + (wav.length - pcm) / 176400).toFixed(3), nearMono: nearMono(wav, pcm)});
  await repl.emitAudio('data:audio/wav;base64,' + wav.toString('base64'));
}

export function listen(args = [], cwd = process.cwd(), {lyrics = false} = {}) {
  const script = fileURLToPath(new URL('./listen.py', import.meta.url));
  const child = spawn(tool('python'), ['-B', '-X', 'utf8', '-u', script, ...args], {
    cwd, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe']
  });
  const stream = createInterface({input: child.stdout})[Symbol.asyncIterator]();
  let pending, folder, stopped = false, error = '';
  child.stderr.on('data', b => { error = (error + b).slice(-500); });
  child.on('error', e => { error = e.message; });
  const clips = new Map();
  let sheet, lookup, started, pendingLyrics, delivered = 0, sent = false;

  function startLyrics({title, artist, duration}) {
    if (!title || !artist) return;
    const get = fileURLToPath(new URL('./get_music.py', import.meta.url));
    const params = ['-B', '-X', 'utf8', get, '--lyrics-only', '--artist=' + artist];
    if (duration) params.push('--duration', String(duration));
    params.push('--', title);
    return new Promise(resolve => {
      lookup = execFile(tool('python'), params, {cwd, windowsHide: true, timeout: 20000}, (err, stdout, stderr) => {
        try {
          const result = JSON.parse(stdout);
          sheet = result.lyrics
            ? {...result.lyrics, id: result.id, artists: result.artists ?? result.candidates?.[0]?.artists,
               seconds: result.seconds ?? result.candidates?.[0]?.seconds}
            : {status: result.status, reason: result.reason, candidates: result.candidates};
        } catch {
          // Keep the exception type, not a full traceback, paths or URLs.
          const last = stderr?.trim().split(/\r?\n/).pop() || '';
          const missing = last.match(/No module named ['"]([\w.]+)['"]/);
          const kind = last.match(/^([\w.]+(?:Error|Exception))\b/)?.[1];
          const reason = err?.killed ? 'timeout' : missing ? 'missing_module:' + missing[1]
            : kind || (err ? 'lookup_failed' : 'invalid_json');
          sheet = {status: 'unavailable', reason, exit: err?.code};
        }
        resolve();
      });
    });
  }

  function attachLyrics(item) {
    if (!sheet) return;
    if (sheet.status !== 'synced') {
      if (!sent) item.lyrics = sheet;
      sent = true;
      return;
    }
    const lines = [];
    while (delivered < sheet.lines.length && sheet.lines[delivered][0] < item.end) {
      lines.push(sheet.lines[delivered++]);
    }
    item.lyrics = {status: 'synced', id: sheet.id, artists: sheet.artists,
      reference_only: sheet.reference_only, lines};
  }

  async function finishLyrics(item) {
    await pendingLyrics;
    if (!sheet || stopped) return;
    const reliable = item.coverage !== 'partial' && ['duration', 'track_changed', 'end_pause'].includes(item.reason);
    if (reliable && ['ambiguous', 'unavailable', 'error'].includes(sheet.status)) {
      sent = false;
      await startLyrics({...started, duration: item.seconds});
    }
    if (stopped) return;
    if (reliable && sheet.seconds && Math.abs(sheet.seconds - item.seconds) > 3) {
      item.lyrics = {status: 'version_mismatch', artists: sheet.artists, seconds: sheet.seconds};
      return;
    }
    if (sheet.status === 'synced') {
      const lines = sheet.lines.slice(delivered);
      item.lyrics = {status: 'synced', id: sheet.id, artists: sheet.artists,
        reference_only: sheet.reference_only,
        total: sheet.lines.length, delivered, remaining: lines.length};
      if (lines.length && item.coverage !== 'partial') item.lyrics.lines = lines;
    } else {
      item.lyrics = sent && sheet.status === 'plain' ? {status: sheet.status, artists: sheet.artists} : sheet;
    }
  }

  async function replay(repl, index) {
    if (!clips.has(index)) throw new Error('Clip not received yet');
    const wav = await readFile(clips.get(index));
    if (nearMono(wav, 44)) repl.write({index, nearMono: true});
    await repl.emitAudio('data:audio/wav;base64,' + wav.toString('base64'));
  }

  async function next(repl, waitMs = 22000) {
    // Keep the same read across timeouts so a delayed event is never skipped.
    pending ??= stream.next();
    let timer;
    const timeout = new Promise(resolve => { timer = setTimeout(resolve, waitMs); });
    const line = await Promise.race([pending, timeout]);
    clearTimeout(timer);
    if (!line) return repl.write({event: 'WAITING'});
    pending = undefined;
    if (line.done) return repl.write({event: 'CLOSED', error});
    const item = JSON.parse(line.value);
    if (item.event === 'READY') folder = item.folder;
    if (lyrics && !stopped && item.event === 'STARTED' && !item.partial_start) {
      started = item;
      pendingLyrics = startLyrics(item);
    }
    if (!stopped && item.event === 'CHUNK_READY') attachLyrics(item);
    if (!stopped && item.event === 'FINISHED' && pendingLyrics) await finishLyrics(item);
    // Keep nested timestamps and singer labels visible even at shallow REPL inspect depth.
    repl.write(item.lyrics ? JSON.stringify(item) : item);
    if (item.event === 'CHUNK_READY' && !stopped) {
      clips.set(item.index, item.path);
      await replay(repl, item.index);
    }
  }

  async function stop() {
    stopped = true;
    lookup?.kill();
    if (child.exitCode !== null) return;
    if (folder) await writeFile(join(folder, 'stop'), '');
    else child.kill();
  }
  return {next, replay, stop};
}
