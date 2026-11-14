// Adapter for the Pampadu agents' cabinet (aggregator), OSAGO form:
//   https://agents.pampadu.ru/app/insurance/osago/form
// Written from a field list of that page (no access to the live site), so it is cautious:
//  - it only FILLS the form; it never presses «Проверить» or «Рассчитать» — the agent does;
//  - anything it cannot fill is listed in a banner on the page instead of being guessed;
//  - result collection is not implemented yet (needs the structure of the results page).
// Pure data mapping (`pampaduBuildPlan`) is separated from DOM work (`pampaduFillForm`) for testing.
(function (root) {
  const ORIGIN = 'https://agents.pampadu.ru';
  const FORM_PATH = '/app/insurance/osago/form';

  // ---------- pure mapping: CRM snapshot -> what to type where ----------
  function ruDate(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
    return m ? m[3] + '.' + m[2] + '.' + m[1] : '';
  }

  function joinNonEmpty(parts) {
    return parts.filter(Boolean).join(' ');
  }

  const PURPOSES = {
    personal: 'Личная', taxi: 'Такси', training: 'Учебная езда', rental: 'Прокат',
    passenger_transport: 'Перевозка пассажиров', dangerous_goods: 'Опасные грузы',
    road_special: 'Дорожные', emergency_utility: 'Экстренные', other: 'Прочее',
  };

  function personPlan(client) {
    if (!client) return null;
    const name = client.name || {};
    const id = client.identity || {};
    const address = (client.addresses || []).find(a => a.is_current) || (client.addresses || [])[0];
    const license = (client.driver_licenses || []).find(l => l.is_current) || (client.driver_licenses || [])[0];
    const categories = (license && license.categories) || [];
    const b = categories.find(c => c.category === 'B') || categories[0];
    return {
      clientId: client.client_id,
      gender: name.gender === 'F' || name.gender === 'female' ? 'ЖЕН' : (name.gender ? 'МУЖ' : null),
      lastName: name.last_name || '', firstName: name.first_name || '', middleName: name.middle_name || '',
      birthDate: ruDate(name.birth_date),
      passport: joinNonEmpty([id.passport_series, id.passport_number]),
      passportDate: ruDate(id.passport_issue_date),
      address: address ? address.full_address || '' : '',
      license: license ? joinNonEmpty([license.series, license.number]) : '',
      licenseDate: license ? ruDate(license.issue_date) : '',
      experienceStart: b ? ruDate(b.experience_start_date) : '',
    };
  }

  function pampaduBuildPlan(data) {
    const request = (data && data.request) || {};
    const product = request.product_data_json || {};
    const participants = (data && data.participants) || [];
    const byRole = role => participants.filter(p => p.role === role).map(p => p.client);
    const primary = data && data.primary_client;
    const holder = personPlan(byRole('policyholder')[0] || primary);
    const owner = personPlan(byRole('owner')[0] || (byRole('policyholder')[0] || primary));
    const unlimited = product.driver_admission === 'unlimited';
    const drivers = unlimited ? [] : byRole('driver').map(personPlan);
    const vehicleLink = ((data && data.insured_objects) || [])[0];
    const v = (vehicleLink && vehicleLink.vehicle) || {};
    const contacts = (holder && primary && primary.contacts) || [];
    const phone = product.insurance_phone || (contacts.find(c => c.type === 'phone') || {}).value || '';
    const email = product.insurance_email || (contacts.find(c => c.type === 'email') || {}).value || '';
    const sameAs = (a, b) => Boolean(a && b && a.clientId === b.clientId);
    return {
      params: {
        ownerStatus: primary && primary.client_type === 'organization' ? 'Юридическое лицо' : 'Физическое лицо',
        category: v.vehicle_category || '',
        purpose: PURPOSES[product.usage_purpose] || '',
        startDate: ruDate(request.start_date),
        trailer: Boolean(product.trailer),
      },
      vehicle: {
        make: v.make || '', model: v.model || '', year: v.year ? String(v.year) : '',
        vin: v.vin || '', plate: v.registration_number || '',
        stsNumber: joinNonEmpty([v.sts_series, v.sts_number]), stsDate: ruDate(v.sts_issue_date),
      },
      holder,
      owner,
      ownerIsHolder: sameAs(holder, owner),
      holderIsDriver: !unlimited && drivers.some(d => sameAs(holder, d)),
      drivers: drivers.filter(d => !sameAs(holder, d)),
      unlimited,
      contacts: { phone, email },
    };
  }

  // ---------- DOM helpers ----------
  const LOOKALIKE = { A: 'А', B: 'В', C: 'С', E: 'Е', H: 'Н', K: 'К', M: 'М', O: 'О', P: 'Р', T: 'Т', X: 'Х', Y: 'У' };
  function norm(text) {
    return String(text || '').replace(/\s+/g, ' ').trim().replace(/[A-Z]/g, ch => LOOKALIKE[ch] || ch).toLowerCase();
  }
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

  function labelOf(doc, field) {
    if (field.id) {
      const explicit = doc.querySelector('label[for="' + field.id.replace(/"/g, '') + '"]');
      if (explicit) return norm(explicit.textContent);
    }
    const wrapping = field.closest('label');
    return wrapping ? norm(wrapping.textContent) : '';
  }

  function findFields(doc, scope, label) {
    const wanted = norm(label);
    return Array.from(scope.querySelectorAll('input, textarea')).filter(f => labelOf(doc, f) === wanted);
  }

  function setText(field, value) {
    const proto = field.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(field, value);
    field.dispatchEvent(new Event('input', { bubbles: true }));
    field.dispatchEvent(new Event('change', { bubbles: true }));
    field.dispatchEvent(new Event('blur', { bubbles: true }));
  }

  async function pickOption(doc, field, text) {
    field.focus();
    field.click();
    setText(field, text);
    for (let i = 0; i < 12; i += 1) {
      await sleep(150);
      const options = Array.from(doc.querySelectorAll('[role="option"], .v-list-item'))
        .filter(o => o.offsetParent !== null);
      const match = options.find(o => norm(o.textContent).includes(norm(text))) || null;
      if (match) { match.click(); await sleep(150); return true; }
    }
    return false;
  }

  function clickButton(doc, scope, label, index) {
    const buttons = Array.from(scope.querySelectorAll('button')).filter(b => norm(b.textContent) === norm(label));
    const button = buttons[index || 0];
    if (button) button.click();
    return Boolean(button);
  }

  function setChecked(field, wanted) {
    if (field.checked !== wanted) field.click();
  }

  // The block of one person: the widest ancestor that still holds only this surname field.
  function personBlock(doc, surnameField) {
    const all = findFields(doc, doc, 'Фамилия');
    let node = surnameField;
    while (node.parentElement && node.parentElement !== doc.body) {
      const parent = node.parentElement;
      if (all.filter(f => parent.contains(f)).length > 1) break;
      node = parent;
    }
    return node;
  }

  function showBanner(doc, missing) {
    const old = doc.getElementById('autoinsurer-banner');
    if (old) old.remove();
    const banner = doc.createElement('div');
    banner.id = 'autoinsurer-banner';
    banner.style.cssText = 'position:fixed;z-index:99999;top:8px;right:8px;max-width:360px;padding:10px 12px;background:#fff8e1;border:1px solid #f0b429;border-radius:8px;font:13px system-ui,sans-serif;color:#222;box-shadow:0 2px 8px rgba(0,0,0,.2)';
    const title = doc.createElement('b');
    title.textContent = 'AutoInsurer: форма заполнена. ';
    banner.append(title, doc.createTextNode('Проверьте данные, нажмите «Проверить» и «Рассчитать» сами.'));
    if (missing.length) {
      const list = doc.createElement('div');
      list.style.marginTop = '6px';
      list.textContent = 'Не удалось заполнить: ' + missing.join('; ') + '.';
      banner.append(list);
    }
    const close = doc.createElement('button');
    close.type = 'button'; close.textContent = '×'; close.style.cssText = 'position:absolute;top:2px;right:6px;border:0;background:none;cursor:pointer';
    close.addEventListener('click', () => banner.remove());
    banner.append(close);
    doc.body.append(banner);
  }

  async function waitForForm(doc, seconds) {
    for (let i = 0; i < seconds * 4; i += 1) {
      if (findFields(doc, doc, 'Фамилия').length) return true;
      await sleep(250);
    }
    return false;
  }

  async function fillPerson(doc, block, person, kind, missing) {
    const set = (label, value, what) => {
      if (!value) { if (what) missing.push(what); return; }
      const field = findFields(doc, block, label)[0];
      if (!field) { missing.push(what || label); return; }
      setText(field, value);
    };
    const who = kind + ' ' + (person.lastName || '');
    if (person.gender) clickButton(doc, block, person.gender, 0);
    set('Фамилия', person.lastName, who + ': фамилия');
    set('Имя', person.firstName, who + ': имя');
    if (person.middleName) set('Отчество', person.middleName);
    else findFields(doc, block, 'Нет отчества').slice(0, 1).forEach(f => setChecked(f, true));
    set('Дата рождения', person.birthDate, who + ': дата рождения');
    if (kind === 'Водитель') {
      const docField = findFields(doc, block, 'Документ')[0];
      if (docField) await pickOption(doc, docField, 'Водительское удостоверение РФ');
      set('Серия и номер ВУ', person.license, who + ': серия и номер ВУ');
      set('Дата выдачи ВУ', person.licenseDate, who + ': дата выдачи ВУ');
      set('Дата начала стажа', person.experienceStart, who + ': дата начала стажа');
    } else {
      const idField = findFields(doc, block, 'Удостоверение личности')[0];
      if (idField) await pickOption(doc, idField, 'Паспорт РФ');
      set('Серия и номер паспорта', person.passport, who + ': паспорт');
      set('Дата выдачи', person.passportDate, who + ': дата выдачи паспорта');
      const address = findFields(doc, block, 'Адрес регистрации до квартиры/дома')[0];
      if (address && person.address) {
        if (!(await pickOption(doc, address, person.address))) missing.push(who + ': адрес (выберите из подсказок)');
      } else if (!person.address) missing.push(who + ': адрес регистрации');
    }
  }

  async function pampaduFillForm(data, doc) {
    doc = doc || document;
    const plan = pampaduBuildPlan(data);
    const missing = [];
    if (!(await waitForForm(doc, 20))) throw new Error('Форма ОСАГО не открылась. Войдите в кабинет и откройте «Новый полис».');

    const pick = async (label, value, what) => {
      const field = findFields(doc, doc, label)[0];
      if (!field || !value) { if (what) missing.push(what); return; }
      if (!(await pickOption(doc, field, value))) missing.push(what || label);
    };
    const text = (label, value, what) => {
      const field = findFields(doc, doc, label)[0];
      if (!field || !value) { if (what) missing.push(what); return; }
      setText(field, value);
    };

    await pick('Статус собственника', plan.params.ownerStatus, 'статус собственника');
    await pick('Категория авто', plan.params.category, 'категория авто');
    await pick('Цель использования', plan.params.purpose, 'цель использования');
    text('Дата начала действия', plan.params.startDate, 'дата начала действия');
    findFields(doc, doc, 'Есть прицеп').forEach(f => setChecked(f, plan.params.trailer));

    await pick('Марка', plan.vehicle.make, 'марка');
    await pick('Модель', plan.vehicle.model, 'модель');
    text('Год выпуска', plan.vehicle.year, 'год выпуска');
    missing.push('мощность двигателя (её нет в CRM)');
    if (plan.vehicle.vin) {
      await pick('Идентификатор', 'VIN', null);
      text('Введите VIN', plan.vehicle.vin, 'VIN');
    } else missing.push('VIN');
    await pick('Регистрационный документ', 'СТС', null);
    text('Серия и номер СТС', plan.vehicle.stsNumber, 'серия и номер СТС');
    text('Дата выдачи СТС', plan.vehicle.stsDate, 'дата выдачи СТС');

    // Toggles first: the page adds/removes person blocks when they change.
    findFields(doc, doc, 'Он же собственник').forEach(f => setChecked(f, plan.ownerIsHolder));
    findFields(doc, doc, 'Он же водитель').forEach(f => setChecked(f, plan.holderIsDriver));
    findFields(doc, doc, 'Мультидрайв').forEach(f => setChecked(f, plan.unlimited));
    await sleep(500);

    let blocks = findFields(doc, doc, 'Фамилия').map(f => personBlock(doc, f));
    let next = 0;
    if (plan.holder && blocks[next]) await fillPerson(doc, blocks[next++], plan.holder, 'Страхователь', missing);
    if (!plan.ownerIsHolder && plan.owner && blocks[next]) await fillPerson(doc, blocks[next++], plan.owner, 'Собственник', missing);
    if (plan.holderIsDriver && plan.holder) { /* the policyholder is the driver: the page reuses their data */ }
    for (let i = 0; i < plan.drivers.length; i += 1) {
      blocks = findFields(doc, doc, 'Фамилия').map(f => personBlock(doc, f));
      if (!blocks[next]) {
        if (!clickButton(doc, doc, 'Добавить водителя', 0)) { missing.push('водитель ' + plan.drivers[i].lastName + ' (нет кнопки «Добавить водителя»)'); continue; }
        await sleep(500);
        blocks = findFields(doc, doc, 'Фамилия').map(f => personBlock(doc, f));
      }
      if (blocks[next]) await fillPerson(doc, blocks[next++], plan.drivers[i], 'Водитель', missing);
      else missing.push('водитель ' + plan.drivers[i].lastName);
    }

    text('Tелефон', plan.contacts.phone.replace(/\D/g, '').replace(/^[78]/, ''), 'телефон');
    text('E-mail', plan.contacts.email, null);
    showBanner(doc, missing);
    return { missing };
  }

  root.pampaduBuildPlan = pampaduBuildPlan;
  root.pampaduFillForm = pampaduFillForm;
  root.registerAdapter({
    code: 'pampadu',
    title: 'Пампаду — ОСАГО (заполнение формы)',
    providerType: 'aggregator',
    origin: ORIGIN,
    startUrl: ORIGIN + FORM_PATH,
    collectsResults: false,
    defaultSelected: false, // owner decision 2026-11-14: parked in favour of НЭП (elpolis.js)
    matches: url => url.startsWith(ORIGIN + FORM_PATH),
    fill: data => pampaduFillForm(data, document),
  });
})(typeof self !== 'undefined' ? self : globalThis);
