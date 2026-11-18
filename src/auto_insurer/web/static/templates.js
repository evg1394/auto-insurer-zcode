(() => {
  const list = document.querySelector('[data-template-list]');
  const form = document.querySelector('[data-template-form]');
  if (!list || !form) return;

  const message = document.getElementById('template-message');
  const error = form.querySelector('[data-template-error]');
  const nameInput = form.querySelector('[data-template-name]');
  const textInput = form.querySelector('[data-template-text]');
  const title = form.querySelector('[data-template-form-title]');
  let editingId = null;

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function showMessage(text, isError = false) {
    message.textContent = text;
    message.hidden = false;
    message.classList.toggle('is-error', isError);
    clearTimeout(showMessage.timer);
    showMessage.timer = setTimeout(() => { message.hidden = true; }, 4000);
  }

  function showError(text) {
    error.textContent = text;
    error.hidden = false;
  }

  function clearError() {
    error.textContent = '';
    error.hidden = true;
  }

  function itemHtml(template) {
    return '<article class="template-item" data-template-id="' + escapeHtml(template.id) + '">' +
      '<div class="template-item-head"><b>' + escapeHtml(template.name) + '</b>' +
      '<span class="template-item-actions">' +
      '<button type="button" data-template-edit>Изменить</button>' +
      '<button class="template-delete" type="button" data-template-delete>Удалить</button>' +
      '</span></div>' +
      '<pre class="template-body">' + escapeHtml(template.body) + '</pre>' +
      '</article>';
  }

  function render(templates) {
    list.innerHTML = templates.length
      ? templates.map(itemHtml).join('')
      : '<p class="client360-empty">Шаблонов пока нет. Нажмите «+ Новый шаблон».</p>';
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

  async function load() {
    try {
      render(await request('/api/message-templates'));
    } catch (err) {
      showMessage(err.message, true);
    }
  }

  function openForm(template = null) {
    editingId = template ? template.id : null;
    title.textContent = template ? 'Изменить шаблон' : 'Новый шаблон';
    nameInput.value = template ? template.name : '';
    textInput.value = template ? template.body : '';
    form.hidden = false;
    clearError();
    nameInput.focus();
  }

  function closeForm() {
    editingId = null;
    form.hidden = true;
    clearError();
  }

  document.addEventListener('click', async event => {
    if (event.target.closest('[data-template-new]')) {
      openForm();
      return;
    }
    if (event.target.closest('[data-template-cancel]')) {
      closeForm();
      return;
    }
    if (event.target.closest('[data-insert-variable]')) {
      const code = event.target.closest('[data-insert-variable]').dataset.insertVariable;
      const placeholder = '{{' + code + '}}';
      const start = textInput.selectionStart ?? textInput.value.length;
      const end = textInput.selectionEnd ?? textInput.value.length;
      textInput.value = textInput.value.slice(0, start) + placeholder + textInput.value.slice(end);
      textInput.selectionStart = textInput.selectionEnd = start + placeholder.length;
      textInput.focus();
      return;
    }
    const editButton = event.target.closest('[data-template-edit]');
    if (editButton) {
      const card = editButton.closest('[data-template-id]');
      const name = card.querySelector('b').textContent;
      const body = card.querySelector('.template-body').textContent;
      openForm({ id: card.dataset.templateId, name, body });
      return;
    }
    const deleteButton = event.target.closest('[data-template-delete]');
    if (deleteButton) {
      const card = deleteButton.closest('[data-template-id]');
      if (!window.confirm('Удалить шаблон «' + card.querySelector('b').textContent + '»?')) return;
      deleteButton.disabled = true;
      try {
        await request('/api/message-templates/' + card.dataset.templateId, { method: 'DELETE' });
        await load();
        showMessage('Шаблон удалён.');
      } catch (err) {
        deleteButton.disabled = false;
        showMessage(err.message, true);
      }
      return;
    }
    if (event.target.closest('[data-template-save]')) {
      const name = nameInput.value.trim();
      const body = textInput.value.trim();
      if (!name) {
        showError('Укажите название шаблона.');
        nameInput.focus();
        return;
      }
      if (!body) {
        showError('Введите текст шаблона.');
        textInput.focus();
        return;
      }
      const button = event.target.closest('[data-template-save]');
      button.disabled = true;
      try {
        const payload = { name, body };
        await request(
          editingId ? '/api/message-templates/' + editingId : '/api/message-templates',
          {
            method: editingId ? 'PUT' : 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          },
        );
        closeForm();
        await load();
        showMessage('Шаблон сохранён.');
      } catch (err) {
        showError(err.message);
      } finally {
        button.disabled = false;
      }
    }
  });
})();
