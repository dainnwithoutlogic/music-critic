'use strict';
const select = query => document.querySelector(query);
const audio = select('#audio');
const seek = select('.wave input');
const notice = select('#alert');
const transports = document.querySelectorAll('.transport');
const cues = document.querySelectorAll('[data-seek]');
const video = select('video');
const dialog = select('dialog');
let segment = null;
let frame = null;

function update() {
  if (segment && audio.currentTime >= Number(segment.dataset.seek) + 5) {
    audio.pause();
    audio.currentTime = Number(segment.dataset.seek) + 5;
    segment = null;
  }
  const t = audio.currentTime;
  seek.value = t;
  seek.setAttribute('aria-valuetext', Math.round(t) + ' 秒，共 40 秒');
  select('#time').textContent = '00:' + String(Math.floor(t)).padStart(2,'0');
  select('#elapsed').setAttribute('width', Math.min(t / 40, 1) * 736);
}

function sync() {
  const running = !audio.paused;
  document.body.classList.toggle('playing', running);
  transports.forEach(button => {
    button.setAttribute('aria-label', running ? '暂停《夜航》' : '播放《夜航》');
    button.querySelector('use').setAttribute('href', running ? '#pause' : '#play');
    const label = button.querySelector('span');
    if (label) label.textContent = running ? '暂停《夜航》' : '试听《夜航》';
  });
  cues.forEach(button => {
    const active = running && button === segment;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
    button.querySelector('use').setAttribute('href', active ? '#pause' : '#play');
  });
  cancelAnimationFrame(frame);
  if (running) frame = requestAnimationFrame(tick);
}
function tick() {
  update();
  if (!audio.paused) frame = requestAnimationFrame(tick);
}
async function start() {
  notice.textContent = '';
  try {
    await audio.play();
    sync();
  } catch (error) {
    if (error.name !== 'AbortError') notice.textContent = '没能播放《夜航》，请检查网络或刷新页面。';
  }
}
transports.forEach(button => button.addEventListener('click', () => {
  segment = null;
  if (audio.paused) {
    if (audio.ended || audio.currentTime >= 39.99) audio.currentTime = 0;
    start();
  } else audio.pause();
}));
cues.forEach(button => button.addEventListener('click', () => {
  if (segment === button && !audio.paused) {
    segment = null;
    audio.pause();
    return;
  }
  segment = button;
  audio.currentTime = Number(button.dataset.seek);
  start();
}));
seek.addEventListener('input', () => {
  segment = null;
  audio.currentTime = Number(seek.value);
  update();
  sync();
});
audio.addEventListener('timeupdate', update);
audio.addEventListener('play', sync);
audio.addEventListener('pause', sync);
audio.addEventListener('ended', sync);
update();
sync();

document.querySelectorAll('[data-movie]').forEach(button => {
  button.addEventListener('click', () => {
    audio.pause();
    dialog.showModal();
    video.currentTime = Number(button.dataset.movie);
    video.play().catch(() => {
      if (video.error) {
        dialog.close();
        window.location.href = 'mv.html';
      }
    });
  });
});
select('dialog button').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => video.pause());
dialog.addEventListener('click', event => {
  if (event.target === dialog) dialog.close();
});
document.querySelectorAll('[data-copy]').forEach(button => {
  const original = button.textContent;
  const text = document.getElementById(button.dataset.copy);
  let timer;
  button.addEventListener('click', async () => {
    clearTimeout(timer);
    try {
      await navigator.clipboard.writeText(text.textContent);
      button.textContent = '已复制 ✓';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(text);
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = '已选中，请手动复制';
    }
    timer = setTimeout(() => { button.textContent = original; }, 2200);
  });
});
