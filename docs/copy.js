'use strict';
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
