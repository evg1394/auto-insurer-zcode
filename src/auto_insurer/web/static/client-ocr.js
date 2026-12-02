/* Recognition inside the client card: a photo becomes the client's data, not just text on a screen.

Passport fields are written into the client profile (the current values are merged over, so nothing is
lost), СТС/ПТС become client documents with the scan attached, a driving licence becomes a ВУ record.
Nothing is written without the agent's button.
*/
(() => {
  const root = document.querySelector('[data-client-ocr]');
  if (!root) return;
  const required = ['[data-ocr-file]', '[data-ocr-run]', '[data-ocr-message]', '[data-ocr-summary]'];
  if (required.some((selector) => !root.querySelector(selector))) return;
  const clientId = root.dataset.clientId;
  const input = root.querySelector('[data-ocr-file]');
  const fileName = root.querySelector('[data-ocr-file-name]');
  const runButton = root.querySelector('[data-ocr-run]');
  const message = root.querySelector('[data-ocr-message]');
  const summary = root.querySelector('[data-ocr-summary]');
  const fieldsBox = root.querySelector('[data-ocr-fields]');
  const actions = root.querySelector('[data-ocr-actions]');
  const details = root.querySelector('[data-ocr-details]');
  const textBox = root.querySelector('[data-ocr-text]');
  const FIELD_TITLES = {
    last_name: 'Фамилия', first_name: 'Имя', middle_name: 'Отчество', birth_date: 'Дата рождения',
    sex: 'Пол', series: 'Серия', number: 'Номер', issued_by: 'Кем выдан',
    issue_date: 'Дата выдачи', department_code: 'Код подразделения',
    expiry_date: 'Действительно до', categories: 'Категории', vin: 'VIN',
    plate: 'Госномер', make: 'Марка', model: 'Модель', make_model: 'Марка и модель',
    year: 'Год выпуска', engine_number: 'Номер двигателя', chassis: 'Шасси',
    body: 'Кузов', color: 'Цвет', power: 'Мощность', owner: 'Собственник',
  };
  const TITLE_BY_TYPE = {
    passport: 'Паспорт РФ',
    driver_license: 'Водительское удостоверение',
    sts: 'СТС',
    pts: 'ПТС',
  };
  const DOCUMENT_TYPE_BY_OCR = { sts: 'vehicle_registration_certificate', pts: 'vehicle_passport' };
  let result = null;
  let file = null;

  function showMessage(text, kind) {
    message.textContent = text;
    message.dataset.kind = kind || '';
    message.hidden = !text;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function isoDate(text) {
    const match = /(\d{2})\.(\d{2})\.(\d{4})/.exec(text || '');
    return match ? `${match[3]}-${match[2]}-${match[1]}` : null;
  }

  function row(key, data) {
    const line = document.createElement('div');
    line.className = 'backup-row';
    const label = document.createElement('span');
    label.className = 'backup-row-label';
    label.textContent = FIELD_TITLES[key] || key;
    const value = document.createElement('strong');
    value.textContent = String(data.value);
    if (typeof data.confidence === 'number' && data.confidence < 0.6) {
      value.title = 'Низкая уверенность распознавания — проверьте значение';
      value.textContent += ' ?';
    }
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button button-secondary';
    button.textContent = 'Копировать';
    button.addEventListener('click', () => {
      navigator.clipboard.writeText(String(data.value)).catch(() => {});
      button.textContent = 'Скопировано';
      window.setTimeout(() => { button.textContent = 'Копировать'; }, 1200);
    });
    line.append(label, value, button);
    return line;
  }

  function actionButton(label, handler) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button button-primary';
    button.textContent = label;
    button.addEventListener('click', async () => {
      button.disabled = true;
      try {
        await handler(button);
      } finally {
        button.disabled = false;
      }
    });
    return button;
  }

  async function api(method, url, body) {
    const response = await fetch(url, {
      method,
      headers: body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : (body instanceof FormData ? body : JSON.stringify(body)),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Не удалось выполнить запрос.');
    return data;
  }

  function value(key) {
    const data = result.fields[key];
    return data ? String(data.value) : null;
  }

  function passportPayload(current) {
    const mapping = {
      last_name: 'last_name', first_name: 'first_name', middle_name: 'middle_name',
      birth_date: 'birth_date', sex: 'gender', series: 'passport_series',
      number: 'passport_number', issue_date: 'passport_issue_date',
      issued_by: 'passport_issued_by', department_code: 'passport_department_code',
    };
    const payload = { ...current, contacts: current.contacts };
    Object.entries(mapping).forEach(([key, field]) => {
      const recognised = value(key);
      if (recognised) {
        payload[field] = key === 'birth_date' || key === 'issue_date' ? isoDate(recognised) : recognised;
      }
    });
    if (payload.gender === 'М') payload.gender = 'male';
    else if (payload.gender === 'Ж') payload.gender = 'female';
    return payload;
  }

  async function applyPassport(button) {
    const current = await api('GET', `/api/clients/${clientId}`);
    const saved = await api('PUT', `/api/clients/${clientId}`, passportPayload(current));
    button.textContent = 'Записано ✓';
    showMessage(
      `Паспортные данные записаны: ${saved.last_name || ''} ${saved.passport_series || ''} `
      + `${saved.passport_number || ''}`.trim() + '.',
      'ok',
    );
  }

  async function attachScan(documentId, originalName) {
    const buffer = await file.arrayBuffer();
    const response = await fetch(
      `/api/clients/${clientId}/documents/${documentId}/file`,
      {
        method: 'POST',
        headers: {
          'Content-Type': file.type || 'application/octet-stream',
          'X-File-Name': encodeURIComponent(originalName),
        },
        body: buffer,
      },
    );
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || 'Не удалось прикрепить скан.');
    }
  }

  async function applyVehicleDocument(button) {
    const ocrType = result.document_type;
    const document = await api('POST', `/api/clients/${clientId}/documents`, {
      document_type: DOCUMENT_TYPE_BY_OCR[ocrType] || 'other',
      title: `${TITLE_BY_TYPE[ocrType] || 'Скан'} ${value('series') || ''} ${value('number') || ''}`.trim(),
      series: value('series'),
      number: value('number'),
      issued_by: value('issued_by'),
      issue_date: isoDate(value('issue_date')),
      expiry_date: isoDate(value('expiry_date')),
    });
    await attachScan(document.id, file ? file.name : 'scan');
    button.textContent = 'Добавлено ✓';
    showMessage(`Скан прикреплён к документам клиента: ${document.title}.`, 'ok');
  }

  async function applyDriverLicense(button) {
    const issueDate = isoDate(value('issue_date'));
    const number = (value('number') || '').replace(/\D/g, '');
    if (!number || !issueDate) {
      showMessage(
        'Для записи ВУ нужны как минимум номер и дата выдачи — на фото их не хватило.',
        'error',
      );
      return;
    }
    await api('POST', `/api/clients/${clientId}/driver-licenses`, {
      is_current: true,
      number,
      issue_date: issueDate,
      expiry_date: isoDate(value('expiry_date')),
      issued_by: value('issued_by'),
      holder_last_name: value('last_name'),
      holder_first_name: value('first_name'),
      holder_middle_name: value('middle_name'),
    });
    button.textContent = 'Добавлено ✓';
    showMessage('Водительское удостоверение добавлено в карточку.', 'ok');
  }

  async function attachScanOnly(button) {
    const document = await api('POST', `/api/clients/${clientId}/documents`, {
      document_type: 'other',
      title: `Скан: ${result.document_title || 'документ'} ${value('number') || ''}`.trim(),
      number: value('number'),
      issue_date: isoDate(value('issue_date')),
    });
    await attachScan(document.id, file ? file.name : 'scan');
    button.textContent = 'Прикреплено ✓';
    showMessage('Скан прикреплён к документам клиента.', 'ok');
  }

  function renderActions() {
    clear(actions);
    if (!result || result.document_type === 'unknown') return;
    if (result.document_type === 'passport') {
      actions.appendChild(actionButton('Записать паспорт в карточку', applyPassport));
    }
    if (result.document_type === 'driver_license') {
      actions.appendChild(actionButton('Добавить ВУ клиенту', applyDriverLicense));
    }
    if (result.document_type === 'sts' || result.document_type === 'pts') {
      actions.appendChild(actionButton('Добавить как документ + скан', applyVehicleDocument));
    }
    if (file) {
      actions.appendChild(actionButton('Только прикрепить скан', attachScanOnly));
    }
  }

  function render() {
    clear(summary);
    clear(fieldsBox);
    clear(actions);
    const title = document.createElement('div');
    title.className = 'backup-row';
    const nameLabel = document.createElement('span');
    nameLabel.className = 'backup-row-label';
    nameLabel.textContent = 'Тип документа';
    const type = document.createElement('strong');
    type.textContent = result.document_title || 'Не распознан';
    title.append(nameLabel, type);
    summary.appendChild(title);
    const confidence = document.createElement('div');
    confidence.className = 'backup-row';
    const confidenceLabel = document.createElement('span');
    confidenceLabel.className = 'backup-row-label';
    confidenceLabel.textContent = 'Уверенность';
    const confidenceValue = document.createElement('strong');
    confidenceValue.textContent = Math.round((result.confidence || 0) * 100) + ' %';
    confidence.append(confidenceLabel, confidenceValue);
    summary.appendChild(confidence);
    (result.field_order || Object.keys(result.fields || {})).forEach((key) => {
      if (result.fields[key]) fieldsBox.appendChild(row(key, result.fields[key]));
    });
    (result.notes || []).forEach((note) => {
      const paragraph = document.createElement('p');
      paragraph.className = 'backup-warning';
      paragraph.textContent = note;
      root.querySelector('[data-ocr-notes]').appendChild(paragraph);
    });
    textBox.textContent = result.text || '';
    details.hidden = !result.text;
    renderActions();
  }

  input.addEventListener('change', () => {
    file = input.files && input.files[0];
    fileName.textContent = file ? file.name : 'Файл не выбран';
  });

  runButton.addEventListener('click', async () => {
    if (!file) {
      showMessage('Сначала выберите фото или скан документа.', 'error');
      return;
    }
    runButton.disabled = true;
    showMessage('Распознаём… Это может занять несколько секунд.', '');
    try {
      const response = await fetch('/api/ocr/document', {
        method: 'POST',
        headers: { 'Content-Type': file.type || 'application/octet-stream' },
        body: file,
      });
      result = await response.json().catch(() => ({}));
      if (!response.ok) {
        showMessage(result.detail || 'Не удалось распознать документ.', 'error');
        return;
      }
      render();
      showMessage('Готово. Проверьте поля и запишите то, что нужно.', 'ok');
    } catch (error) {
      showMessage('Не удалось распознать документ.', 'error');
    } finally {
      runButton.disabled = false;
    }
  });
})();
