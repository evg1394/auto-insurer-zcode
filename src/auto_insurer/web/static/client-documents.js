(() => {
  const list = document.getElementById('client-documents-list');
  if (!list) return;

  const byId = id => document.getElementById(id);
  const editor = byId('client-document-editor');
  const editorTitle = byId('client-document-editor-title');
  const typeInput = byId('client-document-type');
  const vehicleWrap = byId('client-document-vehicle-wrap');
  const vehicleInput = byId('client-document-vehicle');
  const titleInput = byId('client-document-title');
  const seriesInput = byId('client-document-series');
  const numberInput = byId('client-document-number');
  const departmentInput = byId('client-document-department-code');
  const issuerInput = byId('client-document-issued-by');
  const issueDateInput = byId('client-document-issue-date');
  const expiryDateInput = byId('client-document-expiry-date');
  const currentInput = byId('client-document-current');
  const notesInput = byId('client-document-notes');
  const errorBox = byId('client-document-error');

  const labels = {
    vehicle_registration_certificate: 'СТС',
    vehicle_passport: 'ПТС',
    electronic_vehicle_passport: 'ЭПТС',
    insurance_policy: 'Страховой полис',
    mortgage_document: 'Документ по ипотеке',
    credit_agreement: 'Кредитный договор',
    egrn_extract: 'Выписка ЕГРН',
    other: 'Другой документ'
  };
  const vehicleTypes = new Set([
    'vehicle_registration_certificate', 'vehicle_passport', 'electronic_vehicle_passport'
  ]);
  let clientId = null;
  let documents = [];
  let vehicles = [];
  let editingDocumentId = null;
  let lastDefaultTitle = '';

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function showToast(message, isError = false) {
    const toast = byId('app-toast');
    if (!toast) return;
    toast.textContent = message;
    toast.classList.toggle('toast-error', isError);
    toast.hidden = false;
    if (showToast.timer) clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => { toast.hidden = true; }, 3000);
  }

  function vehicleLabel(vehicle) {
    const title = [vehicle.make, vehicle.model].filter(Boolean).join(' ');
    return [title || 'Автомобиль', vehicle.registration_number, vehicle.vin]
      .filter(Boolean).join(' · ');
  }

  async function loadVehicles() {
    if (!clientId) return;
    try {
      const response = await fetch('/api/clients/' + clientId + '/vehicles?include_related=false');
      if (!response.ok) throw new Error();
      vehicles = await response.json();
      const selected = vehicleInput.value;
      vehicleInput.innerHTML = '<option value="">Выберите автомобиль</option>' +
        vehicles.map(vehicle => '<option value="' + escapeHtml(vehicle.id) + '">' +
          escapeHtml(vehicleLabel(vehicle)) + '</option>').join('');
      if (selected) vehicleInput.value = selected;
    } catch (_) {
      vehicles = [];
      vehicleInput.innerHTML = '<option value="">Не удалось загрузить автомобили</option>';
    }
  }

  function updateTypeState() {
    const type = typeInput.value;
    const needsVehicle = vehicleTypes.has(type);
    vehicleWrap.hidden = !needsVehicle;
    vehicleInput.required = false;
    if (!needsVehicle) vehicleInput.value = '';
    const defaultTitle = labels[type] || 'Документ';
    if (!titleInput.value.trim() || titleInput.value === lastDefaultTitle) {
      titleInput.value = defaultTitle;
    }
    lastDefaultTitle = defaultTitle;
    departmentInput.closest('label').hidden = true;
    departmentInput.closest('label').style.display = 'none';
    vehicleWrap.style.display = needsVehicle ? '' : 'none';
  }

  function clearEditor() {
    editingDocumentId = null;
    editorTitle.textContent = 'Новый документ';
    typeInput.disabled = false;
    typeInput.value = 'vehicle_registration_certificate';
    vehicleInput.value = '';
    titleInput.value = '';
    seriesInput.value = '';
    numberInput.value = '';
    departmentInput.value = '';
    issuerInput.value = '';
    issueDateInput.value = '';
    expiryDateInput.value = '';
    currentInput.checked = true;
    currentInput.disabled = false;
    notesInput.value = '';
    errorBox.hidden = true;
    lastDefaultTitle = '';
    updateTypeState();
  }


  function documentSubtitle(document) {
    const parts = [];
    if (document.series) parts.push('серия ' + document.series);
    if (document.number) parts.push('№ ' + document.number);
    if (document.issue_date) parts.push('выдан ' + new Date(document.issue_date + 'T00:00:00').toLocaleDateString('ru-RU'));
    if (document.expiry_date) parts.push('до ' + new Date(document.expiry_date + 'T00:00:00').toLocaleDateString('ru-RU'));
    if (document.issued_by) parts.push(document.issued_by);
    if (document.vehicle_id) {
      const vehicle = vehicles.find(item => item.id === document.vehicle_id);
      if (vehicle) parts.push(vehicleLabel(vehicle));
    }
    if (document.notes) parts.push(document.notes);
    return parts.join(' · ') || 'Реквизиты не заполнены';
  }

  function renderDocuments() {
    if (!documents.length) {
      list.innerHTML = '<div class="muted">Документы ещё не добавлены.</div>';
      return;
    }
    list.innerHTML = documents.map(document => {
      const currentTag = document.is_current
        ? '<span class="tag document-current-tag">Актуальный</span>'
        : '<span class="tag document-history-tag">История</span>';
      return '<div class="client-document-item"><div class="client-document-main">' +
        '<div class="client-document-heading"><strong>' + escapeHtml(document.title || labels[document.document_type] || 'Документ') +
        '</strong>' + currentTag + '</div><div class="client-document-meta">' +
        escapeHtml(documentSubtitle(document)) + '</div></div><button class="button button-secondary client-document-edit" type="button" data-document-id="' +
        escapeHtml(document.id) + '">Изменить</button></div>';
    }).join('');
  }

  async function loadDocuments() {
    if (!clientId) {
      list.innerHTML = '<div class="muted">Сохраните клиента, чтобы добавлять документы.</div>';
      return;
    }
    list.innerHTML = '<div class="muted">Загружаю документы…</div>';
    try {
      const response = await fetch('/api/clients/' + clientId + '/documents');
      const result = await response.json().catch(() => []);
      if (!response.ok) throw new Error(result.detail || 'Не удалось загрузить документы.');
      documents = Array.isArray(result) ? result : [];
      renderDocuments();
    } catch (error) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(error.message || 'Не удалось загрузить документы.') + '</div>';
    }
  }

  function openEditor(document = null) {
    if (!clientId) {
      showToast('Сначала сохраните карточку клиента.', true);
      return;
    }
    clearEditor();
    editingDocumentId = document?.id || null;
    editorTitle.textContent = document ? 'Изменить документ' : 'Новый документ';
    typeInput.value = document?.document_type || 'passport';
    typeInput.disabled = Boolean(document);
    titleInput.value = document?.title || labels[typeInput.value] || 'Документ';
    seriesInput.value = document?.series || '';
    numberInput.value = document?.number || '';
    departmentInput.value = document?.department_code || '';
    issuerInput.value = document?.issued_by || '';
    issueDateInput.value = document?.issue_date || '';
    expiryDateInput.value = document?.expiry_date || '';
    currentInput.checked = document ? Boolean(document.is_current) : true;
    currentInput.disabled = false;
    notesInput.value = document?.notes || '';
    lastDefaultTitle = labels[typeInput.value] || '';
    updateTypeState();
    editor.hidden = false;
    loadVehicles().then(() => { vehicleInput.value = document?.vehicle_id || ''; });
    errorBox.hidden = true;
    setTimeout(() => titleInput.focus(), 0);
  }

  function closeEditor() {
    editor.hidden = true;
    clearEditor();
  }

  function apiError(result, fallback) {
    if (Array.isArray(result?.detail)) {
      return result.detail.map(item => item.msg).join('; ');
    }
    return result?.detail || fallback;
  }

  async function saveDocument() {
    if (!clientId) return;
    errorBox.hidden = true;
    const type = typeInput.value;
    if (vehicleTypes.has(type) && !vehicleInput.value) {
      errorBox.textContent = 'Выберите автомобиль для документа ТС.';
      errorBox.hidden = false;
      vehicleInput.focus();
      return;
    }
    const payload = {
      document_type: type,
      title: titleInput.value.trim(),
      vehicle_id: vehicleTypes.has(type) ? (vehicleInput.value || null) : null,
      series: seriesInput.value.trim() || null,
      number: numberInput.value.trim() || null,
      department_code: departmentInput.value.trim() || null,
      issued_by: issuerInput.value.trim() || null,
      issue_date: issueDateInput.value || null,
      expiry_date: expiryDateInput.value || null,
      notes: notesInput.value.trim() || null,
      is_current: currentInput.checked
    };
    if (!payload.title) {
      errorBox.textContent = 'Укажите название документа.';
      errorBox.hidden = false;
      titleInput.focus();
      return;
    }
    const wasEditing = Boolean(editingDocumentId);
    const button = byId('save-client-document');
    button.disabled = true;
    try {
      const url = editingDocumentId
        ? '/api/clients/' + clientId + '/documents/' + editingDocumentId
        : '/api/clients/' + clientId + '/documents';
      const response = await fetch(url, {
        method: editingDocumentId ? 'PUT' : 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(payload)
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(apiError(result, 'Не удалось сохранить документ.'));
      await loadDocuments();
      closeEditor();
      showToast(wasEditing ? 'Документ обновлён.' : 'Документ добавлен.');
    } catch (error) {
      errorBox.textContent = error.message || 'Не удалось сохранить документ.';
      errorBox.hidden = false;
    } finally {
      button.disabled = false;
    }
  }

  byId('new-client-document').addEventListener('click', () => openEditor());
  byId('cancel-client-document').addEventListener('click', closeEditor);
  byId('cancel-client-document-edit').addEventListener('click', closeEditor);
  typeInput.addEventListener('change', updateTypeState);
  byId('save-client-document').addEventListener('click', saveDocument);
  list.addEventListener('click', event => {
    const button = event.target.closest('[data-document-id]');
    if (!button) return;
    const document = documents.find(item => item.id === button.dataset.documentId);
    if (document) openEditor(document);
  });

  async function activateForClient(id) {
    clientId = id;
    editor.hidden = true;
    clearEditor();
    await loadVehicles();
    await loadDocuments();
  }

  const baseOpenClient = window.openClient;
  if (typeof baseOpenClient === 'function') {
    window.openClient = async id => {
      await baseOpenClient(id);
      await activateForClient(id);
    };
  }

  const openFromUrl = new URLSearchParams(window.location.search).get('open');
  if (openFromUrl) {
    const modal = document.getElementById('client-modal');
    if (modal && !modal.hidden) activateForClient(openFromUrl);
  }

  document.addEventListener('client-relationships-changed', () => {
    if (clientId) loadVehicles();
  });
})();