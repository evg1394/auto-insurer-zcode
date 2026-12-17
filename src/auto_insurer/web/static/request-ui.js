(() => {
  let currentClientId = null;
  let requestContextClientId = null;
  let currentVehicles = [];
  let currentRequest = null;
  let allClients = null;
  let lastAutoEndDate = null;
  let selectedRequestDocumentIds = new Set();
  let requestDocumentsLoadFailed = false;
  let requestDocumentsLoading = false;

  const roleLabels = {
    owner: 'Собственник',
    policyholder: 'Страхователь',
    driver: 'Водитель',
  };
  const statusLabels = {
    draft: 'Новая',
    awaiting_documents: 'Документы',
    calculating: 'Расчёт',
    quote_sent: 'КП отправлено',
    underwriting: 'Андеррайтинг',
    awaiting_payment: 'Оформление',
    issued: 'Полис оформлен',
    refused: 'Отказ',
    cancelled: 'Отмена',
    won: 'Выиграна',
  };
  const purposeOptions = [
    ['personal', 'Личная'],
    ['taxi', 'Такси'],
    ['training', 'Учебная езда'],
    ['rental', 'Прокат / краткосрочная аренда'],
    ['passenger_transport', 'Регулярные пассажирские перевозки / перевозки по заказам'],
    ['dangerous_goods', 'Перевозка опасных и легковоспламеняющихся грузов'],
    ['road_special', 'Дорожные и специальные транспортные средства'],
    ['emergency_utility', 'Экстренные и коммунальные службы'],
    ['other', 'Прочее'],
  ];

  const modal = document.getElementById('request-modal');
  const form = document.getElementById('request-form');
  const error = document.getElementById('request-form-error');
  const vehicleList = document.getElementById('request-vehicle-list');
  const addVehicleButton = document.getElementById('request-add-vehicle');
  const vehicleModal = document.getElementById('request-vehicle-modal');
  const vehicleSearchStep = document.getElementById('request-vehicle-search-step');
  const vehicleSearch = document.getElementById('request-vehicle-search');
  const vehicleResults = document.getElementById('request-vehicle-results');
  const vehicleNewForm = document.getElementById('request-vehicle-new-form');
  const vehicleNewError = document.getElementById('request-vehicle-error');
  let vehicleSearchTimer = null;
  const participants = document.getElementById('request-participants');
  const policyholderSelect = document.getElementById('request-policyholder');
  const ownerSelect = document.getElementById('request-owner');
  const purposeSelect = document.getElementById('request-usage-purpose');
  const registrationCountry = document.getElementById('request-registration-country');
  const registrationOrInspection = document.getElementById('request-registration-or-inspection');
  const usagePeriodSelect = document.getElementById('request-usage-period');
  const trailerField = document.getElementById('request-trailer-field');
  const trailerInput = document.getElementById('request-trailer');
  const driverAdmission = document.getElementById('request-driver-admission');
  const osagoPhone = document.getElementById('request-insurance-phone');
  const osagoEmail = document.getElementById('request-insurance-email');
  const requestClientPicker = document.getElementById('request-client-picker');
  const requestClientSelect = document.getElementById('request-client-select');
  const deleteRequestButton = document.getElementById('delete-request-button');
  const quickSaveButton = document.getElementById('request-quick-save');
  const submitButton = form.querySelector('button[type="submit"]');
  const insuranceTypeSelect = form.elements.insurance_type;
  const ownerField = document.getElementById('request-owner-field');
  const vehicleBlock = document.getElementById('request-vehicle-block');
  const usageBlock = document.getElementById('request-usage-block');
  const driversBlock = document.getElementById('request-drivers-block');
  const osagoFields = document.getElementById('request-osago-fields');
  const kaskoFields = document.getElementById('request-kasko-fields');
  const mortgageFields = document.getElementById('request-mortgage-fields');
  const vzrFields = document.getElementById('request-vzr-fields');
  const nsFields = document.getElementById('request-ns-fields');
  const propertyFields = document.getElementById('request-property-fields');
  const kaskoCredit = document.getElementById('request-kasko-credit');
  const kaskoBankField = document.getElementById('request-kasko-bank-field');
  const mortgageEnd = document.getElementById('request-mortgage-end');
  const mortgageDays = document.getElementById('request-mortgage-days');
  const INSURANCE_LABELS = {
    osago: 'ОСАГО', kasko: 'КАСКО', mortgage: 'Ипотечное страхование',
    accident: 'Несчастный случай', travel: 'ВЗР (путешествия)', property: 'Имущество',
    dms: 'ДМС', ifl: 'ИФЛ', vzr: 'ВЗР', other: 'Другое страхование',
  };

  function syncInsuranceType() {
    const type = insuranceTypeSelect.value;
    const osago = type === 'osago';
    const kasko = type === 'kasko';
    const vehicleTypes = osago || kasko;
    ownerField.hidden = !vehicleTypes;
    vehicleBlock.hidden = !vehicleTypes;
    usageBlock.hidden = !vehicleTypes;
    osagoFields.hidden = !osago;
    kaskoFields.hidden = !kasko;
    mortgageFields.hidden = type !== 'mortgage';
    vzrFields.hidden = !(type === 'travel' || type === 'vzr');
    nsFields.hidden = type !== 'accident';
    propertyFields.hidden = type !== 'property';
    kaskoBankField.hidden = !kasko || !kaskoCredit.checked;
    document.getElementById('request-terms-title').textContent =
      osago ? 'Параметры ОСАГО' : 'Сроки и контакты';
    form.elements.title.placeholder = (INSURANCE_LABELS[type] || 'Страхование') + ' — Фамилия Имя';
    document.getElementById('request-modal-subtitle').textContent =
      (INSURANCE_LABELS[type] || 'Страхование') + ' — страховой кейс клиента';
    syncParticipantsVisibility();
  }

  insuranceTypeSelect.addEventListener('change', syncInsuranceType);
  kaskoCredit.addEventListener('change', () => { kaskoBankField.hidden = !kaskoCredit.checked; });

  function daysBetween(start, end) {
    const first = new Date(start + 'T00:00:00');
    const second = new Date(end + 'T00:00:00');
    if (Number.isNaN(first.valueOf()) || Number.isNaN(second.valueOf())) return '';
    return Math.max(1, Math.round((second - first) / 86400000));
  }
  function syncMortgageTerm(source) {
    const start = form.elements.start_date.value;
    if (!start) return;
    if (source === 'end' && mortgageEnd.value) {
      mortgageDays.value = daysBetween(start, mortgageEnd.value) || '';
    } else if (source === 'days' && mortgageDays.value) {
      mortgageEnd.value = addDays(start, mortgageDays.value);
    }
  }
  mortgageEnd.addEventListener('change', () => syncMortgageTerm('end'));
  mortgageDays.addEventListener('change', () => syncMortgageTerm('days'));
  form.elements.start_date.addEventListener('change', () => {
    if (mortgageDays.value) syncMortgageTerm('days');
    else if (mortgageEnd.value) syncMortgageTerm('end');
  });

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const clientName = client => [client?.last_name, client?.first_name, client?.middle_name]
    .filter(Boolean).join(' ').trim() || 'Без имени';

  const textOrNull = id => {
    const element = document.getElementById(id);
    return element && element.value.trim() ? element.value.trim() : null;
  };
  const numberOrNull = id => {
    const element = document.getElementById(id);
    if (!element || element.value.trim() === '') return null;
    const value = Number(element.value);
    return Number.isFinite(value) ? value : null;
  };

  const apiErrorMessage = (payload, fallback) => {
    if (Array.isArray(payload?.detail)) {
      const messages = payload.detail
        .map(item => typeof item === 'string' ? item : item?.msg)
        .filter(Boolean);
      if (messages.length) return messages.join('; ');
    }
    if (payload?.detail && typeof payload.detail === 'object') return payload.detail.msg || fallback;
    return payload?.detail || fallback;
  };

  const todayIso = () => {
    const date = new Date();
    return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  };

  const formatDate = value => value
    ? new Date(value + 'T00:00:00').toLocaleDateString('ru-RU')
    : '—';

  const addDays = (value, days) => {
    if (!value) return '';
    const [year, month, day] = value.split('-').map(Number);
    const date = new Date(year, month - 1, day);
    date.setDate(date.getDate() + days);
    return [
      date.getFullYear(),
      String(date.getMonth() + 1).padStart(2, '0'),
      String(date.getDate()).padStart(2, '0'),
    ].join('-');
  };

  const autoEndDate = startDate => {
    if (!startDate) return '';
    const [year, month, day] = startDate.split('-').map(Number);
    const date = new Date(year, month - 1, day);
    date.setFullYear(date.getFullYear() + 1);
    date.setDate(date.getDate() - 1);
    return [
      date.getFullYear(),
      String(date.getMonth() + 1).padStart(2, '0'),
      String(date.getDate()).padStart(2, '0'),
    ].join('-');
  };

  function ensureStyles() {
    if (document.getElementById('request-ui-styles')) return;
    const style = document.createElement('style');
    style.id = 'request-ui-styles';
    style.textContent =
      '.request-section{margin-top:0}' +
      '.request-list{display:flex;flex-direction:column;gap:8px}' +
      '.request-item{display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px}' +
      '.request-main{flex:1;min-width:0}.request-title{font-weight:600}.request-meta{font-size:12px;color:#718096;margin-top:3px}' +
      '.request-actions{display:flex;gap:6px;flex-wrap:wrap}.request-actions .button{padding:7px 10px}' +
      '.request-empty{color:#718096;padding:8px 0}' +
      '.request-status{display:inline-block;margin-left:7px;padding:3px 7px;border-radius:999px;background:#edf3f8;color:#48657b;font-size:11px;font-weight:600}' +
      '.request-summary{display:flex;flex-wrap:wrap;gap:5px 12px;margin-top:6px;font-size:12px;color:#46596b}.request-summary span{display:inline-block}' +
      '.request-modal .modal{max-width:900px}' +
      '.request-subsection{margin-top:12px}' +
      '.request-vehicle-list{display:grid;gap:7px;margin-top:12px}' +
      '.request-vehicle-option{display:grid;grid-template-columns:minmax(0,1fr) 20px;align-items:start;gap:10px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px;background:#fff}' +
      '.request-vehicle-option:hover{background:#f8fafc}' +
      '.request-vehicle-option > span{grid-column:1;grid-row:1;min-width:0;text-align:left}' +
      '.request-vehicle-option input{grid-column:2;grid-row:1;justify-self:end;margin-top:3px}' +
      '.request-vehicle-title{display:block;font-weight:600}.request-vehicle-meta{display:block;font-size:12px;color:#718096;margin-top:3px}' +
      '.request-participants{display:grid;gap:8px;margin-top:12px}' +
      '.request-document-list{display:grid;gap:7px;margin-top:10px}' +
      '.request-document-option{display:grid;grid-template-columns:18px minmax(0,1fr);gap:10px;align-items:start;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px;background:#fff}' +
      '.request-document-option input{margin-top:3px}' +
      '.request-document-title{display:block;font-weight:600}.request-document-meta{display:block;font-size:12px;color:#718096;margin-top:3px}' +
      '.request-participant-row{display:grid;grid-template-columns:minmax(0,1fr) 190px 34px;gap:8px;align-items:start}' +
      '.request-participant-row .remove-request-participant{font-size:20px}' +
      '.request-participant-data{grid-column:1 / -1;padding:10px 12px;border:1px solid #e5eaf0;border-radius:8px;background:#f8fafc}' +
      '.driver-new-client{margin-bottom:10px;padding-bottom:10px;border-bottom:1px dashed #d5dee9}' +
      '.driver-new-client-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;align-items:end}' +
      '.driver-new-actions{margin-top:8px}' +
      '.driver-license-grid{display:grid;grid-template-columns:minmax(140px,.8fr) minmax(160px,.9fr) minmax(160px,.9fr) minmax(170px,.8fr);gap:8px;align-items:end}' +
      '.driver-category-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;align-items:end;margin-top:8px}' +
      '.driver-foreign-field{grid-column:1 / -1}' +
      '.driver-license-country-label[hidden],.previous-license-country-label[hidden]{display:none!important}' +
      '.driver-previous{margin-top:12px;padding-top:12px;border-top:1px solid #e3e8ef}' +
      '.driver-previous-grid{display:grid;grid-template-columns:minmax(130px,.7fr) minmax(150px,.8fr) minmax(160px,.8fr) minmax(170px,.9fr);gap:8px;align-items:end;margin-top:8px}' +
      '.driver-previous-name-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;align-items:end;margin-top:8px}' +
      '.request-checkbox{display:flex;align-items:center;gap:7px;font-size:13px;color:#344454;min-height:38px}' +
      '.request-checkbox input{width:auto;margin:0}' +
      '.request-product-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}' +
      '.request-client-select,.request-role-select,.request-select{width:100%;padding:10px 11px;border:1px solid #e3e8ef;border-radius:8px;background:#fff;color:#1d2733;outline:none}' +
      '.request-derived{background:#eef3f7!important;color:#4b5b69}' +
      '@media(max-width:760px){.driver-license-grid,.driver-previous-grid,.driver-previous-name-grid,.driver-new-client-grid,.request-product-grid{grid-template-columns:1fr}.driver-category-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}' +
      '@media(max-width:650px){.request-participant-row{grid-template-columns:1fr}.request-participant-row .remove-request-participant{justify-self:end}}';
    document.head.appendChild(style);
  }

  async function loadClients() {
    if (allClients) return allClients;
    const response = await fetch('/api/clients?limit=500');
    const result = await response.json().catch(() => []);
    if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось загрузить список клиентов.'));
    allClients = result;
    return allClients;
  }

  function clientOptions(selectedId = '') {
    const options = (allClients || []).map(client =>
      '<option value="' + client.id + '" ' + (client.id === selectedId ? 'selected' : '') + '>' +
      escapeHtml(clientName(client)) + '</option>'
    );
    return '<option value="">Выберите клиента</option>' + options.join('');
  }

  function driverClientOptions(selectedId = '') {
    const options = (allClients || []).map(client =>
      '<option value="' + client.id + '" ' + (client.id === selectedId ? 'selected' : '') + '>' +
      escapeHtml(clientName(client)) + '</option>'
    );
    return '<option value="">Выберите клиента</option>' + options.join('') +
      '<option value="__new__"' + (selectedId === '__new__' ? ' selected' : '') +
      '>➕ Новый водитель (вручную)</option>';
  }

  function insuranceContactsForClient(clientId) {
    const client = (allClients || []).find(item => item.id === clientId);
    const contacts = client?.contacts || [];
    const phone = contacts.find(item => item.purpose === 'insurance' && item.contact_type === 'phone');
    const email = contacts.find(item => item.purpose === 'insurance' && item.contact_type === 'email');
    return {phone: phone?.value || '', email: email?.value || ''};
  }

  function syncInsuranceContactsFromPolicyholder(force = false) {
    const contacts = insuranceContactsForClient(policyholderSelect.value);
    if (force || !osagoPhone.value) osagoPhone.value = contacts.phone;
    if (force || !osagoEmail.value) osagoEmail.value = contacts.email;
  }

  async function loadVehicles(clientId) {
    const response = await fetch('/api/clients/' + clientId + '/vehicles?include_related=false');
    const result = await response.json().catch(() => []);
    if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось загрузить автомобили.'));
    currentVehicles = result;
    renderVehicleChoices();
  }

  function vehicleTitle(vehicle) {
    const name = [vehicle.make, vehicle.model].filter(Boolean).join(' ').trim() || 'Автомобиль';
    return [name, vehicle.year ? String(vehicle.year) : ''].filter(Boolean).join(', ');
  }

  function vehicleMeta(vehicle) {
    return [
      vehicle.year ? String(vehicle.year) : '',
      vehicle.vehicle_category ? 'категория ' + vehicle.vehicle_category : '',
      vehicle.association_type === 'related' && vehicle.association_client_name
        ? 'через ' + vehicle.association_client_name
        : '',
      vehicle.registration_number ? 'госномер ' + vehicle.registration_number : '',
      vehicle.vin ? 'VIN ' + vehicle.vin : '',
    ].filter(Boolean).join(' · ');
  }

  function getSelectedVehicle() {
    const selectedId = vehicleList?.querySelector('input[name="vehicle_id"]:checked')?.value;
    return currentVehicles.find(vehicle => vehicle.id === selectedId) || null;
  }

  function renderVehicleChoices(selectedVehicleId = '') {
    if (!vehicleList) return;
    if (!currentVehicles.length) {
      vehicleList.innerHTML = '<div class="request-empty">У клиента нет доступных автомобилей. Добавьте автомобиль кнопкой ниже.</div>';
      syncVehicleDependentFields();
      return;
    }
    const current = selectedVehicleId || currentRequest?.objects?.[0]?.vehicle_id ||
      (currentVehicles.length === 1 ? currentVehicles[0].id : '');
    vehicleList.innerHTML = currentVehicles.map(vehicle =>
      '<label class="request-vehicle-option">' +
      '<input type="radio" name="vehicle_id" value="' + vehicle.id + '" ' +
      (vehicle.id === current ? 'checked' : '') + '>' +
      '<span><span class="request-vehicle-title">' + escapeHtml(vehicleTitle(vehicle)) + '</span>' +
      '<span class="request-vehicle-meta">' + escapeHtml(vehicleMeta(vehicle) || 'Идентификаторы не заполнены') + '</span></span>' +
      '</label>'
    ).join('');
    syncVehicleDependentFields();
  }

  function closeVehicleModal() {
    if (vehicleModal) vehicleModal.hidden = true;
  }

  function openVehicleModal() {
    if (!ownerSelect.value) {
      showRequestError('Сначала выберите собственника автомобиля.');
      return;
    }
    if (!vehicleModal) return;
    vehicleSearchStep.hidden = false;
    vehicleNewForm.hidden = true;
    vehicleNewError.hidden = true;
    vehicleSearch.value = '';
    vehicleResults.innerHTML = '<p class="muted">Начните вводить запрос.</p>';
    vehicleModal.hidden = false;
    vehicleSearch.focus();
  }

  function renderVehicleSearchResults(rows) {
    if (!rows.length) {
      vehicleResults.innerHTML = '<p class="muted">Ничего не найдено. Создайте новый автомобиль.</p>';
      return;
    }
    vehicleResults.innerHTML = rows.map(vehicle =>
      '<button class="request-vehicle-result" type="button" data-vehicle-pick="' + vehicle.id + '">' +
      '<strong>' + escapeHtml(vehicle.title) + '</strong>' +
      '<span>' + escapeHtml(vehicle.details || 'Идентификаторы не заполнены') + '</span>' +
      '</button>'
    ).join('');
    vehicleResults.querySelectorAll('[data-vehicle-pick]').forEach(button => {
      button.addEventListener('click', () => linkVehicleToOwner(button.dataset.vehiclePick));
    });
  }

  async function searchVehicles(query) {
    const response = await fetch('/api/vehicles/search?q=' + encodeURIComponent(query));
    const rows = await response.json().catch(() => []);
    if (!response.ok) {
      vehicleResults.innerHTML = '<p class="form-error">Не удалось выполнить поиск.</p>';
      return;
    }
    renderVehicleSearchResults(rows);
  }

  async function linkVehicleToOwner(vehicleId) {
    const response = await fetch(
      '/api/clients/' + ownerSelect.value + '/vehicles/' + vehicleId + '/link',
      { method: 'POST' },
    );
    const result = await response.json().catch(() => null);
    if (!response.ok) {
      vehicleResults.innerHTML = '<p class="form-error">' +
        escapeHtml(apiErrorMessage(result, 'Не удалось привязать автомобиль.')) + '</p>';
      return;
    }
    await loadVehicles(ownerSelect.value);
    renderVehicleChoices(vehicleId);
    closeVehicleModal();
  }

  async function createVehicleAndSelect(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(vehicleNewForm).entries());
    const payload = {
      make: data.make || null,
      model: data.model || null,
      year: data.year ? Number(data.year) : null,
      vehicle_category: data.vehicle_category || null,
      registration_number: data.registration_number || null,
      vin: data.vin || null,
      body_number: data.body_number || null,
      chassis_number: data.chassis_number || null,
    };
    const response = await fetch('/api/clients/' + ownerSelect.value + '/vehicles', {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify(payload),
    });
    const result = await response.json().catch(() => null);
    if (!response.ok) {
      vehicleNewError.textContent = apiErrorMessage(result, 'Не удалось создать автомобиль.');
      vehicleNewError.hidden = false;
      return;
    }
    await loadVehicles(ownerSelect.value);
    renderVehicleChoices(result.id);
    closeVehicleModal();
  }

  addVehicleButton?.addEventListener('click', openVehicleModal);
  document.getElementById('request-vehicle-close')?.addEventListener('click', closeVehicleModal);
  document.getElementById('request-vehicle-back')?.addEventListener('click', () => {
    vehicleNewForm.hidden = true;
    vehicleSearchStep.hidden = false;
  });
  document.getElementById('request-vehicle-new')?.addEventListener('click', () => {
    vehicleSearchStep.hidden = true;
    vehicleNewForm.hidden = false;
    vehicleNewError.hidden = true;
    vehicleNewForm.elements.make.focus();
  });
  vehicleNewForm?.addEventListener('submit', createVehicleAndSelect);
  vehicleSearch?.addEventListener('input', () => {
    clearTimeout(vehicleSearchTimer);
    const query = vehicleSearch.value.trim();
    if (query.length < 2) {
      vehicleResults.innerHTML = '<p class="muted">Введите минимум 2 символа.</p>';
      return;
    }
    vehicleSearchTimer = setTimeout(() => searchVehicles(query), 220);
  });


  const documentTypeLabels = {
    vehicle_registration_certificate: 'СТС',
    vehicle_passport: 'ПТС',
    electronic_vehicle_passport: 'ЭПТС',
    insurance_policy: 'Страховой полис',
    mortgage_document: 'Документ по ипотеке',
    credit_agreement: 'Кредитный договор',
    egrn_extract: 'Выписка ЕГРН',
    other: 'Другой документ',
  };

  function selectedDocumentIdsFromUi() {
    return new Set(
      [...document.getElementById('request-documents-list').querySelectorAll('input[name="request_document_id"]:checked')]
        .map(input => input.value)
    );
  }

  async function renderRequestDocuments(explicitSelectedIds = null) {
    const list = document.getElementById('request-documents-list');
    if (!list) return;
    requestDocumentsLoadFailed = false;
    const priorSelected = explicitSelectedIds === null ? selectedDocumentIdsFromUi() : new Set(explicitSelectedIds);
    const clientIds = [
      policyholderSelect.value,
      ownerSelect.value,
      ...[...participants.querySelectorAll('.request-participant-row')]
        .map(row => row.querySelector('.request-client-select')?.value),
    ].filter(Boolean);
    const uniqueClientIds = [...new Set(clientIds)].filter(id => id && id !== '__new__');
    const vehicle = getSelectedVehicle();
    if (!uniqueClientIds.length) {
      selectedRequestDocumentIds = new Set();
      list.innerHTML = '<div class="request-empty">Сначала выберите страхователя и собственника.</div>';
      return;
    }

    requestDocumentsLoading = true;
    try {
      const documentLists = await Promise.all(uniqueClientIds.map(async clientId => {
        const response = await fetch('/api/clients/' + clientId + '/documents');
        const result = await response.json().catch(() => []);
        if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось загрузить документы клиента.'));
        return result.map(item => ({
          ...item,
          client_name: clientName((allClients || []).find(client => client.id === clientId)),
        }));
      }));
      const applicable = documentLists.flat().filter(item =>
        !item.vehicle_id || (vehicle && item.vehicle_id === vehicle.id)
      );
      const applicableIds = new Set(applicable.map(item => item.id));
      selectedRequestDocumentIds = new Set([...priorSelected].filter(id => applicableIds.has(id)));
      if (!applicable.length) {
        list.innerHTML = '<div class="request-empty">У выбранных участников и транспортного средства пока нет документов. Задачу можно сохранить без документов.</div>';
        requestDocumentsLoading = false;
        return;
      }
      list.innerHTML = applicable.map(item => {
        const detail = [item.series, item.number].filter(Boolean).join(' ');
        const metadata = [
          item.client_name,
          item.vehicle_id ? 'документ выбранного ТС' : 'документ клиента',
          detail,
          item.is_current ? 'текущий' : 'исторический',
        ].filter(Boolean).join(' · ');
        return '<label class="request-document-option">' +
          '<input type="checkbox" name="request_document_id" value="' + item.id + '" ' +
          (selectedRequestDocumentIds.has(item.id) ? 'checked' : '') + '>' +
          '<span><span class="request-document-title">' + escapeHtml(item.title || documentTypeLabels[item.document_type] || item.document_type) +
          '</span><span class="request-document-meta">' + escapeHtml(metadata) + '</span></span></label>';
      }).join('');
      requestDocumentsLoading = false;
    } catch (err) {
      requestDocumentsLoading = false;
      requestDocumentsLoadFailed = true;
      list.innerHTML = '<div class="form-error">' + escapeHtml(err.message || 'Не удалось загрузить документы.') +
        ' Выбор документов не изменён. Повторите загрузку перед сохранением задачи. ' +
        '<button type="button" class="button button-secondary" id="request-documents-retry">Повторить загрузку</button></div>';
    }
  }

  function renderPurposeOptions(selected) {
    purposeSelect.innerHTML = purposeOptions.map(([value, label]) =>
      '<option value="' + value + '" ' + (value === selected ? 'selected' : '') + '>' + label + '</option>'
    ).join('');
  }

  function setUsagePeriodOptions(selected = '') {
    const country = registrationCountry.value;
    const registrationMode = registrationOrInspection.checked;
    let options;
    if (registrationMode) {
      options = [['20_days', 'До 20 дней']];
    } else if (country === 'other') {
      options = [
        ['5_15_days', 'От 5 до 15 дней'],
        ['16_days_to_month', 'От 16 дней до месяца'],
        ['2_months', '2 месяца'],
        ['3', '3 месяца'],
        ['4', '4 месяца'],
        ['5', '5 месяцев'],
        ['6', '6 месяцев'],
        ['7', '7 месяцев'],
        ['8', '8 месяцев'],
        ['9', '9 месяцев'],
        ['10', '10 месяцев'],
        ['11', '11 месяцев'],
        ['12', '12 месяцев'],
      ];
    } else {
      options = [
        ['3', '3 месяца'],
        ['4', '4 месяца'],
        ['5', '5 месяцев'],
        ['6', '6 месяцев'],
        ['7', '7 месяцев'],
        ['8', '8 месяцев'],
        ['9', '9 месяцев'],
        ['10_plus', '10 и более месяцев'],
      ];
    }
    usagePeriodSelect.innerHTML = options.map(([value, label]) =>
      '<option value="' + value + '">' + label + '</option>'
    ).join('');
    usagePeriodSelect.value = options.some(item => item[0] === selected)
      ? selected : options[options.length - 1][0];
    if (registrationMode) {
      usagePeriodSelect.disabled = true;
    } else {
      usagePeriodSelect.disabled = false;
    }
  }

  function syncRegistrationMode() {
    const vehicle = getSelectedVehicle();
    const vehicleCountry = vehicle ? (vehicle.is_foreign_registered ? 'other' : 'russia') : registrationCountry.value;
    registrationCountry.value = vehicleCountry;
    registrationCountry.disabled = Boolean(vehicle);
    if (vehicleCountry !== 'russia') registrationOrInspection.checked = false;
    registrationOrInspection.disabled = registrationCountry.value !== 'russia';
    if (registrationCountry.value === 'russia') {
      registrationOrInspection.parentElement.title = '';
    } else {
      registrationOrInspection.parentElement.title = 'Доступно только для транспорта с регистрацией в России.';
    }
    setUsagePeriodOptions(usagePeriodSelect.value);
    syncRegistrationDates();
  }

  function syncRegistrationDates() {
    if (registrationOrInspection.checked) {
      const end = addDays(form.elements.start_date.value, 19);
      form.elements.end_date.value = end;
      form.elements.end_date.readOnly = true;
      lastAutoEndDate = end;
    } else {
      form.elements.end_date.readOnly = false;
      if (lastAutoEndDate && form.elements.end_date.value === lastAutoEndDate) {
        form.elements.end_date.value = autoEndDate(form.elements.start_date.value);
        lastAutoEndDate = form.elements.end_date.value;
      }
    }
  }

  function syncVehicleDependentFields() {
    const vehicle = getSelectedVehicle();
    const isTrailerAvailable = vehicle?.vehicle_category === 'C';
    trailerField.hidden = !isTrailerAvailable;
    trailerInput.disabled = !isTrailerAvailable;
    if (!isTrailerAvailable) trailerInput.checked = false;
  }


  const driverLicenseCache = new Map();

  function driverLicenseLabel(license) {
    const kind = license.is_current ? 'Актуальное' : 'Прежнее';
    const number = [license.series, license.number].filter(Boolean).join(' ');
    const when = license.issue_date
      ? new Date(license.issue_date + 'T00:00:00').toLocaleDateString('ru-RU')
      : '';
    return kind + ' ВУ ' + number + (when ? ' от ' + when : '');
  }

  async function loadDriverLicenses(clientId) {
    if (!clientId || clientId === '__new__') return [];
    if (!driverLicenseCache.has(clientId)) {
      try {
        const response = await fetch('/api/clients/' + clientId + '/driver-licenses');
        driverLicenseCache.set(clientId, response.ok ? await response.json() : []);
      } catch (_) {
        driverLicenseCache.set(clientId, []);
      }
    }
    return driverLicenseCache.get(clientId);
  }

  function fillCurrentLicense(row, license) {
    if (!license) return;
    const foreign = Boolean(license.is_foreign);
    row.querySelector('.driver-license-foreign').checked = foreign;
    row.querySelector('.driver-license-country').value = license.license_country || '';
    row.querySelector('.driver-license-series').value = license.series || '';
    row.querySelector('.driver-license-number').value = license.number || '';
    row.querySelector('.driver-license-date').value = license.issue_date || '';
    const categories = license.categories || [];
    row.querySelectorAll('.driver-category-start').forEach(input => {
      const category = categories.find(item => item.category === input.dataset.category);
      input.value = category ? category.experience_start_date : '';
    });
    syncDriverFields(row);
  }

  function fillPreviousLicense(row, license) {
    if (!license) return;
    row.querySelector('.previous-license-enabled').checked = true;
    const foreign = Boolean(license.is_foreign);
    row.querySelector('.previous-license-foreign').checked = foreign;
    row.querySelector('.previous-license-country').value = license.license_country || '';
    row.querySelector('.previous-license-series').value = license.series || '';
    row.querySelector('.previous-license-number').value = license.number || '';
    const client = (allClients || []).find(item => item.id === row.querySelector('.request-client-select')?.value) || {};
    const holder = {
      last: license.holder_last_name || '', first: license.holder_first_name || '',
      middle: license.holder_middle_name || '',
    };
    const unchanged = (!holder.last && !holder.first && !holder.middle) ||
      (holder.last === (client.last_name || '') &&
       holder.first === (client.first_name || '') &&
       holder.middle === (client.middle_name || ''));
    row.querySelector('.previous-name-unchanged').checked = unchanged;
    row.querySelector('.previous-name-last').value = holder.last || client.last_name || '';
    row.querySelector('.previous-name-first').value = holder.first || client.first_name || '';
    row.querySelector('.previous-name-middle').value = holder.middle || client.middle_name || '';
    syncDriverFields(row);
  }

  async function hydrateDriverLicenses(row, data = {}) {
    const clientId = row.querySelector('.request-client-select')?.value;
    if (!clientId || clientId === '__new__') return;
    const licenses = await loadDriverLicenses(clientId);
    if (!row.isConnected) return;
    const currentSelect = row.querySelector('.driver-saved-license');
    const previousSelect = row.querySelector('.previous-saved-license');
    if (!currentSelect || !previousSelect) return;
    const option = license => '<option value="' + escapeHtml(license.id) + '">' + escapeHtml(driverLicenseLabel(license)) + '</option>';
    currentSelect.innerHTML = '<option value="">Заполнить вручную</option>' + licenses.map(option).join('');
    previousSelect.innerHTML = '<option value="">Заполнить вручную</option>' + licenses.map(option).join('');
    currentSelect.addEventListener('change', () => {
      const license = licenses.find(item => item.id === currentSelect.value);
      if (license) fillCurrentLicense(row, license);
    });
    previousSelect.addEventListener('change', () => {
      const license = licenses.find(item => item.id === previousSelect.value);
      if (license) fillPreviousLicense(row, license);
    });
    const current = licenses.find(item => item.is_current);
    const history = licenses
      .filter(item => !item.is_current)
      .sort((a, b) => String(b.issue_date).localeCompare(String(a.issue_date)));
    // Auto-fill only on the first render for this client: re-rendering after the agent unticks
    // «Указать предыдущее ВУ» must not put the saved previous licence back.
    if (!row.dataset.licenseAutoFilled) {
      row.dataset.licenseAutoFilled = '1';
      const numberInput = row.querySelector('.driver-license-number');
      if (numberInput && !numberInput.value && !row.querySelector('.driver-license-series').value && current) {
        fillCurrentLicense(row, current);
        currentSelect.value = current.id;
      }
      const previousNumber = row.querySelector('.previous-license-number');
      if (previousNumber && !previousNumber.value && history.length &&
          !row.querySelector('.previous-license-enabled').checked) {
        fillPreviousLicense(row, history[0]);
        previousSelect.value = history[0].id;
      }
    }
    const currentValue = row.querySelector('.driver-license-series')?.value + '|' +
      row.querySelector('.driver-license-number')?.value + '|' +
      row.querySelector('.driver-license-date')?.value;
    const matchingCurrent = licenses.find(item =>
      (item.series || '') + '|' + item.number + '|' + item.issue_date === currentValue);
    if (matchingCurrent) currentSelect.value = matchingCurrent.id;
    const previousValue = row.querySelector('.previous-license-series')?.value + '|' +
      row.querySelector('.previous-license-number')?.value;
    const matchingPrevious = licenses.find(item =>
      (item.series || '') + '|' + item.number === previousValue);
    if (matchingPrevious) previousSelect.value = matchingPrevious.id;
  }

  function previousLicenseHtml(data = {}, client = {}) {
    const previous = data.previous_license || {};
    const previousForeign = Boolean(previous.is_foreign);
    const name = {
      last: previous.previous_last_name || client.last_name || '',
      first: previous.previous_first_name || client.first_name || '',
      middle: previous.previous_middle_name || client.middle_name || '',
    };
    return (
      '<div class="driver-previous">' +
      '<label class="request-checkbox"><input class="previous-license-enabled" type="checkbox" ' +
      (data.previous_license ? 'checked' : '') + '>Указать предыдущее ВУ</label>' +
      '<div class="previous-license-fields" ' + (data.previous_license ? '' : 'hidden') + '>' +
      '<label class="driver-saved-license-label">Прежнее ВУ из карточки' +
      '<select class="previous-saved-license"><option value="">Заполнить вручную</option></select></label>' +
      '<div class="driver-previous-grid">' +
      '<label class="request-checkbox"><input class="previous-license-foreign" type="checkbox" ' +
      (previousForeign ? 'checked' : '') + '>Иностранное ВУ</label>' +
      '<label class="previous-license-country-label" ' + (previousForeign ? '' : 'hidden') + '>Страна выдачи' +
      '<input class="previous-license-country" maxlength="100" value="' + escapeHtml(previous.country || '') + '"></label>' +
      '<label>Серия ВУ<input class="previous-license-series" maxlength="4" value="' + escapeHtml(previous.series || '') + '"></label>' +
      '<label>Номер ВУ<input class="previous-license-number" maxlength="10" value="' + escapeHtml(previous.number || '') + '"></label>' +
      '</div>' +
      '<div class="field-hint" style="margin-top:7px">У предыдущего ВУ сохраняются только реквизиты и прежнее ФИО. Дата выдачи и стаж относятся только к действующему ВУ.</div>' +
      '<div class="driver-previous-name-grid">' +
      '<label>Фамилия<input class="previous-name-last" value="' + escapeHtml(name.last) + '" ' + (previous.previous_name_unchanged ? 'readonly' : '') + '></label>' +
      '<label>Имя<input class="previous-name-first" value="' + escapeHtml(name.first) + '" ' + (previous.previous_name_unchanged ? 'readonly' : '') + '></label>' +
      '<label>Отчество<input class="previous-name-middle" value="' + escapeHtml(name.middle) + '" ' + (previous.previous_name_unchanged ? 'readonly' : '') + '></label>' +
      '</div>' +
      '<label class="request-checkbox"><input class="previous-name-unchanged" type="checkbox" ' +
      (previous.previous_name_unchanged ? 'checked' : '') + '>ФИО не менял</label>' +
      '</div>' +
      '</div>'
    );
  }

  function currentLicenseHtml(data = {}, client = {}) {
    const foreign = Boolean(data.is_foreign);
    const categoryDates = data.category_experience_start_dates || {};
    const vehicle = getSelectedVehicle();
    const category = vehicle?.vehicle_category || '';
    const applicationExperience = (
      currentRequest?.objects?.[0]?.vehicle_id === vehicle?.id && data.application_experience_start_date
    ) ? data.application_experience_start_date : (category ? (categoryDates[category] || '') : '');
    return (
      '<label class="driver-saved-license-label">ВУ из карточки клиента' +
      '<select class="driver-saved-license"><option value="">Заполнить вручную</option></select></label>' +
      '<div class="driver-license-grid">' +
      '<label class="request-checkbox"><input class="driver-license-foreign" type="checkbox" ' +
      (foreign ? 'checked' : '') + '>Иностранное ВУ</label>' +
      '<label class="driver-license-country-label" ' + (foreign ? '' : 'hidden') + '>Страна выдачи' +
      '<input class="driver-license-country" maxlength="100" value="' + escapeHtml(data.license_country || '') + '"></label>' +
      '<label>Серия ВУ<input class="driver-license-series" maxlength="4" value="' + escapeHtml(data.license_series || '') + '" placeholder="' + (foreign ? 'до 4 символов' : '0000') + '"></label>' +
      '<label>Номер ВУ<input class="driver-license-number" maxlength="10" value="' + escapeHtml(data.license_number || '') + '" placeholder="' + (foreign ? 'до 10 символов' : '000000') + '"></label>' +
      '<label>Дата выдачи ВУ<input class="driver-license-date" type="date" value="' + escapeHtml(data.license_issue_date || '') + '"></label>' +
      '<label>Стаж для задачи<input class="driver-application-experience request-derived" type="date" value="' +
      escapeHtml(applicationExperience) + '" readonly></label>' +
      '</div>' +
      '<span class="field-hint" style="display:block;margin-top:7px">' +
      (category
        ? 'Дата стажа для задачи подставляется автоматически из стажа по категории ' + category + '.'
        : 'Сначала выберите автомобиль с категорией A, B, C или D.') +
      '</span>' +
      '<div class="driver-category-grid">' +
      ['A','B','C','D'].map(categoryName =>
        '<label>Стаж ' + categoryName + '<input class="driver-category-start" data-category="' + categoryName +
        '" type="date" value="' + escapeHtml(categoryDates[categoryName] || '') + '"></label>'
      ).join('') +
      '</div>' +
      previousLicenseHtml(data, client)
    );
  }

  function newDriverClientHtml() {
    return (
      '<div class="driver-new-client">' +
      '<div class="field-hint">Новый водитель будет сразу добавлен в базу клиентов.</div>' +
      '<div class="driver-new-client-grid">' +
      '<label>Фамилия<input class="driver-new-last" maxlength="100" autocomplete="off"></label>' +
      '<label>Имя<input class="driver-new-first" maxlength="100" autocomplete="off"></label>' +
      '<label>Отчество<input class="driver-new-middle" maxlength="100" autocomplete="off"></label>' +
      '<label>Телефон<input class="driver-new-phone" maxlength="18" placeholder="+7..." autocomplete="off"></label>' +
      '</div>' +
      '<div class="driver-new-actions"><button class="button button-secondary" type="button" data-create-driver-client>Создать водителя</button></div>' +
      '<div class="form-error" data-new-driver-error hidden></div>' +
      '</div>'
    );
  }

  function renderDriverData(row, data = {}) {
    const host = row.querySelector('.request-participant-data');
    if (!host) return;
    const clientId = row.querySelector('.request-client-select')?.value;
    const client = (allClients || []).find(item => item.id === clientId) || {};
    host.hidden = false;
    host.innerHTML = (clientId === '__new__' ? newDriverClientHtml() : '') + currentLicenseHtml(data, client);
    syncDriverFields(row);
    hydrateDriverLicenses(row, data);
  }

  function collectParticipantData(row) {
    if (row.querySelector('.request-role-select').value !== 'driver') return null;
    const categoryDates = {};
    row.querySelectorAll('.driver-category-start').forEach(input => {
      if (input.value) categoryDates[input.dataset.category] = input.value;
    });
    const previousEnabled = row.querySelector('.previous-license-enabled')?.checked;
    let previousLicense = null;
    if (previousEnabled) {
      previousLicense = {
        is_foreign: row.querySelector('.previous-license-foreign')?.checked || false,
        country: row.querySelector('.previous-license-country')?.value.trim() || null,
        series: row.querySelector('.previous-license-series')?.value.trim() || null,
        number: row.querySelector('.previous-license-number')?.value.trim() || null,
        previous_name_unchanged: row.querySelector('.previous-name-unchanged')?.checked || false,
        previous_last_name: row.querySelector('.previous-name-last')?.value.trim() || null,
        previous_first_name: row.querySelector('.previous-name-first')?.value.trim() || null,
        previous_middle_name: row.querySelector('.previous-name-middle')?.value.trim() || null,
      };
    }
    const data = {
      is_foreign: row.querySelector('.driver-license-foreign')?.checked || false,
      license_country: row.querySelector('.driver-license-country')?.value.trim() || null,
      license_series: row.querySelector('.driver-license-series')?.value.trim() || null,
      license_number: row.querySelector('.driver-license-number')?.value.trim() || null,
      license_issue_date: row.querySelector('.driver-license-date')?.value || null,
      category_experience_start_dates: Object.keys(categoryDates).length ? categoryDates : null,
      previous_license: previousLicense,
    };
    return data;
  }

  function validateParticipantData(item, vehicle) {
    if (!item.clientId || item.clientId === '__new__') {
      return 'Выберите водителя из списка или создайте нового.';
    }
    const data = item.roleData;
    if (!data?.license_number) {
      return 'У водителя ' + clientName(item.client) + ' заполните номер ВУ.';
    }
    if (!data.category_experience_start_dates || !Object.keys(data.category_experience_start_dates).length) {
      return 'Для водителя ' + clientName(item.client) + ' укажите стаж хотя бы по одной категории.';
    }
    if (data.is_foreign) {
      if (!data.license_country) return 'Для иностранного ВУ водителя ' + clientName(item.client) + ' укажите страну выдачи.';
    } else {
      if (!/^\d{4}$/.test(data.license_series || '')) return 'Для российского ВУ водителя ' + clientName(item.client) + ' укажите серию из 4 цифр.';
      if (!/^\d{6}$/.test(data.license_number || '')) return 'Для российского ВУ водителя ' + clientName(item.client) + ' укажите номер из 6 цифр.';
    }
    if (data.category_experience_start_dates[vehicle.vehicle_category] === undefined) {
      return 'Для водителя ' + clientName(item.client) + ' не указан стаж по категории ' + vehicle.vehicle_category + '.';
    }
    if (data.previous_license) {
      const previous = data.previous_license;
      if (previous.is_foreign) {
        if (!previous.country || !previous.number) return 'Для иностранного предыдущего ВУ укажите страну и номер.';
      } else if (!/^\d{4}$/.test(previous.series || '') || !/^\d{6}$/.test(previous.number || '')) {
        return 'Для российского предыдущего ВУ укажите серию 4 цифры и номер 6 цифр.';
      }
      if (!previous.previous_name_unchanged &&
          !previous.previous_last_name && !previous.previous_first_name && !previous.previous_middle_name) {
        return 'Для предыдущего ВУ укажите прежнее ФИО или отметьте «ФИО не менял».';
      }
    }
    return '';
  }

  function syncPreviousLicenseFields(row) {
    const enabled = row.querySelector('.previous-license-enabled')?.checked;
    const fields = row.querySelector('.previous-license-fields');
    if (!fields) return;
    fields.hidden = !enabled;
    if (!enabled) return;
    const foreign = row.querySelector('.previous-license-foreign')?.checked;
    const countryLabel = row.querySelector('.previous-license-country-label');
    if (countryLabel) countryLabel.hidden = !foreign;
    const series = row.querySelector('.previous-license-series');
    const number = row.querySelector('.previous-license-number');
    if (series) series.placeholder = foreign ? 'до 4 символов' : '0000';
    if (number) number.placeholder = foreign ? 'до 10 символов' : '000000';
    if (series) series.maxLength = 4;
    if (number) number.maxLength = 10;
  }

  function syncDriverFields(row) {
    const foreign = row.querySelector('.driver-license-foreign')?.checked;
    const countryLabel = row.querySelector('.driver-license-country-label');
    if (countryLabel) countryLabel.hidden = !foreign;
    const series = row.querySelector('.driver-license-series');
    const number = row.querySelector('.driver-license-number');
    if (series) series.placeholder = foreign ? 'до 4 символов' : '0000';
    if (number) number.placeholder = foreign ? 'до 10 символов' : '000000';
    if (series) series.maxLength = 4;
    if (number) number.maxLength = 10;
    const unchanged = row.querySelector('.previous-name-unchanged')?.checked;
    const nameInputs = row.querySelectorAll('.previous-name-last,.previous-name-first,.previous-name-middle');
    nameInputs.forEach(input => input.readOnly = Boolean(unchanged));
    if (unchanged) {
      const client = (allClients || []).find(item => item.id === row.querySelector('.request-client-select')?.value) || {};
      row.querySelector('.previous-name-last').value = client.last_name || '';
      row.querySelector('.previous-name-first').value = client.first_name || '';
      row.querySelector('.previous-name-middle').value = client.middle_name || '';
    }
    syncPreviousLicenseFields(row);
  }

  function addDriverRow(data = {}) {
    const row = document.createElement('div');
    row.className = 'request-participant-row driver-row';
    row.innerHTML =
      '<select class="request-client-select" aria-label="Водитель">' + driverClientOptions(data.client_id || currentClientId || '') + '</select>' +
      '<select class="request-role-select" aria-label="Роль"><option value="driver" selected>Водитель</option></select>' +
      '<button class="icon-button remove-request-participant" type="button" title="Удалить водителя">×</button>' +
      '<div class="request-participant-data"></div>';
    participants.appendChild(row);
    renderDriverData(row, data.role_data_json || data);
  }

  async function createDriverClient(row) {
    const host = row.querySelector('.request-participant-data');
    if (!host) return;
    const errorBox = host.querySelector('[data-new-driver-error]');
    const last = host.querySelector('.driver-new-last')?.value.trim() || '';
    const first = host.querySelector('.driver-new-first')?.value.trim() || '';
    const middle = host.querySelector('.driver-new-middle')?.value.trim() || '';
    const phone = host.querySelector('.driver-new-phone')?.value.trim() || '';
    const button = host.querySelector('[data-create-driver-client]');
    const fail = message => {
      if (errorBox) { errorBox.textContent = message; errorBox.hidden = false; }
    };
    if (!last || !first) return fail('Укажите фамилию и имя водителя.');
    const contacts = phone
      ? [{contact_type: 'phone', value: phone, purpose: 'insurance', is_primary: true}]
      : [];
    if (button) button.disabled = true;
    try {
      const response = await fetch('/api/clients', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          client_type: 'person', last_name: last, first_name: first,
          middle_name: middle || null, contacts,
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        const message = Array.isArray(result.detail)
          ? result.detail.map(item => item.msg).join('; ')
          : (result.detail || 'Не удалось создать водителя.');
        return fail(message);
      }
      allClients = allClients || [];
      allClients.push(result);
      const data = collectParticipantData(row) || {};
      const select = row.querySelector('.request-client-select');
      select.innerHTML = driverClientOptions(result.id);
      const policyholder = policyholderSelect.value;
      const owner = ownerSelect.value;
      fillClientSelectors(policyholder, owner);
      participants.querySelectorAll('.request-participant-row').forEach(other => {
        if (other === row) return;
        const otherSelect = other.querySelector('.request-client-select');
        if (!otherSelect) return;
        const selected = otherSelect.value;
        otherSelect.innerHTML = driverClientOptions(selected);
      });
      delete row.dataset.licenseAutoFilled;
      renderDriverData(row, data);
      renderRequestDocuments();
    } catch (_) {
      fail('Нет связи с локальным сервером CRM.');
    } finally {
      if (button) button.disabled = false;
    }
  }

  function syncParticipantsVisibility() {
    const type = insuranceTypeSelect.value;
    const limited = (type === 'osago' || type === 'kasko') && driverAdmission.value === 'limited';
    const driversBlock = document.getElementById('request-drivers-block');
    if (driversBlock) driversBlock.hidden = !limited;
    participants.hidden = !limited;
    participants.querySelectorAll('.request-participant-row').forEach(row => { row.hidden = !limited; });
  }

  async function prepareNewRequestForClient(clientId) {
    currentClientId = clientId || null;
    if (!currentClientId) {
      vehicleList.innerHTML = '<div class="request-empty">Выберите клиента, чтобы подобрать автомобиль.</div>';
      participants.innerHTML = '';
      policyholderSelect.value = '';
      ownerSelect.value = '';
      submitButton.disabled = true;
      return;
    }
    submitButton.disabled = false;
    policyholderSelect.value = currentClientId;
    ownerSelect.value = currentClientId;
    await loadVehicles(currentClientId);
    participants.innerHTML = '';
    const client = (allClients || []).find(item => item.id === currentClientId);
    const isOrganization = client && ['organization', 'company'].includes(client.client_type);
    if (isOrganization) {
      // A legal entity is not its own driver: add the linked people of type «Водитель».
      try {
        const response = await fetch(`/api/clients/${currentClientId}/relationships`);
        const links = response.ok ? await response.json() : [];
        const drivers = links.filter(item => item.relationship_type === 'driver');
        drivers.forEach(driver => addDriverRow({ client_id: driver.related_client_id }));
        if (!drivers.length) driverAdmission.value = 'unlimited';
      } catch (_) {
        driverAdmission.value = 'unlimited';
      }
    } else {
      addDriverRow({client_id: currentClientId, role: 'driver'});
    }
    syncInsuranceContactsFromPolicyholder(true);
    syncVehicleDependentFields();
    syncParticipantsVisibility();
    await renderRequestDocuments([]);
  }

  function fillClientSelectors(policyholderId = '', ownerId = '') {
    policyholderSelect.innerHTML = clientOptions(policyholderId);
    ownerSelect.innerHTML = clientOptions(ownerId || policyholderId);
  }

  function resetForm() {
    form.reset();
    requestDocumentsLoadFailed = false;
    requestDocumentsLoading = false;
    currentRequest = null;
    requestContextClientId = null;
    lastAutoEndDate = null;
    error.hidden = true;
    submitButton.disabled = false;
    deleteRequestButton.hidden = true;
    participants.innerHTML = '';
    requestClientPicker.hidden = true;
    currentClientId = null;
    requestContextClientId = null;
    currentVehicles = [];
    selectedRequestDocumentIds = new Set();
    document.getElementById('request-documents-list').innerHTML = '<div class="request-empty">Выберите участников задачи.</div>';
    form.elements.insurance_type.value = 'osago';
    form.elements.source.value = 'manual';
    form.elements.start_date.value = todayIso();
    form.elements.end_date.value = autoEndDate(form.elements.start_date.value);
    lastAutoEndDate = form.elements.end_date.value;
    form.elements.title.value = '';
    form.elements.comment.value = '';
    policyholderSelect.innerHTML = '<option value="">Выберите клиента</option>';
    ownerSelect.innerHTML = '<option value="">Выберите клиента</option>';
    renderPurposeOptions('personal');
    registrationCountry.value = 'russia';
    registrationCountry.disabled = false;
    registrationOrInspection.checked = false;
    registrationOrInspection.disabled = false;
    setUsagePeriodOptions('10_plus');
    driverAdmission.value = 'limited';
    trailerInput.checked = false;
    syncVehicleDependentFields();
    syncParticipantsVisibility();
  }

  async function openNewRequest(clientId = null) {
    document.getElementById('request-tasks-section')?.remove();
    document.getElementById('request-policies-section')?.remove();
    document.getElementById('request-status-history')?.remove();
    document.getElementById('request-refusal-section')?.remove();
    document.getElementById('request-calculations-section').hidden = true;
    resetForm();
    await loadClients();
    requestContextClientId = clientId || null;
    const globalMode = !clientId;
    requestClientPicker.hidden = !globalMode;
    if (globalMode) {
      requestClientSelect.value = '';
      requestClientSelect.innerHTML = clientOptions('');
      submitButton.disabled = true;
      vehicleList.innerHTML = '<div class="request-empty">Выберите страхователя, чтобы подобрать автомобиль.</div>';
    } else {
      currentClientId = clientId;
      fillClientSelectors(clientId, clientId);
      await prepareNewRequestForClient(clientId);
      await renderRequestDocuments([]);
    }
    document.getElementById('request-modal-title').textContent = 'Новая задача на оформление';
    submitButton.textContent = 'Создать задачу';
    quickSaveButton.hidden = false;
    syncInsuranceType();    modal.hidden = false;
  }

  async function openRequestEditor(requestId) {
    try {
      error.hidden = true;
      const response = await fetch('/api/requests/' + requestId);
      const request = await response.json().catch(() => null);
      if (!response.ok || !request) throw new Error(apiErrorMessage(request, 'Не удалось загрузить задачу.'));
      currentRequest = request;
      currentClientId = request.client_id;
      await loadClients();
      requestClientPicker.hidden = true;
      requestClientSelect.innerHTML = clientOptions(request.client_id);
      requestClientSelect.value = request.client_id;
      const policyholderId = request.participants.find(item => item.role === 'policyholder')?.client_id || request.client_id;
      const ownerId = request.participants.find(item => item.role === 'owner')?.client_id || request.client_id;
      fillClientSelectors(policyholderId, ownerId);
      await loadVehicles(ownerId);
      const documentsResponse = await fetch('/api/requests/' + request.id + '/documents');
      const documentOptions = await documentsResponse.json().catch(() => []);
      if (!documentsResponse.ok) throw new Error(apiErrorMessage(documentOptions, 'Не удалось загрузить выбранные документы.'));
      const selectedDocumentIds = documentOptions.filter(item => item.selected).map(item => item.id);
      selectedRequestDocumentIds = new Set(selectedDocumentIds);
      const requestType = request.insurance_type === 'ifl'
        ? 'property'
        : request.insurance_type === 'vzr' ? 'travel' : request.insurance_type;
      form.elements.insurance_type.value = requestType;
      syncInsuranceType();
      form.elements.source.value = request.source;
      form.elements.start_date.value = request.start_date || '';
      form.elements.end_date.value = request.end_date || '';
      lastAutoEndDate = request.start_date && request.end_date === autoEndDate(request.start_date) ? request.end_date : null;
      form.elements.title.value = request.title || '';
      form.elements.comment.value = request.comment || '';
      const product = request.product_data_json || {};
      renderPurposeOptions(product.usage_purpose || 'personal');
      registrationCountry.value = product.registration_country || 'russia';
      registrationOrInspection.checked = Boolean(product.registration_or_inspection);
      setUsagePeriodOptions(product.usage_period || (product.usage_period_months ? (product.usage_period_months === 12 ? '10_plus' : String(product.usage_period_months)) : '10_plus'));
      trailerInput.checked = Boolean(product.trailer);
      driverAdmission.value = product.driver_admission || 'limited';
      osagoPhone.value = product.insurance_phone || '';
      osagoEmail.value = product.insurance_email || '';
      const setValue = (id, value) => {
        const element = document.getElementById(id);
        if (element) element.value = value ?? '';
      };
      setValue('request-kasko-mileage', product.mileage);
      setValue('request-kasko-sum', product.insured_sum);
      setValue('request-kasko-bank', product.bank);
      document.getElementById('request-kasko-credit').checked = Boolean(product.credit);
      setValue('request-mortgage-type', product.object_type || 'apartment');
      setValue('request-mortgage-address', product.address);
      setValue('request-mortgage-area', product.area);
      setValue('request-mortgage-cadastral', product.cadastral_number);
      setValue('request-mortgage-value', product.market_value);
      setValue('request-mortgage-rate', product.loan_rate);
      setValue('request-mortgage-rate-no', product.rate_without_insurance);
      setValue('request-mortgage-bank', product.bank);
      setValue('request-mortgage-end', product.loan_end_date);
      setValue('request-mortgage-days', product.loan_term_days);
      document.getElementById('request-mortgage-construct').checked = Boolean(product.construct);
      document.getElementById('request-mortgage-life').checked = Boolean(product.life);
      document.getElementById('request-mortgage-title').checked = Boolean(product.title);
      setValue('request-vzr-last', product.last_name_latin);
      setValue('request-vzr-first', product.first_name_latin);
      setValue('request-ns-sum', product.insured_sum);
      setValue('request-property-type', product.object_type || 'apartment');
      setValue('request-property-area', product.area);
      setValue('request-property-cadastral', product.cadastral_number);
      setValue('request-property-address', product.address);
      syncInsuranceType();
      participants.innerHTML = '';
      const drivers = request.participants.filter(item => item.role === 'driver');
      drivers.forEach(item => addDriverRow(item));
      renderVehicleChoices(request.objects?.[0]?.vehicle_id || '');
      syncRegistrationMode();
      syncParticipantsVisibility();
      syncVehicleDependentFields();
      await renderRequestDocuments(selectedDocumentIds);
      document.getElementById('request-modal-title').textContent = 'Задача на оформление';
      document.getElementById('request-modal-subtitle').textContent =
        (request.insurance_type === 'osago' ? 'ОСАГО' : request.insurance_type) +
        ' · ' + (statusLabels[request.status] || request.status);
      submitButton.textContent = 'Сохранить изменения';
      quickSaveButton.hidden = true;
      submitButton.disabled = false;
      ensureRequestTasksSection();
      loadRequestTasks(request.id);
      loadRequestCalculations(request.id);
      ensureRequestPoliciesSection();
      loadRequestPolicies(request.id);
      loadRequestStatusHistory(request.id);
      renderRefusalSection(request);
      deleteRequestButton.hidden = false;
      modal.hidden = false;
    } catch (err) {
      window.alert(err.message || 'Не удалось открыть задачу.');
    }
  }

  function closeRequest() {
    modal.hidden = true;
    resetForm();
    document.getElementById('request-tasks-section')?.remove();
    document.getElementById('request-policies-section')?.remove();
    document.getElementById('request-status-history')?.remove();
    document.getElementById('request-refusal-section')?.remove();
    if (document.body.dataset.requestPage === '1') {
      // Standalone request page: closing the card returns to the page the agent came from.
      let sameOrigin = false;
      try {
        sameOrigin = Boolean(document.referrer) && new URL(document.referrer).origin === location.origin;
      } catch (_) {
        sameOrigin = false;
      }
      if (sameOrigin) history.back();
      else window.location.href = '/clients';
    }
  }

  async function deleteRequest(requestId = currentRequest?.id) {
    if (!requestId || !window.confirm('Удалить задачу? Участники и привязки задачи будут удалены.')) return;
    try {
      const response = await fetch('/api/requests/' + requestId, {method:'DELETE'});
      const payload = await response.json().catch(() => null);
      if (!response.ok) throw new Error(apiErrorMessage(payload, 'Не удалось удалить задачу.'));
      const clientId = requestContextClientId || currentRequest?.client_id || currentClientId;
      closeRequest();
      if (clientId) await loadRequests(clientId);
      else window.location.reload();
    } catch (err) {
      error.textContent = err.message || 'Не удалось удалить задачу.';
      error.hidden = false;
    }
  }

  async function quickSaveRequest() {
    error.hidden = true;
    const clientId = requestClientPicker.hidden
      ? (policyholderSelect.value || requestContextClientId || currentClientId)
      : requestClientSelect.value;
    if (!clientId) return showRequestError('Выберите клиента — остальное можно заполнить позже.');
    quickSaveButton.disabled = true;
    try {
      const response = await fetch('/api/clients/' + clientId + '/requests', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({
          insurance_type: insuranceTypeSelect.value,
          source: form.elements.source.value,
          title: form.elements.title.value.trim() || null,
          comment: form.elements.comment.value.trim() || null,
          status: 'draft',
        }),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) throw new Error(apiErrorMessage(result, 'Не удалось создать быструю задачу.'));
      window.location.href = '/requests/' + result.id;
    } catch (err) {
      showRequestError(err.message || 'Не удалось создать быструю задачу.');
      quickSaveButton.disabled = false;
    }
  }

  quickSaveButton?.addEventListener('click', quickSaveRequest);

  async function saveRequest(event) {
    event.preventDefault();
    error.hidden = true;
    if (requestDocumentsLoading || requestDocumentsLoadFailed) {
      return showRequestError('Дождитесь успешной загрузки документов или повторите загрузку перед сохранением задачи, чтобы случайно не потерять сохранённый выбор.');
    }

    const insuranceType = insuranceTypeSelect.value;
    const osago = insuranceType === 'osago';
    const kasko = insuranceType === 'kasko';
    const vehicleTypes = osago || kasko;
    const policyholderId = policyholderSelect.value;
    let ownerId = ownerSelect.value;
    const vehicle = vehicleTypes ? getSelectedVehicle() : null;
    if (!policyholderId) return showRequestError('Выберите страхователя.');
    if (vehicleTypes && !ownerId) return showRequestError('Выберите собственника.');
    if (vehicleTypes) {
      if (!vehicle) return showRequestError('Выберите транспортное средство.');
      if (!vehicle.vehicle_category) return showRequestError('У выбранного транспорта не указана категория A, B, C или D.');
      if (trailerInput.checked && vehicle.vehicle_category !== 'C') return showRequestError('Прицеп можно указать только для транспортного средства категории C.');
    } else {
      ownerId = policyholderId;
    }

    const startDate = form.elements.start_date.value || null;
    const endDate = form.elements.end_date.value || null;
    if (!startDate || !endDate) return showRequestError('Укажите даты начала и окончания страхования.');
    if (endDate < startDate) return showRequestError('Дата окончания не может быть раньше даты начала.');
    if (osago && registrationOrInspection.checked && registrationCountry.value !== 'russia') {
      return showRequestError('Режим «Для регистрации / прохождения ТО» доступен только для транспорта с регистрацией в России.');
    }

    const limited = vehicleTypes && driverAdmission.value === 'limited';
    const desiredParticipants = limited
      ? [...participants.querySelectorAll('.request-participant-row')].map(row => ({
          clientId: row.querySelector('.request-client-select').value,
          role: 'driver',
          roleData: collectParticipantData(row),
          client: (allClients || []).find(item => item.id === row.querySelector('.request-client-select').value),
        })).filter(item => item.clientId)
      : [];

    if (limited && !desiredParticipants.length) return showRequestError('Добавьте хотя бы одного водителя.');
    for (const item of desiredParticipants) {
      const validation = validateParticipantData(item, vehicle);
      if (validation) return showRequestError(validation);
    }

    const requestClientId = currentRequest
      ? currentRequest.client_id
      : (requestContextClientId || policyholderId);
    if (!requestClientId) return showRequestError('Не удалось определить клиента задачи.');

    const osagoData = {
      driver_admission: driverAdmission.value,
      usage_purpose: purposeSelect.value,
      registration_country: vehicle?.is_foreign_registered ? 'other' : 'russia',
      trailer: Boolean(trailerInput.checked),
      registration_or_inspection: Boolean(registrationOrInspection.checked),
      usage_period: usagePeriodSelect.value,
      insurance_phone: osagoPhone.value.trim() || null,
      insurance_email: osagoEmail.value.trim() || null,
    };
    let productData = null;
    if (osago) {
      productData = osagoData;
    } else if (kasko) {
      productData = {
        ...osagoData,
        mileage: numberOrNull('request-kasko-mileage'),
        credit: kaskoCredit.checked,
        bank: kaskoCredit.checked ? textOrNull('request-kasko-bank') : null,
        insured_sum: numberOrNull('request-kasko-sum'),
      };
    } else if (insuranceType === 'mortgage') {
      productData = {
        object_type: document.getElementById('request-mortgage-type').value,
        construct: document.getElementById('request-mortgage-construct').checked,
        life: document.getElementById('request-mortgage-life').checked,
        title: document.getElementById('request-mortgage-title').checked,
        address: textOrNull('request-mortgage-address'),
        area: numberOrNull('request-mortgage-area'),
        cadastral_number: textOrNull('request-mortgage-cadastral'),
        market_value: numberOrNull('request-mortgage-value'),
        loan_rate: numberOrNull('request-mortgage-rate'),
        rate_without_insurance: numberOrNull('request-mortgage-rate-no'),
        bank: textOrNull('request-mortgage-bank'),
        loan_end_date: document.getElementById('request-mortgage-end').value || null,
        loan_term_days: numberOrNull('request-mortgage-days'),
      };
    } else if (insuranceType === 'travel' || insuranceType === 'vzr') {
      productData = {
        last_name_latin: textOrNull('request-vzr-last'),
        first_name_latin: textOrNull('request-vzr-first'),
      };
    } else if (insuranceType === 'accident') {
      productData = { insured_sum: numberOrNull('request-ns-sum') };
    } else if (insuranceType === 'property') {
      productData = {
        object_type: document.getElementById('request-property-type').value,
        area: numberOrNull('request-property-area'),
        cadastral_number: textOrNull('request-property-cadastral'),
        address: textOrNull('request-property-address'),
      };
    }

    const payload = {
      insurance_type: insuranceType,
      source: form.elements.source.value,
      title: form.elements.title.value.trim() || null,
      start_date: startDate,
      end_date: endDate,
      comment: form.elements.comment.value.trim() || null,
      product_data_json: productData,
      status: currentRequest?.status || 'draft',
    };

    try {
      const participantsToSave = vehicleTypes
        ? [
            {client_id: policyholderId, role: 'policyholder', role_data_json: null, is_primary: true},
            {client_id: ownerId, role: 'owner', role_data_json: null, is_primary: true},
            ...desiredParticipants.map((item, index) => ({
              client_id: item.clientId,
              role: 'driver',
              role_data_json: item.roleData,
              is_primary: index === 0,
            })),
          ]
        : [{client_id: policyholderId, role: 'policyholder', role_data_json: null, is_primary: true}];
      const fullPayload = {
        ...payload,
        participants: participantsToSave,
        objects: vehicleTypes && vehicle ? [{vehicle_id: vehicle.id, role: 'main'}] : [],
        selected_document_ids: [...selectedDocumentIdsFromUi()],
        take_snapshot: true,
      };
      const url = currentRequest
        ? '/api/requests/' + currentRequest.id + '/full'
        : '/api/clients/' + requestClientId + '/requests/full';
      const method = currentRequest ? 'PUT' : 'POST';
      const response = await fetch(url, {
        method,
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(fullPayload),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) throw new Error(apiErrorMessage(result, 'Не удалось сохранить задачу.'));

      modal.hidden = true;
      if (typeof window.openClient === 'function') {
        await window.openClient(requestClientId);
      } else {
        window.location.reload();
      }
    } catch (err) {
      showRequestError(err.message || 'Не удалось сохранить задачу.');
    }
  }

  function showRequestError(message) {
    error.textContent = message;
    error.hidden = false;
  }


  const calculationStatusLabels = {
    pending: 'Ожидает выполнения',
    completed: 'Завершён',
    failed: 'Ошибка',
  };

  const quoteStatusLabels = {
    offered: 'Предложение',
    selected: 'Выбрано',
    rejected: 'Отклонено',
    expired: 'Истекло',
  };

  async function loadRequestCalculations(requestId) {
    const section = document.getElementById('request-calculations-section');
    const list = document.getElementById('request-calculation-list');
    const quoteEntry = document.getElementById('request-quote-entry');
    if (!section || !list || !quoteEntry) return;
    section.hidden = false;
    list.innerHTML = '<div class="request-empty">Загружаю историю расчётов…</div>';
    quoteEntry.hidden = true;
    try {
      const [attemptResponse, quoteResponse] = await Promise.all([
        fetch('/api/requests/' + requestId + '/calculations'),
        fetch('/api/requests/' + requestId + '/quotes'),
      ]);
      const [attempts, quotes] = await Promise.all([
        attemptResponse.json().catch(() => null),
        quoteResponse.json().catch(() => null),
      ]);
      if (!attemptResponse.ok) throw new Error(apiErrorMessage(attempts, 'Не удалось загрузить расчёты.'));
      if (!quoteResponse.ok) throw new Error(apiErrorMessage(quotes, 'Не удалось загрузить предложения.'));
      const connectors = await fetch('/api/connectors')
        .then(r => (r.ok ? r.json() : []))
        .catch(() => []);
      const runnable = connectors.filter(item => item.available);
      const latestAttempt = attempts[0] || null;
      const staleWarning = currentRequest?.needs_fresh_calculation ? '<div class="form-error" role="status">\u0421\u0440\u043e\u043a \u043d\u0430\u0447\u0430\u043b\u0430 \u0441\u0442\u0440\u0430\u0445\u043e\u0432\u0430\u043d\u0438\u044f \u043f\u0440\u043e\u0448\u0451\u043b. \u0421\u043e\u0437\u0434\u0430\u0439\u0442\u0435 \u0441\u0432\u0435\u0436\u0438\u0439 \u0440\u0430\u0441\u0447\u0451\u0442.</div>' : '';
      quoteEntry.hidden = !latestAttempt;
      const attemptsHtml = attempts.length
        ? attempts.map(attempt =>
          '<div class="request-item"><div class="request-main">' +
          '<div class="request-title">Расчёт №' + attempt.sequence + '</div>' +
          '<div class="request-meta">Источник: ' + escapeHtml(attempt.provider_code) +
          ' · Статус: ' + escapeHtml(calculationStatusLabels[attempt.status] || attempt.status) +
          ' · ' + escapeHtml(formatDate((attempt.started_at || '').slice(0, 10))) +
          (attempt.status === 'failed' && attempt.error_message ? ' · ' + escapeHtml(attempt.error_message) : '') + '</div></div></div>'
        ).join('')
        : '<div class="request-empty">Расчётов пока нет. Создайте попытку, чтобы начать фиксировать предложения.</div>';
      const quotesHtml = attempts.map(attempt => {
        const attemptQuotes = quotes.filter(quote => quote.calculation_attempt_id === attempt.id);
        if (!attemptQuotes.length) return '';
        const activeQuotes = attemptQuotes.filter(quote => ['offered', 'selected'].includes(quote.status));
        const archivedQuotes = attemptQuotes.filter(quote => ['rejected', 'expired'].includes(quote.status));
        const renderQuote = quote =>
          '<div class="request-item"><div class="request-main">' +
          '<div class="request-title">' + escapeHtml(quote.insurer_name) +
          '<span class="request-status">' + escapeHtml(quoteStatusLabels[quote.status] || quote.status) + '</span></div>' +
          '<div class="request-meta">' + escapeHtml(quote.product_name || '\u0421\u0442\u0440\u0430\u0445\u043e\u0432\u043e\u0439 \u043f\u0440\u043e\u0434\u0443\u043a\u0442') +
          ' \u00b7 ' + escapeHtml(Number(quote.premium_amount).toLocaleString('ru-RU', {minimumFractionDigits:2, maximumFractionDigits:2})) + ' \u20bd' +
          (quote.valid_until ? ' \u00b7 \u0434\u043e ' + escapeHtml(new Date(quote.valid_until).toLocaleDateString('ru-RU')) : '') +
          (quote.sent_to_client_at ? ' \u00b7 \u041f\u0435\u0440\u0435\u0434\u0430\u043d\u043e \u043a\u043b\u0438\u0435\u043d\u0442\u0443: ' + escapeHtml(new Date(quote.sent_to_client_at).toLocaleDateString('ru-RU')) : '') +
          (quote.refusal_reason ? ' \u00b7 \u041f\u0440\u0438\u0447\u0438\u043d\u0430: ' + escapeHtml(quote.refusal_reason) : '') + '</div></div>' +
          '<div class="request-actions">' +
          (quote.status === 'offered' ? '<button class="button button-secondary" type="button" data-quote-action="selected" data-quote-id="' + quote.id + '">\u0412\u044b\u0431\u0440\u0430\u0442\u044c</button>' +
            '<button class="button button-secondary" type="button" data-quote-action="rejected" data-quote-id="' + quote.id + '">\u041e\u0442\u043a\u0430\u0437\u0430\u0442\u044c</button>' +
            '<button class="button button-secondary" type="button" data-quote-action="expired" data-quote-id="' + quote.id + '">\u0418\u0441\u0442\u0435\u043a\u043b\u043e</button>' :
            '<button class="button button-secondary" type="button" data-quote-action="offered" data-quote-id="' + quote.id + '">' +
              (quote.status === 'selected' ? '\u0421\u043d\u044f\u0442\u044c \u0432\u044b\u0431\u043e\u0440' : '\u0412\u0435\u0440\u043d\u0443\u0442\u044c \u0432 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f') + '</button>') +
          (['offered', 'selected'].includes(quote.status) ?
            '<button class="button button-secondary" type="button" data-quote-sent="' + (quote.sent_to_client_at ? 'false' : 'true') + '" data-quote-id="' + quote.id + '">' +
              (quote.sent_to_client_at ? '\u041e\u0442\u043c\u0435\u043d\u0438\u0442\u044c \u043f\u0435\u0440\u0435\u0434\u0430\u0447\u0443' : '\u041f\u0435\u0440\u0435\u0434\u0430\u043d\u043e \u043a\u043b\u0438\u0435\u043d\u0442\u0443') + '</button>' : '') +
          '</div></div>';
        return '<div class="section-title" style="margin-top:12px">\u041f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f \u043a \u0440\u0430\u0441\u0447\u0451\u0442\u0443 \u2116' + attempt.sequence + '</div>' +
          (activeQuotes.length ? activeQuotes.map(renderQuote).join('') : '<div class="request-empty">\u041d\u0435\u0442 \u0430\u043a\u0442\u0438\u0432\u043d\u044b\u0445 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0439.</div>') +
          (archivedQuotes.length ? '<details class="request-history"><summary>\u0418\u0441\u0442\u043e\u0440\u0438\u044f: \u043e\u0442\u043a\u043b\u043e\u043d\u0451\u043d\u043d\u044b\u0435 \u0438 \u0438\u0441\u0442\u0435\u043a\u0448\u0438\u0435 (' + archivedQuotes.length + ')</summary>' + archivedQuotes.map(renderQuote).join('') + '</details>' : '');
      }).join('');
      list.innerHTML = staleWarning + '<div class="section-hint">' + (latestAttempt ? '\u0422\u0435\u043a\u0443\u0449\u0438\u0439 \u0440\u0430\u0441\u0447\u0451\u0442: \u2116' + latestAttempt.sequence + '. \u041d\u043e\u0432\u0430\u044f \u043f\u043e\u043f\u044b\u0442\u043a\u0430 \u0441\u043e\u0437\u0434\u0430\u0451\u0442\u0441\u044f \u0442\u043e\u043b\u044c\u043a\u043e \u043f\u043e \u043a\u043d\u043e\u043f\u043a\u0435 \u043d\u0438\u0436\u0435.' : '\u041f\u043e\u043a\u0430 \u043d\u0435\u0442 \u043f\u043e\u043f\u044b\u0442\u043e\u043a \u0440\u0430\u0441\u0447\u0451\u0442\u0430.') + '</div>' + attemptsHtml + quotesHtml +
        '<div class="request-actions" style="margin-top:10px"><button class="button button-secondary" type="button" data-create-calculation>+ Новая попытка расчёта</button>' +
        (Array.isArray(quotes) && quotes.some(q => q.status === 'offered' || q.status === 'selected') ? '<button class="button button-secondary" type="button" data-client-message style="margin-left:8px">Сообщение клиенту</button>' : '') +
        (Array.isArray(quotes) && quotes.length ? '<a class="button button-secondary" style="margin-left:8px" href="/api/requests/' + encodeURIComponent(requestId) + '/offers.csv" download>Скачать в Excel</a>' : '') +
        runnable.map(item => '<button class="button button-secondary" type="button" data-run-connector="' + escapeHtml(item.code) + '" style="margin-left:8px">Рассчитать: ' + escapeHtml(item.title) + '</button>').join('') + '</div><div class="client-message-box" data-client-message-box hidden></div>';
      const messageButton = list.querySelector('[data-client-message]');
      const messageBox = list.querySelector('[data-client-message-box]');
      if (messageButton && messageBox) {
        messageButton.addEventListener('click', async () => {
          messageButton.disabled = true;
          try {
            const response = await fetch('/api/requests/' + requestId + '/client-message');
            const result = await response.json().catch(() => null);
            if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось подготовить сообщение.'));
            messageBox.replaceChildren();
            const area = document.createElement('textarea');
            area.rows = 9; area.readOnly = true; area.value = result.text; area.style.width = '100%';
            const copy = document.createElement('button');
            copy.type = 'button'; copy.className = 'button button-secondary'; copy.textContent = 'Скопировать';
            copy.addEventListener('click', async () => {
              try { await navigator.clipboard.writeText(area.value); } catch (_) { area.select(); document.execCommand('copy'); }
              copy.textContent = 'Скопировано';
            });
            messageBox.append(area, copy);
            messageBox.hidden = false;
          } catch (err) {
            showRequestError(err.message || 'Не удалось подготовить сообщение.');
          } finally { messageButton.disabled = false; }
        });
      }
      list.querySelectorAll('[data-run-connector]').forEach(button => {
        button.addEventListener('click', async () => {
          const label = button.textContent;
          button.disabled = true;
          button.textContent = 'Считаю…';
          try {
            const response = await fetch('/api/requests/' + requestId + '/calculations/run', {
              method: 'POST',
              headers: {'Content-Type':'application/json'},
              body: JSON.stringify({provider_code: button.dataset.runConnector}),
            });
            const result = await response.json().catch(() => null);
            if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось выполнить расчёт.'));
            if (currentRequest) currentRequest.needs_fresh_calculation = false;
            await loadRequestCalculations(requestId);
            if (typeof loadRequests === 'function' && currentClientId) loadRequests(currentClientId);
            if (result.attempt.status === 'failed') {
              showRequestError((result.attempt.error_message || 'Расчёт не выполнен.') + ' Предложения можно внести вручную.');
            } else if (result.reused) {
              showRequestError('Для этих данных расчёт уже был выполнен недавно — показан он.');
            }
          } catch (err) {
            button.disabled = false;
            button.textContent = label;
            showRequestError(err.message || 'Не удалось выполнить расчёт.');
          }
        });
      });
      list.querySelector('[data-create-calculation]')?.addEventListener('click', async (event) => {
        const button = event.currentTarget;
        button.disabled = true;
        button.textContent = '\u0421\u043e\u0437\u0434\u0430\u044e \u0440\u0430\u0441\u0447\u0451\u0442\u2026';
        try {
          const response = await fetch('/api/requests/' + requestId + '/calculations', {
            method: 'POST',
            headers: {'Content-Type':'application/json'},
            body: JSON.stringify({provider_code:'manual', provider_type:'manual'}),
          });
          const result = await response.json().catch(() => null);
          if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось создать расчёт.'));
          if (currentRequest) currentRequest.needs_fresh_calculation = false;
          await loadRequestCalculations(requestId);
        } catch (err) {
          button.disabled = false;
          button.textContent = '+ Новая попытка расчёта';
          showRequestError(err.message || 'Не удалось создать расчёт.');
        }
      });
      list.querySelectorAll('[data-quote-sent]').forEach(button => {
        button.addEventListener('click', async () => {
          try {
            const response = await fetch('/api/requests/' + requestId + '/quotes/' + button.dataset.quoteId + '/sent', {
              method: 'POST',
              headers: {'Content-Type':'application/json'},
              body: JSON.stringify({sent: button.dataset.quoteSent === 'true'}),
            });
            const result = await response.json().catch(() => null);
            if (!response.ok) throw new Error(apiErrorMessage(result, '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043e\u0442\u043c\u0435\u0442\u0438\u0442\u044c \u043f\u0435\u0440\u0435\u0434\u0430\u0447\u0443 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f.'));
            // The request stage may have moved to "awaiting decision"; keep the open form in sync
            // so saving it does not write the old stage back.
            const fresh = await fetch('/api/requests/' + requestId).then(r => r.ok ? r.json() : null).catch(() => null);
            if (fresh && currentRequest && currentRequest.id === fresh.id) currentRequest.status = fresh.status;
            await loadRequestCalculations(requestId);
            if (typeof loadRequests === 'function' && currentClientId) loadRequests(currentClientId);
          } catch (err) {
            showRequestError(err.message || '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043e\u0442\u043c\u0435\u0442\u0438\u0442\u044c \u043f\u0435\u0440\u0435\u0434\u0430\u0447\u0443 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f.');
          }
        });
      });
      list.querySelectorAll('[data-quote-action]').forEach(button => {
        button.addEventListener('click', async () => {
          const status = button.dataset.quoteAction;
          const payload = {status};
          if (status === 'rejected') {
            const reason = window.prompt('Укажи причину отказа:');
            if (!reason || !reason.trim()) return;
            payload.refusal_reason = reason.trim();
          }
          try {
            const response = await fetch('/api/requests/' + requestId + '/quotes/' + button.dataset.quoteId, {
              method: 'PATCH',
              headers: {'Content-Type':'application/json'},
              body: JSON.stringify(payload),
            });
            const result = await response.json().catch(() => null);
            if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось обновить предложение.'));
            await loadRequestCalculations(requestId);
          } catch (err) {
            showRequestError(err.message || 'Не удалось обновить предложение.');
          }
        });
      });
      loadRequestStatusHistory(requestId);
    } catch (err) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(err.message || 'Не удалось загрузить расчёты.') + '</div>';
    }
  }

  document.getElementById('request-add-quote')?.addEventListener('click', async () => {
    if (!currentRequest?.id) return;
    const insurerField = document.getElementById('request-quote-insurer');
    const productField = document.getElementById('request-quote-product');
    const premiumField = document.getElementById('request-quote-premium');
    const validUntilField = document.getElementById('request-quote-valid-until');
    const insurerName = insurerField.value.trim();
    const premiumAmount = Number(premiumField.value);
    if (!insurerName || !Number.isFinite(premiumAmount) || premiumAmount <= 0) {
      showRequestError('Укажи страховую компанию и положительную стоимость предложения.');
      return;
    }
    try {
      const attemptsResponse = await fetch('/api/requests/' + currentRequest.id + '/calculations');
      const attempts = await attemptsResponse.json().catch(() => []);
      if (!attemptsResponse.ok || !attempts.length) {
        throw new Error('Сначала создай попытку расчёта.');
      }
      const payload = {
        insurer_name: insurerName,
        product_name: productField.value.trim() || null,
        premium_amount: premiumAmount,
        currency: 'RUB',
        valid_until: validUntilField.value ? new Date(validUntilField.value).toISOString() : null,
      };
      const response = await fetch('/api/requests/' + currentRequest.id + '/calculations/' + attempts[0].id + '/quotes', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось сохранить предложение.'));
      insurerField.value = '';
      productField.value = '';
      premiumField.value = '';
      validUntilField.value = '';
      error.hidden = true;
      await loadRequestCalculations(currentRequest.id);
    } catch (err) {
      showRequestError(err.message || 'Не удалось сохранить предложение.');
    }
  });

  async function loadRequests(clientId) {
    currentClientId = clientId;
    ensureStyles();
    ensureRequestSection();
    const list = document.getElementById('request-list');
    if (!list) return;
    list.innerHTML = '<div class="request-empty">\u0417\u0430\u0433\u0440\u0443\u0436\u0430\u044e \u0437\u0430\u0434\u0430\u0447\u0438\u2026</div>';
    try {
      const response = await fetch('/api/clients/' + clientId + '/requests');
      const result = await response.json().catch(() => []);
      if (!response.ok) throw new Error(apiErrorMessage(result, '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u0437\u0430\u0434\u0430\u0447\u0438.'));
      if (!result.length) {
        list.innerHTML = '<div class="request-empty">\u0417\u0430\u0434\u0430\u0447 \u043f\u043e\u043a\u0430 \u043d\u0435\u0442.</div>';
        return;
      }
      const summaries = await Promise.all(result.map(async request => {
        const [attemptsResponse, quotesResponse] = await Promise.all([
          fetch('/api/requests/' + request.id + '/calculations'),
          fetch('/api/requests/' + request.id + '/quotes'),
        ]);
        const attempts = attemptsResponse.ok ? await attemptsResponse.json().catch(() => []) : [];
        const quotes = quotesResponse.ok ? await quotesResponse.json().catch(() => []) : [];
        const latestAttempt = attempts[0] || null;
        const selected = quotes.find(quote => quote.status === 'selected');
        const activeQuotes = quotes.filter(quote => ['offered', 'selected'].includes(quote.status));
        const minPremium = activeQuotes.reduce((min, quote) => {
          const amount = Number(quote.premium_amount);
          return Number.isFinite(amount) ? Math.min(min, amount) : min;
        }, Number.POSITIVE_INFINITY);
        const calculationLabels = {pending: '\u0432\u044b\u043f\u043e\u043b\u043d\u044f\u0435\u0442\u0441\u044f', completed: '\u0437\u0430\u0432\u0435\u0440\u0448\u0451\u043d', failed: '\u043e\u0448\u0438\u0431\u043a\u0430'};
        const summary = [];
        if (latestAttempt) summary.push('\u0420\u0430\u0441\u0447\u0451\u0442: ' + (calculationLabels[latestAttempt.status] || latestAttempt.status));
        if (selected) {
          summary.push('\u0412\u044b\u0431\u0440\u0430\u043d\u043e \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0435: ' + (selected.insurer_name || '\u0441\u0442\u0440\u0430\u0445\u043e\u0432\u0430\u044f \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f') +
            (Number.isFinite(Number(selected.premium_amount)) ? ' \u2014 ' + Number(selected.premium_amount).toLocaleString('ru-RU') + ' \u20bd' : ''));
        } else if (activeQuotes.length) {
          summary.push('\u041f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0439: ' + activeQuotes.length +
            (Number.isFinite(minPremium) ? ' \u2014 \u043e\u0442 ' + minPremium.toLocaleString('ru-RU') + ' \u20bd' : ''));
        }
        if (latestAttempt?.status === 'failed') summary.push('\u0422\u0440\u0435\u0431\u0443\u0435\u0442 \u0432\u043d\u0438\u043c\u0430\u043d\u0438\u044f');
        return {request, summary};
      }));
      list.innerHTML = summaries.map(({request, summary}) =>
        '<div class="request-item">' +
        '<div class="request-main">' +
        '<div class="request-title">' + escapeHtml(request.title || '\u0417\u0430\u0434\u0430\u0447\u0430') +
        '<span class="request-status">' + escapeHtml(statusLabels[request.status] || request.status) + '</span></div>' +
        '<div class="request-meta">' + escapeHtml(request.insurance_type === 'osago' ? '\u041e\u0421\u0410\u0413\u041e' : request.insurance_type) +
        ' \u00b7 ' + formatDate(request.start_date) + ' \u2013 ' + formatDate(request.end_date) + '</div>' +
        (summary.length ? '<div class="request-summary">' + summary.map(item => '<span>' + escapeHtml(item) + '</span>').join('') + '</div>' :
          '<div class="request-meta">\u0420\u0430\u0441\u0447\u0451\u0442 \u0435\u0449\u0451 \u043d\u0435 \u0432\u044b\u043f\u043e\u043b\u043d\u044f\u043b\u0441\u044f \u0438\u043b\u0438 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f \u043d\u0435 \u0434\u043e\u0431\u0430\u0432\u043b\u0435\u043d\u044b.</div>') +
        '</div>' +
        '<div class="request-actions">' +
        '<button class="button button-secondary" type="button" data-open-request="' + request.id + '">\u041e\u0442\u043a\u0440\u044b\u0442\u044c</button>' +
        '<button class="button button-secondary" type="button" data-delete-request="' + request.id + '">\u0423\u0434\u0430\u043b\u0438\u0442\u044c</button>' +
        '</div>' +
        '</div>'
      ).join('');
    } catch (err) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(err.message || '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u0437\u0430\u0434\u0430\u0447\u0438.') + '</div>';
    }
  }

  function ensureRequestPoliciesSection() {
    if (document.getElementById('request-policies-section')) return;
    const calculations = document.getElementById('request-calculations-section');
    if (!calculations) return;
    const section = document.createElement('section');
    section.id = 'request-policies-section';
    section.className = 'form-section request-policies-section';
    section.hidden = true;
    section.innerHTML =
      '<div class="section-title-row"><div><div class="section-title">\u0412\u044b\u0434\u0430\u043d\u043d\u044b\u0435 \u043f\u043e\u043b\u0438\u0441\u044b</div>' +
      '<div class="section-hint">Выберите предложение — данные подставятся сами. Номер полиса можно добавить позже, после оплаты: нажмите «Изменить» у полиса.</div></div>' +
      '<button class="button button-secondary" type="button" data-new-policy>+ \u0417\u0430\u0444\u0438\u043a\u0441\u0438\u0440\u043e\u0432\u0430\u0442\u044c \u043f\u043e\u043b\u0438\u0441</button></div>' +
      '<div class="request-list" data-policy-list><div class="request-empty">\u0417\u0430\u0433\u0440\u0443\u0436\u0430\u044e \u043f\u043e\u043b\u0438\u0441\u044b\u2026</div></div>' +
      '<form class="request-policy-form" data-policy-form hidden>' +
      '<div class="form-grid two-columns">' +
      '<label>\u0421\u0442\u0440\u0430\u0445\u043e\u0432\u0430\u044f \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f<input name="insurer_name" maxlength="255" required></label>' +
      '<label>Номер полиса (если уже известен)<input name="policy_number" maxlength="100" placeholder="можно указать позже, после оплаты"></label>' +
      '<label>\u041f\u0440\u043e\u0434\u0443\u043a\u0442<input name="product_name" maxlength="255"></label>' +
      '<label>\u0421\u0443\u043c\u043c\u0430, \u20bd<input name="premium_amount" type="number" min="0.01" step="0.01" required></label>' +
      '<label>\u041a\u0412, \u20bd<input name="commission_amount" type="number" min="0" step="0.01" placeholder="\u041a\u043e\u043c\u0438\u0441\u0441\u0438\u044f \u0430\u0433\u0435\u043d\u0442\u0430"></label>' +
      '<label>\u0414\u0430\u0442\u0430 \u0432\u044b\u0434\u0430\u0447\u0438<input name="issued_at" type="date" required></label>' +
      '<label>\u041d\u0430\u0447\u0430\u043b\u043e \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u044f<input name="start_date" type="date" required></label>' +
      '<label>\u041e\u043a\u043e\u043d\u0447\u0430\u043d\u0438\u0435 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u044f<input name="end_date" type="date" required></label>' +
      '<label>\u041e\u043f\u043b\u0430\u0442\u0430<select name="payment_status"><option value="unpaid">\u041d\u0435 \u043e\u043f\u043b\u0430\u0447\u0435\u043d</option><option value="partial">\u0427\u0430\u0441\u0442\u0438\u0447\u043d\u043e</option><option value="paid">\u041e\u043f\u043b\u0430\u0447\u0435\u043d</option><option value="refunded">\u0412\u043e\u0437\u0432\u0440\u0430\u0442</option></select></label>' +
      '<label>\u041f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0435<select name="quote_id"><option value="">\u0411\u0435\u0437 \u0441\u0441\u044b\u043b\u043a\u0438</option></select></label>' +
      '<label>\u0421\u0442\u0430\u0442\u0443\u0441<select name="status"><option value="issued">\u0412\u044b\u0434\u0430\u043d</option><option value="active">\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442</option><option value="expired">\u0418\u0441\u0442\u0451\u043a</option><option value="cancelled">\u0410\u043d\u043d\u0443\u043b\u0438\u0440\u043e\u0432\u0430\u043d</option></select></label>' +
      '</div><label>\u0417\u0430\u043c\u0435\u0442\u043a\u0438<textarea name="notes" rows="2" maxlength="10000"></textarea></label>' +
      '<div class="form-error" data-policy-error hidden></div><div class="request-actions">' +
      '<button class="button button-secondary" type="button" data-cancel-policy>\u041e\u0442\u043c\u0435\u043d\u0430</button><button class="button button-primary" type="submit">\u0421\u043e\u0445\u0440\u0430\u043d\u0438\u0442\u044c \u043f\u043e\u043b\u0438\u0441</button></div></form>';
    calculations.insertAdjacentElement('afterend', section);
    const form = section.querySelector('[data-policy-form]');
    let policyQuotes = [];
    const lockedWhenEditing = ['insurer_name', 'product_name', 'premium_amount', 'issued_at', 'start_date', 'end_date', 'quote_id'];
    function setEditMode(policy) {
      form.dataset.editId = policy ? policy.id : '';
      lockedWhenEditing.forEach(name => { form.elements[name].disabled = Boolean(policy); });
      form.querySelector('[type="submit"]').textContent = policy ? 'Сохранить изменения' : 'Сохранить полис';
    }
    function fillFromQuote(quoteId) {
      const quote = policyQuotes.find(item => item.id === quoteId);
      if (!quote) return;
      form.elements.insurer_name.value = quote.insurer_name || '';
      form.elements.product_name.value = quote.product_name || '';
      form.elements.premium_amount.value = quote.premium_amount || '';
    }
    form.elements.quote_id.addEventListener('change', () => fillFromQuote(form.elements.quote_id.value));
    section.querySelector('[data-policy-list]').addEventListener('click', event => {
      const button = event.target.closest('[data-edit-policy]');
      if (!button) return;
      const policy = (window.__policiesById || {})[button.dataset.editPolicy];
      if (!policy) return;
      form.reset();
      setEditMode(policy);
      form.hidden = false;
      form.elements.insurer_name.value = policy.insurer_name || '';
      form.elements.product_name.value = policy.product_name || '';
      form.elements.premium_amount.value = policy.premium_amount || '';
      form.elements.issued_at.value = policy.issued_at || '';
      form.elements.start_date.value = policy.start_date || '';
      form.elements.end_date.value = policy.end_date || '';
      form.elements.policy_number.value = policy.policy_number || '';
      form.elements.payment_status.value = policy.payment_status;
      form.elements.status.value = policy.status;
      form.elements.notes.value = policy.notes || '';
      form.querySelector('[data-policy-error]').hidden = true;
      form.elements.policy_number.focus();
    });
    section.querySelector('[data-new-policy]').addEventListener('click', async () => {
      if (form.dataset.editId) {
        form.reset();
        setEditMode(null);
        form.hidden = true;
      }
      form.hidden = !form.hidden;
      if (form.hidden) return;
      setEditMode(null);
      const today = new Date();
      const iso = d => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
      form.elements.issued_at.value = iso(today);
      form.elements.start_date.value = currentRequest?.start_date || iso(today);
      form.elements.end_date.value = currentRequest?.end_date || '';
      const error = form.querySelector('[data-policy-error]'); error.hidden = true;
      const quoteSelect = form.elements.quote_id;
      quoteSelect.innerHTML = '<option value="">\u0411\u0435\u0437 \u0441\u0441\u044b\u043b\u043a\u0438</option>';
      try {
        const response = await fetch('/api/requests/' + currentRequest.id + '/quotes');
        if (response.ok) {
          const quotes = await response.json();
          policyQuotes = quotes.filter(q => q.status === 'offered' || q.status === 'selected');
          quoteSelect.innerHTML += policyQuotes.map(q => '<option value="' + q.id + '">' + escapeHtml(q.insurer_name + ' \u00b7 ' + q.premium_amount + ' \u20bd (' + (quoteStatusLabels[q.status] || q.status) + ')') + '</option>').join('');
          const chosen = policyQuotes.find(q => q.status === 'selected');
          if (chosen) { quoteSelect.value = chosen.id; fillFromQuote(chosen.id); }
        }
      } catch (_) {}
      form.elements.insurer_name.focus();
    });
    section.querySelector('[data-cancel-policy]').addEventListener('click', () => { form.hidden = true; setEditMode(null); });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const error = form.querySelector('[data-policy-error]'); error.hidden = true;
      const editId = form.dataset.editId;
      const submitData = new FormData(form);
      if (editId) {
        const update = {
          commission_amount: String(form.elements.commission_amount.value || '').trim() || null,
          policy_number: String(form.elements.policy_number.value || '').trim() || null,
          payment_status: form.elements.payment_status.value,
          status: form.elements.status.value,
          notes: String(form.elements.notes.value || '').trim() || null,
        };
        const saveButton = form.querySelector('[type="submit"]'); saveButton.disabled = true;
        try {
          const response = await fetch('/api/requests/' + currentRequest.id + '/policies/' + editId, {
            method: 'PUT', headers: {'Content-Type':'application/json'}, body: JSON.stringify(update),
          });
          const result = await response.json().catch(() => null);
          if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось сохранить изменения полиса.'));
          form.reset(); setEditMode(null); form.hidden = true;
          await loadRequestPolicies(currentRequest.id);
          document.dispatchEvent(new CustomEvent('request-policies-changed'));
        } catch (err) {
          error.textContent = err.message || 'Не удалось сохранить изменения полиса.'; error.hidden = false;
        } finally { saveButton.disabled = false; }
        return;
      }
      const data = submitData;
      const payload = {
        insurer_name: String(data.get('insurer_name') || '').trim(),
        policy_number: String(data.get('policy_number') || '').trim() || null,
        product_name: String(data.get('product_name') || '').trim() || null,
        premium_amount: data.get('premium_amount'),
        commission_amount: String(data.get('commission_amount') || '').trim() || null,
        issued_at: data.get('issued_at'), start_date: data.get('start_date'), end_date: data.get('end_date'),
        payment_status: data.get('payment_status'), status: data.get('status'),
        vehicle_id: currentRequest?.objects?.[0]?.vehicle_id || null,
        quote_id: data.get('quote_id') || null, notes: String(data.get('notes') || '').trim() || null,
      };
      const submit = form.querySelector('[type="submit"]'); submit.disabled = true;
      try {
        const response = await fetch('/api/requests/' + currentRequest.id + '/policies', {
          method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload),
        });
        const result = await response.json().catch(() => null);
        if (!response.ok) throw new Error(apiErrorMessage(result, '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0441\u043e\u0445\u0440\u0430\u043d\u0438\u0442\u044c \u043f\u043e\u043b\u0438\u0441.'));
        form.reset(); form.hidden = true;
        await loadRequestPolicies(currentRequest.id);
        await loadRequestCalculations(currentRequest.id);
        document.dispatchEvent(new CustomEvent('request-policies-changed'));
      } catch (err) {
        error.textContent = err.message || '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0441\u043e\u0445\u0440\u0430\u043d\u0438\u0442\u044c \u043f\u043e\u043b\u0438\u0441.'; error.hidden = false;
      } finally { submit.disabled = false; }
    });
  }

  const statusSourceLabels = {
    manual: '\u0432\u0440\u0443\u0447\u043d\u0443\u044e',
    calculation: '\u0440\u0430\u0441\u0447\u0451\u0442',
    policy: '\u043e\u0444\u043e\u0440\u043c\u043b\u0435\u043d\u0438\u0435 \u043f\u043e\u043b\u0438\u0441\u0430',
    quote_sent: '\u043f\u0435\u0440\u0435\u0434\u0430\u043d\u043e \u043a\u043b\u0438\u0435\u043d\u0442\u0443',
  };

  function renderStatusHistory(rows) {
    if (!rows.length) return '<div class="request-empty">\u0421\u043c\u0435\u043d\u044b \u0441\u0442\u0430\u0442\u0443\u0441\u0430 \u043f\u043e\u043a\u0430 \u043d\u0435 \u0437\u0430\u0444\u0438\u043a\u0441\u0438\u0440\u043e\u0432\u0430\u043d\u044b.</div>';
    return rows.map(row => '<div class="request-item"><div class="request-main"><div class="request-meta">' +
      escapeHtml(new Date(row.changed_at).toLocaleString('ru-RU', {dateStyle: 'short', timeStyle: 'short'})) +
      ' \u00b7 ' + escapeHtml(row.from_status ? (statusLabels[row.from_status] || row.from_status) : '\u2014') +
      ' \u2192 <strong>' + escapeHtml(statusLabels[row.to_status] || row.to_status) + '</strong>' +
      ' \u00b7 ' + escapeHtml(statusSourceLabels[row.source] || row.source) + '</div></div></div>').join('');
  }

  async function loadRequestStatusHistory(requestId) {
    const anchor = document.getElementById('request-calculations-section');
    if (!anchor) return;
    let section = document.getElementById('request-status-history');
    if (!section) {
      section = document.createElement('details');
      section.id = 'request-status-history';
      section.className = 'request-history';
      section.innerHTML = '<summary>\u0418\u0441\u0442\u043e\u0440\u0438\u044f \u0441\u0442\u0430\u0442\u0443\u0441\u043e\u0432</summary><div data-status-history-list></div>';
      anchor.parentNode.insertBefore(section, anchor.nextSibling);
    }
    const list = section.querySelector('[data-status-history-list]');
    try {
      const response = await fetch('/api/requests/' + requestId + '/status-history');
      const rows = await response.json().catch(() => null);
      if (!response.ok || !Array.isArray(rows)) throw new Error('\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u0438\u0441\u0442\u043e\u0440\u0438\u044e \u0441\u0442\u0430\u0442\u0443\u0441\u043e\u0432.');
      section.querySelector('summary').textContent = '\u0418\u0441\u0442\u043e\u0440\u0438\u044f \u0441\u0442\u0430\u0442\u0443\u0441\u043e\u0432 (' + rows.length + ')';
      list.innerHTML = renderStatusHistory(rows);
    } catch (err) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(err.message || '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u0438\u0441\u0442\u043e\u0440\u0438\u044e \u0441\u0442\u0430\u0442\u0443\u0441\u043e\u0432.') + '</div>';
    }
  }

  async function loadRequestPolicies(requestId) {
    ensureRequestPoliciesSection();
    const section = document.getElementById('request-policies-section');
    if (!section) return;
    section.hidden = false;
    const list = section.querySelector('[data-policy-list]');
    list.innerHTML = '<div class="request-empty">\u0417\u0430\u0433\u0440\u0443\u0436\u0430\u044e\u2026</div>';
    try {
      const response = await fetch('/api/requests/' + requestId + '/policies');
      const result = await response.json().catch(() => []);
      if (!response.ok) throw new Error(apiErrorMessage(result, '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u043f\u043e\u043b\u0438\u0441\u044b.'));
      const statusLabels = {issued:'\u0412\u044b\u0434\u0430\u043d',active:'\u0414\u0435\u0439\u0441\u0442\u0432\u0443\u0435\u0442',expired:'\u0418\u0441\u0442\u0451\u043a',cancelled:'\u0410\u043d\u043d\u0443\u043b\u0438\u0440\u043e\u0432\u0430\u043d'};
      const paymentLabels = {unpaid:'\u043d\u0435 \u043e\u043f\u043b\u0430\u0447\u0435\u043d',partial:'\u0447\u0430\u0441\u0442\u0438\u0447\u043d\u043e \u043e\u043f\u043b\u0430\u0447\u0435\u043d',paid:'\u043e\u043f\u043b\u0430\u0447\u0435\u043d',refunded:'\u0432\u043e\u0437\u0432\u0440\u0430\u0442'};
      window.__policiesById = Object.fromEntries(result.map(item => [item.id, item]));
      if (!result.length) { list.innerHTML = '<div class="request-empty">\u041f\u043e\u043b\u0438\u0441\u044b \u043f\u043e\u043a\u0430 \u043d\u0435 \u0437\u0430\u0444\u0438\u043a\u0441\u0438\u0440\u043e\u0432\u0430\u043d\u044b.</div>'; return; }
      list.innerHTML = result.map(policy => '<div class="request-item"><div class="request-main">' +
        '<div class="request-title">' + escapeHtml(policy.insurer_name) + ' \u00b7 ' + escapeHtml(policy.policy_number || 'номер не указан') +
        '<span class="request-status">' + escapeHtml(statusLabels[policy.status] || policy.status) + '</span></div>' +
        '<div class="request-meta">' + escapeHtml(policy.product_name || '\u0421\u0442\u0440\u0430\u0445\u043e\u0432\u043e\u0439 \u043f\u0440\u043e\u0434\u0443\u043a\u0442') +
        ' \u00b7 ' + escapeHtml(Number(policy.premium_amount).toLocaleString('ru-RU', {minimumFractionDigits:2, maximumFractionDigits:2})) + ' \u20bd \u00b7 ' +
        escapeHtml(policy.start_date) + ' \u00b7 ' + escapeHtml(policy.end_date) + ' \u00b7 ' + escapeHtml(paymentLabels[policy.payment_status] || policy.payment_status) + '</div>' +
        (policy.commission_amount ? '<div class="request-meta">\u041a\u0412: ' + escapeHtml(Number(policy.commission_amount).toLocaleString('ru-RU', {minimumFractionDigits:2, maximumFractionDigits:2})) + ' \u20bd</div>' : '') + (policy.notes ? '<div class="request-meta">' + escapeHtml(policy.notes) + '</div>' : '') + '</div>' +
        '<div class="request-actions"><button class="button button-secondary" type="button" data-edit-policy="' + escapeHtml(policy.id) + '">Изменить</button></div></div>').join('');
    } catch (err) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(err.message || '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u0437\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c \u043f\u043e\u043b\u0438\u0441\u044b.') + '</div>';
    }
  }

  async function loadRequestTasks(requestId) {
    ensureRequestTasksSection();
    const section=document.getElementById('request-tasks-section');
    if(!section)return;
    const list=section.querySelector('.request-task-list');
    list.innerHTML='<div class="request-empty">Загружаю задачи…</div>';
    try{
      const response=await fetch('/api/tasks?request_id='+requestId+'&limit=100');
      const result=await response.json().catch(()=>[]);
      if(!response.ok)throw new Error(apiErrorMessage(result,'Не удалось загрузить задачи задачи.'));
      const active=result.filter(task=>['open','in_progress'].includes(task.status));
      let html='';
      if(active.length){
        html+='<div class="request-next-other">Дополнительные задачи</div>';
        html+=active.map(task =>
          '<div class="request-task-item" data-task-id="'+task.id+'">' +
          '<div><div class="request-task-title">'+escapeHtml(task.title)+'</div><div class="request-task-meta">'+formatDate(task.start_date)+' → '+formatDate(task.due_date)+'</div></div>' +
          '<button class="button button-secondary" type="button" data-open-linked-task="'+task.id+'">Открыть</button>' +
          '</div>'
        ).join('');
      } else {
        html+='<div class="request-next-empty">Дополнительных задач нет.</div>';
      }
      list.innerHTML=html;
      list.querySelectorAll('[data-open-linked-task]').forEach(button => {
        button.addEventListener('click', () => { if(typeof window.openTaskDetails === 'function') window.openTaskDetails(button.dataset.openLinkedTask); });
      });
    }catch(err){
      list.innerHTML='<div class="form-error">'+escapeHtml(err.message||'Не удалось загрузить задачи задачи.')+'</div>';
    }
  }

  let refusalReasonsCache = null;

  async function loadRefusalReasons() {
    if (refusalReasonsCache) return refusalReasonsCache;
    try {
      const response = await fetch('/api/refusal-reasons?active=true');
      refusalReasonsCache = response.ok ? await response.json() : [];
    } catch (_) {
      refusalReasonsCache = [];
    }
    return refusalReasonsCache;
  }

  async function renderRefusalSection(request) {
    document.getElementById('request-refusal-section')?.remove();
    if (!['refused', 'cancelled'].includes(request.status)) return;
    const host = document.getElementById('request-form');
    if (!host) return;
    const reasons = await loadRefusalReasons();
    const section = document.createElement('section');
    section.id = 'request-refusal-section';
    section.className = 'form-section';
    section.innerHTML =
      '<div class="section-title">Причина отказа/отмены</div>' +
      '<div class="section-hint">Помогает понять, почему теряем клиентов. Список настраивается в «Данных».</div>' +
      '<div class="form-grid two-columns">' +
      '<label>Причина<select data-refusal-reason><option value="">Не указана</option>' +
      reasons.map(reason => '<option value="' + escapeHtml(reason.id) + '"' +
        (reason.id === request.refusal_reason_id ? ' selected' : '') + '>' +
        escapeHtml(reason.label) + '</option>').join('') +
      '</select></label>' +
      '<label>Комментарий<input data-refusal-comment maxlength="1000" value="' +
        escapeHtml(request.refusal_comment || '') + '"></label>' +
      '</div>' +
      '<div class="request-actions"><button class="button button-secondary" type="button" data-save-refusal>Сохранить причину</button>' +
      '<span class="section-hint" data-refusal-status></span></div>';
    host.appendChild(section);
    section.querySelector('[data-save-refusal]').addEventListener('click', async event => {
      const button = event.currentTarget;
      const status = section.querySelector('[data-refusal-status]');
      button.disabled = true;
      status.textContent = 'Сохраняю…';
      try {
        const response = await fetch('/api/requests/' + request.id + '/refusal', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            refusal_reason_id: section.querySelector('[data-refusal-reason]').value || null,
            refusal_comment: section.querySelector('[data-refusal-comment]').value.trim() || null,
          }),
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось сохранить причину.'));
        currentRequest = result;
        status.textContent = 'Сохранено.';
      } catch (err) {
        status.textContent = err.message;
      } finally {
        button.disabled = false;
      }
    });
  }

  function ensureRequestTasksSection() {
    if(document.getElementById('request-tasks-section'))return;
    const host=document.getElementById('request-form');
    if(!host)return;
    const section=document.createElement('section');
    section.id='request-tasks-section';
    section.className='form-section request-tasks-section';
    section.innerHTML='<div class="section-title">Дополнительные задачи</div><div class="section-hint">Звонки, продления и другие напоминания по этому оформлению.</div><div class="request-task-list request-list"><div class="request-empty">Загружаю задачи…</div></div>';
    host.insertAdjacentElement('afterbegin', section);
  }

  function ensureRequestSection() {
    if (document.getElementById('request-section')) return;
    const host = document.getElementById('vehicle-section');
    if (!host) return;
    const section = document.createElement('section');
    section.id = 'request-section';
    section.className = 'form-section request-section';
    section.innerHTML =
      '<div class="section-title-row">' +
      '<div><div class="section-title">Задачи на оформление</div><div class="section-hint">Каждая задача хранит параметры конкретного оформления отдельно от клиента и транспорта.</div></div>' +
      '<button class="button button-secondary" type="button" data-new-request>+ Задача на оформление</button>' +
      '</div>' +
      '<div id="request-list" class="request-list"><div class="request-empty">Загрузите карточку клиента.</div></div>';
    host.insertAdjacentElement('beforebegin', section);
    section.querySelector('[data-new-request]').addEventListener('click', () => openNewRequest(currentClientId));
    section.addEventListener('click', event => {
      const deleteButton = event.target.closest('[data-delete-request]');
      if (deleteButton) {
        event.stopPropagation();
        deleteRequest(deleteButton.dataset.deleteRequest);
        return;
      }
      const button = event.target.closest('[data-open-request]');
      if (button) openRequestEditor(button.dataset.openRequest);
    });
  }

  document.querySelectorAll('.client-actions [data-action="request"]').forEach(button => {
    button.addEventListener('click', async event => {
      event.preventDefault();
      event.stopPropagation();
      try {
        await openNewRequest(button.dataset.clientId);
      } catch (err) {
        window.alert(err.message || 'Не удалось открыть создание задачи.');
      }
    });
  });

  document.querySelectorAll('[data-close-request]').forEach(button => button.addEventListener('click', closeRequest));
  modal.addEventListener('click', event => { if (event.target === modal) closeRequest(); });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !modal.hidden) closeRequest();
  });

  requestClientSelect.addEventListener('change', async () => {
    error.hidden = true;
    const clientId = requestClientSelect.value;
    if (!clientId) {
      currentClientId = null;
      submitButton.disabled = true;
      vehicleList.innerHTML = '<div class="request-empty">Выберите страхователя, чтобы подобрать автомобиль.</div>';
      participants.innerHTML = '';
      return;
    }
    try {
      await prepareNewRequestForClient(clientId);
      fillClientSelectors(clientId, clientId);
      syncInsuranceContactsFromPolicyholder(true);
      await renderRequestDocuments([]);
    } catch (err) {
      showRequestError(err.message || 'Не удалось подготовить задачу.');
    }
  });

  policyholderSelect.addEventListener('change', async () => {
    const clientId = policyholderSelect.value;
    if (clientId) {
      if (!requestContextClientId && !currentRequest) currentClientId = clientId;
      ownerSelect.value = ownerSelect.value || clientId;
      syncInsuranceContactsFromPolicyholder(true);
      if (ownerSelect.value === clientId && !currentRequest) {
        try {
          await loadVehicles(ownerSelect.value);
        } catch (err) {
          showRequestError(err.message);
        }
      }
      participants.querySelectorAll('.request-participant-row').forEach(row => {
        if (row.querySelector('.request-client-select')?.value === '') {
          row.querySelector('.request-client-select').value = clientId;
          renderDriverData(row, collectParticipantData(row) || {});
        }
      });
    }
  });

  ownerSelect.addEventListener('change', async () => {
    error.hidden = true;
    if (!ownerSelect.value) return;
    try {
      if (!currentRequest) currentClientId = currentClientId || ownerSelect.value;
      await loadVehicles(ownerSelect.value);
      await renderRequestDocuments();
      const currentVehicleId = getSelectedVehicle()?.id || '';
      renderVehicleChoices(currentVehicleId);
      syncVehicleDependentFields();
    } catch (err) {
      showRequestError(err.message || 'Не удалось загрузить автомобили собственника.');
    }
  });

  registrationCountry.addEventListener('change', syncRegistrationMode);
  registrationOrInspection.addEventListener('change', () => {
    setUsagePeriodOptions(registrationOrInspection.checked ? '20_days' : '');
    syncRegistrationMode();
  });
  form.elements.start_date.addEventListener('change', () => {
    if (registrationOrInspection.checked) {
      const nextEnd = addDays(form.elements.start_date.value, 19);
      form.elements.end_date.value = nextEnd;
      lastAutoEndDate = nextEnd;
      return;
    }
    const next = autoEndDate(form.elements.start_date.value);
    if (next && (!form.elements.end_date.value || form.elements.end_date.value === lastAutoEndDate)) {
      form.elements.end_date.value = next;
      lastAutoEndDate = next;
    }
  });
  form.elements.end_date.addEventListener('change', event => {
    if (!registrationOrInspection.checked && event.target.value !== lastAutoEndDate) lastAutoEndDate = null;
  });

  vehicleList.addEventListener('change', event => {
    if (event.target.name === 'vehicle_id') {
      syncVehicleDependentFields();
      syncRegistrationMode();
      participants.querySelectorAll('.request-participant-row').forEach(row => renderDriverData(row, collectParticipantData(row) || {}));
    }
  });

  driverAdmission.addEventListener('change', () => {
    syncParticipantsVisibility();
  });

  document.getElementById('add-request-participant').addEventListener('click', () => {
    addDriverRow({client_id: policyholderSelect.value || currentClientId, role:'driver'});
    syncParticipantsVisibility();
  });

  participants.addEventListener('change', event => {
    const row = event.target.closest('.request-participant-row');
    if (!row) return;
    if (event.target.classList.contains('driver-license-foreign') ||
        event.target.classList.contains('previous-license-enabled') ||
        event.target.classList.contains('previous-license-foreign') ||
        event.target.classList.contains('previous-name-unchanged')) {
      renderDriverData(row, collectParticipantData(row) || {});
      return;
    }
    if (event.target.classList.contains('request-client-select')) {
      delete row.dataset.licenseAutoFilled;
      renderDriverData(row, {});
    }
  });

  participants.addEventListener('input', event => {
    const row = event.target.closest('.request-participant-row');
    if (!row) return;
    if (event.target.classList.contains('driver-category-start')) {
      const vehicle = getSelectedVehicle();
      const field = row.querySelector('.driver-application-experience');
      if (field && vehicle?.vehicle_category === event.target.dataset.category) field.value = event.target.value || '';
    }
    if (event.target.classList.contains('previous-name-unchanged') === false &&
        event.target.classList.contains('previous-name-last')) return;
  });

  participants.addEventListener('click', event => {
    const remove = event.target.closest('.remove-request-participant');
    if (remove) {
      remove.closest('.request-participant-row')?.remove();
      return;
    }
    const create = event.target.closest('[data-create-driver-client]');
    if (create) {
      const row = create.closest('.request-participant-row');
      if (row) createDriverClient(row);
    }
  });

  document.getElementById('request-documents-list').addEventListener('change', event => {
    if (event.target.name === 'request_document_id') {
      selectedRequestDocumentIds = selectedDocumentIdsFromUi();
    }
  });
  policyholderSelect.addEventListener('change', () => renderRequestDocuments());
  ownerSelect.addEventListener('change', () => renderRequestDocuments());
  vehicleList.addEventListener('change', event => {
    if (event.target.name === 'vehicle_id') renderRequestDocuments();
  });
  participants.addEventListener('change', event => {
    if (event.target.classList.contains('request-client-select')) renderRequestDocuments();
  });

  document.getElementById('request-documents-list')?.addEventListener('click', event => {
    if (!event.target.closest('#request-documents-retry')) return;
    renderRequestDocuments([...selectedRequestDocumentIds]);
  });

  form.addEventListener('submit', saveRequest);

  deleteRequestButton.addEventListener('click', () => deleteRequest());

  window.openNewRequest = openNewRequest;

  window.openRequestEditor = openRequestEditor;
  const newRequestButton = document.getElementById('new-request-button');
  if (newRequestButton) newRequestButton.addEventListener('click', () => openNewRequest());

  document.addEventListener('DOMContentLoaded', () => {
    ensureStyles();
    ensureRequestSection();
    const baseOpenClient = window.openClient;
    if (typeof baseOpenClient === 'function') {
      window.openClient = async clientId => {
        await baseOpenClient(clientId);
        await loadRequests(clientId);
      };
    }
    const params = new URLSearchParams(location.search);
    if (params.get('newRequest') === '1') openNewRequest(params.get('clientId') || null);
    const requestToOpen = params.get('request');
    if (requestToOpen) {
      // Old request links: open only the request, never the client card behind it.
      const clean = new URL(location.href);
      clean.searchParams.delete('request');
      history.replaceState(null, '', clean.pathname + clean.search + clean.hash);
      (async () => {
        try {
          await openRequestEditor(requestToOpen);
        } catch (err) {
          showRequestError(err.message || '\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043e\u0442\u043a\u0440\u044b\u0442\u044c \u0437\u0430\u0434\u0430\u0447\u0443.');
        }
      })();
    }
  });
})();
