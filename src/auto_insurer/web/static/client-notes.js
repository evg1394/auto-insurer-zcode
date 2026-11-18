(() => {
  const root = document.querySelector('[data-client-notes]');
  if (!root) return;

  const clientId = root.dataset.clientId;
  const list = root.querySelector('[data-note-list]');
  const form = root.querySelector('[data-note-form]');
  const textarea = form.querySelector('textarea');
  const submit = root.querySelector('[data-note-submit]');
  const status = root.querySelector('[data-note-status]');
  let editingId = null;
  let statusTimer = null;

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function showStatus(message, error = false) {
    status.textContent = message;
    status.hidden = false;
    status.classList.toggle('is-error', error);
    clearTimeout(statusTimer);
    statusTimer = setTimeout(() => { status.hidden = true; }, 4000);
  }

  function formatDate(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return '';
    return date.toLocaleDateString('ru-RU') + ' ' +
      date.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
  }

  function noteHtml(note) {
    return '<article class="note-item' + (note.pinned ? ' is-pinned' : '') +
      '" data-note-id="' + escapeHtml(note.id) + '">' +
      '<div class="note-head"><span class="note-date">' + escapeHtml(formatDate(note.created_at)) + '</span>' +
      (note.pinned ? '<span class="note-pinned-label">Закреплено</span>' : '') +
      '</div>' +
      '<p class="note-body">' + escapeHtml(note.body) + '</p>' +
      '<div class="note-actions">' +
      '<button type="button" data-note-pin>' + (note.pinned ? 'Открепить' : 'Закрепить') + '</button>' +
      '<button type="button" data-note-edit>Изменить</button>' +
      '<button class="note-delete" type="button" data-note-delete>Удалить</button>' +
      '</div>' +
      '</article>';
  }

  function render(notes) {
    list.innerHTML = notes.length
      ? notes.map(noteHtml).join('')
      : '<p class="client360-empty">Заметок нет. Добавьте, что важно помнить о клиенте.</p>';
  }

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    if (response.status === 204) return null;
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(result.detail) ? result.detail[0]?.msg : result.detail;
      throw new Error(detail || 'Не удалось выполнить действие.');
    }
    return result;
  }

  async function load() {
    try {
      render(await request('/api/clients/' + clientId + '/notes'));
    } catch (error) {
      showStatus(error.message, true);
    }
  }

  function openForm(note = null) {
    editingId = note ? note.id : null;
    textarea.value = note ? note.body : '';
    submit.textContent = note ? 'Сохранить' : 'Добавить';
    form.hidden = false;
    textarea.focus();
  }

  function closeForm() {
    editingId = null;
    form.hidden = true;
    textarea.value = '';
    submit.textContent = 'Добавить';
  }

  function actionId(element) {
    return element.closest('[data-note-id]')?.dataset.noteId || '';
  }

  root.addEventListener('click', async event => {
    if (event.target.closest('[data-note-new]')) {
      openForm();
      return;
    }
    if (event.target.closest('[data-note-cancel]')) {
      closeForm();
      return;
    }
    if (event.target.closest('[data-note-edit]')) {
      const note = {
        id: actionId(event.target),
        body: event.target.closest('[data-note-id]').querySelector('.note-body').textContent,
      };
      openForm(note);
      return;
    }
    if (event.target.closest('[data-note-pin]')) {
      const button = event.target.closest('[data-note-pin]');
      const card = button.closest('[data-note-id]');
      const pinned = !card.classList.contains('is-pinned');
      button.disabled = true;
      try {
        await request('/api/clients/' + clientId + '/notes/' + card.dataset.noteId, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ pinned }),
        });
        await load();
        showStatus(pinned ? 'Заметка закреплена.' : 'Заметка откреплена.');
      } catch (error) {
        button.disabled = false;
        showStatus(error.message, true);
      }
      return;
    }
    if (event.target.closest('[data-note-delete]')) {
      const button = event.target.closest('[data-note-delete]');
      const noteId = actionId(button);
      if (!noteId || !window.confirm('Удалить заметку?')) return;
      button.disabled = true;
      try {
        await request('/api/clients/' + clientId + '/notes/' + noteId, { method: 'DELETE' });
        await load();
        showStatus('Заметка удалена.');
      } catch (error) {
        button.disabled = false;
        showStatus(error.message, true);
      }
    }
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const body = textarea.value.trim();
    if (!body) {
      showStatus('Введите текст заметки.', true);
      return;
    }
    submit.disabled = true;
    try {
      if (editingId) {
        await request('/api/clients/' + clientId + '/notes/' + editingId, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ body }),
        });
      } else {
        await request('/api/clients/' + clientId + '/notes', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ body }),
        });
      }
      closeForm();
      await load();
      showStatus('Заметка сохранена.');
    } catch (error) {
      showStatus(error.message, true);
    } finally {
      submit.disabled = false;
    }
  });
})();
