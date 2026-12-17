// node --test tests/test_watch.mjs. Only synthetic media on loopback, no browser or devices.
import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {watch} from '../scripts/watch.mjs';

function clip(seconds, color = 'red', sound = 'sine=frequency=440') {
  return execFileSync('ffmpeg', ['-nostdin', '-v', 'error',
    '-f', 'lavfi', '-i', 'color=c=' + color + ':size=160x90:rate=12',
    '-f', 'lavfi', '-i', sound, '-t', String(seconds), '-c:v', 'libvpx',
    '-deadline', 'realtime', '-c:a', 'libopus', '-f', 'webm', 'pipe:1'],
    {windowsHide: true, timeout: 15000, maxBuffer: 4 * 1024 * 1024});
}
function receiver() {
  const result = {images: [], times: []};
  return {
    result,
    write(item) {
      if (item.event) result.meta = item;
      else result.times.push(item.frameSecond);
    },
    emitImage(buf) {
      assert.equal(buf.readUInt16BE(0), 0xffd8);
      assert.equal(buf.readUInt16BE(buf.length-2), 0xffd9);
      result.images.push(buf);
    },
    emitAudio(uri) {
      const wav = Buffer.from(uri.split(',')[1], 'base64');
      assert.equal(wav.readUInt32LE(4), wav.length-8);
      assert.equal(wav.readUInt32LE(24), 44100);
      assert.equal(wav.readUInt32LE(40), wav.length-44);
      result.pcm = wav.subarray(44);
    }
  };
}
async function setup(t) {
  const s = await watch({open: false});
  t.after(() => s.stop());
  async function next(ms = 3000) {
    const recv = receiver();
    await s.next(recv, ms);
    return recv.result;
  }
  const {meta} = await next();
  assert.equal(meta.event, 'READY');
  const {url} = meta, {origin, hostname} = new URL(url);
  assert.equal(hostname, '127.0.0.1');
  const post = (action, body, from = origin) => fetch(url + action,
    {method: 'POST', headers: {origin: from}, body});
  let seq = 0;
  async function send(buf) {
    for (let pos = 0; pos < buf.length; pos += 15367) {
      const response = await post('part/' + seq++, buf.subarray(pos, pos + 15367));
      assert.equal(response.status, 200);
      await response.json();
    }
  }
  return {s, url, next, post, send, finish: () => post('ended/' + seq)};
}

test('private endpoint, single start, ordered packets and cancelling a waiting read', async t => {
  const {url, next, post, s} = await setup(t);
  assert.equal((await fetch(url)).status, 200);
  assert.equal((await fetch(new URL('/', url))).status, 404);
  assert.equal((await post('begin', null, 'https://example.org')).status, 403);
  assert.equal((await next(10)).meta.event, 'WAITING');
  assert.equal((await post('begin')).status, 200);
  assert.equal((await next()).meta.event, 'SHARING');
  assert.equal((await post('begin')).status, 409);
  assert.equal((await post('part/2', 'lost')).status, 409);
  assert.equal((await post('finish/1')).status, 409);
  const waiting = next();
  await s.stop();
  assert.equal((await waiting).meta.event, 'STOPPED');
  assert.equal((await next()).meta.event, 'CLOSED');
});

