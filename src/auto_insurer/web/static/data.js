(() => {
  const fileInput = document.getElementById('backup-file');
  const fileName = document.getElementById('backup-file-name');
  const checkButton = document.getElementById('check-backup');
  const restoreButton = document.getElementById('restore-backup');
  const summary = document.getElementById('backup-summary');
  const message = document.getElementById('data-message');
  const scansToggle = document.getElementById('backup-scans');
  const downloadLink = document.getElementById('download-backup');
  const scansWarning = document.getElementById('backup-scans-warning');
  const tokenMeta = document.querySelector('meta[name="crm-shutdown-token"]');
  const crmToken = tokenMeta ? tokenMeta.content : '';
  let backup = null;
  let backupIsArchive = false;

  function authHeaders(extra) {
    return { ...(extra || {}), 'X-CRM-Token': crmToken };
  }

  const updateDownload = () => {
    const withScans = scansToggle.checked;
    downloadLink.href = withScans ? '/api/backup.zip' : '/api/backup.zip?scans=0';
    scansWarning.hidden = withScans;
  };
  scansToggle.addEventListener('change', updateDownload);
  updateDownload();

  function toBase64(bytes) {
    let binary = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  fileInput.addEventListener('change', () => {
    const file = fileInput.files && fileInput.files[0];
    fileName.textContent = file ? file.name : 'Файл не выбран';
  });

  const TABLE_LABELS = {
    clients: 'Клиенты', client_contacts: 'Контакты', client_relationships: 'Связи клиентов',
    client_addresses: 'Адреса', client_documents: 'Документы клиентов',
    driver_licenses: 'Водительские удостоверения',
    driver_license_categories: 'Категории ВУ', vehicles: 'Автомобили',
    client_vehicle_links: 'Связи клиент — авто', insured_objects: 'Объекты страхования',
    requests: 'Задачи', request_participants: 'Участники задач',
    request_objects: 'Объекты задач', request_status_history: 'История статусов',
    request_data_snapshots: 'Снимки данных',
    request_document_selections: 'Документы задач',
    calculation_attempts: 'Попытки расчёта', insurance_quotes: 'Предложения',
    client_document_files: 'Файлы сканов',
    issued_policies: 'Полисы', tasks: 'Задачи', integration_settings: 'Настройки интеграций',
  };

  function labelFor(name) {
    return TABLE_LABELS[name] || name;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function showMessage(text, kind) {
    message.textContent = text;
    message.dataset.kind = kind || '';
    message.hidden = !text;
  }

  function summaryRow(label, value) {
    const line = document.createElement('div');
    line.className = 'backup-row';
    const name = document.createElement('span');
    name.className = 'backup-row-label';
    name.textContent = label;
    const amount = document.createElement('strong');
    amount.textContent = String(value);
    line.append(name, amount);
    return line;
  }

  function warning(text) {
    const paragraph = document.createElement('p');
    paragraph.className = 'backup-warning';
    paragraph.textContent = text;
    return paragraph;
  }

  async function post(url, body) {
    const response = await fetch(url, {
      method: 'POST',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    });
    const result = await response.json().catch(() => ({}));
    return { ok: response.ok, result };
  }

  checkButton.addEventListener('click', async () => {
    backup = null;
    restoreButton.disabled = true;
    clear(summary);
    showMessage('');
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      showMessage('Сначала выберите файл резервной копии.', 'error');
      return;
    }
    let parsed;
    try {
      const bytes = new Uint8Array(await file.arrayBuffer());
      backupIsArchive = bytes.length > 3 && bytes[0] === 0x50 && bytes[1] === 0x4b;
      parsed = backupIsArchive ? toBase64(bytes) : JSON.parse(new TextDecoder().decode(bytes));
    } catch (error) {
      showMessage('Не удалось прочитать файл: это не резервная копия Auto Insurer.', 'error');
      return;
    }
    try {
      const { ok, result } = await post(
        backupIsArchive ? '/api/backup/archive/preview' : '/api/backup/preview',
        backupIsArchive ? { archive: parsed } : { backup: parsed },
      );
      if (!ok || !result.ok) {
        showMessage((result.errors || ['Не удалось проверить файл.']).join(' '), 'error');
        return;
      }
      backup = parsed;
      summary.appendChild(summaryRow(
        'Файл создан',
        result.created_at ? new Date(result.created_at).toLocaleString('ru-RU') : '—',
      ));
      summary.appendChild(summaryRow('Всего записей', result.total_rows));
      if (result.scans_count !== undefined) summary.appendChild(
        summaryRow('Сканы документов в копии', result.scans_count),
      );
      Object.entries(result.incoming || {})
        .filter(([, count]) => count > 0)
        .sort((a, b) => b[1] - a[1])
        .forEach(([name, count]) => summary.appendChild(summaryRow(labelFor(name), count)));
      (result.warnings || []).forEach((text) => summary.appendChild(warning(text)));
      restoreButton.disabled = false;
    } catch (error) {
      showMessage('Не удалось проверить файл.', 'error');
    }
  });

  restoreButton.addEventListener('click', async () => {
    if (!backup) return;
    const confirmed = window.confirm(
      'Заменить ВСЕ данные текущей базы содержимым файла? Перед заменой будет сохранена страховочная копия.',
    );
    if (!confirmed) return;
    restoreButton.disabled = true;
    try {
      const { ok, result } = await post(
        backupIsArchive ? '/api/backup/archive/restore' : '/api/backup/restore',
        backupIsArchive ? { archive: backup, confirm: true } : { backup, confirm: true },
      );
      if (!ok) {
        showMessage(result.detail || 'Не удалось восстановить данные.', 'error');
        restoreButton.disabled = false;
        return;
      }
      const scans = result.scans_included
        ? ' Сканы документов восстановлены: ' + result.scans_restored + '.'
        : result.scans_included === false ? ' Сканы документов в копии не было.' : '';
      const missing = Array.isArray(result.scans_missing) && result.scans_missing.length
        ? ' Не найдено файлов сканов: ' + result.scans_missing.join(', ') + '.'
        : '';
      showMessage(
        'Данные восстановлены.' + scans + missing + ' Страховочная копия: ' + (result.safety_copy || '—'),
        'ok',
      );
    } catch (error) {
      showMessage('Не удалось восстановить данные.', 'error');
      restoreButton.disabled = false;
    }
  });

  // --- Корзина: скрытые карточки клиентов. ---
  const trashBox = document.getElementById('trash-clients');

  function trashRow(client) {
    const line = document.createElement('div');
    line.className = 'backup-row';
    const info = document.createElement('div');
    const name = document.createElement('strong');
    name.textContent = client.name || 'Без имени';
    const meta = document.createElement('div');
    meta.className = 'field-hint';
    const parts = [];
    if (client.phone) parts.push(client.phone);
    if (client.archived_at) {
      parts.push('скрыт ' + new Date(client.archived_at).toLocaleDateString('ru-RU'));
    }
    meta.textContent = parts.join(' · ');
    info.append(name, meta);
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button button-secondary';
    button.textContent = 'Восстановить';
    button.addEventListener('click', () => restoreFromTrash(client.id, button));
    line.append(info, button);
    return line;
  }

  async function loadTrash() {
    if (!trashBox) return;
    clear(trashBox);
    try {
      const response = await fetch('/api/trash/clients');
      if (!response.ok) throw new Error();
      const clients = await response.json();
      if (!clients.length) {
        const empty = document.createElement('p');
        empty.className = 'muted';
        empty.textContent = 'Корзина пуста.';
        trashBox.appendChild(empty);
        return;
      }
      clients.forEach((client) => trashBox.appendChild(trashRow(client)));
    } catch (error) {
      const problem = document.createElement('p');
      problem.className = 'muted';
      problem.textContent = 'Не удалось загрузить корзину.';
      trashBox.appendChild(problem);
    }
  }

  async function restoreFromTrash(clientId, button) {
    button.disabled = true;
    try {
      const response = await fetch(`/api/clients/${clientId}/restore`, { method: 'POST' });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось восстановить клиента.');
      showMessage('Клиент восстановлен в рабочем списке.', 'ok');
      await loadTrash();
    } catch (error) {
      showMessage(error.message || 'Не удалось восстановить клиента.', 'error');
      button.disabled = false;
    }
  }

  loadTrash();

  // --- Корзина: удалённые задачи и полисы. ---
  const trashItemsBox = document.getElementById('trash-items');

  function trashItemRow(item) {
    const line = document.createElement('div');
    line.className = 'backup-row';
    const info = document.createElement('div');
    const name = document.createElement('strong');
    name.textContent = (item.entity_label || 'Запись') + ': ' + item.title;
    const meta = document.createElement('div');
    meta.className = 'field-hint';
    meta.textContent = item.deleted_at
      ? 'удалён ' + new Date(item.deleted_at).toLocaleDateString('ru-RU')
      : '';
    info.append(name, meta);
    const actions = document.createElement('div');
    actions.className = 'button-group';
    const restore = document.createElement('button');
    restore.type = 'button';
    restore.className = 'button button-secondary';
    restore.textContent = 'Восстановить';
    restore.addEventListener('click', () => restoreTrashItem(item.id, restore));
    const purge = document.createElement('button');
    purge.type = 'button';
    purge.className = 'button button-secondary';
    purge.textContent = 'Удалить навсегда';
    purge.addEventListener('click', () => purgeTrashItem(item, purge));
    actions.append(restore, purge);
    line.append(info, actions);
    return line;
  }

  async function loadTrashItems() {
    if (!trashItemsBox) return;
    clear(trashItemsBox);
    try {
      const response = await fetch('/api/trash/items');
      if (!response.ok) throw new Error();
      const items = await response.json();
      if (!items.length) {
        const empty = document.createElement('p');
        empty.className = 'muted';
        empty.textContent = 'Удалённых задач и полисов нет.';
        trashItemsBox.appendChild(empty);
        return;
      }
      items.forEach((item) => trashItemsBox.appendChild(trashItemRow(item)));
    } catch (error) {
      const problem = document.createElement('p');
      problem.className = 'muted';
      problem.textContent = 'Не удалось загрузить корзину.';
      trashItemsBox.appendChild(problem);
    }
  }

  async function restoreTrashItem(itemId, button) {
    button.disabled = true;
    try {
      const response = await fetch(`/api/trash/items/${itemId}/restore`, { method: 'POST' });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось восстановить запись.');
      showMessage('Запись восстановлена.', 'ok');
      await loadTrashItems();
    } catch (error) {
      showMessage(error.message || 'Не удалось восстановить запись.', 'error');
      button.disabled = false;
    }
  }

  async function purgeTrashItem(item, button) {
    const label = (item.entity_label || 'запись').toLowerCase();
    if (!window.confirm(`Удалить из корзины навсегда: ${label} «${item.title}»?`)) return;
    button.disabled = true;
    try {
      const response = await fetch(`/api/trash/items/${item.id}`, { method: 'DELETE' });
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || 'Не удалось удалить запись из корзины.');
      }
      showMessage('Запись удалена из корзины.', 'ok');
      await loadTrashItems();
    } catch (error) {
      showMessage(error.message || 'Не удалось удалить запись из корзины.', 'error');
      button.disabled = false;
    }
  }

  loadTrashItems();

  // --- Хранилище: размеры и безопасная очистка мусора. ---
  const storageBox = document.getElementById('storage-overview');
  const cleanupButton = document.getElementById('cleanup-garbage');

  function formatBytes(value) {
    const bytes = Number(value) || 0;
    if (bytes < 1024) return bytes + ' Б';
    const units = ['КБ', 'МБ', 'ГБ', 'ТБ'];
    let size = bytes / 1024;
    let index = 0;
    while (size >= 1024 && index < units.length - 1) {
      size /= 1024;
      index += 1;
    }
    return size.toLocaleString('ru-RU', { maximumFractionDigits: 1 }) + ' ' + units[index];
  }

  function storageRow(label, value) {
    const line = document.createElement('div');
    line.className = 'backup-row';
    const name = document.createElement('span');
    name.className = 'backup-row-label';
    name.textContent = label;
    const amount = document.createElement('strong');
    amount.textContent = value;
    line.append(name, amount);
    return line;
  }

  function renderStorage(data) {
    clear(storageBox);
    storageBox.appendChild(storageRow('База данных', formatBytes(data.database_bytes)));
    storageBox.appendChild(storageRow(
      'Сканы документов',
      data.documents.files + ' файлов · ' + formatBytes(data.documents.bytes),
    ));
    storageBox.appendChild(storageRow(
      'Резервные копии',
      data.backups.files + ' файлов · ' + formatBytes(data.backups.bytes),
    ));
    storageBox.appendChild(storageRow(
      'Временные файлы импорта',
      data.imports.files + ' файлов · ' + formatBytes(data.imports.bytes),
    ));
    storageBox.appendChild(storageRow(
      'Корзина',
      ((Number(data.trash_clients) || 0) + (Number(data.trash_items) || 0)) +
        ' (клиентов ' + (Number(data.trash_clients) || 0) +
        ', задач/полисов ' + (Number(data.trash_items) || 0) + ')',
    ));
    storageBox.appendChild(storageRow('Ключи идемпотентности', String(data.idempotency_keys)));
    if (data.orphaned_documents && data.orphaned_documents.files) {
      storageBox.appendChild(storageRow(
        'Файлы без записи в базе',
        data.orphaned_documents.files + ' · ' + formatBytes(data.orphaned_documents.bytes) +
          ' (не удаляются автоматически)',
      ));
    }
  }

  async function loadStorage() {
    if (!storageBox) return;
    try {
      const response = await fetch('/api/maintenance/storage', { headers: authHeaders() });
      if (!response.ok) throw new Error();
      renderStorage(await response.json());
    } catch (error) {
      clear(storageBox);
      const problem = document.createElement('p');
      problem.className = 'muted';
      problem.textContent = 'Не удалось получить размер данных.';
      storageBox.appendChild(problem);
    }
  }

  if (cleanupButton) cleanupButton.addEventListener('click', async () => {
    if (!window.confirm(
      'Очистить мусор? Это удалит старые попытки расчёта, ключи идемпотентности, временные файлы импорта ' +
      'и записи корзины старше 30 дней. Перед очисткой будет сохранена страховочная копия.',
    )) return;
    cleanupButton.disabled = true;
    try {
      const { ok, result } = await post('/api/maintenance/cleanup', { confirm: true });
      if (!ok) throw new Error(result.detail || 'Не удалось очистить данные.');
      showMessage(
        'Очищено: попыток расчёта — ' + result.stale_attempts +
        ', ключей — ' + result.idempotency_keys +
        ', записей корзины — ' + result.trash_items + '.',
        'ok',
      );
      await loadStorage();
    } catch (error) {
      showMessage(error.message || 'Не удалось очистить данные.', 'error');
    } finally {
      cleanupButton.disabled = false;
    }
  });

  loadStorage();
})();
