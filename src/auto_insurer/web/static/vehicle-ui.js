(() => {
  let currentClientId = null;
  let editingVehicleId = null;
  let currentVehicles = [];

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const showToast = message => {
    document.querySelector('.vehicle-toast')?.remove();
    const toast = document.createElement('div');
    toast.className = 'vehicle-toast';
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 2200);
  };

  function ensureStyles() {
    if (document.getElementById('vehicle-ui-styles')) return;
    const style = document.createElement('style');
    style.id = 'vehicle-ui-styles';
    style.textContent = `
      .vehicle-section{margin-top:0}
      .vehicle-list{display:flex;flex-direction:column;gap:8px}
      .vehicle-item{display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px}
      .vehicle-main{flex:1;min-width:0}.vehicle-title{font-weight:600}.vehicle-meta{font-size:12px;color:#718096;margin-top:3px;white-space:pre-wrap}
      .vehicle-actions{display:flex;gap:6px}.vehicle-actions .button{padding:7px 10px}
      .vehicle-empty{color:#718096;padding:8px 0}.vehicle-hint{font-size:13px;color:#718096;margin-top:4px}
      .vehicle-toast{position:fixed;right:24px;bottom:24px;z-index:10000;background:#17212b;color:#fff;padding:12px 16px;border-radius:10px;box-shadow:0 8px 30px rgba(0,0,0,.18);font-size:14px}
      .vehicle-edit-modal .modal{max-width:760px}.vehicle-edit-form{padding:0 25px 25px}
      .vehicle-edit-form .form-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
      .vehicle-edit-form input,.vehicle-edit-form textarea{width:100%}
      @media(max-width:600px){.vehicle-edit-form .form-grid{grid-template-columns:1fr}}
    `;
    document.head.appendChild(style);
  }

  function ensureVehicleSection() {
    if (document.getElementById('vehicle-section')) return;
    const relationships = document.getElementById('relationships-section');
    if (!relationships) return;
    const section = document.createElement('section');
    section.id = 'vehicle-section';
    section.className = 'form-section vehicle-section';
    section.innerHTML = '<div class="section-title-row"><div><div class="section-title">Автомобили</div><div class="vehicle-hint">Автомобили, которые обычно связаны с клиентом. Владелец, страхователь и водитель определяются отдельно в заявке.</div></div><button class="button button-secondary" type="button" data-add-vehicle>+ Автомобиль</button></div><div id="vehicle-list" class="vehicle-list"><div class="vehicle-empty">Загрузите карточку клиента.</div></div>';
    relationships.insertAdjacentElement('afterend', section);
    section.querySelector('[data-add-vehicle]').addEventListener('click', () => openVehicleEditor());
  }

  function vehicleTitle(vehicle) {
    const title = [vehicle.make, vehicle.model].filter(Boolean).join(' ').trim();
    return title || 'Автомобиль';
  }

  function vehicleMeta(vehicle) {
    const first = [
      vehicle.year ? String(vehicle.year) : '',
      vehicle.registration_number ? 'госномер ' + vehicle.registration_number : '',
      vehicle.vin ? 'VIN ' + vehicle.vin : '',
      vehicle.body_number ? 'кузов ' + vehicle.body_number : '',
      vehicle.chassis_number ? 'шасси ' + vehicle.chassis_number : '',
    ].filter(Boolean).join(' · ');
    const second = [
      vehicle.pts_number ? (vehicle.pts_type === 'epts' ? 'ЭПТС ' : 'ПТС ') + vehicle.pts_number : '',
      vehicle.sts_number ? 'СТС ' + vehicle.sts_number : '',
    ].filter(Boolean).join(' · ');
    return [first, second].filter(Boolean).join('\n');
  }

  function renderVehicles(vehicles) {
    currentVehicles = vehicles || [];
    const list = document.getElementById('vehicle-list');
    if (!list) return;
    if (!currentVehicles.length) {
      list.innerHTML = '<div class="vehicle-empty">Автомобилей пока нет.</div>';
      return;
    }
    list.innerHTML = currentVehicles.map(vehicle => `
      <div class="vehicle-item" data-vehicle-id="${vehicle.id}">
        <div class="vehicle-main">
          <div class="vehicle-title">${escapeHtml(vehicleTitle(vehicle))}</div>
          <div class="vehicle-meta">${escapeHtml(vehicleMeta(vehicle) || 'Данные не заполнены')}</div>
        </div>
        <div class="vehicle-actions">
          <button class="button button-secondary" type="button" data-edit-vehicle="${vehicle.id}">Изменить</button>
          <button class="button button-secondary" type="button" data-archive-vehicle="${vehicle.id}">Удалить</button>
        </div>
      </div>
    `).join('');
    list.querySelectorAll('[data-edit-vehicle]').forEach(button => {
      button.addEventListener('click', () => {
        const vehicle = currentVehicles.find(item => item.id === button.dataset.editVehicle);
        if (vehicle) openVehicleEditor(vehicle);
      });
    });
    list.querySelectorAll('[data-archive-vehicle]').forEach(button => {
      button.addEventListener('click', () => archiveVehicle(button.dataset.archiveVehicle));
    });
  }

  async function loadVehicles(clientId) {
    currentClientId = clientId;
    ensureStyles();
    ensureVehicleSection();
    const list = document.getElementById('vehicle-list');
    if (!list) return;
    list.innerHTML = '<div class="empty-small">Загружаю автомобили…</div>';
    try {
      const response = await fetch(`/api/clients/${clientId}/vehicles`);
      if (!response.ok) throw new Error();
      renderVehicles(await response.json());
    } catch {
      list.innerHTML = '<div class="form-error">Не удалось загрузить автомобили.</div>';
    }
  }

  function ensureEditor() {
    if (document.getElementById('vehicle-edit-modal')) return;
    const modal = document.createElement('div');
    modal.id = 'vehicle-edit-modal';
    modal.className = 'modal-backdrop vehicle-edit-modal';
    modal.hidden = true;
    modal.innerHTML = '<div class="modal" role="dialog" aria-modal="true" aria-labelledby="vehicle-edit-title"><div class="modal-header"><div><h2 id="vehicle-edit-title">Автомобиль</h2><p>Данные можно использовать повторно при страховании.</p></div><button class="icon-button" type="button" data-close-vehicle aria-label="Закрыть">×</button></div><form id="vehicle-edit-form" class="client-form vehicle-edit-form"><section class="form-section"><div class="form-grid"><label>Марка<input name="make" maxlength="100" placeholder="Toyota"></label><label>Модель<input name="model" maxlength="100" placeholder="Camry"></label><label>Год выпуска<input name="year" type="number" min="1900" max="2100" inputmode="numeric"></label><label>Госномер<input name="registration_number" maxlength="20" placeholder="А123ВС777"></label><label>VIN<input name="vin" maxlength="17" placeholder="если есть, 17 символов"></label><label>Номер кузова<input name="body_number" maxlength="50"></label><label>Номер шасси<input name="chassis_number" maxlength="50"></label><label>Тип паспорта<select name="pts_type"><option value="">Не указан</option><option value="pts">ПТС</option><option value="epts">ЭПТС</option></select></label><label>Номер ПТС / ЭПТС<input name="pts_number" maxlength="50"></label><label>СТС<input name="sts_number" maxlength="50"></label></div></section><section class="form-section"><label>Комментарий<textarea name="comment" rows="3"></textarea></label></section><div id="vehicle-edit-error" class="form-error" hidden></div><div class="modal-actions"><button class="button button-secondary" type="button" data-close-vehicle>Отмена</button><button class="button button-primary" type="submit">Сохранить</button></div></form></div>';
    document.body.appendChild(modal);
    modal.addEventListener('click', event => {
      if (event.target === modal || event.target.closest('[data-close-vehicle]')) closeEditor();
    });
    modal.querySelector('input[name="vin"]').addEventListener('input', event => {
      event.target.value = event.target.value.toUpperCase().replace(/[^A-HJ-NPR-Z0-9]/g, '').slice(0, 17);
    });
    modal.querySelector('input[name="registration_number"]').addEventListener('input', event => {
      event.target.value = event.target.value.toUpperCase();
    });
    modal.querySelector('#vehicle-edit-form').addEventListener('submit', saveVehicle);
  }

  function openVehicleEditor(vehicle = null) {
    if (!currentClientId) return;
    ensureEditor();
    editingVehicleId = vehicle?.id || null;
    const modal = document.getElementById('vehicle-edit-modal');
    const form = document.getElementById('vehicle-edit-form');
    const error = document.getElementById('vehicle-edit-error');
    document.getElementById('vehicle-edit-title').textContent = vehicle ? 'Редактирование автомобиля' : 'Новый автомобиль';
    error.hidden = true;
    form.elements.make.value = vehicle?.make || '';
    form.elements.model.value = vehicle?.model || '';
    form.elements.year.value = vehicle?.year || '';
    form.elements.registration_number.value = vehicle?.registration_number || '';
    form.elements.vin.value = vehicle?.vin || '';
    form.elements.body_number.value = vehicle?.body_number || '';
    form.elements.chassis_number.value = vehicle?.chassis_number || '';
    form.elements.pts_type.value = vehicle?.pts_type || '';
    form.elements.pts_number.value = vehicle?.pts_number || '';
    form.elements.sts_number.value = vehicle?.sts_number || '';
    form.elements.comment.value = vehicle?.comment || '';
    modal.hidden = false;
    setTimeout(() => form.elements.make.focus(), 0);
  }

  function closeEditor() {
    const modal = document.getElementById('vehicle-edit-modal');
    if (modal) modal.hidden = true;
    editingVehicleId = null;
  }

  async function saveVehicle(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const error = document.getElementById('vehicle-edit-error');
    error.hidden = true;
    const payload = {
      make: form.elements.make.value.trim() || null,
      model: form.elements.model.value.trim() || null,
      year: form.elements.year.value ? Number(form.elements.year.value) : null,
      registration_number: form.elements.registration_number.value.trim() || null,
      vin: form.elements.vin.value.trim() || null,
      body_number: form.elements.body_number.value.trim() || null,
      chassis_number: form.elements.chassis_number.value.trim() || null,
      pts_type: form.elements.pts_type.value || null,
      pts_number: form.elements.pts_number.value.trim() || null,
      sts_number: form.elements.sts_number.value.trim() || null,
      comment: form.elements.comment.value.trim() || null,
    };
    if (!payload.make && !payload.model && !payload.registration_number && !payload.vin && !payload.body_number && !payload.chassis_number) {
      error.textContent = 'Укажите хотя бы марку/модель, госномер, VIN, номер кузова или номер шасси.';
      error.hidden = false;
      return;
    }
    try {
      const url = editingVehicleId ? `/api/vehicles/${editingVehicleId}` : `/api/clients/${currentClientId}/vehicles`;
      const method = editingVehicleId ? 'PUT' : 'POST';
      const response = await fetch(url, { method, headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload) });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(Array.isArray(result.detail) ? result.detail.map(item => item.msg).join('; ') : (result.detail || 'Не удалось сохранить автомобиль.'));
      }
      const wasEditing = Boolean(editingVehicleId);
      closeEditor();
      showToast(wasEditing ? 'Автомобиль изменён.' : 'Автомобиль добавлен.');
      await loadVehicles(currentClientId);
    } catch (errorObject) {
      error.textContent = errorObject.message || 'Не удалось сохранить автомобиль.';
      error.hidden = false;
    }
  }

  async function archiveVehicle(vehicleId) {
    const vehicle = currentVehicles.find(item => item.id === vehicleId);
    const label = vehicle ? vehicleTitle(vehicle) : 'автомобиль';
    if (!window.confirm(`Удалить «${label}» из карточки клиента?`)) return;
    try {
      const response = await fetch(`/api/vehicles/${vehicleId}`, { method: 'DELETE' });
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || 'Не удалось удалить автомобиль.');
      }
      showToast('Автомобиль удалён.');
      await loadVehicles(currentClientId);
    } catch (error) {
      showToast(error.message || 'Не удалось удалить автомобиль.');
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    const baseOpenClient = window.openClient;
    if (typeof baseOpenClient !== 'function') return;
    window.openClient = async clientId => {
      await baseOpenClient(clientId);
      await loadVehicles(clientId);
    };
    ensureStyles();
  });
})();
