(() => {
  let currentClientId = null;
  let currentVehicles = [];
  let currentRequest = null;
  let allClients = null;
  let lastAutoEndDate = null;

  const roleLabels = {
    owner: 'Собственник',
    policyholder: 'Страхователь',
    driver: 'Водитель',
    insured: 'Застрахованный',
    beneficiary: 'Выгодоприобретатель',
    borrower: 'Заёмщик',
    co_borrower: 'Созаемщик',
    other: 'Другой участник',
  };
  const statusLabels = {
    new: 'Новая',
    data_collection: 'Сбор данных',
    calculation: 'Расчёт',
    offer_sent: 'Предложено',
    awaiting_decision: 'Ожидание решения',
    issuance: 'Оформление',
    issued: 'Выпущено',
    refused: 'Отказ',
    cancelled: 'Отменена',
  };

  const modal = document.getElementById('request-modal');
  const form = document.getElementById('request-form');
  const error = document.getElementById('request-form-error');
  const participants = document.getElementById('request-participants');
  const vehicleList = document.getElementById('request-vehicle-list');
  const requestClientPicker = document.getElementById('request-client-picker');
  const requestClientSelect = document.getElementById('request-client-select');
  const deleteRequestButton = document.getElementById('delete-request-button');

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const clientName = client => [client.last_name, client.first_name, client.middle_name]
    .filter(Boolean).join(' ').trim() || 'Без имени';

  const apiErrorMessage = (payload, fallback) => {
    if (Array.isArray(payload?.detail)) {
      const messages = payload.detail
        .map(item => typeof item === 'string' ? item : item?.msg)
        .filter(Boolean);
      if (messages.length) return messages.join('; ');
    }
    if (payload?.detail && typeof payload.detail === 'object') {
      return payload.detail.msg || fallback;
    }
    return payload?.detail || fallback;
  };

  const todayIso = () => {
    const date = new Date();
    return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
      .toISOString().slice(0, 10);
  };

  const typeLabel = value => value === 'osago' ? 'ОСАГО' : value;
  const formatDate = value => value
    ? new Date(value + 'T00:00:00').toLocaleDateString('ru-RU')
    : '—';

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
    style.textContent = '.request-section{margin-top:0}' +
      '.request-list{display:flex;flex-direction:column;gap:8px}' +
      '.request-item{display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px}' +
      '.request-main{flex:1;min-width:0}.request-title{font-weight:600}.request-meta{font-size:12px;color:#718096;margin-top:3px}' +
      '.request-actions{display:flex;gap:6px}.request-actions .button{padding:7px 10px}' +
      '.request-empty{color:#718096;padding:8px 0}' +
      '.request-status{display:inline-block;margin-left:7px;padding:3px 7px;border-radius:999px;background:#edf3f8;color:#48657b;font-size:11px;font-weight:600}' +
      '.request-modal .modal{max-width:820px}' +
      '.request-vehicle-list{display:grid;gap:7px;margin-top:12px}' +
      '.request-vehicle-option{display:grid;grid-template-columns:minmax(0,1fr) 20px;align-items:start;gap:10px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px;background:#fff}' +
      '.request-vehicle-option:hover{background:#f8fafc}' +
      '.request-vehicle-option > span{grid-column:1;grid-row:1;min-width:0;text-align:right}' +
      '.request-vehicle-option input{grid-column:2;grid-row:1;justify-self:end;margin-top:3px}' +
      '.request-vehicle-title{display:block;font-weight:600}.request-vehicle-meta{display:block;font-size:12px;color:#718096;margin-top:3px}' +
      '.request-participants{display:grid;gap:8px;margin-top:12px}' +
      '.request-participant-row{display:grid;grid-template-columns:minmax(0,1fr) 190px 34px;gap:8px;align-items:start}' +
      '.request-participant-row .remove-request-participant{font-size:20px}' +
      '.request-participant-data{grid-column:1 / -1;padding:10px 12px;border:1px solid #e5eaf0;border-radius:8px;background:#f8fafc}' +
      '.driver-license-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr)) minmax(170px,.72fr);gap:8px;align-items:start}' +
      '.driver-category-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;align-items:start;margin-top:8px}' +
      '.request-participant-data label{font-size:12px;color:#526171;min-width:0}' +
      '.request-participant-data input{width:100%;margin-top:4px;padding:9px 10px;border:1px solid #e3e8ef;border-radius:7px;background:#fff;box-sizing:border-box}' +
      '.request-participant-data input[readonly]{background:#eef3f7;color:#4b5b69}' +
      '.request-participant-data .field-hint{display:block;margin-top:7px}' +
      '.request-product-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}' +
      '.request-product-grid .full-width{grid-column:1 / -1}' +
      '.request-client-select,.request-role-select{width:100%;padding:10px 11px;border:1px solid #e3e8ef;border-radius:8px;background:#fff;color:#1d2733;outline:none}' +
      '@media(max-width:650px){.request-participant-row{grid-template-columns:1fr}.request-participant-row .remove-request-participant{justify-self:end}.driver-license-grid,.driver-category-grid{grid-template-columns:1fr}.request-product-grid{grid-template-columns:1fr}}';
    document.head.appendChild(style);
  }

  async function loadClients() {
    if (allClients) return allClients;
    const response = await fetch('/api/clients?limit=500');
    if (!response.ok) throw new Error('Не удалось загрузить список клиентов.');
    allClients = await response.json();
    return allClients;
  }

  async function loadVehicles(clientId) {
    const response = await fetch('/api/clients/' + clientId + '/vehicles');
    const result = await response.json().catch(() => []);
    if (!response.ok) throw new Error(result.detail || 'Не удалось загрузить автомобили.');
    currentVehicles = result;
    renderVehicleChoices();
  }

  function vehicleTitle(vehicle) {
    const name = [vehicle.make, vehicle.model].filter(Boolean).join(' ').trim() || 'Автомобиль';
    return [name, vehicle.year ? String(vehicle.year) : ''].filter(Boolean).join(', ');
  }

  function vehicleMeta(vehicle) {
    return [
      vehicle.association_type === 'related' && vehicle.association_client_name
        ? 'через ' + vehicle.association_client_name
        : '',
      vehicle.registration_number ? 'госномер ' + vehicle.registration_number : '',
      vehicle.vin ? 'VIN ' + vehicle.vin : '',
    ].filter(Boolean).join(' · ');
  }

  function renderVehicleChoices(selectedVehicleId) {
    if (!vehicleList) return;
    if (!currentVehicles.length) {
      vehicleList.innerHTML = '<div class="request-empty">У клиента нет доступных автомобилей. Добавьте новый автомобиль или свяжите существующий в разделе «Автомобили».</div>';
      return;
    }
    const requestVehicleId = currentRequest && currentRequest.objects && currentRequest.objects[0]
      ? currentRequest.objects[0].vehicle_id : '';
    const selected = selectedVehicleId || requestVehicleId || '';
    vehicleList.innerHTML = currentVehicles.map(vehicle =>
      '<label class="request-vehicle-option">' +
      '<input type="radio" name="vehicle_id" value="' + vehicle.id + '" ' +
      (vehicle.id === selected ? 'checked' : '') + '>' +
      '<span><span class="request-vehicle-title">' + escapeHtml(vehicleTitle(vehicle)) + '</span>' +
      '<span class="request-vehicle-meta">' + escapeHtml(vehicleMeta(vehicle) || 'Идентификаторы не заполнены') + '</span></span>' +
      '</label>'
    ).join('');
  }

  function getSelectedVehicle() {
    const selectedId = participants?.closest('form')?.querySelector('input[name="vehicle_id"]:checked')?.value;
    return currentVehicles.find(vehicle => vehicle.id === selectedId) || null;
  }

  function refreshDriverExperienceFields() {
    participants.querySelectorAll('.request-participant-row').forEach(row => {
      if (row.querySelector('.request-role-select')?.value !== 'driver') return;
      const data = collectParticipantData(row) || {};
      renderParticipantData(row, data);
    });
  }

  function renderParticipantData(row, data = {}) {
    const host = row.querySelector('.request-participant-data');
    if (!host) return;
    const role = row.querySelector('.request-role-select').value;
    if (role !== 'driver') {
      host.hidden = true;
      host.innerHTML = '';
      return;
    }
    host.hidden = false;
    const categoryDates = data.category_experience_start_dates || {};
    const selectedVehicle = getSelectedVehicle();
    const vehicleCategory = selectedVehicle?.vehicle_category || '';
    const selectedVehicleId = selectedVehicle?.id || '';
    const originalVehicleId = currentRequest?.objects?.[0]?.vehicle_id || '';
    const applicationExperienceStart = (
      selectedVehicleId === originalVehicleId && data.application_experience_start_date
    ) ? data.application_experience_start_date : (
      vehicleCategory ? (categoryDates[vehicleCategory] || '') : ''
    );
    host.innerHTML =
      '<div class="driver-license-grid">' +
      '<label>Серия ВУ<input class="driver-license-series" inputmode="numeric" maxlength="4" value="' +
      escapeHtml(data.license_series || '') + '" placeholder="0000"></label>' +
      '<label>Номер ВУ<input class="driver-license-number" inputmode="numeric" maxlength="6" value="' +
      escapeHtml(data.license_number || '') + '" placeholder="000000"></label>' +
      '<label>Дата выдачи ВУ<input class="driver-license-date" type="date" value="' +
      escapeHtml(data.license_issue_date || '') + '"></label>' +
      '<label>Стаж для заявки<input class="driver-application-experience" type="date" value="' +
      escapeHtml(applicationExperienceStart) + '" readonly></label>' +
      '</div>' +
      '<span class="field-hint">' +
      (vehicleCategory
        ? 'Дата подставляется автоматически из стажа водителя по категории ' + vehicleCategory + '. Это поле нельзя редактировать вручную.'
        : 'Выберите автомобиль с указанной категорией ТС — CRM автоматически подставит соответствующую дату стажа.') +
      '</span>' +
      '<div class="driver-category-grid">' +
      '<label>Стаж A<input class="driver-category-start" data-category="A" type="date" value="' +
      escapeHtml(categoryDates.A || '') + '"></label>' +
      '<label>Стаж B<input class="driver-category-start" data-category="B" type="date" value="' +
      escapeHtml(categoryDates.B || '') + '"></label>' +
      '<label>Стаж C<input class="driver-category-start" data-category="C" type="date" value="' +
      escapeHtml(categoryDates.C || '') + '"></label>' +
      '<label>Стаж D<input class="driver-category-start" data-category="D" type="date" value="' +
      escapeHtml(categoryDates.D || '') + '"></label>' +
      '</div>';
  }

  function collectParticipantData(row) {
    if (row.querySelector('.request-role-select').value !== 'driver') return null;
    const category_experience_start_dates = {};
    row.querySelectorAll('.driver-category-start').forEach(input => {
      if (input.value) category_experience_start_dates[input.dataset.category] = input.value;
    });
    const data = {
      license_series: row.querySelector('.driver-license-series')?.value.trim() || null,
      license_number: row.querySelector('.driver-license-number')?.value.trim() || null,
      license_issue_date: row.querySelector('.driver-license-date')?.value || null,
      category_experience_start_dates: Object.keys(category_experience_start_dates).length
        ? category_experience_start_dates : null,
    };
    return Object.values(data).some(Boolean) ? data : null;
  }

  function setOsagoProductData(data = {}) {
    form.elements.driver_admission.value = data.driver_admission || 'limited';
    form.elements.usage_purpose.value = data.usage_purpose || 'personal';
    form.elements.usage_period_months.value = String(data.usage_period_months || 12);
  }

  function collectOsagoProductData() {
    return {
      driver_admission: form.elements.driver_admission.value,
      usage_purpose: form.elements.usage_purpose.value,
      usage_period_months: Number(form.elements.usage_period_months.value),
    };
  }

  function clientOptions(selectedId) {
    const items = (allClients || []).map(client => {
      const name = clientName(client);
      return '<option value="' + client.id + '" ' +
        (client.id === selectedId ? 'selected' : '') + '>' + escapeHtml(name) + '</option>';
    });
    return '<option value="">Выберите клиента</option>' + items.join('');
  }

  function addParticipantRow(data = {}) {
    const row = document.createElement('div');
    row.className = 'request-participant-row';
    row.dataset.existingId = data.id || '';
    const selectedClient = data.client_id || currentClientId || '';
    const selectedRole = data.role || 'driver';
    const roleOptions = Object.entries(roleLabels).map(item =>
      '<option value="' + item[0] + '" ' + (item[0] === selectedRole ? 'selected' : '') + '>' +
      item[1] + '</option>'
    ).join('');
    row.innerHTML =
      '<select class="request-client-select" aria-label="Участник">' + clientOptions(selectedClient) + '</select>' +
      '<select class="request-role-select" aria-label="Роль">' + roleOptions + '</select>' +
      '<button class="icon-button remove-request-participant" type="button" title="Удалить участника">×</button>' +
      '<div class="request-participant-data" hidden></div>';
    participants.appendChild(row);
    renderParticipantData(row, data.role_data_json || {});
  }

  function renderRequestClientPicker(selectedId = '') {
    if (!requestClientSelect) return;
    requestClientSelect.innerHTML = clientOptions(selectedId);
  }

  function syncDriverAdmissionVisibility() {
    const unlimited = form.elements.driver_admission.value === 'unlimited';
    participants.querySelectorAll('.request-participant-row').forEach(row => {
      const isDriver = row.querySelector('.request-role-select')?.value === 'driver';
      row.hidden = unlimited && isDriver;
    });
  }

  async function prepareNewRequestForClient(clientId) {
    currentClientId = clientId || null;
    participants.innerHTML = '';
    if (!currentClientId) {
      currentVehicles = [];
      vehicleList.innerHTML = '<div class="request-empty">Сначала выберите клиента.</div>';
      syncDriverAdmissionVisibility();
      form.querySelector('button[type="submit"]').disabled = true;
      return;
    }
    form.querySelector('button[type="submit"]').disabled = false;
    await loadVehicles(currentClientId);
    addParticipantRow({client_id: currentClientId, role:'policyholder'});
    addParticipantRow({client_id: currentClientId, role:'owner'});
    addParticipantRow({client_id: currentClientId, role:'driver'});
    renderVehicleChoices();
    refreshDriverExperienceFields();
    syncDriverAdmissionVisibility();
  }

  function resetForm() {
    form.reset();
    currentRequest = null;
    lastAutoEndDate = null;
    error.hidden = true;
    participants.innerHTML = '';
    form.elements.insurance_type.value = 'osago';
    form.elements.source.value = 'manual';
    form.elements.start_date.value = todayIso();
    form.elements.end_date.value = autoEndDate(form.elements.start_date.value);
    lastAutoEndDate = form.elements.end_date.value;
    form.elements.title.value = '';
    form.elements.comment.value = '';
    setOsagoProductData();
  }

  async function openNewRequest(clientId = null) {
    resetForm();
    await loadClients();
    currentClientId = clientId || currentClientId || null;
    const globalMode = !currentClientId;
    requestClientPicker.hidden = !globalMode;
    if (globalMode) {
      renderRequestClientPicker();
      form.elements.request_client_id.value = '';
      currentVehicles = [];
      vehicleList.innerHTML = '<div class="request-empty">Выберите клиента, чтобы подобрать автомобиль.</div>';
      participants.innerHTML = '';
      form.querySelector('button[type="submit"]').disabled = true;
    } else {
      form.elements.request_client_id.value = currentClientId;
      await prepareNewRequestForClient(currentClientId);
    }
    deleteRequestButton.hidden = true;
    document.getElementById('request-modal-title').textContent = 'Новая заявка';
    document.getElementById('request-modal-subtitle').textContent = 'ОСАГО — страховой кейс клиента';
    form.querySelector('button[type="submit"]').textContent = 'Создать заявку';
    modal.hidden = false;
    if (!globalMode) setTimeout(() => form.elements.title.focus(), 0);
  }

  async function openRequestEditor(requestId) {
    try {
      error.hidden = true;
      const response = await fetch('/api/requests/' + requestId);
      const request = await response.json().catch(() => null);
      if (!response.ok || !request) throw new Error('Не удалось загрузить заявку.');
      currentRequest = request;
      currentClientId = request.client_id;
      requestClientPicker.hidden = true;
      form.elements.request_client_id.value = request.client_id;
      await loadClients();
      await loadVehicles(currentClientId);
      form.elements.insurance_type.value = request.insurance_type;
      form.elements.source.value = request.source;
      form.elements.start_date.value = request.start_date || '';
      form.elements.end_date.value = request.end_date || '';
      lastAutoEndDate = request.start_date && request.end_date === autoEndDate(request.start_date)
        ? request.end_date
        : null;
      form.elements.title.value = request.title || '';
      form.elements.comment.value = request.comment || '';
      setOsagoProductData(request.product_data_json || {});
      participants.innerHTML = '';
      request.participants.forEach(item => addParticipantRow(item));
      if (!request.participants.length) addParticipantRow({client_id: request.client_id, role: 'policyholder'});
      renderVehicleChoices(request.objects && request.objects[0] ? request.objects[0].vehicle_id : null);
      refreshDriverExperienceFields();
      document.getElementById('request-modal-title').textContent = 'Заявка на страхование';
      document.getElementById('request-modal-subtitle').textContent =
        typeLabel(request.insurance_type) + ' · ' + (statusLabels[request.status] || request.status);
      form.querySelector('button[type="submit"]').textContent = 'Сохранить изменения';
      form.querySelector('button[type="submit"]').disabled = false;
      deleteRequestButton.hidden = false;
      syncDriverAdmissionVisibility();
      modal.hidden = false;
    } catch (err) {
      window.alert(err.message || 'Не удалось открыть заявку.');
    }
  }

  function closeRequest() {
    modal.hidden = true;
    requestClientPicker.hidden = true;
    form.elements.request_client_id.value = '';
    deleteRequestButton.hidden = true;
    form.querySelector('button[type="submit"]').disabled = false;
    resetForm();
  }

  async function deleteRequest(requestId = currentRequest?.id) {
    if (!requestId) return;
    if (!window.confirm('Удалить заявку? Участники и привязки заявки будут удалены.')) return;
    try {
      const response = await fetch('/api/requests/' + requestId, {method:'DELETE'});
      const result = await response.json().catch(() => null);
      if (!response.ok) throw new Error(apiErrorMessage(result, 'Не удалось удалить заявку.'));
      closeRequest();
      await loadRequests(currentClientId);
    } catch (err) {
      error.textContent = err.message || 'Не удалось удалить заявку.';
      error.hidden = false;
    }
  }

  async function saveRequest(event) {
    event.preventDefault();
    error.hidden = true;
    const startDate = form.elements.start_date.value || null;
    const endDate = form.elements.end_date.value || null;
    if (startDate && endDate && endDate < startDate) {
      error.textContent = 'Дата окончания не может быть раньше даты начала.';
      error.hidden = false;
      return;
    }
    const selectedVehicle = form.querySelector('input[name="vehicle_id"]:checked')?.value || null;
    if (!selectedVehicle) {
      error.textContent = 'Для заявки ОСАГО выберите автомобиль.';
      error.hidden = false;
      return;
    }
    const vehicle = getSelectedVehicle();
    if (!vehicle?.vehicle_category) {
      error.textContent = 'У выбранного автомобиля не указана категория ТС. Укажите категорию A, B, C или D в карточке автомобиля.';
      error.hidden = false;
      return;
    }
    const unlimitedDrivers = form.elements.driver_admission.value === 'unlimited';
    const desiredParticipants = [...participants.querySelectorAll('.request-participant-row')]
      .map(row => ({
        clientId: row.querySelector('.request-client-select').value,
        role: row.querySelector('.request-role-select').value,
        roleData: collectParticipantData(row),
      }))
      .filter(item => item.clientId && !(unlimitedDrivers && item.role === 'driver'));
    if (!desiredParticipants.length) {
      error.textContent = 'Добавьте хотя бы одного участника заявки.';
      error.hidden = false;
      return;
    }
    const incompleteLicense = desiredParticipants.find(item =>
      item.role === 'driver'
      && (!item.roleData?.license_series || !item.roleData?.license_number)
    );
    if (incompleteLicense) {
      const client = (allClients || []).find(item => item.id === incompleteLicense.clientId);
      error.textContent = 'Для водителя ' + clientName(client || {}) + ' заполните серию и номер водительского удостоверения.';
      error.hidden = false;
      return;
    }
    const missingExperience = desiredParticipants.find(item =>
      item.role === 'driver'
      && !item.roleData?.category_experience_start_dates?.[vehicle.vehicle_category]
    );
    if (missingExperience) {
      const client = (allClients || []).find(item => item.id === missingExperience.clientId);
      error.textContent = 'Для водителя ' + clientName(client || {}) +
        ' не указан стаж по категории ' + vehicle.vehicle_category + '. Заполните его в заявке.';
      error.hidden = false;
      return;
    }
    const payload = {
      insurance_type: 'osago',
      source: form.elements.source.value,
      title: form.elements.title.value.trim() || null,
      start_date: startDate,
      end_date: endDate,
      comment: form.elements.comment.value.trim() || null,
      product_data_json: collectOsagoProductData(),
      status: currentRequest?.status || 'new',
    };
    try {
      const url = currentRequest ? '/api/requests/' + currentRequest.id : '/api/clients/' + currentClientId + '/requests';
      const method = currentRequest ? 'PUT' : 'POST';
      const response = await fetch(url, {
        method, headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload)
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) {
        throw new Error(Array.isArray(result?.detail)
          ? result.detail.map(item => item.msg).join('; ')
          : (result?.detail || 'Не удалось сохранить заявку.'));
      }
      const requestId = result.id;
      if (currentRequest) {
        for (const participant of currentRequest.participants) {
          const removeResponse = await fetch('/api/requests/' + requestId + '/participants/' + participant.id, {method:'DELETE'});
          if (!removeResponse.ok) throw new Error('Не удалось обновить участников заявки.');
        }
        for (const object of currentRequest.objects) {
          const removeResponse = await fetch('/api/requests/' + requestId + '/objects/' + object.insured_object_id, {method:'DELETE'});
          if (!removeResponse.ok) throw new Error('Не удалось обновить автомобиль заявки.');
        }
      }
      for (const participant of desiredParticipants) {
        const participantResponse = await fetch('/api/requests/' + requestId + '/participants', {
          method: 'POST',
          headers: {'Content-Type':'application/json'},
          body: JSON.stringify({
            client_id: participant.clientId,
            role: participant.role,
            role_data_json: participant.roleData,
            is_primary: true,
          }),
        });
        if (!participantResponse.ok) {
          const detail = await participantResponse.json().catch(() => ({}));
          throw new Error(apiErrorMessage(detail, 'Не удалось сохранить участника заявки.'));
        }
      }
      const objectResponse = await fetch('/api/requests/' + requestId + '/objects', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify({vehicle_id: selectedVehicle, role: 'main'}),
      });
      if (!objectResponse.ok) {
        const detail = await objectResponse.json().catch(() => ({}));
        throw new Error(apiErrorMessage(detail, 'Не удалось привязать автомобиль к заявке.'));
      }
      modal.hidden = true;
      await loadRequests(currentClientId);
    } catch (err) {
      error.textContent = err.message || 'Не удалось сохранить заявку.';
      error.hidden = false;
    }
  }

  async function loadRequests(clientId) {
    currentClientId = clientId;
    ensureStyles();
    ensureRequestSection();
    const list = document.getElementById('request-list');
    if (!list) return false;
    list.innerHTML = '<div class="request-empty">Загружаю заявки…</div>';
    try {
      const response = await fetch('/api/clients/' + clientId + '/requests');
      const result = await response.json().catch(() => []);
      if (!response.ok) throw new Error(result.detail || 'Не удалось загрузить заявки.');
      if (!result.length) {
        list.innerHTML = '<div class="request-empty">Заявок пока нет.</div>';
        return true;
      }
      list.innerHTML = result.map(request =>
        '<div class="request-item">' +
        '<div class="request-main">' +
        '<div class="request-title">' + escapeHtml(request.title) +
        '<span class="request-status">' + escapeHtml(statusLabels[request.status] || request.status) + '</span></div>' +
        '<div class="request-meta">' + escapeHtml(typeLabel(request.insurance_type)) + ' · ' +
        formatDate(request.start_date) + ' → ' + formatDate(request.end_date) + '</div>' +
        '</div>' +
        '<div class="request-actions">' +
        '<button class="button button-secondary" type="button" data-open-request="' + request.id + '">Открыть</button>' +
        '<button class="button button-secondary" type="button" data-delete-request="' + request.id + '">Удалить</button>' +
        '</div>' +
        '</div>'
      ).join('');
      return true;
    } catch (err) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(err.message || 'Не удалось загрузить заявки.') + '</div>';
      return false;
    }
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
      '<div><div class="section-title">Заявки на страхование</div>' +
      '<div class="section-hint">Заявка хранит страховой кейс отдельно от клиента и автомобиля.</div></div>' +
      '<button class="button button-secondary" type="button" data-new-request>+ Заявка</button>' +
      '</div>' +
      '<div id="request-list" class="request-list"><div class="request-empty">Загрузите карточку клиента.</div></div>';
    host.insertAdjacentElement('beforebegin', section);
    section.querySelector('[data-new-request]').addEventListener('click', () => openNewRequest());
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
      event.stopPropagation();
      try {
        await window.openClient(button.dataset.clientId);
        document.getElementById('request-section')?.scrollIntoView({block:'nearest'});
      } catch (err) {
        window.alert(err.message || 'Не удалось открыть клиента.');
      }
    });
  });

  document.querySelectorAll('[data-close-request]').forEach(button => {
    button.addEventListener('click', closeRequest);
  });
  modal.addEventListener('click', event => { if (event.target === modal) closeRequest(); });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !modal.hidden) closeRequest();
  });
  requestClientSelect.addEventListener('change', async () => {
    try {
      error.hidden = true;
      await prepareNewRequestForClient(requestClientSelect.value);
    } catch (err) {
      error.textContent = err.message || 'Не удалось подготовить заявку.';
      error.hidden = false;
    }
  });
  form.elements.driver_admission.addEventListener('change', syncDriverAdmissionVisibility);
  deleteRequestButton.addEventListener('click', () => deleteRequest());

  document.getElementById('add-request-participant').addEventListener('click', async () => {
    try {
      await loadClients();
      addParticipantRow();
    } catch (err) {
      error.textContent = err.message || 'Не удалось загрузить список клиентов.';
      error.hidden = false;
    }
  });
  participants.addEventListener('click', event => {
    const button = event.target.closest('.remove-request-participant');
    if (!button) return;
    button.closest('.request-participant-row')?.remove();
  });
  participants.addEventListener('change', event => {
    if (!event.target.classList.contains('request-role-select')) return;
    const row = event.target.closest('.request-participant-row');
    if (row) {
      renderParticipantData(row, collectParticipantData(row) || {});
      syncDriverAdmissionVisibility();
    }
  });
  vehicleList.addEventListener('change', event => {
    if (event.target.name !== 'vehicle_id') return;
    refreshDriverExperienceFields();
  });
  participants.addEventListener('input', event => {
    if (!event.target.classList.contains('driver-category-start')) return;
    const row = event.target.closest('.request-participant-row');
    const selectedVehicle = getSelectedVehicle();
    const applicationField = row?.querySelector('.driver-application-experience');
    if (applicationField && selectedVehicle?.vehicle_category === event.target.dataset.category) {
      applicationField.value = event.target.value || '';
    }
  });
  form.elements.start_date.addEventListener('change', () => {
    const nextEndDate = autoEndDate(form.elements.start_date.value);
    const currentEndDate = form.elements.end_date.value;
    if (nextEndDate && (!currentEndDate || currentEndDate === lastAutoEndDate)) {
      form.elements.end_date.value = nextEndDate;
      lastAutoEndDate = nextEndDate;
    }
  });
  form.elements.end_date.addEventListener('change', event => {
    if (event.target.value !== lastAutoEndDate) lastAutoEndDate = null;
  });
  form.addEventListener('submit', saveRequest);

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
    if (params.get('newRequest') === '1') {
      openNewRequest(params.get('clientId') || null);
    }
  });
})();