(() => {
  const button = document.querySelector('[data-summary-copy]');
  const source = document.querySelector('[data-summary-text]');
  const message = document.getElementById('summary-message');
  if (!button || !source) return;

  function say(text, isError = false) {
    message.textContent = text;
    message.hidden = false;
    message.classList.toggle('is-error', isError);
    clearTimeout(say.timer);
    say.timer = setTimeout(() => { message.hidden = true; }, 4000);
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

  button.addEventListener('click', async () => {
    const text = source.value.trim();
    if (!text) return;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        try {
          await navigator.clipboard.writeText(text);
        } catch (_) {
          fallbackCopy(text);
        }
      } else {
        fallbackCopy(text);
      }
      say('Сводка скопирована — можно вставить в Telegram или письмо.');
    } catch (_) {
      say('Не удалось скопировать. Выделите текст и скопируйте вручную.', true);
    }
  });
})();
