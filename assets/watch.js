'use strict';
const el = id => document.getElementById(id);
const audioOnly = document.body.hasAttribute('data-audio-only');
let stream, recorder, control, timer, started, phase = 'waiting', sequence = 0, pending = 0;
let sends = Promise.resolve(), finishAction = 'ended', lastReceived = 0;

function panel(state, status, title, tip, hint) {
  phase = document.body.dataset.state = state;
  el('state').textContent = status;
  el('title').textContent = title;
  el('tip').textContent = tip;
  el('hint').textContent = hint;
  el('hint').classList.toggle('alert', state === 'error');
  el('action').hidden = !['waiting','watching'].includes(state);
  el('cancel').hidden = state !== 'watching';
}
function release() {
  clearInterval(timer);
  control?.close();
  stream?.getTracks().forEach(t => t.stop());
}
function discard(message) {
  if (['done','error'].includes(phase)) return;
  panel(message ? 'error' : 'done', '已停止', message ? '共享中断' : '已放弃本次',
    message || '已停止接收，清除了本机回看缓存。已送到对话的片段仍在对话中。',
    '请回到对话。想再看一次，可以重新发起陪看。');
  release();
  if (recorder?.state === 'recording') recorder.stop();
  navigator.sendBeacon('discard');
}
async function post(action, body) {
  const res = await fetch(action, {method: 'POST', body, signal: AbortSignal.timeout(15000)});
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Error(data.message || '本次连接已失效，请回到对话重新发起。');
  return data;
}
function finish(action) {
  if (phase !== 'watching') return;
  finishAction = action;
  panel('finishing', '正在收尾', '正在核对最后一段', audioOnly ? '正在接收最后一段声音。' : '正在核对最后一段的声音和画面。', '请稍候，先别关闭这个页面。');
  if (recorder.state !== 'inactive') recorder.stop();
  release();
}
function tick() {
  const s = Math.floor((performance.now() - started) / 1000);
  el('elapsed').textContent = [Math.floor(s / 60), s % 60].map(x => String(x).padStart(2, '0')).join(':');
  if (s >= 899) finish('ended');
  else if (performance.now() - lastReceived > 20000) discard('共享数据已经中断。');
}
function upload({data}) {
  if (!data.size || !['watching','finishing'].includes(phase)) return;
  if (++pending > 10) return discard('接收速度跟不上播放，已终止本次共享。');
  sends = sends.then(async () => {
    if (!['watching','finishing'].includes(phase)) return;
    const stats = await post('part/' + sequence++, data);
    pending--;
    lastReceived = performance.now();
    if (phase !== 'watching') return;
    const warning = stats.seconds > 8 && (!stats.audible ? '还没听到声音，请检查标签页音量。' :
      !audioOnly && !stats.picture ? '画面接近全黑，请检查 MV 是否正常显示。' : '');
    el('hint').textContent = warning || '请保留本页。暂停或拖动进度条也会被记录。';
    el('hint').classList.toggle('alert', !!warning);
  }).catch(() => discard('陪看连接已断开或已被停止。'));
}
async function completed() {
  if (phase === 'watching') finish('ended');
  await sends;
  if (phase !== 'finishing') return;
  try {
    const result = await post(finishAction + '/' + sequence);
    panel('done', '共享已结束', '回对话聊聊吧', '懂哥收到了约 ' + Math.round(result.seconds) +
      ' 秒的共享内容。接下来会核对歌曲的首尾和完整性。', '可以关闭这个页面了。');
  } catch (e) { discard(e.message); }
}
function retry(message) {
  release();
  el('action').disabled = false;
  el('hint').textContent = message;
  el('hint').classList.add('alert');
}
async function choose() {
  el('action').disabled = true;
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({
      video: {displaySurface: 'browser', width: {max: 1280}, height: {max: 720}, frameRate: {max: 15}},
      audio: {suppressLocalAudioPlayback: false, echoCancellation: false, noiseSuppression: false, autoGainControl: false},
      selfBrowserSurface: 'exclude', surfaceSwitching: 'exclude', monitorTypeSurfaces: 'exclude',
      systemAudio: 'exclude'
    });
  } catch (e) {
    return retry(e.name === 'NotAllowedError' ? '还没有共享，准备好时可以再选一次。' :
      '浏览器无法共享，请用桌面版 Chrome 打开本页。');
  }
  const video = stream.getVideoTracks()[0], audio = stream.getAudioTracks()[0];
  if (video?.getSettings().displaySurface !== 'browser') return retry('请选择一个浏览器标签页。已停止接收其他来源。');
  if (!audio || audio.readyState !== 'live') return retry('缺少声音，请重新选择并勾选「共享标签页音频」。');
  try {
    // Chrome requires a video track for the tab chooser. Drop it before encoding.
    if (audioOnly) video.enabled = false;
    const mimeType = (audioOnly ? ['audio/webm;codecs=opus'] :
      ['video/webm;codecs=vp8,opus','video/webm;codecs=vp9,opus'])
      .find(type => MediaRecorder.isTypeSupported(type));
    if (!mimeType) return retry('当前浏览器无法编码音画，请使用桌面版 Chrome。');
    recorder = audioOnly
      ? new MediaRecorder(new MediaStream([audio]), {mimeType, audioBitsPerSecond: 192000})
      : new MediaRecorder(stream, {mimeType, audioBitsPerSecond: 192000, videoBitsPerSecond: 1800000});
    await post('begin');
    if (video.readyState !== 'live' || audio.readyState !== 'live') return discard();
    control = new EventSource('control');
    control.onmessage = event => { if (event.data === 'finish') finish('finish'); };
    control.onerror = () => { if (phase === 'watching') discard('陪看连接已断开或已被停止。'); };
    recorder.ondataavailable = upload;
    recorder.onstop = completed;
    recorder.onerror = () => discard('浏览器无法继续接收音画。');
    video.onended = () => finish('ended');
    audio.onended = () => finish('ended');
    panel('watching', audioOnly ? '正在一起听' : '正在陪看', '现在可以播放了',
      audioOnly ? '回到刚才选的标签页，从头播放歌曲，播完点击「停止共享」。' :
        '回到刚才选的标签页，从头播放 MV。播完点浏览器的「停止共享」，或在对话里说「看完了」。',
      '请保留本页。暂停或拖动进度条也会被记录。');
    el('icon').setAttribute('d', 'M2 2h14v14H2Z');
    el('action').disabled = false;
    el('label').textContent = '结束并写乐评';
    started = lastReceived = performance.now();
    recorder.start(1000);
    timer = setInterval(tick, 500);
  } catch (e) { discard(e.message); }
}
el('action').onclick = () => phase === 'watching' ? finish('finish') : choose();
el('cancel').onclick = () => discard();
window.addEventListener('pagehide', () => {
  if (['watching','finishing'].includes(phase)) discard();
  else release();
});
if (!navigator.mediaDevices?.getDisplayMedia || !window.MediaRecorder) {
  panel('error', '无法共享', '需要桌面浏览器', '请用桌面版 Chrome 打开这个链接。', '本次等待共享的时间为 3 分钟。');
}
