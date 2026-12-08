(() => {
  const backdrop = document.querySelector('[data-block-drawer]');
  if (!backdrop) return;

  const clientId = backdrop.dataset.clientId || '';
  const clientName = backdrop.dataset.clientName || 'клиент';
  const title = backdrop.querySelector('[data-block-title]');
  const form = backdrop.querySelector('[data-block-form]');
  const status = backdrop.querySelector('[data-block-status]');
  const warning = backdrop.querySelector('[data-block-warning]');
  const reload = () => window.setTimeout(() => window.location.reload(), 600);

  const TITLES = {
    personal: 'Личные данные',
    address: 'Адрес',
    license: 'Водительское удостоверение',
    vehicle: 'Автомобиль',
    object: 'Объект страхования',
  };
  let current = { block: null, data: null, changed: false };

  const esc = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const field = (name, label, value, type = 'text', extra = '', wide = false) =>
    '<label class="block-field' + (wide ? ' block-field-wide' : '') + '">' + label +
    '<input type="' + type + '" name="' + name + '" value="' + esc(value ?? '') + '" ' + extra + '></label>';

  const area = (name, label, value) =>
    '<label class="block-field block-field-wide">' + label +
    '<textarea name="' + name + '">' + esc(value ?? '') + '</textarea></label>';

  function showStatus(text, error = false) {
    status.textContent = text;
    status.hidden = false;
    status.classList.toggle('is-error', error);
  }

  function clearFeedback() {
    status.hidden = true;
    warning.hidden = true;
    warning.innerHTML = '';
  }

  async function request(url, options = {}) {
    const response = await fetch(url, options);
    if (response.status === 204) return null;
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = Array.isArray(result.detail)
        ? result.detail.map(item => item.msg).join('; ')
        : result.detail;
      throw new Error(detail || 'Не удалось сохранить изменения.');
    }
    return result;
  }

  function values() {
    const data = Object.fromEntries(new FormData(form).entries());
    Object.keys(data).forEach(key => {
      if (typeof data[key] === 'string' && data[key].trim() === '') data[key] = null;
    });
    form.querySelectorAll('input[type="checkbox"][name^="cat_"]').forEach(box => {
      data[box.name] = box.checked;
    });
    return data;
  }

  function quickPasteHtml() {
    return '<div class="block-quick-paste"><button class="button button-secondary" type="button" data-quick-paste>Вставить из буфера</button><span class="block-quick-paste-status" data-quick-paste-status></span></div>';
  }

  function parseClipboard(text) {
    const set = (name, value) => {
      const input = form.elements[name];
      if (input && value && !input.value) {
        input.value = value;
        return 1;
      }
      return 0;
    };
    const iso = value => {
      const match = /(\d{2})[.\/](\d{2})[.\/](\d{4})/.exec(value || '');
      return match ? `${match[3]}-${match[2]}-${match[1]}` : null;
    };
    let filled = 0;
    const name = (label) => {
      const match = new RegExp(label + '[:\\s]+([А-ЯЁа-яё-]+)', 'i').exec(text);
      return match ? match[1] : null;
    };
    filled += set('last_name', name('Фамилия'));
    filled += set('first_name', name('Имя'));
    filled += set('middle_name', name('Отчество'));
    const birth = /Дата рождения[:\s]+([\d.\/]+)/i.exec(text);
    if (birth) filled += set('birth_date', iso(birth[1]));
    const issue = /Дата выдачи[:\s]+([\d.\/]+)/i.exec(text);
    if (issue) filled += set('passport_issue_date', iso(issue[1]));
    const code = /Код подразделения[:\s]+(\d{3}[-\s]?\d{3})/i.exec(text);
    if (code) filled += set('passport_department_code', code[1].replace(/\s/g, '-'));
    const issued = /Кем выдан[:\s]+([^\n]+)/i.exec(text);
    if (issued) filled += set('passport_issued_by', issued[1].trim());
    const tax = /ИНН[:\s]+(\d{10,12})/i.exec(text);
    if (tax) filled += set('tax_id', tax[1]);
    const passport = /(\d{4})\s*(?:№|номер)?\s*(\d{6})/.exec(text);
    if (passport) {
      filled += set('passport_series', passport[1]);
      filled += set('passport_number', passport[2]);
    }
    return filled;
  }

  async function quickPaste() {
    const status = form.querySelector('[data-quick-paste-status]');
    let text = '';
    try {
      text = await navigator.clipboard.readText();
    } catch (_) {
      text = window.prompt('Вставьте текст из мессенджера:') || '';
    }
    if (!text.trim()) {
      if (status) status.textContent = 'Буфер обмена пуст.';
      return;
    }
    const filled = parseClipboard(text);
    if (status) status.textContent = filled ? `Заполнено полей: ${filled}.` : 'Ничего не распознано.';
  }

  function personalHtml(client) {
    if (client.client_type === 'organization') {
      return '<div class="block-grid">' +
        field('organization_name', 'Организация', client.organization_name, 'text', 'required', true) +
        field('tax_id', 'ИНН', client.tax_id) +
        '</div>' + area('comment', 'Комментарий', client.comment);
    }
    return '<div class="block-grid">' +
      field('last_name', 'Фамилия', client.last_name) +
      field('first_name', 'Имя', client.first_name) +
      field('middle_name', 'Отчество', client.middle_name) +
      field('birth_date', 'Дата рождения', client.birth_date, 'date') +
      field('passport_series', 'Серия паспорта', client.passport_series) +
      field('passport_number', 'Номер паспорта', client.passport_number) +
      field('passport_issue_date', 'Дата выдачи', client.passport_issue_date, 'date') +
      field('passport_department_code', 'Код подразделения', client.passport_department_code) +
      field('passport_issued_by', 'Кем выдан', client.passport_issued_by, 'text', '', true) +
      field('tax_id', 'ИНН', client.tax_id) +
      '</div>' + quickPasteHtml() + area('comment', 'Комментарий', client.comment);
  }

  function addressHtml(address) {
    const current = address && address.is_current ? address : null;
    return '<div class="block-grid"><div class="block-field block-field-wide">Адрес<textarea name="full_address" required>' +
      esc(current?.full_address || '') + '</textarea></div>' +
      field('postal_code', 'Почтовый индекс', current?.postal_code) +
      '</div><p class="section-hint">Если адрес меняется, подпись «регион / город / улица» из подсказок будет очищена — адрес останется единым текстом.</p>';
  }

  function licenseHtml(license) {
    const categories = { A: false, B: false, C: false, D: false };
    (license?.categories || []).forEach(item => { categories[item.category] = true; });
    return '<div class="block-grid">' +
      field('series', 'Серия', license?.series) +
      field('number', 'Номер', license?.number, 'text', 'required') +
      field('issue_date', 'Дата выдачи', license?.issue_date, 'date', 'required') +
      field('expiry_date', 'Действует до', license?.expiry_date, 'date') +
      field('issued_by', 'Кем выдано', license?.issued_by, 'text', '', true) +
      '</div>' +
      '<div class="block-field block-field-wide">Категории<div class="block-checklist">' +
      ['A', 'B', 'C', 'D'].map(category =>
        '<label><input type="checkbox" name="cat_' + category + '"' + (categories[category] ? ' checked' : '') + '> ' + category + '</label>'
      ).join('') + '</div></div>' +
      '<div class="block-field block-field-wide"><label class="import-checkbox"><input type="checkbox" name="is_foreign"' +
      (license?.is_foreign ? ' checked' : '') + '> Иностранное ВУ</label></div>' +
      field('license_country', 'Страна выдачи (для иностранного)', license?.license_country) +
      (license ? '<p class="section-hint">Это редактирование текущего ВУ: сохранение заменит его данные. Чтобы сохранить историю замены, добавьте новое ВУ в полной карточке клиента.</p>' : '');
  }

  function objectHtml(object) {
    const labels = {
      apartment: 'Квартира', house: 'Дом', room: 'Комната',
      other_building: 'Другое строение', apartments: 'Апартаменты',
      land: 'Земельный участок', other: 'Другой объект',
    };
    const options = Object.entries(labels).map(([value, label]) =>
      '<option value="' + value + '"' + (object?.object_type === value ? ' selected' : '') + '>' + label + '</option>'
    ).join('');
    return '<div class="block-grid">' +
      '<label class="block-field">Тип<select name="object_type">' + options + '</select></label>' +
      field('title', 'Название', object?.title) +
      field('area', 'Площадь, м²', object?.area, 'number', 'step="0.01" min="0"') +
      field('market_value', 'Рыночная стоимость, ₽', object?.market_value, 'number', 'step="0.01" min="0"') +
      field('cadastral_number', 'Кадастровый номер', object?.cadastral_number) +
      field('address', 'Адрес', object?.address, 'text', '', true) +
      '</div>';
  }

  function vehicleHtml(vehicle) {
    return '<div class="block-grid">' +
      field('make', 'Марка', vehicle?.make) +
      field('model', 'Модель', vehicle?.model) +
      field('year', 'Год', vehicle?.year, 'number', 'min="1900" max="2100"') +
      field('registration_number', 'Госномер', vehicle?.registration_number) +
      field('vin', 'VIN', vehicle?.vin) +
      field('body_number', 'Номер кузова', vehicle?.body_number) +
      field('chassis_number', 'Номер шасси', vehicle?.chassis_number) +
      '</div>' + area('comment', 'Комментарий', vehicle?.comment);
  }

  const SAVE_LABELS = { personal: 'Сохранить данные', address: 'Сохранить адрес', license: 'Сохранить ВУ', vehicle: 'Сохранить автомобиль', object: 'Сохранить объект' };

  function withActions(html, block) {
    return html + '<div class="block-actions"><button class="button button-primary" type="submit">' +
      SAVE_LABELS[block] + '</button><button class="button button-secondary" type="button" data-block-cancel>Отмена</button></div>';
  }

  async function open(block, identifier = null) {
    current = { block, data: null, changed: false, identifier };
    title.textContent = TITLES[block];
    clearFeedback();
    form.innerHTML = '<p class="muted">Загружаю…</p>';
    backdrop.hidden = false;
    document.body.classList.add('message-drawer-open');
    try {
      if (block === 'personal') {
        const client = await request('/api/clients/' + clientId);
        current.data = client;
        form.innerHTML = withActions(personalHtml(client), block);
      } else if (block === 'address') {
        const addresses = await request('/api/clients/' + clientId + '/addresses');
        current.data = (addresses || []).find(item => item.is_current) || (addresses || [])[0] || null;
        form.innerHTML = withActions(addressHtml(current.data), block);
      } else if (block === 'license') {
        const licenses = await request('/api/clients/' + clientId + '/driver-licenses');
        current.data = (licenses || []).find(item => item.is_current) || (licenses || [])[0] || null;
        title.textContent = current.data ? 'Редактирование ВУ' : 'Новое ВУ';
        form.innerHTML = withActions(licenseHtml(current.data), block);
      } else if (block === 'vehicle') {
        const vehicles = await request('/api/clients/' + clientId + '/vehicles');
        current.data = identifier ? (vehicles || []).find(item => item.id === identifier) : null;
        form.innerHTML = withActions(vehicleHtml(current.data), block);
      } else if (block === 'object') {
        const objects = await request('/api/clients/' + clientId + '/objects');
        current.data = identifier ? (objects || []).find(item => item.id === identifier) : null;
        title.textContent = current.data ? 'Объект страхования' : 'Новый объект';
        form.innerHTML = withActions(objectHtml(current.data), block);
      }
      const first = form.querySelector('input, textarea');
      if (first) first.focus();
    } catch (error) {
      form.innerHTML = '<div class="form-error">' + esc(error.message) + '</div>';
    }
  }

  function close() {
    backdrop.hidden = true;
    document.body.classList.remove('message-drawer-open');
    form.innerHTML = '';
    clearFeedback();
  }

  function personalPayload(client) {
    const data = values();
    const payload = {
      client_type: client.client_type,
      last_name: data.last_name,
      first_name: data.first_name,
      middle_name: data.middle_name,
      birth_date: data.birth_date,
      gender: client.gender,
      passport_series: data.passport_series,
      passport_number: data.passport_number,
      passport_issue_date: data.passport_issue_date,
      passport_issued_by: data.passport_issued_by,
      passport_department_code: data.passport_department_code,
      is_nonresident: Boolean(client.is_nonresident),
      organization_name: data.organization_name,
      tax_id: data.tax_id,
      comment: data.comment,
      contacts: (client.contacts || []).map(contact => ({
        contact_type: contact.contact_type,
        value: contact.value,
        purpose: contact.purpose,
        is_primary: contact.is_primary,
        comment: contact.comment,
      })),
    };
    const passportFields = ['passport_series', 'passport_number', 'passport_issued_by',
      'passport_issue_date', 'organization_name'];
    const changed = passportFields.some(name => (client[name] || '') !== (payload[name] || ''));
    return { payload, changed };
  }

  async function savePersonal() {
    const { payload, changed } = personalPayload(current.data);
    await request('/api/clients/' + clientId, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    return changed;
  }

  async function saveAddress() {
    const data = values();
    const existing = current.data;
    const changedAddress = existing && existing.full_address !== data.full_address;
    const payload = existing
      ? {
        full_address: data.full_address,
        postal_code: data.postal_code,
        source: existing.source || 'manual',
        is_current: true,
        fias_id: changedAddress ? null : existing.fias_id,
        kladr_id: changedAddress ? null : existing.kladr_id,
        region: changedAddress ? null : existing.region,
        region_fias_id: changedAddress ? null : existing.region_fias_id,
        city: changedAddress ? null : existing.city,
        city_fias_id: changedAddress ? null : existing.city_fias_id,
        settlement: changedAddress ? null : existing.settlement,
        street: changedAddress ? null : existing.street,
        house: changedAddress ? null : existing.house,
        flat: changedAddress ? null : existing.flat,
        geo_lat: changedAddress ? null : existing.geo_lat,
        geo_lon: changedAddress ? null : existing.geo_lon,
      }
      : { full_address: data.full_address, postal_code: data.postal_code, source: 'manual', is_current: true };
    await request(
      existing
        ? '/api/clients/' + clientId + '/addresses/' + existing.id
        : '/api/clients/' + clientId + '/addresses',
      {
        method: existing ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    );
    return false;
  }

  async function saveLicense() {
    const data = values();
    const existing = current.data;
    const known = {};
    (existing?.categories || []).forEach(item => { known[item.category] = item; });
    const categories = ['A', 'B', 'C', 'D']
      .filter(category => data['cat_' + category])
      .map(category => ({
        category,
        experience_start_date: known[category]?.experience_start_date || data.issue_date,
        expiry_date: known[category]?.expiry_date || null,
        restrictions: known[category]?.restrictions || null,
      }));
    const payload = {
      is_current: true,
      is_foreign: Boolean(data.is_foreign),
      license_country: data.license_country,
      series: data.series,
      number: data.number,
      issue_date: data.issue_date,
      expiry_date: data.expiry_date,
      issued_by: data.issued_by,
      holder_last_name: existing?.holder_last_name || null,
      holder_first_name: existing?.holder_first_name || null,
      holder_middle_name: existing?.holder_middle_name || null,
      notes: existing?.notes || null,
      categories,
    };
    await request(
      existing ? '/api/driver-licenses/' + existing.id : '/api/clients/' + clientId + '/driver-licenses',
      {
        method: existing ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    );
    return false;
  }

  const VEHICLE_FIELDS = [
    'make', 'model', 'year', 'vehicle_category', 'is_foreign_registered', 'registration_number',
    'vin', 'body_number', 'chassis_number', 'pts_type', 'special_document_mode',
    'special_document_type', 'pts_series', 'pts_number', 'pts_issue_date', 'sts_series',
    'sts_number', 'sts_issue_date', 'comment',
  ];

  async function saveVehicle() {
    const data = values();
    const existing = current.data;
    if (existing) {
      const payload = {};
      VEHICLE_FIELDS.forEach(name => { payload[name] = existing[name] ?? null; });
      ['make', 'model', 'year', 'registration_number', 'vin', 'body_number', 'chassis_number', 'comment']
        .forEach(name => { payload[name] = data[name]; });
      payload.year = data.year ? Number(data.year) : null;
      const changed = ['make', 'model', 'year', 'registration_number', 'vin', 'body_number', 'chassis_number']
        .some(name => String(existing[name] ?? '') !== String(payload[name] ?? ''));
      await request('/api/vehicles/' + existing.id, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      return changed;
    }
    await request('/api/clients/' + clientId + '/vehicles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        make: data.make,
        model: data.model,
        year: data.year ? Number(data.year) : null,
        registration_number: data.registration_number,
        vin: data.vin,
        body_number: data.body_number,
        chassis_number: data.chassis_number,
        comment: data.comment,
      }),
    });
    return false;
  }

  async function saveObject() {
    const data = values();
    const existing = current.data;
    const payload = {
      object_type: data.object_type || 'other',
      title: data.title,
      area: data.area ? Number(data.area) : null,
      market_value: data.market_value ? Number(data.market_value) : null,
      cadastral_number: data.cadastral_number,
      address: data.address,
    };
    await request(
      existing
        ? '/api/clients/' + clientId + '/objects/' + existing.id
        : '/api/clients/' + clientId + '/objects',
      {
        method: existing ? 'PUT' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    );
    return false;
  }

  const SAVE = {
    personal: savePersonal,
    address: saveAddress,
    license: saveLicense,
    vehicle: saveVehicle,
    object: saveObject,
  };
  const SUCCESS = {
    personal: 'Данные клиента сохранены.',
    address: 'Адрес сохранён.',
    license: 'Водительское удостоверение сохранено.',
    vehicle: 'Автомобиль сохранён.',
    object: 'Объект страхования сохранён.',
  };

  function warningHtml(count) {
    return '<h3>Есть действующие полисы</h3>' +
      '<p>У клиента ' + count + ' действующих полисов. Если паспорт или данные автомобиля изменились, ' +
      'сообщите в страховую и оформите изменения. Создать задачу с напоминанием?</p>' +
      '<div class="block-warning-actions">' +
      '<button class="button button-primary" type="button" data-block-task>Создать задачу</button>' +
      '<button class="button button-secondary" type="button" data-block-skip>Продолжить без задачи</button>' +
      '</div>';
  }

  async function createEndorsementTask(button) {
    button.disabled = true;
    const iso = value => new Date(value.getTime() - value.getTimezoneOffset() * 60000)
      .toISOString().slice(0, 10);
    const today = new Date();
    try {
      await request('/api/tasks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client_id: clientId,
          title: 'Изменение данных в полисе: ' + clientName,
          description: 'Данные клиента изменились, у него есть действующие полисы. Сообщить в страховую и оформить изменения.',
          task_type: 'policy',
          start_date: iso(today),
          due_date: iso(new Date(today.getTime() + 86400000)),
        }),
      });
      close();
      window.location.reload();
    } catch (error) {
      button.disabled = false;
      showStatus(error.message, true);
    }
  }

  async function afterSave(changed) {
    current.changed = changed;
    let count = 0;
    if (changed) {
      try {
        const policies = await request('/api/clients/' + clientId + '/policies');
        count = (policies || []).filter(
          policy => ['issued', 'active'].includes(policy.status) && policy.days_left >= 0,
        ).length;
      } catch (_) {
        count = 0;
      }
    }
    if (count > 0) {
      warning.innerHTML = warningHtml(count);
      warning.hidden = false;
      status.hidden = true;
      return;
    }
    reload();
  }

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    clearFeedback();
    try {
      const changed = await SAVE[current.block]();
      showStatus(SUCCESS[current.block]);
      await afterSave(Boolean(changed));
    } catch (error) {
      showStatus(error.message, true);
      if (button) button.disabled = false;
    }
  });

  document.addEventListener('click', event => {
    const edit = event.target.closest('[data-edit-block]');
    if (edit) {
      event.preventDefault();
      open(edit.dataset.editBlock);
      return;
    }
    const vehicle = event.target.closest('[data-edit-vehicle]');
    if (vehicle) {
      event.preventDefault();
      open('vehicle', vehicle.dataset.editVehicle);
      return;
    }
    const objectEdit = event.target.closest('[data-edit-object]');
    if (objectEdit) {
      event.preventDefault();
      open('object', objectEdit.dataset.editObject);
      return;
    }
    if (event.target.closest('[data-object-add]')) {
      event.preventDefault();
      open('object');
      return;
    }
    const objectDelete = event.target.closest('[data-delete-object]');
    if (objectDelete) {
      event.preventDefault();
      if (!window.confirm('Удалить объект страхования?')) return;
      request('/api/clients/' + clientId + '/objects/' + objectDelete.dataset.deleteObject, {
        method: 'DELETE',
      }).then(() => window.location.reload()).catch(error => showStatus(error.message, true));
      return;
    }
    if (event.target.closest('[data-quick-paste]')) {
      event.preventDefault();
      quickPaste();
      return;
    }
    if (event.target.closest('[data-block-close]') || event.target.closest('[data-block-cancel]')) {
      close();
      return;
    }
    if (event.target.closest('[data-block-task]')) {
      createEndorsementTask(event.target.closest('[data-block-task]'));
      return;
    }
    if (event.target.closest('[data-block-skip]')) {
      close();
      window.location.reload();
      return;
    }
    if (event.target === backdrop) close();
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !backdrop.hidden) close();
  });
})();
