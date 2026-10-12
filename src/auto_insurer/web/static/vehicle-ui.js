(() => {
  let currentClientId = null;
  let editingVehicleId = null;
  let currentVehicles = [];
  let vehicleCatalog = null;
  let vehicleCatalogPromise = null;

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

  async function loadVehicleCatalog() {
    if (vehicleCatalog) return vehicleCatalog;
    if (vehicleCatalogPromise) return vehicleCatalogPromise;
    vehicleCatalogPromise = fetch('/api/vehicle-catalog')
      .then(async response => {
        const result = await response.json().catch(() => []);
        if (!response.ok) throw new Error(result.detail || 'Не удалось загрузить каталог.');
        return result;
      })
      .then(result => {
        vehicleCatalog = Array.isArray(result) ? result : [];
        return vehicleCatalog;
      })
      .catch(() => null)
      .finally(() => {
        vehicleCatalogPromise = null;
      });
    return vehicleCatalogPromise;
  }

  function normalizeCatalogValue(value) {
    return String(value || '').trim().toLocaleLowerCase('ru-RU');
  }

  function uniqueCatalogOptions(values) {
    return [...new Map(
      values.filter(Boolean).map(value => [normalizeCatalogValue(value), value])
    ).entries()].map(([, value]) => value);
  }

  function renderCatalogOptions(form) {
    if (!vehicleCatalog) return;
    const makeInput = form.elements.make;
    const modelInput = form.elements.model;
    const makeList = form.querySelector('#vehicle-make-options');
    const modelList = form.querySelector('#vehicle-model-options');
    if (!makeList || !modelList) return;

    const makeOptions = [];
    vehicleCatalog.forEach(mark => {
      if (mark.cyrillic_name) makeOptions.push(mark.cyrillic_name);
      if (mark.name) makeOptions.push(mark.name);
    });
    makeList.innerHTML = uniqueCatalogOptions(makeOptions)
      .map(value => '<option value="' + escapeHtml(value) + '"></option>')
      .join('');

    const makeValue = normalizeCatalogValue(makeInput.value);
    const mark = vehicleCatalog.find(item =>
      [item.name, item.cyrillic_name].some(value => normalizeCatalogValue(value) === makeValue)
    );
    const modelOptions = mark ? mark.models.flatMap(item =>
      item.cyrillic_name ? [item.cyrillic_name, item.name] : [item.name]
    ) : [];
    modelList.innerHTML = uniqueCatalogOptions(modelOptions)
      .map(value => '<option value="' + escapeHtml(value) + '"></option>')
      .join('');
  }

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
      .vehicle-edit-form input,.vehicle-edit-form textarea{width:100%}.vehicle-edit-form .form-grid>label{align-content:start}
      .vehicle-section-actions{display:flex;gap:8px;flex-direction:column;align-items:stretch;width:184px;min-width:184px}.vehicle-section-actions .button{width:184px!important;min-width:184px;height:42px;min-height:42px;display:inline-flex;align-items:center;justify-content:center;text-align:center;line-height:1.25;padding:8px 10px}.vehicle-registration-flag{grid-column:1/-1;min-height:38px}
      .vehicle-association{font-size:12px;color:#718096;margin-top:5px}
      .vehicle-link-modal .modal{max-width:760px}.vehicle-link-form{padding:0 25px 25px}
      .vehicle-search-results{display:grid;gap:8px;margin-top:12px}
      .vehicle-search-item{display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px}
      .vehicle-search-main{flex:1;min-width:0}.vehicle-search-title{font-weight:600}.vehicle-search-meta{font-size:12px;color:#718096;margin-top:4px}
      .vehicle-search-actions{display:flex;gap:6px}
      @media(max-width:600px){.vehicle-edit-form .form-grid{grid-template-columns:1fr}.vehicle-search-item{align-items:flex-start;flex-direction:column}.vehicle-search-actions{width:100%;justify-content:flex-end}}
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
    section.innerHTML = '<div class="section-title-row"><div><div class="section-title">Автомобили</div><div class="vehicle-hint">Собственные и связанные автомобили клиента. Один автомобиль может быть связан с несколькими карточками. Эта связь не меняет юридического собственника — он указывается отдельно в заявке.</div></div><div class="vehicle-section-actions"><button class="button button-secondary" type="button" data-link-vehicle>Связать существующий</button><button class="button button-secondary" type="button" data-add-vehicle>+ Автомобиль</button></div></div><div id="vehicle-list" class="vehicle-list"><div class="vehicle-empty">Загрузите карточку клиента.</div></div>';
    relationships.insertAdjacentElement('afterend', section);
    section.querySelector('[data-add-vehicle]').addEventListener('click', () => openVehicleEditor());
    section.querySelector('[data-link-vehicle]').addEventListener('click', () => openVehicleLinker());
  }

  function vehicleTitle(vehicle) {
    const title = [vehicle.make, vehicle.model].filter(Boolean).join(' ').trim();
    return title || 'Автомобиль';
  }

  function vehicleMeta(vehicle) {
    const first = [
      vehicle.year ? String(vehicle.year) : '',
      vehicle.vehicle_category ? 'категория ' + vehicle.vehicle_category : '',
      vehicle.registration_number ? 'госномер ' + vehicle.registration_number : '',
      vehicle.vin ? 'VIN ' + vehicle.vin : '',
      vehicle.body_number ? 'кузов ' + vehicle.body_number : '',
      vehicle.chassis_number ? 'шасси ' + vehicle.chassis_number : '',
    ].filter(Boolean).join(' · ');
    const second = [
      vehicle.pts_number ? (vehicle.special_document_mode ? (vehicle.special_document_type === 'psm' ? 'ПСМ ' : 'Иностр. ТС ') : (vehicle.pts_type === 'epts' ? 'ЭПТС ' : 'ПТС ') + (vehicle.pts_series ? vehicle.pts_series + ' ' : '')) + vehicle.pts_number + (vehicle.pts_issue_date ? ' от ' + new Date(vehicle.pts_issue_date + 'T00:00:00').toLocaleDateString('ru-RU') : '') : '',
      vehicle.sts_number ? 'СТС ' + (vehicle.sts_series ? vehicle.sts_series + ' ' : '') + vehicle.sts_number + (vehicle.sts_issue_date ? ' от ' + new Date(vehicle.sts_issue_date + 'T00:00:00').toLocaleDateString('ru-RU') : '') : '',
    ].filter(Boolean).join(' · ');
    return [first, second].filter(Boolean).join('\n');
  }

  function renderVehicles(vehicles) {
    currentVehicles = vehicles || [];
    const list = document.getElementById('vehicle-list');
    if (!list) return;
    if (!currentVehicles.length) {
      list.innerHTML = '<div class="vehicle-empty">У клиента пока нет доступных автомобилей. Добавьте новый или свяжите существующий.</div>';
      return;
    }
    list.innerHTML = currentVehicles.map(vehicle => {
      const related = vehicle.association_type === 'related';
      const association = related
        ? '<div class="vehicle-association">Связано через: ' + escapeHtml(vehicle.association_client_name || 'другого клиента') + '</div>'
        : '<div class="vehicle-association">Связано с этой карточкой напрямую</div>';
      const actions = related
        ? '<button class="button button-secondary" type="button" data-link-client-vehicle="' + vehicle.id + '">Связать с этой карточкой</button>'
        : '<button class="button button-secondary" type="button" data-edit-vehicle="' + vehicle.id + '">Изменить</button><button class="button button-secondary" type="button" data-unlink-vehicle="' + vehicle.id + '">Отвязать</button>';
      return '<div class="vehicle-item" data-vehicle-id="' + vehicle.id + '">' +
        '<div class="vehicle-main">' +
        '<div class="vehicle-title">' + escapeHtml(vehicleTitle(vehicle)) + '</div>' +
        '<div class="vehicle-meta">' + escapeHtml(vehicleMeta(vehicle) || 'Данные не заполнены') + '</div>' +
        association +
        '</div><div class="vehicle-actions">' + actions + '</div></div>';
    }).join('');
    list.querySelectorAll('[data-edit-vehicle]').forEach(button => {
      button.addEventListener('click', () => {
        const vehicle = currentVehicles.find(item => item.id === button.dataset.editVehicle);
        if (vehicle) openVehicleEditor(vehicle);
      });
    });
    list.querySelectorAll('[data-unlink-vehicle]').forEach(button => {
      button.addEventListener('click', () => unlinkVehicle(button.dataset.unlinkVehicle));
    });
    list.querySelectorAll('[data-link-client-vehicle]').forEach(button => {
      button.addEventListener('click', () => linkVehicle(button.dataset.linkClientVehicle));
    });
  }

  async function loadVehicles(clientId) {
    currentClientId = clientId;
    ensureStyles();
    ensureVehicleSection();
    const list = document.getElementById('vehicle-list');
    if (!list) return false;
    list.innerHTML = '<div class="empty-small">Загружаю автомобили…</div>';
    try {
      const response = await fetch(`/api/clients/${clientId}/vehicles`);
      const result = await response.json().catch(() => []);
      if (!response.ok) {
        throw new Error(result.detail || 'Не удалось загрузить автомобили.');
      }
      renderVehicles(result);
      return true;
    } catch (error) {
      list.innerHTML = '<div class="form-error">' + escapeHtml(error.message || 'Не удалось загрузить автомобили.') + '</div>';
      return false;
    }
  }

  function ensureLinkModal() {
    if (document.getElementById('vehicle-link-modal')) return;
    const modal = document.createElement('div');
    modal.id = 'vehicle-link-modal';
    modal.className = 'modal-backdrop vehicle-link-modal';
    modal.hidden = true;
    modal.innerHTML =
      '<div class="modal" role="dialog" aria-modal="true" aria-labelledby="vehicle-link-title">' +
      '<div class="modal-header"><div><h2 id="vehicle-link-title">Связать существующий автомобиль</h2>' +
      '<p>Автомобиль останется одной общей записью и появится в карточке клиента.</p></div>' +
      '<button class="icon-button" type="button" data-close-vehicle-link aria-label="Закрыть">×</button></div>' +
      '<form id="vehicle-link-form" class="client-form vehicle-link-form">' +
      '<label>Поиск по марке, модели, госномеру, VIN, кузову или шасси' +
      '<input id="vehicle-link-search" type="search" autocomplete="off" placeholder="Например, А123ВС777 или Camry" minlength="2"></label>' +
      '<div id="vehicle-link-results" class="vehicle-search-results"><div class="vehicle-empty">Введите минимум 2 символа.</div></div>' +
      '<div class="modal-actions"><button class="button button-secondary" type="button" data-close-vehicle-link>Закрыть</button></div>' +
      '</form></div>';
    document.body.appendChild(modal);

    modal.addEventListener('click', event => {
      if (event.target === modal || event.target.closest('[data-close-vehicle-link]')) {
        modal.hidden = true;
      }
    });

    const form = modal.querySelector('#vehicle-link-form');
    const input = modal.querySelector('#vehicle-link-search');
    let timer = null;
    input.addEventListener('input', () => {
      clearTimeout(timer);
      const query = input.value.trim();
      if (query.length < 2) {
        modal.querySelector('#vehicle-link-results').innerHTML =
          '<div class="vehicle-empty">Введите минимум 2 символа.</div>';
        return;
      }
      const results = modal.querySelector('#vehicle-link-results');
      results.innerHTML = '<div class="vehicle-empty">Ищу…</div>';
      timer = setTimeout(() => searchAndRenderVehicles(query), 180);
    });
    form.addEventListener('submit', event => event.preventDefault());
  }

  async function searchAndRenderVehicles(query) {
    const modal = document.getElementById('vehicle-link-modal');
    const results = modal.querySelector('#vehicle-link-results');
    try {
      const response = await fetch('/api/vehicles/search?q=' + encodeURIComponent(query));
      const data = await response.json().catch(() => []);
      if (!response.ok) throw new Error(data.detail || 'Не удалось выполнить поиск.');
      if (!data.length) {
        results.innerHTML = '<div class="vehicle-empty">Ничего не найдено.</div>';
        return;
      }
      const alreadyLinked = new Set(currentVehicles.filter(item => item.association_type === 'direct').map(item => item.id));
      results.innerHTML = data.map(item =>
        '<div class="vehicle-search-item">' +
        '<div class="vehicle-search-main"><div class="vehicle-search-title">' + escapeHtml(item.title) + '</div>' +
        '<div class="vehicle-search-meta">' + escapeHtml(item.details) + '</div>' +
        '<div class="vehicle-association">' + escapeHtml(item.associated_client_names.length
          ? 'Связано с: ' + item.associated_client_names.join(', ')
          : 'Пока ни с кем не связано') + '</div></div>' +
        '<div class="vehicle-search-actions">' +
        (alreadyLinked.has(item.id)
          ? '<span class="muted">Уже связано</span>'
          : '<button class="button button-secondary" type="button" data-link-search-vehicle="' + item.id + '">Связать</button>') +
        '</div></div>'
      ).join('');
      results.querySelectorAll('[data-link-search-vehicle]').forEach(button => {
        button.addEventListener('click', () => linkVehicle(button.dataset.linkSearchVehicle));
      });
    } catch (error) {
      results.innerHTML = '<div class="form-error">' + escapeHtml(error.message || 'Не удалось выполнить поиск.') + '</div>';
    }
  }

  async function linkVehicle(vehicleId) {
    try {
      const response = await fetch('/api/clients/' + currentClientId + '/vehicles/' + vehicleId + '/link', {method:'POST'});
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось связать автомобиль.');
      document.getElementById('vehicle-link-modal').hidden = true;
      await loadVehicles(currentClientId);
      showToast('Автомобиль связан с карточкой клиента.');
    } catch (error) {
      showToast(error.message || 'Не удалось связать автомобиль.');
    }
  }

  async function unlinkVehicle(vehicleId) {
    if (!window.confirm('Отвязать автомобиль от этой карточки клиента? Сам автомобиль и связи с другими клиентами сохранятся.')) return;
    try {
      const response = await fetch('/api/clients/' + currentClientId + '/vehicles/' + vehicleId + '/link', {method:'DELETE'});
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || 'Не удалось отвязать автомобиль.');
      }
      await loadVehicles(currentClientId);
      showToast('Автомобиль отвязан от карточки клиента.');
    } catch (error) {
      showToast(error.message || 'Не удалось отвязать автомобиль.');
    }
  }

  function openVehicleLinker() {
    if (!currentClientId) return;
    ensureLinkModal();
    const modal = document.getElementById('vehicle-link-modal');
    modal.hidden = false;
    const input = modal.querySelector('#vehicle-link-search');
    input.value = '';
    modal.querySelector('#vehicle-link-results').innerHTML =
      '<div class="vehicle-empty">Введите минимум 2 символа.</div>';
    setTimeout(() => input.focus(), 0);
  }

  function formatDigits(value, maxLength) {
    return String(value || '').replace(/\D/g, '').slice(0, maxLength);
  }

  function formatPtsSeries(value) {
    const chars=String(value||'').toUpperCase().replace(/[^0-9А-ЯЁ]/g,'');
    let out='';
    for(const char of chars){
      if(out.length<2 && /[0-9]/.test(char)) out+=char;
      else if(out.length>=2 && /[А-ЯЁ]/.test(char)) out+=char;
      if(out.length>=4)break;
    }
    return out;
  }

  function formatStsSeries(value) {
    const chars=String(value||'').toUpperCase().replace(/[^0-9А-ЯЁ]/g,'');
    if(chars.length>=3 && /[А-ЯЁ]/.test(chars[2])){
      let out=chars.slice(0,2).replace(/\D/g,'');
      for(const char of chars.slice(2)){
        if(/[А-ЯЁ]/.test(char))out+=char;
        if(out.length>=4)break;
      }
      return out;
    }
    return chars.replace(/\D/g,'').slice(0,4);
  }

  function ensureEditor() {
    if (document.getElementById('vehicle-edit-modal')) return;
    const modal = document.createElement('div');
    modal.id = 'vehicle-edit-modal';
    modal.className = 'modal-backdrop vehicle-edit-modal';
    modal.hidden = true;
    modal.innerHTML = '<div class="modal" role="dialog" aria-modal="true" aria-labelledby="vehicle-edit-title"><div class="modal-header"><div><h2 id="vehicle-edit-title">Автомобиль</h2><p>Данные можно использовать повторно при страховании.</p></div><button class="icon-button" type="button" data-close-vehicle aria-label="Закрыть">×</button></div><form id="vehicle-edit-form" class="client-form vehicle-edit-form"><section class="form-section"><div class="form-grid"><label>Марка<input name="make" maxlength="100" list="vehicle-make-options" placeholder="Toyota"><datalist id="vehicle-make-options"></datalist><div class="field-hint" id="vehicle-catalog-status">Загрузка каталога марок…</div></label><label>Модель<input name="model" maxlength="100" list="vehicle-model-options" placeholder="Camry"><datalist id="vehicle-model-options"></datalist></label><label>Год выпуска<input name="year" type="number" min="1900" max="2100" inputmode="numeric"></label><label>Категория ТС<select name="vehicle_category" required><option value="">Выберите</option><option value="A">A — мотоциклы</option><option value="B">B — легковые</option><option value="C">C — грузовые</option><option value="D">D — автобусы</option></select></label><label class="checkbox-row vehicle-registration-flag"><input name="is_foreign_registered" type="checkbox"><span>ТС зарегистрировано в иностранном государстве</span></label><label>Госномер<input name="registration_number" maxlength="20" placeholder="А123ВС777"></label><label>VIN<input name="vin" maxlength="17" placeholder="если есть, 17 символов"></label><label>Номер кузова<input name="body_number" maxlength="50"></label><label>Номер шасси<input name="chassis_number" maxlength="50"></label></div></section><section class="form-section"><div class="section-title">Документы на ТС</div><label class="checkbox-row"><input name="special_document_mode" type="checkbox"><span class="checkbox-row-text">- ПСМ / иностранное ТС — не применять стандартные маски</span></label><div class="form-grid"><label class="standard-document-control">Тип документа<select name="pts_type"><option value="">Не указан</option><option value="pts">ПТС</option><option value="epts">ЭПТС</option></select></label><label class="special-document-control" hidden>Тип специального документа<select name="special_document_type"><option value="">Выберите</option><option value="psm">ПСМ</option><option value="foreign">Иностранное ТС</option></select></label><label><span data-pts-series-label>Серия ПТС</span><input name="pts_series" maxlength="4" placeholder="11АА"></label><label><span data-pts-number-label>Номер ПТС</span><input name="pts_number" maxlength="15" inputmode="numeric" placeholder="123456"></label><label><span data-pts-date-label>Дата выдачи</span><input name="pts_issue_date" type="date"></label><label><span>Серия СТС</span><input name="sts_series" maxlength="4" placeholder="1234 или 12АА"></label><label><span>Номер СТС</span><input name="sts_number" maxlength="6" inputmode="numeric" placeholder="123456"></label><label><span>Дата выдачи СТС</span><input name="sts_issue_date" type="date"></label></div></section><section class="form-section"><label>Комментарий<textarea name="comment" rows="3"></textarea></label></section><div id="vehicle-edit-error" class="form-error" hidden></div><div class="modal-actions"><button class="button button-secondary" type="button" data-close-vehicle>Отмена</button><button class="button button-primary" type="submit">Сохранить</button></div></form></div>';
    document.body.appendChild(modal);

    const form=modal.querySelector('#vehicle-edit-form');
    const specialCheckbox=form.elements.special_document_mode;
    const standardType=form.elements.pts_type;
    const specialType=form.elements.special_document_type;
    const ptsSeries=form.elements.pts_series;
    const ptsNumber=form.elements.pts_number;
    const ptsDate=form.elements.pts_issue_date;
    const stsSeries=form.elements.sts_series;
    const stsNumber=form.elements.sts_number;
    const stsDate=form.elements.sts_issue_date;
    const standardControl=modal.querySelector('.standard-document-control');
    const specialControl=modal.querySelector('.special-document-control');
    const seriesLabel=modal.querySelector('[data-pts-series-label]');
    const numberLabel=modal.querySelector('[data-pts-number-label]');
    const dateLabel=modal.querySelector('[data-pts-date-label]');

    function updateDocumentState(){
      const special=specialCheckbox.checked;
      standardControl.hidden=special;
      specialControl.hidden=!special;
      standardType.disabled=special;
      specialType.disabled=!special;

      ptsSeries.placeholder=special?'Серия документа':'11АА';
      ptsSeries.maxLength=special?50:4;
      ptsNumber.placeholder=special?'Номер документа':standardType.value==='epts'?'123456789012345':'123456';
      ptsNumber.maxLength=special?50:standardType.value==='epts'?15:6;
      ptsSeries.disabled=!special && standardType.value==='epts';
      ptsSeries.required=!special && standardType.value==='pts';
      ptsNumber.required=!special && Boolean(standardType.value);
      ptsDate.required=!special && Boolean(standardType.value);
      seriesLabel.textContent=special?'Серия документа':'Серия ПТС';
      numberLabel.textContent=special?'Номер документа':standardType.value==='epts'?'Номер ЭПТС':'Номер ПТС';

      if(special){
        ptsSeries.removeAttribute('pattern');
        ptsNumber.removeAttribute('pattern');
      }else if(standardType.value==='pts'){
        ptsSeries.pattern='\\d{2}[А-ЯЁ]{2}';
        ptsNumber.pattern='\\d{6}';
      }else if(standardType.value==='epts'){
        ptsNumber.pattern='\\d{15}';
        ptsSeries.removeAttribute('pattern');
      }else{
        ptsSeries.removeAttribute('pattern');
        ptsNumber.removeAttribute('pattern');
      }

      if(!special && standardType.value==='epts') ptsSeries.value='';
      const hasSts=Boolean(stsSeries.value || stsNumber.value || stsDate.value);
      stsSeries.required=hasSts;
      stsNumber.required=hasSts;
      stsDate.required=hasSts;
      if(special)stsSeries.removeAttribute('pattern'); else stsSeries.pattern='(?:\\d{4}|\\d{2}[А-ЯЁ]{2})';
      if(special)stsNumber.removeAttribute('pattern'); else stsNumber.pattern='\\d{6}';
    }

    standardType.addEventListener('change',updateDocumentState);
    specialCheckbox.addEventListener('change',updateDocumentState);
    ptsSeries.addEventListener('input',()=>{ptsSeries.value=specialCheckbox.checked?ptsSeries.value.slice(0,50):formatPtsSeries(ptsSeries.value); updateDocumentState();});
    ptsNumber.addEventListener('input',()=>{ptsNumber.value=specialCheckbox.checked?ptsNumber.value.slice(0,50):formatDigits(ptsNumber.value,standardType.value==='epts'?15:6);updateDocumentState();});
    stsSeries.addEventListener('input',()=>{stsSeries.value=specialCheckbox.checked?stsSeries.value.slice(0,20):formatStsSeries(stsSeries.value);updateDocumentState();});
    stsNumber.addEventListener('input',()=>{stsNumber.value=specialCheckbox.checked?stsNumber.value.slice(0,20):formatDigits(stsNumber.value,6);updateDocumentState();});
    [ptsDate,stsDate].forEach(input=>input.addEventListener('change',updateDocumentState));

    modal.addEventListener('click', event => {
      if (event.target === modal || event.target.closest('[data-close-vehicle]')) closeEditor();
    });
    modal.querySelector('input[name="vin"]').addEventListener('input', event => {
      event.target.value = event.target.value.toUpperCase().replace(/[^A-HJ-NPR-Z0-9]/g, '').slice(0, 17);
    });
    modal.querySelector('input[name="registration_number"]').addEventListener('input', event => {
      event.target.value = event.target.value
        .toUpperCase()
        .replace(/\s+/g, '')
        .replace(/[^0-9ABEKMHOPCTYXАВЕКМНОРСТУХ]/g, '')
        .slice(0, 20);
    });
    form.elements.make.addEventListener('input', () => renderCatalogOptions(form));
    form.addEventListener('submit', saveVehicle);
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
    form.elements.vehicle_category.value = vehicle?.vehicle_category || '';
    form.elements.is_foreign_registered.checked = Boolean(vehicle?.is_foreign_registered);
    form.elements.registration_number.value = vehicle?.registration_number || '';
    form.elements.vin.value = vehicle?.vin || '';
    form.elements.body_number.value = vehicle?.body_number || '';
    form.elements.chassis_number.value = vehicle?.chassis_number || '';
    form.elements.pts_type.value = vehicle?.pts_type || '';
    form.elements.special_document_mode.checked = Boolean(vehicle?.special_document_mode);
    form.elements.special_document_type.value = vehicle?.special_document_type || '';
    form.elements.pts_series.value = vehicle?.pts_series || '';
    form.elements.pts_number.value = vehicle?.pts_number || '';
    form.elements.pts_issue_date.value = vehicle?.pts_issue_date || '';
    form.elements.sts_series.value = vehicle?.sts_series || '';
    form.elements.sts_number.value = vehicle?.sts_number || '';
    form.elements.sts_issue_date.value = vehicle?.sts_issue_date || '';
    form.elements.pts_type.dispatchEvent(new Event('change'));
    form.elements.sts_number.value = vehicle?.sts_number || '';
    form.elements.comment.value = vehicle?.comment || '';
    modal.hidden = false;
    renderCatalogOptions(form);
    loadVehicleCatalog().then(catalog => {
      renderCatalogOptions(form);
      const status = document.getElementById('vehicle-catalog-status');
      if (status) status.textContent = catalog?.length
        ? 'Начните вводить марку — появятся варианты из каталога.'
        : 'Каталог сейчас недоступен. Марку и модель можно ввести вручную.';
    });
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
      vehicle_category: form.elements.vehicle_category.value || null,
      is_foreign_registered: form.elements.is_foreign_registered.checked,
      registration_number: form.elements.registration_number.value.trim() || null,
      vin: form.elements.vin.value.trim() || null,
      body_number: form.elements.body_number.value.trim() || null,
      chassis_number: form.elements.chassis_number.value.trim() || null,
      pts_type: form.elements.pts_type.value || null,
      special_document_mode: form.elements.special_document_mode.checked,
      special_document_type: form.elements.special_document_type.value || null,
      pts_series: form.elements.pts_series.value.trim() || null,
      pts_number: form.elements.pts_number.value.trim() || null,
      pts_issue_date: form.elements.pts_issue_date.value || null,
      sts_series: form.elements.sts_series.value.trim() || null,
      sts_number: form.elements.sts_number.value.trim() || null,
      sts_issue_date: form.elements.sts_issue_date.value || null,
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
      const loaded = await loadVehicles(currentClientId);
      if (!loaded) {
        throw new Error('Автомобиль сохранён, но список автомобилей не удалось обновить. Попробуйте обновить карточку клиента.');
      }
      closeEditor();
      showToast(wasEditing ? 'Автомобиль изменён.' : 'Автомобиль добавлен.');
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

  document.addEventListener('client-relationships-changed', () => {
    if (currentClientId) loadVehicles(currentClientId);
  });

  document.addEventListener('DOMContentLoaded', () => {
    const baseOpenClient = window.openClient;
    if (typeof baseOpenClient !== 'function') return;
    window.openClient = async clientId => {
      await baseOpenClient(clientId);
      await loadVehicles(clientId);
    };
    ensureStyles();
    loadVehicleCatalog();
  });
})();
