(() => {
  const fileInput = document.getElementById('backup-file');
  const fileName = document.getElementById('backup-file-name');
  const checkButton = document.getElementById('check-backup');
  const restoreButton = document.getElementById('restore-backup');
  const summary = document.getElementById('backup-summary');
  const message = document.getElementById('data-message');
  let backup = null;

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
    requests: 'Заявки', request_participants: 'Участники заявок',
    request_objects: 'Объекты заявок', request_status_history: 'История статусов',
    request_data_snapshots: 'Снимки данных',
    request_document_selections: 'Документы заявок',
    calculation_attempts: 'Попытки расчёта', insurance_quotes: 'Предложения',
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
      headers: { 'Content-Type': 'application/json' },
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
      parsed = JSON.parse(await file.text());
    } catch (error) {
      showMessage('Не удалось прочитать файл: это не JSON.', 'error');
      return;
    }
    try {
      const { ok, result } = await post('/api/backup/preview', { backup: parsed });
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
      const { ok, result } = await post('/api/backup/restore', { backup, confirm: true });
      if (!ok) {
        showMessage(result.detail || 'Не удалось восстановить данные.', 'error');
        restoreButton.disabled = false;
        return;
      }
      showMessage(
        'Данные восстановлены. Страховочная копия: ' + (result.safety_copy || '—'),
        'ok',
      );
    } catch (error) {
      showMessage('Не удалось восстановить данные.', 'error');
      restoreButton.disabled = false;
    }
  });
})();
