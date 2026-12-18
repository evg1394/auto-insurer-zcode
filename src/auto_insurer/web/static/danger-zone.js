(() => {
  const zone = document.getElementById('danger-zone');
  if (!zone) return;

  const list = document.getElementById('danger-clients');
  const message = document.getElementById('danger-message');
  const search = document.getElementById('danger-client-search');
  const selectVisible = document.getElementById('danger-select-visible');
  const selectedCount = document.getElementById('danger-selected-count');
  const selectedButton = zone.querySelector('[data-danger="clients-selected"]');
  const tokenMeta = document.querySelector('meta[name="crm-shutdown-token"]');
  const crmToken = tokenMeta ? tokenMeta.content : '';
  let clients = [];
  const selected = new Set();
  let searchTimer = null;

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
    return [...selected];
  }

  function clientName(client) {
    return [client.last_name, client.first_name, client.middle_name]
      .filter(Boolean).join(' ') || client.organization_name || 'Без имени';
  }

  function clientPhone(client) {
    const contact = (client.contacts || []).find(item =>
      item.contact_type === 'phone' && !item.archived_at);
    return contact ? contact.value : '';
  }

  function refreshSelectionState() {
    selectedButton.disabled = selected.size === 0;
    selectedCount.textContent = 'Выбрано: ' + selected.size;
    const visibleIds = clients.map(client => client.id);
    const allSelected = visibleIds.length > 0 && visibleIds.every(id => selected.has(id));
    selectVisible.disabled = visibleIds.length === 0;
    selectVisible.textContent = allSelected ? 'Снять выбор' : 'Выбрать всех найденных';
  }

  function renderClients() {
    if (!clients.length) {
      list.innerHTML = '<p class="muted">Клиентов не найдено.</p>';
      refreshSelectionState();
      return;
    }
    list.innerHTML = clients.map(client =>
      '<label class="danger-client"><input type="checkbox" value="' + escapeHtml(client.id) + '"' +
        (selected.has(client.id) ? ' checked' : '') + '>' +
        '<span class="danger-client-name">' + escapeHtml(clientName(client)) + '</span>' +
        '<span class="danger-client-meta">' + escapeHtml(clientPhone(client)) + '</span></label>'
    ).join('');
    refreshSelectionState();
  }

  async function loadClients(query = '') {
    try {
      const url = '/api/clients?limit=500' + (query ? '&q=' + encodeURIComponent(query) : '');
      const response = await fetch(url);
      clients = response.ok ? await response.json() : [];
    } catch (_) {
      clients = [];
    }
    renderClients();
  }

  async function post(url, payload) {
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CRM-Token': crmToken },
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
        say('Удалено клиентов: ' + result.clients + ', задач: ' + result.requests +
          ', полисов: ' + result.policies + ', документов: ' + result.documents + '.' + safetyLine(result));
        selected.clear();
        await loadClients(search.value.trim());
        return;
      }
      if (action === 'clients-all') {
        if (!window.confirm('Удалить ВСЕХ клиентов вместе с задачами, полисами и документами? Это действие нельзя отменить.')) return;
        const result = await post('/api/maintenance/clients/delete', { confirm: true, client_ids: null });
        say('Удалено клиентов: ' + result.clients + ', задач: ' + result.requests +
          ', полисов: ' + result.policies + '.' + safetyLine(result));
        selected.clear();
        await loadClients(search.value.trim());
        return;
      }
      if (action === 'requests') {
        if (!window.confirm('Удалить все задачи? История статусов и расчёты удалятся тоже.')) return;
        const result = await post('/api/maintenance/requests/delete', { confirm: true });
        say('Удалено задач: ' + result.deleted + '.' + safetyLine(result));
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
          'Полный сброс удалит всех клиентов, задачи, полисы, задачи и документы.\n' +
          'Настройки и шаблоны останутся.\n\nВведите слово УДАЛИТЬ, чтобы продолжить:'
        );
        if (phrase === null) return;
        if (phrase.trim().toUpperCase() !== 'УДАЛИТЬ') {
          return say('Слово не совпало — сброс отменён.', true);
        }
        const result = await post('/api/maintenance/reset', { confirm: phrase });
        say('CRM очищена. Удалено записей: ' + result.total + ', файлов: ' + result.files + '.' + safetyLine(result));
        selected.clear();
        await loadClients(search.value.trim());
      }
    } catch (error) {
      say(error.message || 'Не удалось выполнить удаление.', true);
    }
  }

  zone.addEventListener('change', event => {
    if (!event.target.matches('.danger-client input[type="checkbox"]')) return;
    if (event.target.checked) selected.add(event.target.value);
    else selected.delete(event.target.value);
    refreshSelectionState();
  });

  search.addEventListener('input', () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => loadClients(search.value.trim()), 250);
  });

  selectVisible.addEventListener('click', () => {
    const visibleIds = clients.map(client => client.id);
    const allSelected = visibleIds.length > 0 && visibleIds.every(id => selected.has(id));
    visibleIds.forEach(id => {
      if (allSelected) selected.delete(id);
      else selected.add(id);
    });
    renderClients();
  });

  zone.addEventListener('click', event => {
    const button = event.target.closest('[data-danger]');
    if (button && !button.disabled) run(button.dataset.danger);
  });

  loadClients();
})();
