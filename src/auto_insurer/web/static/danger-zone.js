(() => {
  const zone = document.getElementById('danger-zone');
  if (!zone) return;

  const list = document.getElementById('danger-clients');
  const message = document.getElementById('danger-message');
  const selectedButton = zone.querySelector('[data-danger="clients-selected"]');
  let clients = [];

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
    message.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function selectedIds() {
    return [...list.querySelectorAll('input[type="checkbox"]:checked')].map(box => box.value);
  }

  function renderClients() {
    if (!clients.length) {
      list.innerHTML = '<p class="muted">Клиентов нет.</p>';
      selectedButton.disabled = true;
      return;
    }
    list.innerHTML = clients.map(client => {
      const name = [client.last_name, client.first_name, client.middle_name]
        .filter(Boolean).join(' ') || client.organization_name || 'Без имени';
      return '<label class="danger-client"><input type="checkbox" value="' + escapeHtml(client.id) + '">' +
        escapeHtml(name) + '</label>';
    }).join('');
    selectedButton.disabled = true;
  }

  async function loadClients() {
    try {
      const response = await fetch('/api/clients?limit=500');
      clients = response.ok ? await response.json() : [];
    } catch (_) {
      clients = [];
    }
    renderClients();
  }

  async function post(url, payload) {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.detail || 'Не удалось выполнить удаление.');
    return result;
  }

  function safetyLine(result) {
    return result.safety_copy ? ' Страховочная копия: ' + result.safety_copy : '';
  }

  async function run(action) {
    try {
      if (action === 'clients-selected') {
        const ids = selectedIds();
        if (!ids.length) return say('Отметьте хотя бы одного клиента.', true);
        if (!window.confirm('Удалить выбранных клиентов: ' + ids.length + '? Это действие нельзя отменить.')) return;
        const result = await post('/api/maintenance/clients/delete', { confirm: true, client_ids: ids });
        say('Удалено клиентов: ' + result.clients + ', заявок: ' + result.requests +
          ', полисов: ' + result.policies + ', документов: ' + result.documents + '.' + safetyLine(result));
        await loadClients();
        return;
      }
      if (action === 'clients-all') {
        if (!window.confirm('Удалить ВСЕХ клиентов вместе с заявками, полисами и документами? Это действие нельзя отменить.')) return;
        const result = await post('/api/maintenance/clients/delete', { confirm: true, client_ids: null });
        say('Удалено клиентов: ' + result.clients + ', заявок: ' + result.requests +
          ', полисов: ' + result.policies + '.' + safetyLine(result));
        await loadClients();
        return;
      }
      if (action === 'requests') {
        if (!window.confirm('Удалить все заявки? История статусов и расчёты удалятся тоже.')) return;
        const result = await post('/api/maintenance/requests/delete', { confirm: true });
        say('Удалено заявок: ' + result.deleted + '.' + safetyLine(result));
        return;
      }
      if (action === 'tasks') {
        if (!window.confirm('Удалить все задачи?')) return;
        const result = await post('/api/maintenance/tasks/delete', { confirm: true });
        say('Удалено задач: ' + result.deleted + '.' + safetyLine(result));
        return;
      }
      if (action === 'documents') {
        if (!window.confirm('Удалить все документы вместе со сканами? Клиенты и полисы останутся.')) return;
        const result = await post('/api/maintenance/documents/delete', { confirm: true });
        say('Удалено документов: ' + result.documents + ', файлов: ' + result.files + '.' + safetyLine(result));
        return;
      }
      if (action === 'reset') {
        const phrase = window.prompt(
          'Полный сброс удалит всех клиентов, заявки, полисы, задачи и документы.\n' +
          'Настройки и шаблоны останутся.\n\nВведите слово УДАЛИТЬ, чтобы продолжить:'
        );
        if (phrase === null) return;
        if (phrase.trim().toUpperCase() !== 'УДАЛИТЬ') {
          return say('Слово не совпало — сброс отменён.', true);
        }
        const result = await post('/api/maintenance/reset', { confirm: phrase });
        say('CRM очищена. Удалено записей: ' + result.total + ', файлов: ' + result.files + '.' + safetyLine(result));
        await loadClients();
      }
    } catch (error) {
      say(error.message || 'Не удалось выполнить удаление.', true);
    }
  }

  zone.addEventListener('change', event => {
    if (event.target.matches('input[type="checkbox"]')) {
      selectedButton.disabled = selectedIds().length === 0;
    }
  });

  zone.addEventListener('click', event => {
    const button = event.target.closest('[data-danger]');
    if (button && !button.disabled) run(button.dataset.danger);
  });

  loadClients();
})();
