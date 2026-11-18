(() => {
  const backdrop = document.querySelector('[data-message-drawer]');
  if (!backdrop) return;

  const clientId = backdrop.dataset.clientId || '';
  const templateSelect = backdrop.querySelector('[data-message-template]');
  const contextSelect = backdrop.querySelector('[data-message-context]');
  const textarea = backdrop.querySelector('[data-message-text]');
  const status = backdrop.querySelector('[data-message-status]');
  let templates = [];
  let composed = null;
  let statusTimer = null;

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function showStatus(text, error = false) {
    status.textContent = text;
    status.hidden = false;
    status.classList.toggle('is-error', error);
    clearTimeout(statusTimer);
    statusTimer = setTimeout(() => { status.hidden = true; }, 5000);
  }

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(result.detail) ? result.detail.map(item => item.msg).join('; ') : result.detail;
      throw new Error(detail || 'Не удалось выполнить действие.');
    }
    return result;
  }

  function resetTemplateOptions() {
    templateSelect.innerHTML = templates.length
      ? templates.map(item => '<option value="' + escapeHtml(item.id) + '">' + escapeHtml(item.name) + '</option>').join('')
      : '<option value="">Шаблонов нет</option>';
  }

  async function loadTemplates() {
    if (templates.length) return;
    templates = await request('/api/message-templates');
    resetTemplateOptions();
  }

  function contextPayload() {
    const value = contextSelect.value || '';
    const [kind, id] = value.split(':');
    const payload = {};
    if (kind === 'policy' && id) payload.policy_id = id;
    if (kind === 'request' && id) payload.request_id = id;
    return payload;
  }

  async function compose() {
    if (!templateSelect.value) {
      textarea.value = '';
      showStatus('Сначала создайте шаблон в разделе «Шаблоны».', true);
      return;
    }
    try {
      composed = await request('/api/clients/' + clientId + '/compose-message', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ template_id: templateSelect.value, ...contextPayload() }),
      });
      textarea.value = composed.text;
      const who = composed.phone ? 'Телефон: ' + composed.phone : 'Телефон не указан';
      showStatus('Шаблон «' + composed.template_name + '». ' + who + '.');
    } catch (error) {
      textarea.value = '';
      showStatus(error.message, true);
    }
  }

  async function open() {
    backdrop.hidden = false;
    document.body.classList.add('message-drawer-open');
    textarea.value = '';
    try {
      await loadTemplates();
    } catch (error) {
      showStatus(error.message, true);
      return;
    }
    await compose();
    textarea.focus();
  }

  function close() {
    backdrop.hidden = true;
    document.body.classList.remove('message-drawer-open');
  }

  function whatsappLink(text) {
    let digits = String(composed?.phone || '').replace(/\D/g, '');
    if (digits.length === 11 && digits.startsWith('8')) digits = '7' + digits.slice(1);
    if (digits.length === 10) digits = '7' + digits;
    if (!digits) return null;
    return 'https://wa.me/' + digits + '?text=' + encodeURIComponent(text);
  }

  function telegramLink(text) {
    const contact = String(composed?.telegram_contact || '')
      .replace(/^https:\/\/t\.me\//, '')
      .replace(/^t\.me\//, '')
      .replace(/^@/, '')
      .trim();
    if (contact) return 'https://t.me/' + encodeURIComponent(contact) + '?text=' + encodeURIComponent(text);
    return 'tg://msg?text=' + encodeURIComponent(text);
  }

  async function logSent(channel, text) {
    try {
      await request('/api/clients/' + clientId + '/messages', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          template_id: templateSelect.value || null,
          channel,
          body: text,
        }),
      });
      return true;
    } catch (error) {
      showStatus(error.message, true);
      return false;
    }
  }

  async function send(channel) {
    const text = textarea.value.trim();
    if (!text) {
      showStatus('Текст сообщения пуст.', true);
      return;
    }
    const url = channel === 'whatsapp' ? whatsappLink(text) : telegramLink(text);
    if (!url) {
      showStatus('У клиента не указан телефон для WhatsApp.', true);
      return;
    }
    window.open(url, '_blank', 'noopener');
    if (await logSent(channel, text)) {
      showStatus(
        channel === 'whatsapp'
          ? 'WhatsApp открыт с текстом. Отправка записана в ленту клиента.'
          : 'Telegram открыт с текстом. Отправка записана в ленту клиента.',
      );
    }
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

  async function copyText() {
    const text = textarea.value.trim();
    if (!text) {
      showStatus('Текст сообщения пуст.', true);
      return;
    }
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
      if (await logSent('copy', text)) {
        showStatus('Текст скопирован. Отправка записана в ленту клиента.');
      }
    } catch (_) {
      showStatus('Не удалось скопировать текст.', true);
    }
  }

  document.addEventListener('click', event => {
    if (event.target.closest('[data-message-open]')) {
      open();
      return;
    }
    if (event.target.closest('[data-message-close]')) {
      close();
      return;
    }
    if (event.target === backdrop) close();
  });

  backdrop.addEventListener('click', event => {
    if (event.target.closest('[data-message-whatsapp]')) send('whatsapp');
    if (event.target.closest('[data-message-telegram]')) send('telegram');
    if (event.target.closest('[data-message-copy]')) copyText();
  });

  templateSelect.addEventListener('change', compose);
  contextSelect.addEventListener('change', compose);

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !backdrop.hidden) close();
  });
})();
