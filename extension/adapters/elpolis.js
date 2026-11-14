// Adapter for НЭП — «Настоящий Электронный Полис» agents' cabinet, OSAGO form:
//   https://el-polis.ru/agent#/product/osago
// Written from a structure dump of that page (stable field ids), not tested on the live site. Rules:
//  - it only FILLS the form; it never presses «Рассчитать», «Сохранить черновик», «Очистить»,
//    «Найти», «Автозаполнение полей» or «Проверить КБМ водителя» — the agent decides;
//  - the page keeps two copies of many fields (desktop + phone); the visible copy is used;
//  - anything it cannot fill is listed in a banner instead of being guessed;
//  - result collection is not implemented yet (needs the structure of the results page).
(function (root) {
  const ORIGIN = 'https://el-polis.ru';
  const START_URL = ORIGIN + '/agent#/product/osago';

  // ---------- pure mapping: CRM snapshot -> what to type where ----------
  function ruDate(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
    return m ? m[3] + '.' + m[2] + '.' + m[1] : '';
  }
  const join = parts => parts.filter(Boolean).join(' ');
  const PURPOSES = { personal: 'Личная', taxi: 'Такси' };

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
      gender: name.gender === 'F' || name.gender === 'female' ? 'Ж' : (name.gender ? 'М' : null),
      fio: join([name.last_name, name.first_name, name.middle_name]),
      lastName: name.last_name || '',
      birthDate: ruDate(name.birth_date),
      passport: join([id.passport_series, id.passport_number]),
      passportDate: ruDate(id.passport_issue_date),
      passportCode: id.passport_department_code || '',
      passportIssuedBy: id.passport_issued_by || '',
      address: address ? address.full_address || '' : '',
      license: license ? join([license.series, license.number]) : '',
      licenseDate: license ? ruDate(license.issue_date) : '',
      experienceStart: b ? ruDate(b.experience_start_date) : '',
    };
  }

  function elpolisBuildPlan(data) {
    const request = (data && data.request) || {};
    const product = request.product_data_json || {};
    const participants = (data && data.participants) || [];
    const byRole = role => participants.filter(p => p.role === role).map(p => p.client);
    const primary = data && data.primary_client;
    const holder = personPlan(byRole('policyholder')[0] || primary);
    const owner = personPlan(byRole('owner')[0] || (byRole('policyholder')[0] || primary));
    const unlimited = product.driver_admission === 'unlimited';
    const drivers = unlimited ? [] : byRole('driver').map(personPlan);
    const v = ((((data && data.insured_objects) || [])[0]) || {}).vehicle || {};
    const contacts = (primary && primary.contacts) || [];
    const sameAs = (a, b) => Boolean(a && b && a.clientId === b.clientId);
    const ownerIsHolder = sameAs(holder, owner);
    return {
      params: {
        legal: Boolean(primary && primary.client_type === 'organization'),
        category: v.vehicle_category || '',
        purpose: PURPOSES[product.usage_purpose] || '',
        purposeWanted: product.usage_purpose || '',
        startDate: ruDate(request.start_date),
      },
      vehicle: {
        make: v.make || '', model: v.model || '', year: v.year ? String(v.year) : '',
        vin: v.vin || '', plate: v.registration_number || '',
        stsNumber: join([v.sts_series, v.sts_number]), stsDate: ruDate(v.sts_issue_date),
      },
      holder, owner, ownerIsHolder,
      holderIsDriver: !unlimited && drivers.some(d => sameAs(holder, d)),
      ownerIsDriver: !unlimited && !ownerIsHolder && drivers.some(d => sameAs(owner, d)),
      drivers: drivers.filter(d => !sameAs(holder, d) && !(!ownerIsHolder && sameAs(owner, d))),
      unlimited,
      contacts: {
        phone: product.insurance_phone || (contacts.find(c => c.type === 'phone') || {}).value || '',
        email: product.insurance_email || (contacts.find(c => c.type === 'email') || {}).value || '',
      },
    };
  }

  // ---------- DOM helpers ----------
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  const norm = text => String(text || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const isVisible = el => Boolean(el && (el.offsetParent !== null || (el.getClientRects && el.getClientRects().length)));

  // Several elements may share an id (desktop and phone copies): prefer the visible one.
  function byId(doc, id) {
    const all = Array.from(doc.querySelectorAll('[id="' + id + '"]'));
    return all.find(isVisible) || null;
  }

  function setText(field, value) {
    const proto = field.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    field.focus();
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(field, value);
    field.dispatchEvent(new Event('input', { bubbles: true }));
    field.dispatchEvent(new Event('change', { bubbles: true }));
    field.dispatchEvent(new Event('blur', { bubbles: true }));
  }

  const OPTION_SELECTOR = '[role="option"], li, .dropdown-item, [class*="option"], [class*="suggest"] div';

  async function pickOption(doc, field, text) {
    field.click();
    setText(field, text);
    field.focus();
    for (let i = 0; i < 14; i += 1) {
      await sleep(150);
      const match = Array.from(doc.querySelectorAll(OPTION_SELECTOR))
        .filter(o => isVisible(o) && !o.contains(field) && norm(o.textContent).includes(norm(text)))
        .sort((a, b) => a.textContent.length - b.textContent.length)[0];
      if (match) { match.click(); await sleep(200); return true; }
    }
    return false;
  }

  function setChecked(box, wanted) {
    if (box && box.checked !== wanted) box.click();
  }

  // Nearest ancestor of `field` that also holds a visible button with this label.
  function scopeWithButton(field, label) {
    let node = field;
    while (node && node.parentElement) {
      node = node.parentElement;
      const hit = Array.from(node.querySelectorAll('button')).find(b => norm(b.textContent) === norm(label) && isVisible(b));
      if (hit) return hit;
    }
    return null;
  }

  function clickButtonByLabel(doc, label) {
    const hit = Array.from(doc.querySelectorAll('button')).find(b => norm(b.textContent) === norm(label) && isVisible(b));
    if (hit) hit.click();
    return Boolean(hit);
  }

  function showBanner(doc, missing) {
    const old = doc.getElementById('autoinsurer-banner');
    if (old) old.remove();
    const banner = doc.createElement('div');
    banner.id = 'autoinsurer-banner';
    banner.style.cssText = 'position:fixed;z-index:99999;top:8px;right:8px;max-width:360px;padding:10px 12px;background:#fff8e1;border:1px solid #f0b429;border-radius:8px;font:13px system-ui,sans-serif;color:#222;box-shadow:0 2px 8px rgba(0,0,0,.2)';
    const title = doc.createElement('b');
    title.textContent = 'AutoInsurer: форма заполнена. ';
    banner.append(title, doc.createTextNode('Проверьте данные и нажмите «Рассчитать» сами.'));
    if (missing.length) {
      const list = doc.createElement('div');
      list.style.marginTop = '6px';
      list.textContent = 'Не удалось заполнить: ' + missing.join('; ') + '.';
      banner.append(list);
    }
    const close = doc.createElement('button');
    close.type = 'button'; close.textContent = '×';
    close.style.cssText = 'position:absolute;top:2px;right:6px;border:0;background:none;cursor:pointer';
    close.addEventListener('click', () => banner.remove());
    banner.append(close);
    doc.body.append(banner);
  }

  async function waitForForm(doc, seconds) {
    for (let i = 0; i < seconds * 4; i += 1) {
      if (byId(doc, 'Mark') && byId(doc, 'Insurer__FIO')) return true;
      await sleep(250);
    }
    return false;
  }

  // Types into one field by id; reports it when the field is absent or the value is empty.
  function makeSetter(doc, missing) {
    return (id, value, what) => {
      if (!value) { if (what) missing.push(what); return false; }
      const field = byId(doc, id);
      if (!field) { missing.push(what || id); return false; }
      setText(field, value);
      return true;
    };
  }

  async function fillPerson(doc, prefix, person, kind, missing, set) {
    const who = kind + ' ' + (person.lastName || '');
    const fio = byId(doc, prefix + '__FIO');
    if (fio && person.fio) {
      setText(fio, person.fio);
      await pickOption(doc, fio, person.fio).catch(() => false);
    } else missing.push(who + ': ФИО');
    if (person.gender && fio) { const b = scopeWithButton(fio, person.gender); if (b) b.click(); }
    set(prefix + '__DOB', person.birthDate, who + ': дата рождения');
    const series = prefix === 'Insurer' ? 'insurer_series_and_number' : 'owner_series_and_number';
    set(series, person.passport, who + ': серия и номер паспорта');
    set(prefix + '__PersonDocument__IssuedDate', person.passportDate, who + ': дата выдачи паспорта');
    set(prefix + '__PersonDocument__SubdivisionCode', person.passportCode, null);
    set(prefix + '__PersonDocument__IssuedBy', person.passportIssuedBy, null);
    set(prefix + '__RegistrationAddress', person.address, who + ': адрес');
  }

  async function fillDriver(doc, n, person, missing) {
    const key = 'FullDriversInfo__FullDriver__' + n + '__';
    const who = 'Водитель ' + (person.lastName || '');
    const fio = byId(doc, 'FullDriversInfo__' + n + '__FIO');
    if (!fio) { missing.push(who + ': нет блока водителя'); return; }
    setText(fio, person.fio);
    await pickOption(doc, fio, person.fio).catch(() => false);
    if (person.gender) { const b = scopeWithButton(fio, person.gender); if (b) b.click(); }
    const set = makeSetter(doc, missing);
    set(key + 'DOB', person.birthDate, who + ': дата рождения');
    set(key + 'DriverLicence__Series_and_Numder', person.license, who + ': серия и номер ВУ');
    set(key + 'DriverLicence__IssuedDate', person.licenseDate, who + ': дата выдачи ВУ');
    set(key + 'ExpertienceStart', person.experienceStart, who + ': дата начала стажа');
  }

  // The first driver block (1..10) whose FIO field is visible and still empty; adds one if needed.
  async function freeDriverIndex(doc) {
    for (let attempt = 0; attempt < 2; attempt += 1) {
      for (let n = 1; n <= 10; n += 1) {
        const f = byId(doc, 'FullDriversInfo__' + n + '__FIO');
        if (f && !f.value) return n;
      }
      if (attempt === 0) { clickButtonByLabel(doc, 'Добавить водителя'); await sleep(400); }
    }
    return null;
  }

  async function elpolisFillForm(data, doc) {
    const missing = [];
    const plan = elpolisBuildPlan(data);
    if (!(await waitForForm(doc, 60))) throw new Error('Форма НЭП не появилась. Откройте форму ОСАГО.');
    const set = makeSetter(doc, missing);

    // Parameters
    clickButtonByLabel(doc, plan.params.legal ? 'Юр. лицо' : 'Физ. лицо');
    if (plan.params.category) { if (!clickButtonByLabel(doc, plan.params.category)) missing.push('категория ' + plan.params.category); }
    else missing.push('категория ТС');
    if (plan.params.purpose) clickButtonByLabel(doc, plan.params.purpose);
    else if (plan.params.purposeWanted) missing.push('цель использования «' + plan.params.purposeWanted + '» (в НЭП только «Личная» и «Такси»)');
    set('ContractBegin', plan.params.startDate, 'дата начала действия');

    // Vehicle
    const v = plan.vehicle;
    if (v.plate) set('RegNumber_0', v.plate, null);
    else setChecked(byId(doc, 'no_RegNumber'), true);
    if (v.vin) { clickButtonByLabel(doc, 'VIN'); set('tsIdentifierFieldValue', v.vin, null); } else missing.push('VIN');
    for (const [id, value, what] of [['Mark', v.make, 'марка'], ['Model', v.model, 'модель'], ['VehicleYear', v.year, 'год выпуска']]) {
      const field = byId(doc, id);
      if (!value) missing.push(what);
      else if (!field || !(await pickOption(doc, field, value))) missing.push(what);
    }
    missing.push('мощность двигателя (её нет в CRM)');
    clickButtonByLabel(doc, 'СТС');
    set('RegDoc__Series_and_Numder', v.stsNumber, 'серия и номер СТС');
    set('RegDoc__Date', v.stsDate, 'дата выдачи СТС');

    // People: the checkbox first (it shows or hides the owner block), then the blocks
    setChecked(byId(doc, 'insurer_is_ownered'), plan.ownerIsHolder);
    await sleep(300);
    const second = byId(doc, 'insurer_is_ownered2');
    if (second) setChecked(second, plan.ownerIsHolder);
    await sleep(300);
    if (plan.holder) await fillPerson(doc, 'Insurer', plan.holder, 'Страхователь', missing, set);
    else missing.push('страхователь');
    set('Insurer__Phone', plan.contacts.phone, 'телефон');
    set('Insurer__Email', plan.contacts.email, null);
    if (!plan.ownerIsHolder && plan.owner) await fillPerson(doc, 'Owner', plan.owner, 'Собственник', missing, set);

    // Drivers
    setChecked(byId(doc, 'no_restriction'), plan.unlimited);
    await sleep(300);
    if (!plan.unlimited) {
      setChecked(byId(doc, 'add_insurer'), plan.holderIsDriver);
      setChecked(byId(doc, 'add_owner'), plan.ownerIsDriver);
      await sleep(300);
      for (const driver of plan.drivers) {
        const n = await freeDriverIndex(doc);
        if (!n) { missing.push('водитель ' + driver.lastName + ': нет свободного блока'); continue; }
        await fillDriver(doc, n, driver, missing);
      }
    }
    showBanner(doc, missing);
    return { missing };
  }

  root.elpolisBuildPlan = elpolisBuildPlan;
  root.elpolisFillForm = elpolisFillForm;
  root.registerAdapter({
    code: 'elpolis',
    title: 'НЭП (el-polis.ru) — ОСАГО (заполнение формы)',
    providerType: 'aggregator',
    origin: ORIGIN,
    startUrl: START_URL,
    collectsResults: false,
    matches: url => url.startsWith(ORIGIN + '/agent') && url.includes('product/osago'),
    fill: data => elpolisFillForm(data, document),
  });
})(typeof self !== 'undefined' ? self : globalThis);
