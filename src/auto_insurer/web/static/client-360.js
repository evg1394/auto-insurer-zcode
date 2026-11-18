(() => {
  const toast = document.createElement('div');
  toast.className = 'client360-toast';
  toast.hidden = true;
  document.body.appendChild(toast);
  let timer = null;

  function show(message) {
    toast.textContent = message;
    toast.hidden = false;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => { toast.hidden = true; }, 1800);
  }

  function fallbackCopy(text) {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', 'readonly');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    if (!copied) throw new Error('copy failed');
  }

  async function copy(value) {
    const text = String(value || '').trim();
    if (!text) return;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        fallbackCopy(text);
      }
      show('Скопировано: ' + text);
    } catch (_) {
      try {
        fallbackCopy(text);
        show('Скопировано: ' + text);
      } catch (_) {
        show('Не удалось скопировать');
      }
    }
  }

  document.querySelectorAll('[data-copy]').forEach(element => {
    element.classList.add('is-copyable');
    if (element.tagName !== 'BUTTON') element.setAttribute('tabindex', '0');
    element.addEventListener('click', () => copy(element.dataset.copy));
    element.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        copy(element.dataset.copy);
      }
    });
  });
})();
