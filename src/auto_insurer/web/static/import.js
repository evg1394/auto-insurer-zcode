(() => {
  const kindSelect = document.getElementById('import-kind');
  const fileInput = document.getElementById('import-file');
  const delimiterSelect = document.getElementById('import-delimiter');
  const encodingSelect = document.getElementById('import-encoding');
  const checkButton = document.getElementById('import-check');
  const errorBox = document.getElementById('import-error');
  const uploadCard = document.getElementById('import-upload-card');
  const setupCard = document.getElementById('import-setup-card');
  const resultCard = document.getElementById('import-result-card');
  const mappingBox = document.getElementById('import-mapping');
  const optionsBox = document.getElementById('import-options');
  const previewBox = document.getElementById('import-preview');
  const summary = document.getElementById('import-summary');
  const runButton = document.getElementById('import-run');
  const resultBox = document.getElementById('import-result');
  const profileSelect = document.getElementById('import-profile-select');
  const profileApply = document.getElementById('import-profile-apply');
  const profileDelete = document.getElementById('import-profile-delete');
  const profileSave = document.getElementById('import-profile-save');
  const profileName = document.getElementById('import-profile-name');
  const profileHint = document.getElementById('import-profile-hint');
  if (!kindSelect || !fileInput || !checkButton) return;

  let state = null;
  let profiles = [];

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const showError = message => {
    errorBox.textContent = message || '';
    errorBox.hidden = !message;
  };

  const kindLabel = () => kindSelect.value === 'tasks' ? 'задач' : kindSelect.value === 'deals' ? 'сделок' : 'клиентов';

  function currentMapping() {
    const mapping = {};
    mappingBox.querySelectorAll('[data-import-field]').forEach(select => {
      if (select.value) mapping[select.dataset.importField] = select.value;
    });
    return mapping;
  }

  function currentOptions() {
    const options = {};
    optionsBox.querySelectorAll('[data-option]').forEach(input => {
      options[input.dataset.option] = input.type === 'checkbox' ? input.checked : input.value;
    });
    if (options.default_due_days) options.default_due_days = Number(options.default_due_days);
    return options;
  }

  function optionSelect(name, label, values, selected) {
    return '<label class="import-field">' + label + '<select data-option="' + name + '">' +
      values.map(([value, text]) => '<option value="' + escapeHtml(value) + '"' +
        (String(selected) === String(value) ? ' selected' : '') + '>' + escapeHtml(text) + '</option>').join('') +
      '</select></label>';
  }

  function renderOptions() {
    const options = state.options || {};
    if (state.kind === 'clients') {
      optionsBox.innerHTML = '<h3>Параметры импорта клиентов</h3><div class="import-form-grid">' +
        optionSelect('match_by', 'Искать дубликаты по', [
          ['auto', 'Автоматически (телефон → e-mail → паспорт → ФИО и дата рождения)'],
          ['phone', 'Телефону'], ['email', 'E-mail'], ['passport', 'Паспорту'],
          ['name_birth', 'ФИО и дате рождения'], ['none', 'Не проверять'],
        ], options.match_by || 'auto') +
        optionSelect('duplicate_mode', 'Если клиент уже есть', [
          ['skip', 'Пропустить строку'], ['update', 'Дополнить карточку клиента'],
        ], options.duplicate_mode || 'skip') +
        '</div>';
    } else if (state.kind === 'tasks') {
      optionsBox.innerHTML = '<h3>Параметры импорта задач</h3><div class="import-form-grid">' +
        '<label class="import-field">Срок по умолчанию (дней)<input data-option="default_due_days" type="number" min="1" max="365" value="' +
          escapeHtml(options.default_due_days || 7) + '"></label>' +
        '<label class="import-field">Тип задачи по умолчанию<input data-option="task_type" maxlength="30" value="' +
          escapeHtml(options.task_type || 'general') + '"></label>' +
        '<label class="import-checkbox"><input data-option="allow_without_client" type="checkbox"' +
          (options.allow_without_client ? ' checked' : '') + '> Создавать задачи без найденного клиента</label>' +
        '</div>';
    } else {
      optionsBox.innerHTML = '<h3>Параметры импорта сделок</h3><p class="section-hint">Сделки импортируются как задачи на оформление. Клиент ищется по полю «Контакт» (фамилия). Сделки без найденного клиента пропускаются.</p>';
    }
  }

  function renderMapping() {
    mappingBox.innerHTML = '<h3>Соответствие колонок</h3><div class="import-mapping-grid">' +
      state.fields.map(field => {
        const selected = state.mapping[field.key] || '';
        return '<label class="import-field"><span>' + escapeHtml(field.label) +
          (field.required ? ' *' : '') + '</span><select data-import-field="' + field.key + '">' +
          '<option value="">— не импортировать —</option>' +
          state.headers.map(header => '<option value="' + escapeHtml(header) + '"' +
            (header === selected ? ' selected' : '') + '>' + escapeHtml(header) + '</option>').join('') +
          '</select></label>';
      }).join('') + '</div>';
  }

  const actionLabels = {
    create: ['Будет создано', 'mint'], update: ['Будет обновлено', 'gold'],
    skip: ['Пропустить', 'neutral'], error: ['Ошибка', 'burgundy'],
  };

  function renderPreview() {    const preview = state.preview;
    const parts = [state.filename, 'строк: ' + preview.total, kindLabel()];
    if (state.delimiter) parts.push('разделитель «' + (state.delimiter === '\t' ? 'табуляция' : state.delimiter) + '»');
    if (state.encoding) parts.push('кодировка ' + state.encoding);
    summary.textContent = parts.join(' · ');
    runButton.textContent = 'Импортировать ' + (preview.counts.create + preview.counts.update) + ' строк';
    runButton.disabled = preview.counts.create + preview.counts.update === 0;
    const mappedFields = state.fields.filter(field => state.mapping[field.key]);
    previewBox.innerHTML =
      '<div class="import-counts">' +
        '<span class="import-count-mint">Новых: ' + preview.counts.create + '</span>' +
        '<span class="import-count-gold">Обновить: ' + preview.counts.update + '</span>' +
        '<span>Пропустить: ' + preview.counts.skip + '</span>' +
        '<span class="import-count-burgundy">Ошибок: ' + preview.counts.error + '</span>' +
      '</div>' +
      '<div class="table-wrap"><table class="directory-table import-preview-table"><thead><tr><th>Строка</th><th>Действие</th>' +
        mappedFields.map(field => '<th>' + escapeHtml(field.label) + '</th>').join('') +
      '</tr></thead><tbody>' +
      preview.rows.map(row => {
        const action = actionLabels[row.action] || [row.action, 'neutral'];
        return '<tr><td>' + row.row + '</td><td><span class="status-pill" data-tone="' + action[1] + '">' +
          escapeHtml(action[0]) + '</span><div class="import-message">' + escapeHtml(row.message) + '</div></td>' +
          mappedFields.map(field => '<td>' + escapeHtml(row.values[field.key] ?? '') + '</td>').join('') + '</tr>';
      }).join('') +
      '</tbody></table></div>';
    if (preview.total > preview.rows.length) {
      previewBox.innerHTML += '<p class="import-hint">Показаны первые ' + preview.rows.length + ' строк из ' + preview.total + '.</p>';
    }
  }

  function setProfileHint(message, isError = false) {
    profileHint.textContent = message || '';
    profileHint.classList.toggle('is-error', Boolean(message) && isError);
  }

  function normalizeHeader(value) {
    return String(value || '').toLowerCase().replaceAll('ё', 'е').replace(/[^a-zа-я0-9]+/g, ' ').trim();
  }

  function selectedProfile() {
    return profiles.find(item => item.id === profileSelect.value) || null;
  }

  function renderProfiles() {
    profileSelect.innerHTML = '<option value="">— профиль не выбран —</option>' +
      profiles.map(item => '<option value="' + escapeHtml(item.id) + '">' + escapeHtml(item.name) +
        ' · колонок: ' + Object.keys(item.mapping || {}).length + '</option>').join('');
    profileDelete.disabled = true;
  }

  async function loadProfiles(kind) {
    const response = await fetch('/api/import-profiles?kind=' + encodeURIComponent(kind));
    const result = await response.json().catch(() => []);
    profiles = response.ok && Array.isArray(result) ? result : [];
    renderProfiles();
    setProfileHint(profiles.length ? '' : 'Профилей пока нет — сохраните текущее сопоставление.');
  }

  async function applyProfile() {
    const profile = selectedProfile();
    if (!profile) return setProfileHint('Выберите профиль.', true);
    const available = {};
    state.headers.forEach(header => { available[normalizeHeader(header)] = header; });
    const applied = {};
    const missing = [];
    const unknownFields = [];
    const fieldKeys = new Set(state.fields.map(field => field.key));
    Object.entries(profile.mapping || {}).forEach(([field, header]) => {
      const actual = available[normalizeHeader(header)];
      if (!actual) missing.push(header);
      else if (!fieldKeys.has(field)) unknownFields.push(field);
      else applied[field] = actual;
    });
    state.mapping = { ...currentMapping(), ...applied };
    state.options = { ...state.options, ...(profile.options || {}) };
    renderMapping();
    renderOptions();
    const notes = [];
    if (missing.length) notes.push('не найдены колонки: ' + missing.join(', '));
    if (unknownFields.length) notes.push('поля другого импорта: ' + unknownFields.join(', '));
    setProfileHint(
      'Применён профиль «' + profile.name + '»' +
      (notes.length ? '; ' + notes.join('; ') : '; остальные поля — из автоматического сопоставления.'),
    );
    await repreview();
  }

  async function saveProfile() {
    const name = profileName.value.trim();
    if (!name) {
      profileName.focus();
      return setProfileHint('Укажите название профиля.', true);
    }
    const mapping = currentMapping();
    if (!Object.keys(mapping).length) {
      return setProfileHint('Сначала сопоставьте хотя бы одну колонку.', true);
    }
    const existing = profiles.find(item => item.name.toLowerCase() === name.toLowerCase());
    if (existing && !window.confirm('Профиль «' + existing.name + '» уже есть. Заменить его?')) return;
    profileSave.disabled = true;
    try {
      const response = await fetch(
        existing ? '/api/import-profiles/' + existing.id : '/api/import-profiles',
        {
          method: existing ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name, kind: state.kind, mapping, options: currentOptions(),
          }),
        },
      );
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось сохранить профиль.');
      await loadProfiles(state.kind);
      profileSelect.value = result.id;
      profileDelete.disabled = false;
      setProfileHint('Профиль «' + result.name + '» сохранён.');
    } catch (error) {
      setProfileHint(error.message || 'Не удалось сохранить профиль.', true);
    } finally {
      profileSave.disabled = false;
    }
  }

  async function deleteProfile() {
    const profile = selectedProfile();
    if (!profile || !window.confirm('Удалить профиль «' + profile.name + '»?')) return;
    profileDelete.disabled = true;
    try {
      const response = await fetch('/api/import-profiles/' + profile.id, { method: 'DELETE' });
      if (!response.ok && response.status !== 204) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || 'Не удалось удалить профиль.');
      }
      await loadProfiles(state.kind);
      setProfileHint('Профиль удалён.');
    } catch (error) {
      setProfileHint(error.message || 'Не удалось удалить профиль.', true);
      profileDelete.disabled = false;
    }
  }

  async function checkFile() {
    showError('');
    const file = fileInput.files[0];
    if (!file) return showError('Выберите файл.');
    checkButton.disabled = true;
    checkButton.textContent = 'Проверяю…';
    try {
      const params = new URLSearchParams({
        kind: kindSelect.value, delimiter: delimiterSelect.value, encoding: encodingSelect.value,
      });
      const response = await fetch('/api/imports/preview?' + params.toString(), {
        method: 'POST',
        headers: { 'X-File-Name': encodeURIComponent(file.name) },
        body: file,
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось прочитать файл.');
      state = result;
      await loadProfiles(result.kind);
      renderMapping();
      renderOptions();
      renderPreview();
      uploadCard.hidden = true;
      setupCard.hidden = false;
      resultCard.hidden = true;
      setupCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (error) {
      showError(error.message || 'Не удалось прочитать файл.');
    } finally {
      checkButton.disabled = false;
      checkButton.textContent = 'Загрузить и проверить';
    }
  }

  async function repreview() {
    showError('');
    const response = await fetch('/api/imports/' + state.token + '/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: state.kind, mapping: currentMapping(), options: currentOptions() }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) return showError(result.detail || 'Не удалось обновить предпросмотр.');
    state.mapping = currentMapping();
    state.options = currentOptions();
    state.preview = result.preview;
    renderPreview();
  }

  async function runImport() {
    showError('');
    runButton.disabled = true;
    runButton.textContent = 'Импортирую…';
    try {
      const response = await fetch('/api/imports/' + state.token + '/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ kind: state.kind, mapping: currentMapping(), options: currentOptions() }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось выполнить импорт.');
      const report = result.result;
      resultBox.innerHTML =
        '<div class="import-counts">' +
          '<span class="import-count-mint">Создано: ' + report.created + '</span>' +
          '<span class="import-count-gold">Обновлено: ' + report.updated + '</span>' +
          '<span>Пропущено: ' + report.skipped + '</span>' +
          '<span class="import-count-burgundy">Ошибок: ' + report.errors.length + '</span>' +
        '</div>' +
        (report.errors.length
          ? '<div class="table-wrap"><table class="directory-table"><thead><tr><th>Строка</th><th>Ошибка</th></tr></thead><tbody>' +
            report.errors.map(item => '<tr><td>' + item.row + '</td><td>' + escapeHtml(item.message) + '</td></tr>').join('') +
            '</tbody></table></div>'
          : '<p class="import-ok">Импорт завершён без ошибок.</p>');
      setupCard.hidden = true;
      resultCard.hidden = false;
      document.getElementById('import-to-clients').hidden = state.kind !== 'clients';
      document.getElementById('import-to-tasks').hidden = state.kind !== 'tasks';
      document.getElementById('import-to-deals').hidden = state.kind !== 'deals';
      resultCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (error) {
      showError(error.message || 'Не удалось выполнить импорт.');
    } finally {
      runButton.disabled = false;
      renderPreview();
    }
  }

  function reset() {
    state = null;
    fileInput.value = '';
    uploadCard.hidden = false;
    setupCard.hidden = true;
    resultCard.hidden = true;
    profileName.value = '';
    profileDelete.disabled = true;
    setProfileHint('');
    showError('');
    uploadCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  profileSelect.addEventListener('change', () => {
    profileDelete.disabled = !selectedProfile();
    setProfileHint('');
  });
  profileApply.addEventListener('click', applyProfile);
  profileSave.addEventListener('click', saveProfile);
  profileDelete.addEventListener('click', deleteProfile);

  checkButton.addEventListener('click', checkFile);
  document.getElementById('import-repreview').addEventListener('click', repreview);
  runButton.addEventListener('click', runImport);
  document.getElementById('import-again').addEventListener('click', reset);
  document.getElementById('import-restart').addEventListener('click', reset);
  kindSelect.addEventListener('change', () => {
    if (state) reset();
  });
})();
