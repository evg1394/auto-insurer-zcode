(() => {
  const list = document.querySelector('[data-reason-list]');
  const form = document.querySelector('[data-reason-form]');
  if (!list || !form) return;

  const message = document.getElementById('reason-message');
  const error = form.querySelector('[data-reason-error]');
  const labelInput = form.querySelector('[data-reason-label]');
  const activeInput = form.querySelector('[data-reason-active]');
  const title = form.querySelector('[data-reason-form-title]');
  let editingId = null;
  let reasons = [];

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function say(text, isError = false) {
    message.textContent = text;
    message.hidden = !text;
    message.classList.toggle('is-error', Boolean(isError));
    clearTimeout(say.timer);
    say.timer = setTimeout(() => { message.hidden = true; }, 4000);
  }

  function showError(text) {
    error.textContent = text;
    error.hidden = false;
  }

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    if (response.status === 204) return null;
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(result.detail)
        ? result.detail.map(item => item.msg).join('; ')
        : result.detail;
      throw new Error(detail || 'Не удалось выполнить действие.');
    }
    return result;
  }

  function itemHtml(reason) {
    return '<article class="template-item" data-reason-id="' + escapeHtml(reason.id) + '">' +
      '<div class="template-item-head"><b>' + escapeHtml(reason.label) + '</b>' +
      '<span class="template-item-actions">' +
      '<span class="tag">' + (reason.is_active ? 'активна' : 'скрыта') + '</span>' +
      '<button type="button" data-reason-edit>Изменить</button>' +
      '<button type="button" data-reason-toggle>' + (reason.is_active ? 'Скрыть' : 'Вернуть') + '</button>' +
      '<button class="template-delete" type="button" data-reason-delete>Удалить</button>' +
      '</span></div></article>';
  }

  function render() {
    list.innerHTML = reasons.length
      ? reasons.map(itemHtml).join('')
      : '<p class="client360-empty">Причин пока нет. Нажмите «+ Новая причина».</p>';
  }

  async function load() {
    try {
      reasons = await request('/api/refusal-reasons');
      render();
    } catch (err) {
      say(err.message, true);
    }
  }

  function openForm(reason = null) {
    editingId = reason ? reason.id : null;
    title.textContent = reason ? 'Изменить причину' : 'Новая причина';
    labelInput.value = reason ? reason.label : '';
    activeInput.checked = reason ? reason.is_active : true;
    form.hidden = false;
    error.hidden = true;
    labelInput.focus();
  }

  function closeForm() {
    editingId = null;
    form.hidden = true;
    error.hidden = true;
  }

  async function save() {
    const label = labelInput.value.trim();
    if (!label) {
      showError('Укажите причину.');
      labelInput.focus();
      return;
    }
    const button = form.querySelector('[data-reason-save]');
    button.disabled = true;
    try {
      const payload = { label, is_active: activeInput.checked };
      if (editingId) {
        await request('/api/refusal-reasons/' + editingId, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      } else {
        await request('/api/refusal-reasons', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      }
      closeForm();
      await load();
      say('Причина сохранена.');
    } catch (err) {
      showError(err.message);
    } finally {
      button.disabled = false;
    }
  }

  document.addEventListener('click', async event => {
    if (event.target.closest('[data-reason-new]')) {
      openForm();
      return;
    }
    if (event.target.closest('[data-reason-cancel]')) {
      closeForm();
      return;
    }
    if (event.target.closest('[data-reason-save]')) {
      save();
      return;
    }
    const card = event.target.closest('[data-reason-id]');
    if (!card) return;
    const reason = reasons.find(item => item.id === card.dataset.reasonId);
    if (!reason) return;
    if (event.target.closest('[data-reason-edit]')) {
      openForm(reason);
      return;
    }
    if (event.target.closest('[data-reason-toggle]')) {
      const button = event.target.closest('[data-reason-toggle]');
      button.disabled = true;
      try {
        await request('/api/refusal-reasons/' + reason.id, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ is_active: !reason.is_active }),
        });
        await load();
        say(reason.is_active ? 'Причина скрыта.' : 'Причина снова доступна.');
      } catch (err) {
        button.disabled = false;
        say(err.message, true);
      }
      return;
    }
    if (event.target.closest('[data-reason-delete]')) {
      if (!window.confirm('Удалить причину «' + reason.label + '»? В старых заявках она станет «Не указана».')) return;
      const button = event.target.closest('[data-reason-delete]');
      button.disabled = true;
      try {
        await request('/api/refusal-reasons/' + reason.id, { method: 'DELETE' });
        await load();
        say('Причина удалена.');
      } catch (err) {
        button.disabled = false;
        say(err.message, true);
      }
    }
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !form.hidden) closeForm();
  });

  load();
})();