test('live chunk, partial tail, timestamps and sample-exact replay across 20 s', async t => {
  const {s, next, post, send, finish} = await setup(t);
  await post('begin');
  await next();
  await send(clip(23.4));
  const a = await next();
  assert.equal(a.meta.event, 'CHUNK_READY');
  assert.deepEqual([a.meta.start, a.meta.end], [0, 20]);
  assert.equal(a.pcm.length, 20*176400);
  assert.deepEqual(a.times, a.meta.frameSeconds);
  assert.equal(a.images.length, 7);
  assert.ok(a.times.every((x,i) => x >= 0 && x < 20 && (!i || x > a.times[i-1])));
  const recent = receiver();
  await s.recent(recent, 1, 4);
  assert.equal(recent.result.pcm.length, 176400);
  assert.equal(recent.result.images.length, 4);
  assert.equal((await finish()).status, 200);
  const b = await next(), done = (await next()).meta;
  assert.equal(b.meta.start, 20);
  assert.ok(Math.abs(b.meta.end - 23.4) < .03);
  assert.equal(done.event, 'FINISHED');
  assert.ok(done.audible && done.picture && done.lastFrame > 23);
  assert.equal(done.coverage, 'check_ends');
  assert.equal(done.seconds, b.meta.end);
  const cross = receiver();
  await s.replay(cross, 19.5, 20.5, 5);
  assert.equal(cross.result.images.length, 5);
  assert.deepEqual(cross.result.pcm, Buffer.concat([a.pcm.subarray(-88200), b.pcm.subarray(0,88200)]));
  const audioOnly = receiver();
  await s.replay(audioOnly, 19.5, 20.5, 0);
  assert.deepEqual(audioOnly.result.pcm, cross.result.pcm);
  assert.equal(audioOnly.result.images.length, 0);
  await assert.rejects(s.replay(receiver(), 0, 31), RangeError);
  await assert.rejects(s.replay(receiver(), 25, 26), RangeError);
  await s.stop();
  assert.throws(() => s.replay(receiver(), 0, 2));
});

test('discard drops pending media and stops the decoder', async t => {
  const {next, post, send, s} = await setup(t);
  await post('begin');
  await send(clip(4));
  assert.equal((await post('discard')).status, 200);
  const result = await next();
  assert.equal(result.meta.event, 'STOPPED');
  assert.equal(result.pcm, undefined);
  assert.throws(() => s.recent(receiver()));
});

for (const [name, color, sound] of [['silent', 'red', 'anullsrc'], ['black', 'black', undefined]]) {
  test(name + ' tab cannot pass as a watched MV', async t => {
    const {next, post, send, finish} = await setup(t);
    await post('begin');
    await next();
    await send(clip(1.6, color, sound));
    const waiting = next();
    const res = await finish();
    const result = await waiting;
    assert.equal(res.status, 422);
    assert.equal(result.meta.event, 'ERROR');
    assert.equal((await res.json()).message, result.meta.reason);
    assert.equal(result.images.length, 0);
  });
}

test('audio-only tab accepts audio without a video track and never emits frames', async t => {
  const s = await watch({open: false, audioOnly: true});
  t.after(() => s.stop());
  const next = async () => {
    const recv = receiver();
    await s.next(recv, 5000);
    return recv.result;
  };
  const {meta: {url, audioOnly}} = await next();
  assert.equal(audioOnly, true);
  const html = await (await fetch(url)).text();
  assert.match(html, /data-audio-only/);
  assert.match(html, /一起听歌/);
  const post = (action, body) => fetch(url + action, {method:'POST', body,
    headers:{origin:new URL(url).origin}});
  const buf = execFileSync('ffmpeg', ['-nostdin','-v','error','-f','lavfi','-i',
    'sine=frequency=600','-t','21.8','-c:a','libopus','-f','webm','pipe:1']);
  assert.equal((await post('begin')).status, 200);
  assert.equal((await next()).meta.event, 'SHARING');
  assert.equal((await post('part/0',buf)).status, 200);
  assert.equal((await post('ended/1')).status, 200);
  const part = await next(), tail = await next(), done = await next();
  assert.equal(part.pcm.length,20*176400);
  assert.equal(part.images.length,0);
  assert.equal(tail.meta.start,20);
  assert.equal(done.meta.event,'FINISHED');
  assert.equal(done.meta.audioOnly,true);
  assert.equal(done.meta.frames,0);
  assert.ok(Math.abs(done.meta.seconds-21.8)<.03);
  const recent=receiver();
  await s.recent(recent,1);
  assert.equal(recent.result.pcm.length,176400);
  assert.equal(recent.result.images.length,0);
});
