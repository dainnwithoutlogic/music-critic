// The card makes no network requests. Online cues are ordinary outbound links.
function initMovie() {
  const shots = all('.still'), viewer = one('#frame-viewer'), select = one('#compare');
  const player = one('#mv-player'), video = player.querySelector('video'), file = one('#mv-file');
  const cues = all('.listen-word'), status = one('#mv-error');
  const useLocal = one('#use-local'), caption = one('.watch-label b'), online = caption.textContent;
  one('.read-hint').hidden = cues.length === 0;
  let current = 0, pending = 0;
  for (const dlg of [viewer,player]) {
    dlg.querySelector('.dismiss').onclick = () => dlg.close();
    dlg.addEventListener('click', event => {
      if (event.target !== dlg) return;
      const rect = dlg.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right ||
          event.clientY < rect.top || event.clientY > rect.bottom) dlg.close();
    });
  }
  function problem(message) {
    status.textContent = message;
    status.hidden = false;
  }
  function seek() {
    if (!player.open) return;
    if (pending >= video.duration) {
      problem('这个时间已超出视频时长，请核对版本或选择同版 MV。');
      return;
    }
    video.currentTime = pending;
    video.play().catch(err => {
      if (err.name === 'NotAllowedError') problem('已定位，点击播放继续。');
    });
  }
  function watch(start, clock) {
    pending = Number(start || 0);
    status.hidden = true;
    one('#mv-at').textContent = 'MV  /  ' + (clock || '00:00');
    if (!player.open) player.showModal();
    if (!video.hasAttribute('src')) {
      problem('选择本机的同版视频，文件只在本页播放。');
      file.click();
    } else if (video.readyState >= 1 && !video.error) seek();
    else { video.preload = 'auto'; video.load(); }
  }
  video.onloadedmetadata = seek;
  video.onerror = () => problem('视频不可用或浏览器不支持此格式，请重新选择。');
  player.onclose = () => video.pause();
  one('#pick-movie').onclick = () => file.click();
  file.onchange = () => {
    if (!file.files.length) return;
    if (video.src.startsWith('blob:')) URL.revokeObjectURL(video.src);
    status.hidden = true;
    video.preload = 'auto';
    video.src = URL.createObjectURL(file.files[0]);
    file.value = '';
    caption.textContent = '播放本地 MV';
    if (useLocal) useLocal.textContent = '切回在线';
    video.load();
  };
  if (useLocal) useLocal.onclick = () => {
    if (!video.hasAttribute('src')) { watch(0); return; }
    URL.revokeObjectURL(video.src);
    video.removeAttribute('src');
    video.load();
    useLocal.textContent = '用本地 MV';
    caption.textContent = online;
  };
  for (const el of all('.poster,.listen-word')) {
    el.onclick = event => {
      if (el.href && !video.hasAttribute('src')) return;
      event.preventDefault();
      watch(el.dataset.start, el.dataset.clock);
    };
  }
  function label(shot) {
    return shot.querySelector('time').textContent + '  ' + shot.querySelector('b').textContent;
  }
  function photo(id, shot) {
    const img = one(id + '-photo');
    img.closest('figure').hidden = !shot;
    if (!shot) return;
    img.src = shot.querySelector('img').src;
    img.alt = shot.querySelector('b').textContent;
    one(id + '-name').textContent = label(shot);
  }
  function compare() {
    const other = shots[select.value];
    viewer.classList.toggle('comparing', Boolean(other));
    photo('#other', other);
  }
  function show(index) {
    current = (index + shots.length) % shots.length;
    const shot = shots[current], clock = shot.querySelector('time').textContent;
    const cue = cues.find(el => el.dataset.start === shot.dataset.start);
    const paragraph = cue?.closest('p,li,tr,blockquote,h3');
    const note = one('#frame-comment'), read = one('#read-shot');
    note.textContent = paragraph?.textContent.trim() || '';
    note.hidden = !note.textContent;
    read.hidden = !cue;
    read.onclick = () => {
      viewer.close();
      const section = cue.closest('details');
      if (section) section.open = true;
      cue.focus({preventScroll:true});
      cue.scrollIntoView({block:'center'});
    };
    const remote = shot.dataset.href && !video.hasAttribute('src');
    const link = document.createElement(remote ? 'a' : 'button');
    if (remote) {
      link.href = shot.dataset.href;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
    } else link.onclick = () => watch(shot.dataset.start, clock);
    link.textContent = '回看 ' + clock + (remote ? ' ↗' : '');
    one('#watch-shot').replaceChildren(link);
    one('#frame-number').textContent = '镜头  ' + (current + 1) + ' / ' + shots.length;
    photo('#frame', shot);
    if (select.value === String(current)) select.value = '';
    for (const option of select.options) option.disabled = option.value === String(current);
    compare();
    if (!viewer.open) viewer.showModal();
    viewer.scrollTop = 0;
  }
  select.add(new Option('单幅查看',''));
  shots.forEach((shot,i) => {
    select.add(new Option(label(shot),String(i)));
    shot.onclick = () => {select.value = ''; show(i);};
  });
  select.onchange = compare;
  one('#swap-shot').onclick = () => {
    const other = Number(select.value);
    select.options[current + 1].disabled = false;
    select.value = String(current);
    show(other);
  };
  for (const element of all('#frame-viewer label,#prev-shot,#next-shot')) element.hidden = shots.length < 2;
  one('#prev-shot').onclick = () => show(current - 1);
  one('#next-shot').onclick = () => show(current + 1);
  viewer.onkeydown = event => {
    if (event.target === select || player.open || shots.length < 2) return;
    if (event.key === 'ArrowLeft') show(current - 1);
    if (event.key === 'ArrowRight') show(current + 1);
  };
}
initMovie();
