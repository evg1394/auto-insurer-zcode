/* Document recognition on the «Документы» page: upload a scan, fill the panel, copy a field.

Everything stays on this computer: the browser posts the file to the local CRM, which runs the OCR.
*/
(() => {
  const input = document.getElementById('ocr-file');
  const fileName = document.getElementById('ocr-file-name');
  const runButton = document.getElementById('ocr-run');
  const message = document.getElementById('ocr-message');
  const summary = document.getElementById('ocr-summary');
  const fieldsBox = document.getElementById('ocr-fields');
  const notesBox = document.getElementById('ocr-notes');
  const textBox = document.getElementById('ocr-text');
  const details = document.getElementById('ocr-details');
  if (!input || !runButton) return;

  const FIELD_TITLES = {
    last_name: 'Фамилия', first_name: 'Имя', middle_name: 'Отчество', birth_date: 'Дата рождения',
    sex: 'Пол', series: 'Серия', number: 'Номер', issued_by: 'Кем выдан',
    issue_date: 'Дата выдачи', department_code: 'Код подразделения',
    expiry_date: 'Действительно до', categories: 'Категории', vin: 'VIN',
    plate: 'Госномер', make: 'Марка', model: 'Модель', make_model: 'Марка и модель',
    year: 'Год выпуска', engine_number: 'Номер двигателя', chassis: 'Шасси',
    body: 'Кузов', color: 'Цвет', power: 'Мощность', owner: 'Собственник',
  };

  function showMessage(text, kind) {
    message.textContent = text;
    message.dataset.kind = kind || '';
    message.hidden = !text;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  input.addEventListener('change', () => {
    const file = input.files && input.files[0];
    fileName.textContent = file ? file.name : 'Файл не выбран';
  });

  function copyValue(value, button) {
    const done = () => {
      const label = button.textContent;
      button.textContent = 'Скопировано';
      window.setTimeout(() => { button.textContent = label; }, 1200);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(value).then(done).catch(() => {});
      return;
    }
    const area = document.createElement('textarea');
    area.value = value;
    document.body.appendChild(area);
    area.select();
    document.execCommand('copy');
    document.body.removeChild(area);
    done();
  }

  function fieldRow(key, data) {
    const row = document.createElement('div');
    row.className = 'backup-row';
    const label = document.createElement('span');
    label.className = 'backup-row-label';
    label.textContent = FIELD_TITLES[key] || key;
    const value = document.createElement('strong');
    value.textContent = String(data.value);
    if (typeof data.confidence === 'number' && data.confidence < 0.6) {
      value.title = 'Низкая уверенность распознавания — проверьте значение';
      value.textContent = value.textContent + ' ?';
    }
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button button-secondary';
    button.textContent = 'Копировать';
    button.addEventListener('click', () => copyValue(String(data.value), button));
    row.append(label, value, button);
    return row;
  }

  function ruDate(iso) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
    return match ? `${match[3]}.${match[2]}.${match[1]}` : null;
  }

  function categoryRow(item) {
    const row = document.createElement('div');
    row.className = 'backup-row';
    const label = document.createElement('span');
    label.className = 'backup-row-label';
    label.textContent = 'Стаж ' + item.category;
    const value = document.createElement('strong');
    value.textContent = item.experience_start_date ? 'с ' + ruDate(item.experience_start_date) : 'не указан';
    if (item.expiry_date) value.textContent += ' · до ' + ruDate(item.expiry_date);
    row.append(label, value);
    return row;
  }

  function render(result) {
    clear(summary);
    clear(fieldsBox);
    clear(notesBox);
    const title = document.createElement('div');
    title.className = 'backup-row';
    const name = document.createElement('span');
    name.className = 'backup-row-label';
    name.textContent = 'Тип документа';
    const type = document.createElement('strong');
    type.textContent = result.document_title || 'Не распознан';
    title.append(name, type);
    summary.appendChild(title);

    const confidence = document.createElement('div');
    confidence.className = 'backup-row';
    const confidenceName = document.createElement('span');
    confidenceName.className = 'backup-row-label';
    confidenceName.textContent = 'Уверенность';
    const confidenceValue = document.createElement('strong');
    confidenceValue.textContent = Math.round((result.confidence || 0) * 100) + ' %';
    confidence.append(confidenceName, confidenceValue);
    summary.appendChild(confidence);

    const order = (result.field_order || []).filter(
      (key) => result.fields && Object.prototype.hasOwnProperty.call(result.fields, key),
    );
    const keys = order.length ? order : Object.keys(result.fields || {});
    keys.forEach((key) => fieldsBox.appendChild(fieldRow(key, result.fields[key])));
    (result.category_dates || []).forEach((item) => {
      fieldsBox.appendChild(categoryRow(item));
    });

    (result.notes || []).forEach((note) => {
      const paragraph = document.createElement('p');
      paragraph.className = 'backup-warning';
      paragraph.textContent = note;
      notesBox.appendChild(paragraph);
    });

    textBox.textContent = result.text || '';
    details.hidden = !result.text;
    details.open = false;
  }

  // The result survives going to a client card and back: it stays until a new recognition.
  const STORAGE_KEY = 'auto-insurer-ocr-result';
  try {
    const saved = window.sessionStorage.getItem(STORAGE_KEY);
    const restored = saved ? JSON.parse(saved) : null;
    if (restored && restored.document_type) {
      render(restored);
      showMessage('Результат прошлого распознавания сохранён. Новый файл заменит его.', 'ok');
    }
  } catch (error) {}

  runButton.addEventListener('click', async () => {
    const file = input.files && input.files[0];
    if (!file) {
      showMessage('Сначала выберите фото или скан документа.', 'error');
      return;
    }
    runButton.disabled = true;
    showMessage('Распознаём… Это может занять несколько секунд.', '');
    clear(summary);
    clear(fieldsBox);
    clear(notesBox);
    details.hidden = true;
    const started = performance.now();
    try {
      const response = await fetch('/api/ocr/document', {
        method: 'POST',
        headers: { 'Content-Type': file.type || 'application/octet-stream' },
        body: file,
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        showMessage(result.detail || 'Не удалось распознать документ.', 'error');
        return;
      }
      render(result);
      try { window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(result)); } catch (error) {}
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      showMessage('Готово за ' + seconds + ' с. Проверьте поля и при необходимости скопируйте.', 'ok');
    } catch (error) {
      showMessage('Не удалось распознать документ.', 'error');
    } finally {
      runButton.disabled = false;
    }
  });
})();
