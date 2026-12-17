syncToggle();
function initReading(index) {
  const links = all('.reading-index a');
  const parts = links.map(a => document.getElementById(a.hash.slice(1)));
  const menu = document.createElement('select');
  menu.setAttribute('aria-label', '跳到乐评章节');
  menu.add(new Option('目录　/　选择章节',''));
  links.forEach((a,i) => {
    menu.add(new Option(a.querySelector('i').textContent + '　' + a.querySelector('span').textContent, i));
    a.onclick = () => {parts[i].querySelector('details').open = true;};
  });
  menu.onchange = () => {
    if (menu.value !== '') links[Number(menu.value)].click();
    menu.value = '';
  };
  index.appendChild(menu);
  let active;
  function locate() {
    const line = Math.max(innerHeight * .27, index.getBoundingClientRect().top + 4);
    const next = parts.findLastIndex(section => section.getBoundingClientRect().top <= line);
    if (active === next) return;
    links[active]?.removeAttribute('aria-current');
    active = next;
    links[active]?.setAttribute('aria-current','location');
  }
  window.addEventListener('scroll',locate,{passive:true});
  window.addEventListener('resize',locate);
  locate();
}
if (one('.reading-index')) initReading(one('.reading-index'));
