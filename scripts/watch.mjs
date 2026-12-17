// One explicitly shared browser tab, one review. No microphone or system loopback.
import {createServer} from 'node:http';
import {randomBytes} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {Timeline, decode} from './mv-media.mjs';
import {tool} from './together.mjs';

const run = promisify(execFile);
const CHUNK = 20, WAIT = 180, LIMIT = 900, STALL = 25;
const MAX_PART = 8 * 1024 * 1024;
const openUrl = 'import os,sys,webbrowser; u=sys.argv[1]; os.startfile(u) if os.name=="nt" else webbrowser.open(u)';

export async function watch({open = true, audioOnly = false} = {}) {
  await run(tool('ffmpeg'), ['-version'], {windowsHide: true, timeout: 6000});
  const [template, client] = await Promise.all(['watch.html','watch.js'].map(file =>
    readFile(new URL('../assets/' + file, import.meta.url))));
  const page = audioOnly ? template.toString().replace('<body ', '<body data-audio-only ')
    .replaceAll('一起看 MV', '一起听歌').replace('>一起看<', '>一起听<')
    .replace('先把 MV 暂停在开头', '先把歌曲暂停在开头')
    .replace('所选标签页的声音和画面', '仅所选标签页的声音') : template;
  const secret = '/' + randomBytes(24).toString('hex') + '/';
  const timeline = new Timeline(), queue = [];
  let origin, state = 'waiting', decoder, writing = false, sequence = 0;
  let control, finishRequested = false, failure;
  let started, lastPart, nextStart = 0, receiver, expire, watchdog, pending = false;
  const created = Date.now();
  const available = () => ['sharing','finishing','finished'].includes(state);
  const push = item => {
    if (receiver) receiver(item);
    else queue.push(item);
  };
  function disconnect() {
    clearInterval(watchdog);
    control?.end();
    control = null;
    server.close();
    server.closeIdleConnections();
  }
  function end(event, reason) {
    if (state === 'closed') return;
    if (event === 'ERROR') failure = reason;
    state = 'closed';
    clearTimeout(expire);
    disconnect();
    decoder?.destroy();
    timeline.clear();
    queue.length = 0;
    push({event, reason});
  }
  const fail = reason => end('ERROR', reason);
  function publish(final = false) {
    if (!available()) return;
    // Wait for both streams: do not send video from the next chunk with this audio.
    const through = final || audioOnly ? timeline.seconds : Math.min(timeline.seconds, timeline.lastFrame);
    while (through >= nextStart + CHUNK || (final && through > nextStart)) {
      const end = Math.min(nextStart + CHUNK, through);
      push({event: 'CHUNK_READY', start: nextStart, end});
      nextStart = end;
    }
  }
  async function finalize(reason) {
    state = 'finishing';
    lastPart = Date.now();
    if (!await decoder.finish() || state === 'closed') return;
    if ((!audioOnly && !timeline.frames.length) || !timeline.bytes) return fail('没有收到可复核的内容，请重新共享。');
    if (!timeline.audible) return fail('整段没有可听声音，请检查标签页音量和共享音频。');
    if (!audioOnly && !timeline.picture) return fail('画面始终接近全黑，无法判断 MV 内容。');
    publish(true);
    state = 'finished';
    const gap = Math.abs(timeline.seconds - timeline.lastFrame);
    push({event: 'FINISHED', reason, ...timeline.summary(),
      audioOnly, coverage: !audioOnly && (gap > 2 || timeline.gaps) ? 'partial' : 'check_ends'});
    disconnect();
    expire = setTimeout(() => end('STOPPED', 'expired'), 10 * 60 * 1000);
    expire.unref();
  }

  async function route(req, res) {
    res.setHeader('Cache-Control', 'no-store');
    res.setHeader('Referrer-Policy', 'no-referrer');
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Content-Security-Policy',
      "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; " +
      "img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
    res.setHeader('Permissions-Policy', 'microphone=(), camera=(), display-capture=(self)');
    function reply(status, body = {}, type = 'application/json') {
      res.writeHead(status, {'Content-Type': type + '; charset=utf-8'});
      res.end(Buffer.isBuffer(body) ? body : JSON.stringify(body));
    }
    if ('http://' + req.headers.host !== origin || !req.url.startsWith(secret)) return reply(404);
    const action = req.url.slice(secret.length);
    if (req.method === 'GET' && state === 'waiting') {
      if (!action) return reply(200, page, 'text/html');
      if (action === 'watch.js') return reply(200, client, 'text/javascript');
    }
    // Let a chat request finish the recording in the browser, including its final blob.
    if (req.method === 'GET' && action === 'control' && state === 'sharing' && !control) {
      control = res;
      res.setTimeout(0);
      res.writeHead(200, {'Content-Type': 'text/event-stream'});
      res.write(finishRequested ? 'data: finish\n\n' : ': watching\n\n');
      res.on('close', () => { if (control === res) control = null; });
      return;
    }
    if (req.method !== 'POST' || req.headers.origin !== origin) return reply(403);
    if (action === 'discard' && state !== 'finished') {
      reply(200);
      return end('STOPPED', 'cancelled');
    }
    if (action === 'begin' && state === 'waiting') {
      started = lastPart = Date.now();
      state = 'sharing';
      decoder = decode(timeline, () => publish(), fail, audioOnly);
      push({event: 'SHARING', clock: 'sharing', limitSeconds: LIMIT});
      return reply(200);
    }
    if (state !== 'sharing' || writing) return reply(409);
    if (action === 'finish/' + sequence || action === 'ended/' + sequence) {
      await finalize(finishRequested ? 'chat_request' : action.startsWith('ended') ? 'sharing_ended' : 'review_button');
      return reply(state === 'finished' ? 200 : 422, {seconds: timeline.summary().seconds, message: failure});
    }
    if (action !== 'part/' + sequence) return reply(409);
    const size = Number(req.headers['content-length']);
    if (!Number.isSafeInteger(size) || size <= 0 || size > MAX_PART) return reply(413);
    writing = true;
    try {
      const pieces = [];
      for await (const buf of req) pieces.push(buf);
      if (state !== 'sharing') return reply(410);
      await decoder.write(Buffer.concat(pieces));
      if (state !== 'sharing') return reply(422);
      sequence++;
      lastPart = Date.now();
      reply(200, timeline.summary());
    } finally { writing = false; }
  }

  const server = createServer({requestTimeout: 15000, headersTimeout: 10000}, (req, res) => {
    route(req, res).catch(() => {
      if (available() && state !== 'finished') fail('浏览器共享连接中断。');
      if (!res.headersSent) res.writeHead(500);
      res.end();
    });
  });
  server.timeout = 15000;
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  server.removeAllListeners('error');
  server.on('error', () => fail('本机陪看服务中断。'));
  origin = 'http://127.0.0.1:' + server.address().port;
  const url = origin + secret;
  watchdog = setInterval(() => {
    const now = Date.now();
    if (state === 'waiting' && now - created > WAIT * 1000) end('STOPPED', 'wait_timeout');
    if (available() && now - lastPart > STALL * 1000) fail('超过 25 秒没有收到片段，已停止。');
    if (state === 'sharing' && now - started >= LIMIT * 1000) end('STOPPED', 'time_limit');
  }, 1000);

  let opened = false;
  if (open) {
    try {
      await run(tool('python'), ['-B', '-c', openUrl, url], {windowsHide: true, timeout: 6000});
      opened = true;
    } catch { /* READY also carries a manual link for a non-default browser. */ }
  }
  queue.unshift({event: 'READY', url, opened, audioOnly, waitSeconds: WAIT});

  async function next(repl, waitMs = 12000) {
    if (pending) throw new Error('已有一次读取在等待');
    pending = true;
    try {
      const item = queue.shift() ?? (['closed','finished'].includes(state)
        ? {event: 'CLOSED'} : await new Promise(resolve => {
          const timer = setTimeout(() => receiver({event: 'WAITING'}), waitMs);
          receiver = value => { clearTimeout(timer); receiver = null; resolve(value); };
        }));
      if (item.event === 'CHUNK_READY') {
        const count = audioOnly ? 0 : Math.max(1, Math.ceil((item.end - item.start) / 3));
        if (available()) await timeline.present(repl, item.start, item.end, count, available, item.event);
      } else repl.write(item);
    } finally { pending = false; }
  }
  function replay(repl, start, end, count = 12) {
    if (!available()) throw new Error('当前没有可回看的共享');
    return timeline.present(repl, start, end, audioOnly ? 0 : count, available);
  }
  function recent(repl, seconds = 6, count = 12) {
    const end = audioOnly ? timeline.seconds : Math.min(timeline.seconds, timeline.lastFrame + .001);
    return replay(repl, Math.max(0, end-seconds), end, count);
  }
  function finish() {
    if (state !== 'sharing') return false;
    finishRequested = true;
    control?.write('data: finish\n\n');
    return true;
  }
  async function stop() {
    end('STOPPED', 'cancelled');
    server.closeAllConnections();
    await decoder?.destroy();
  }
  return {next, replay, recent, finish, stop};
}
