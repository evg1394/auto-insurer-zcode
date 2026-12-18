const modal = document.getElementById('client-modal');
const crmTokenMeta = document.querySelector('meta[name="crm-shutdown-token"]');
const crmToken = crmTokenMeta ? crmTokenMeta.content : '';
const form = document.getElementById('client-form');
const formError = document.getElementById('form-error');
const insuranceContacts = document.getElementById('insurance-contacts');
const modalTitle = document.getElementById('client-modal-title');
const modalSubtitle = document.getElementById('client-modal-subtitle');
const submitButton = form.querySelector('button[type="submit"]');
const relationshipsList = document.getElementById('relationships-list');
const relationshipEditor = document.getElementById('relationship-editor');
const relationshipSearch = document.getElementById('relationship-search');
const relationshipType = document.getElementById('relationship-type');
const relationshipCandidates = document.getElementById('relationship-candidates');
const addRelationshipButton = document.getElementById('add-relationship');
let toastTimer = null;
function showToast(message, isError = false) {
  const toast = document.getElementById('app-toast');
  if (!toast) return;
  toast.textContent = message;
  toast.classList.toggle('toast-error', isError);
  toast.hidden = false;
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 3000);
}
let editingClientId = null;
let selectedRelatedClientId = null;
let allRelationshipCandidates = null;
const phoneSearchTimers = new WeakMap();
const personFields = document.getElementById('client-person-fields');
const orgFields = document.getElementById('client-org-fields');
const taxWrap = document.getElementById('client-tax-wrap');
const passportSection = document.getElementById('client-passport-section');
const driverLicensesSection = document.getElementById('driver-licenses-section');
const soleProprietor = form.elements.is_sole_proprietor;

function currentClientType() {
  return form.querySelector('input[name="client_type"]:checked')?.value || 'person';
}
function isOrganization() {
  return currentClientType() === 'organization';
}
function applyClientType() {
  const organization = isOrganization();
  personFields.hidden = organization;
  orgFields.hidden = !organization;
  passportSection.hidden = organization;
  driverLicensesSection.hidden = organization;
  taxWrap.hidden = !organization && !soleProprietor.checked;
  form.elements.last_name.required = !organization;
  form.elements.organization_name.required = organization;
  form.elements.legal_form.required = organization;
  form.elements.tax_id.required = organization || soleProprietor.checked;
  const phone = insuranceContacts.querySelector('.contact-value[data-contact-kind="phone"]');
  if (phone) phone.required = !organization;
}
form.querySelectorAll('input[name="client_type"]').forEach(input => input.addEventListener('change', applyClientType));
soleProprietor.addEventListener('change', applyClientType);

const EMAIL_PATTERN = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z0-9]{2,}$/;

function normalizePhone(value) { const digits = phoneDigits(value); return digits.length === 10 ? `+7${digits}` : ''; }
function formatPhone(value) { let digits = String(value || '').replace(/\D/g, ''); if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) digits = digits.slice(1); digits = digits.slice(0, 10); let result = '(' + digits.slice(0, 3); if (digits.length >= 3) result += ')'; if (digits.length > 3) result += ' ' + digits.slice(3, 6); if (digits.length >= 6) result += '-'; if (digits.length > 6) result += digits.slice(6, 8); if (digits.length >= 8) result += '-'; if (digits.length > 8) result += digits.slice(8, 10); return digits ? result : ''; }
function phoneDigits(value) { let digits = String(value || '').replace(/\D/g, ''); if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) digits = digits.slice(1); return digits.slice(0, 10); }
function validateEmail(value) { const email = String(value || '').trim(); return email.length > 0 && !email.includes('..') && EMAIL_PATTERN.test(email); }
function updateContactValidity(input) { if (input.dataset.contactKind === 'phone') { if (!input.value.trim() && !input.required) { input.setCustomValidity(''); return; } input.setCustomValidity(normalizePhone(input.value) ? '' : 'Введите 10 цифр номера. Код страны +7 уже указан слева.'); } else if (input.dataset.contactKind === 'email') input.setCustomValidity(validateEmail(input.value) ? '' : 'Введите корректный email латиницей.'); else input.setCustomValidity(''); }
function resetInsuranceContacts() { insuranceContacts.innerHTML = `<div class="contact-row"><select class="contact-type" aria-label="Тип контакта"><option value="phone">Мобильный телефон</option></select><div class="contact-input-wrap"><div class="phone-prefix" aria-hidden="true">+7</div><input class="contact-value phone-input" type="tel" inputmode="numeric" autocomplete="tel" placeholder="(___) ___-__-__" maxlength="15" data-contact-kind="phone" required><div class="phone-match-panel" hidden></div></div><label class="primary-contact"><input class="contact-primary" type="checkbox"> ★</label><button class="icon-button remove-contact" type="button" title="Удалить">×</button></div><div class="contact-row"><select class="contact-type" aria-label="Тип контакта"><option value="email">Личный email</option></select><div class="contact-input-wrap"><input class="contact-value email-input" type="email" inputmode="email" autocomplete="email" placeholder="name@example.ru" data-contact-kind="email" required><div class="field-hint" aria-live="polite"></div></div><label class="primary-contact"><input class="contact-primary" type="checkbox"> ★</label><button class="icon-button remove-contact" type="button" title="Удалить">×</button></div>`; bindContactInputs(insuranceContacts); }
function resetRelationshipState() { selectedRelatedClientId=null; allRelationshipCandidates=null; relationshipSearch.value=''; relationshipCandidates.hidden=true; relationshipCandidates.innerHTML=''; relationshipEditor.hidden=true; relationshipsList.innerHTML='<div class="muted">Сохраните клиента, чтобы добавлять связи.</div>'; }
function setPassportEditMode(editing) { const fields=document.getElementById('client-passport-fields'); const summary=document.getElementById('client-passport-summary'); fields.hidden=Boolean(editingClientId)&&!editing; summary.hidden=!editingClientId||editing; }
function renderPassportSummary() { const values=[form.elements.passport_series.value.trim() ? 'Серия '+form.elements.passport_series.value.trim() : '',form.elements.passport_number.value.trim() ? '№ '+form.elements.passport_number.value.trim() : '',form.elements.passport_issue_date.value ? 'выдан '+new Date(form.elements.passport_issue_date.value+'T00:00:00').toLocaleDateString('ru-RU') : '',form.elements.passport_issued_by.value.trim(),form.elements.passport_department_code.value.trim() ? 'код '+form.elements.passport_department_code.value.trim() : ''].filter(Boolean); document.getElementById('client-passport-summary-text').textContent=values.join(' · ')||'Паспортные данные не заполнены'; }
document.getElementById('edit-client-passport').addEventListener('click',()=>{setPassportEditMode(true);form.elements.passport_series.focus();});
function resetFormState() {
  form.reset();
  resetInsuranceContacts();
  resetRelationshipState();
  editingClientId = null;
  applyClientType();
  setPassportEditMode(false);
  modalTitle.textContent = 'Новый клиент';
  modalSubtitle.textContent = 'Основные данные и контакты для страхования';
  submitButton.textContent = 'Сохранить клиента';
  formError.hidden = true;
  form.elements.last_name.classList.remove('field-invalid');
  form.elements.first_name.classList.remove('field-invalid');
  addressList.innerHTML = '<div class="muted">Адрес можно добавить до сохранения клиента.</div>';
  const deleteButton = document.getElementById('delete-client-button');
  if (deleteButton) deleteButton.hidden = true;
}
function openModal() { resetFormState(); modal.hidden=false; setTimeout(()=>form.querySelector('input[name="last_name"]').focus(),0); }
function closeModal() { modal.hidden=true; resetFormState(); }
document.querySelectorAll('[data-open-client-form]').forEach(button=>button.addEventListener('click',openModal));
document.querySelectorAll('[data-close-client-form]').forEach(button=>button.addEventListener('click',closeModal));
modal.addEventListener('click',event=>{if(event.target===modal)closeModal();});
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!modal.hidden)closeModal();});
function escapeHtml(value){return String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#039;');}
function addInsuranceContact(contact=null){const row=document.createElement('div');row.className='contact-row';const type=contact?.contact_type||'phone';const value=contact?.value||'';row.innerHTML=`<select class="contact-type" aria-label="Тип контакта"><option value="phone" ${type==='phone'?'selected':''}>Телефон</option><option value="email" ${type==='email'?'selected':''}>Email</option></select><div class="contact-input-wrap">${type==='phone'?'<div class="phone-prefix" aria-hidden="true">+7</div>':''}<input class="contact-value" type="text" placeholder="Значение" value="${escapeHtml(value)}"><div class="phone-match-panel" hidden></div><div class="field-hint" aria-live="polite"></div></div><label class="primary-contact"><input class="contact-primary" type="checkbox" ${contact?.is_primary?'checked':''}> ★</label><button class="icon-button remove-contact" type="button" title="Удалить">×</button>`;insuranceContacts.appendChild(row);configureContactRow(row,value);}
document.querySelector('[data-add-insurance-contact]').addEventListener('click',()=>addInsuranceContact());
insuranceContacts.addEventListener('click',event=>{const button=event.target.closest('.remove-contact');if(button&&insuranceContacts.querySelectorAll('.contact-row').length>2)button.closest('.contact-row').remove();});
insuranceContacts.addEventListener('change',event=>{if(event.target.classList.contains('contact-type'))configureContactRow(event.target.closest('.contact-row'));});
function configureContactRow(row,initialValue=null){const type=row.querySelector('.contact-type').value;const input=row.querySelector('.contact-value');const panel=row.querySelector('.phone-match-panel');const hint=row.querySelector('.field-hint');const wrap=row.querySelector('.contact-input-wrap');let prefix=wrap.querySelector('.phone-prefix');if(type==='phone'&&!prefix){prefix=document.createElement('div');prefix.className='phone-prefix';prefix.setAttribute('aria-hidden','true');prefix.textContent='+7';wrap.prepend(prefix);}else if(type!=='phone'&&prefix){prefix.remove();}if(type==='phone'){input.type='tel';input.inputMode='numeric';input.autocomplete='tel';input.maxLength=15;input.placeholder='(___) ___-__-__';input.dataset.contactKind='phone';input.classList.add('phone-input');input.classList.remove('email-input');input.value=formatPhone(initialValue??input.value);if(hint)hint.textContent='';bindPhoneInput(input,panel);}else{input.type='email';input.inputMode='email';input.autocomplete='email';input.maxLength=255;input.placeholder='name@example.ru';input.dataset.contactKind='email';input.classList.add('email-input');input.classList.remove('phone-input');input.value=initialValue??input.value;if(panel){panel.hidden=true;panel.innerHTML='';}bindEmailInput(input,hint);}updateContactValidity(input);}
function bindContactInputs(container){container.querySelectorAll('.contact-row').forEach(row=>configureContactRow(row));}
function bindPhoneInput(input,panel){if(input.dataset.phoneBound==='true')return;input.dataset.phoneBound='true';input.addEventListener('input',()=>{input.value=formatPhone(input.value);updateContactValidity(input);schedulePhoneLookup(input,panel);});input.addEventListener('blur',()=>updateContactValidity(input));}
function bindEmailInput(input,hint){if(input.dataset.emailBound==='true')return;input.dataset.emailBound='true';input.addEventListener('input',()=>{updateContactValidity(input);if(hint)hint.textContent=input.value&&!validateEmail(input.value)?'Формат: name@example.ru; только латиница, один @, без двух точек подряд.':'';});}
function schedulePhoneLookup(input,panel){const digits=phoneDigits(input.value);if(digits.length<4){panel.hidden=true;panel.innerHTML='';return;}panel.hidden=false;panel.innerHTML='<div class="phone-match-loading">Проверяю номер…</div>';const previous=phoneSearchTimers.get(input);if(previous)clearTimeout(previous);const timer=setTimeout(()=>lookupPhoneMatches(input,panel,digits),180);phoneSearchTimers.set(input,timer);}
async function lookupPhoneMatches(input,panel,digits){const params=new URLSearchParams({q:digits});if(editingClientId)params.set('exclude_client_id',editingClientId);try{const response=await fetch(`/api/clients/phone-matches?${params}`);if(!response.ok)throw new Error();const matches=await response.json();if(phoneDigits(input.value)!==digits)return;if(!matches.length){panel.innerHTML='<div class="phone-match-empty">Совпадений не найдено</div>';return;}const title=digits.length===10?`Найдено совпадений: ${matches.length}`:`Совпадения по введённым цифрам: ${matches.length}`;panel.innerHTML=`<div class="phone-match-title">${title}</div><ul>${matches.map(match=>`<li><strong>${escapeHtml(match.name)}</strong><span>${escapeHtml(match.phone)}</span></li>`).join('')}</ul>`;}catch(error){panel.hidden=true;}}
function collectContacts(){const contacts=[];insuranceContacts.querySelectorAll('.contact-row').forEach(row=>{const input=row.querySelector('.contact-value');const type=row.querySelector('.contact-type').value;const raw=input.value.trim();if(!raw)return;const value=type==='phone'?normalizePhone(raw):raw;if(!value)return;contacts.push({contact_type:type,value,purpose:'insurance',is_primary:row.querySelector('.contact-primary').checked});});document.querySelectorAll('[data-channel]').forEach(input=>{const value=input.value.trim();if(value)contacts.push({contact_type:input.dataset.channel,value,purpose:'communication',is_primary:true});});return contacts;}
function showFormError(message){formError.textContent=message;formError.hidden=false;}
function validateClientName(){const lastName=form.elements.last_name;const firstName=form.elements.first_name;const valid=Boolean(lastName.value.trim()||firstName.value.trim());lastName.classList.toggle('field-invalid',!valid);firstName.classList.toggle('field-invalid',!valid);return valid;}
['last_name','first_name'].forEach(name=>form.elements[name].addEventListener('input',()=>{validateClientName();if(form.elements.last_name.value.trim()||form.elements.first_name.value.trim())formError.hidden=true;}));
function fillContactRows(contacts){insuranceContacts.innerHTML='';const insurance=contacts.filter(c=>c.purpose==='insurance');const communication=contacts.filter(c=>c.purpose==='communication');insurance.forEach(c=>addInsuranceContact(c));if(!insurance.length)resetInsuranceContacts();const channels={telegram:'',max:'',whatsapp:''};communication.forEach(c=>{if(Object.hasOwn(channels,c.contact_type))channels[c.contact_type]=c.value;});document.querySelectorAll('[data-channel]').forEach(input=>input.value=channels[input.dataset.channel]||'');}
async function loadRelationships(){if(!editingClientId)return;try{const response=await fetch(`/api/clients/${editingClientId}/relationships`);if(!response.ok)throw new Error();renderRelationships(await response.json());}catch(error){relationshipsList.innerHTML='<div class="muted">Не удалось загрузить связанные клиенты.</div>';}}
function renderRelationships(relationships) {
  if (!relationships.length) {
    relationshipsList.innerHTML = '<div class="muted">Пока нет связанных клиентов.</div>';
    return;
  }
  const labels = { family: 'Семья', related: 'Связанный клиент', driver: 'Водитель' };
  relationshipsList.innerHTML = relationships.map(item =>
    `<div class="relationship-item"><div><strong>${escapeHtml(item.related_client_name)}</strong><span class="tag">${labels[item.relationship_type] || 'Связанный клиент'}</span></div><button class="icon-button relationship-remove" type="button" data-relationship-id="${item.id}" title="Удалить связь">×</button></div>`
  ).join('');
}
async function loadRelationshipCandidates(){if(allRelationshipCandidates)return allRelationshipCandidates;const response=await fetch('/api/clients?limit=500');if(!response.ok)throw new Error();allRelationshipCandidates=await response.json();return allRelationshipCandidates;}
function renderRelationshipCandidates(query){const normalized=query.trim().toLowerCase();if(!normalized){relationshipCandidates.hidden=true;relationshipCandidates.innerHTML='';selectedRelatedClientId=null;return;}const candidates=(allRelationshipCandidates||[]).filter(c=>c.id!==editingClientId).map(c=>({id:c.id,name:[c.last_name,c.first_name,c.middle_name].filter(Boolean).join(' ')||'Без имени'})).filter(c=>c.name.toLowerCase().includes(normalized)).slice(0,8);relationshipCandidates.hidden=false;relationshipCandidates.innerHTML=candidates.length?candidates.map(c=>`<button class="relationship-candidate" type="button" data-client-id="${c.id}">${escapeHtml(c.name)}</button>`).join(''):'<div class="muted">Совпадений не найдено.</div>';if(!candidates.length)selectedRelatedClientId=null;}
relationshipSearch.addEventListener('focus',async()=>{if(!editingClientId)return;relationshipEditor.hidden=false;try{await loadRelationshipCandidates();renderRelationshipCandidates(relationshipSearch.value);}catch(error){relationshipCandidates.hidden=false;relationshipCandidates.innerHTML='<div class="muted">Не удалось загрузить клиентов.</div>';}});
relationshipSearch.addEventListener('input',async()=>{selectedRelatedClientId=null;try{await loadRelationshipCandidates();renderRelationshipCandidates(relationshipSearch.value);}catch(error){relationshipCandidates.hidden=false;relationshipCandidates.innerHTML='<div class="muted">Не удалось загрузить клиентов.</div>';}});
relationshipCandidates.addEventListener('click',event=>{const candidate=event.target.closest('.relationship-candidate');if(!candidate)return;selectedRelatedClientId=candidate.dataset.clientId;relationshipSearch.value=candidate.textContent.trim();relationshipCandidates.hidden=true;});
addRelationshipButton.addEventListener('click',async()=>{if(!editingClientId||!selectedRelatedClientId){relationshipCandidates.hidden=false;relationshipCandidates.innerHTML='<div class="muted">Сначала выберите клиента из списка.</div>';return;}addRelationshipButton.disabled=true;try{const response=await fetch(`/api/clients/${editingClientId}/relationships`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({related_client_id:selectedRelatedClientId,relationship_type:relationshipType.value})});if(!response.ok){const result=await response.json().catch(()=>({}));throw new Error(result.detail||'Не удалось добавить связь.');}relationshipSearch.value='';selectedRelatedClientId=null;relationshipCandidates.hidden=true;await loadRelationships();document.dispatchEvent(new CustomEvent('client-relationships-changed'));}catch(error){relationshipCandidates.hidden=false;relationshipCandidates.innerHTML=`<div class="field-hint">${escapeHtml(error.message)}</div>`;}finally{addRelationshipButton.disabled=false;}});
relationshipsList.addEventListener('click',async event=>{const button=event.target.closest('.relationship-remove');if(!button||!editingClientId)return;const response=await fetch(`/api/clients/${editingClientId}/relationships/${button.dataset.relationshipId}`,{method:'DELETE'});if(response.ok){await loadRelationships();document.dispatchEvent(new CustomEvent('client-relationships-changed'));}});
async function openClient(clientId) {
  resetFormState();
  try {
    const response = await fetch(`/api/clients/${clientId}`);
    if (!response.ok) throw new Error('Не удалось загрузить клиента.');
    const client = await response.json();
    editingClientId = client.id;
    const deleteButton = document.getElementById('delete-client-button');
    if (deleteButton) deleteButton.hidden = false;
    modalTitle.textContent = 'Карточка клиента';
    modalSubtitle.textContent = 'Редактирование основных данных и контактов';
    submitButton.textContent = 'Сохранить изменения';
    form.querySelectorAll('input[name="client_type"]').forEach(input => {
      input.checked = input.value === (['organization', 'company'].includes(client.client_type) ? 'organization' : 'person');
    });
    form.elements.last_name.value = client.last_name || '';
    form.elements.first_name.value = client.first_name || '';
    form.elements.middle_name.value = client.middle_name || '';
    form.elements.birth_date.value = client.birth_date || '';
    form.elements.gender.value = client.gender || '';
    form.elements.snils.value = client.snils || '';
    form.elements.passport_series.value = client.passport_series || '';
    form.elements.passport_number.value = client.passport_number || '';
    form.elements.passport_issue_date.value = client.passport_issue_date || '';
    form.elements.passport_issued_by.value = client.passport_issued_by || '';
    form.elements.passport_department_code.value = client.passport_department_code || '';
    form.elements.organization_name.value = client.organization_name || '';
    form.elements.legal_form.value = client.legal_form || '';
    form.elements.tax_id.value = client.tax_id || '';
    form.elements.is_sole_proprietor.checked = Boolean(client.is_sole_proprietor);
    renderPassportSummary();
    setPassportEditMode(false);
    form.elements.is_nonresident.checked = Boolean(client.is_nonresident);
    form.elements.comment.value = client.comment || '';
    fillContactRows(client.contacts || []);
    applyClientType();
    relationshipEditor.hidden = false;
    relationshipsList.innerHTML = '<div class="muted">Загружаю связи…</div>';
    modal.hidden = false;
    await loadRelationships();
    await loadDriverLicenses(client.id);
    await loadClientAddresses();
    const focusTarget = client.client_type === 'organization'
      ? form.querySelector('input[name="organization_name"]')
      : form.querySelector('input[name="last_name"]');
    setTimeout(() => focusTarget?.focus(), 0);
  } catch (error) {
    window.alert(error.message || 'Не удалось открыть клиента.');
  }
}
window.openClient = openClient;
document.getElementById('delete-client-button')?.addEventListener('click',async()=>{if(!editingClientId)return;const clientName=[form.elements.last_name.value,form.elements.first_name.value,form.elements.middle_name.value].filter(Boolean).join(' ')||'этого клиента';if(!window.confirm('Удалить карточку клиента «'+clientName+'»?\n\nКарточка будет скрыта из рабочего списка. Вернуть её можно в разделе «Данные» → «Корзина». История задач, задач и связи с семьёй сохранятся.'))return;const button=document.getElementById('delete-client-button');button.disabled=true;try{const response=await fetch('/api/clients/'+editingClientId,{method:'DELETE'});const result=await response.json().catch(()=>({}));if(!response.ok)throw new Error(result.detail||'Не удалось удалить клиента.');modal.hidden=true;window.location.reload();}catch(error){showToast(error.message||'Не удалось удалить клиента.',true);}finally{button.disabled=false;}});

const clientOpenParams = new URLSearchParams(window.location.search);
const clientIdToOpen = clientOpenParams.get('open');
// Open after the whole script has run: openClient touches state declared further down (addressList),
// and calling it earlier throws «Cannot access 'addressList' before initialization».
const openClientFromUrl = () => window.openClient(clientIdToOpen);
if (clientIdToOpen && !clientOpenParams.get('request')) {
  if (document.readyState === 'complete') openClientFromUrl();
  else window.addEventListener('load', openClientFromUrl, { once: true });
}
document.querySelectorAll('.client-row[data-client-id]').forEach(row=>row.addEventListener('dblclick',()=>{window.location.href='/clients/'+encodeURIComponent(row.dataset.clientId);}));
form.addEventListener('submit', async event => {
  event.preventDefault();
  formError.hidden = true;
  insuranceContacts.querySelectorAll('.contact-value').forEach(updateContactValidity);
  const organization = isOrganization();
  if (organization) {
    if (!form.elements.organization_name.value.trim()) {
      showFormError('Укажите наименование организации.');
      form.elements.organization_name.focus();
      return;
    }
    if (!/^\d{10}$/.test(form.elements.tax_id.value.trim())) {
      showFormError('ИНН юридического лица — 10 цифр.');
      form.elements.tax_id.focus();
      return;
    }
    if (!form.elements.legal_form.value) {
      showFormError('Выберите организационную форму.');
      form.elements.legal_form.focus();
      return;
    }
  } else {
    if (!validateClientName()) {
      showFormError('Укажите имя или фамилию клиента.');
      form.elements.first_name.focus();
      return;
    }
    if (form.elements.is_sole_proprietor.checked && !/^\d{12}$/.test(form.elements.tax_id.value.trim())) {
      showFormError('ИНН индивидуального предпринимателя — 12 цифр.');
      form.elements.tax_id.focus();
      return;
    }
    const snils = form.elements.snils.value.replace(/\D/g, '');
    if (form.elements.snils.value.trim() && snils.length !== 11) {
      showFormError('СНИЛС — 11 цифр.');
      form.elements.snils.focus();
      return;
    }
  }
  if (!form.checkValidity()) {
    showFormError('Проверьте обязательные поля, телефон и email.');
    form.querySelector(':invalid')?.focus();
    return;
  }
  const data = new FormData(form);
  const contacts = collectContacts();
  const insuranceTypes = contacts.filter(c => c.purpose === 'insurance').map(c => c.contact_type);
  if (!insuranceTypes.includes('email')) {
    showFormError('Укажите email для страхового оформления.');
    return;
  }
  if (!organization && !insuranceTypes.includes('phone')) {
    showFormError('Укажите мобильный телефон для страхового оформления.');
    return;
  }
  const payload = {
    client_type: organization ? 'organization' : 'person',
    last_name: organization ? null : data.get('last_name').trim() || null,
    first_name: organization ? null : data.get('first_name').trim() || null,
    middle_name: organization ? null : data.get('middle_name').trim() || null,
    birth_date: organization ? null : data.get('birth_date') || null,
    gender: organization ? null : data.get('gender') || null,
    passport_series: organization ? null : data.get('passport_series').trim() || null,
    passport_number: organization ? null : data.get('passport_number').trim() || null,
    passport_issue_date: organization ? null : data.get('passport_issue_date') || null,
    passport_issued_by: organization ? null : data.get('passport_issued_by').trim() || null,
    passport_department_code: organization ? null : data.get('passport_department_code').trim() || null,
    is_nonresident: organization ? false : form.elements.is_nonresident.checked,
    organization_name: organization ? data.get('organization_name').trim() : null,
    legal_form: organization ? data.get('legal_form') : null,
    tax_id: (organization || form.elements.is_sole_proprietor.checked) ? data.get('tax_id').trim() : null,
    is_sole_proprietor: organization ? false : form.elements.is_sole_proprietor.checked,
    snils: organization ? null : data.get('snils').replace(/\D/g, '') || null,
    comment: data.get('comment').trim() || null,
    contacts,
  };
  const url = editingClientId ? `/api/clients/${editingClientId}` : '/api/clients';
  const method = editingClientId ? 'PUT' : 'POST';
  try {
    const response = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!response.ok) {
      let message = 'Не удалось сохранить клиента.';
      try {
        const result = await response.json();
        message = Array.isArray(result.detail) ? result.detail.map(i => i.msg).join('; ') : (result.detail || message);
      } catch (_) {}
      showFormError(message);
      return;
    }
    if (editingClientId) {
      window.__crmAllowUnload = true;
      modal.hidden = true;
      window.location.href = '/clients?open=' + editingClientId;
    } else {
      closeModal();
      window.location.reload();
    }
  } catch (error) {
    showFormError('Нет связи с локальным сервером CRM.');
  }
});
const search = document.getElementById('client-search');
const searchEmpty = document.getElementById('client-search-empty');
const perPageSelect = document.getElementById('clients-per-page');
const pageInfo = document.getElementById('clients-page-info');
const prevPageButton = document.getElementById('clients-prev');
const nextPageButton = document.getElementById('clients-next');
let clientsPage = 1;

function clientRows() {
  return [...document.querySelectorAll('.client-row')];
}

function paginateClients(reset = false) {
  if (reset) clientsPage = 1;
  const query = search.value.trim().toLowerCase();
  const matched = clientRows().filter(row => !query || (row.dataset.search || '').includes(query));
  const mode = perPageSelect.value;
  const perPage = mode === 'all' ? Math.max(matched.length, 1) : Number(mode) || 50;
  const pages = Math.max(1, Math.ceil(matched.length / perPage));
  if (clientsPage > pages) clientsPage = pages;
  if (clientsPage < 1) clientsPage = 1;
  const start = (clientsPage - 1) * perPage;
  const end = Math.min(start + perPage, matched.length);
  const visible = new Set(matched.slice(start, end));
  clientRows().forEach(row => { row.hidden = !visible.has(row); });
  if (searchEmpty) searchEmpty.hidden = matched.length > 0 || !query;
  pageInfo.textContent = matched.length
    ? (mode === 'all' ? 'все ' + matched.length : (start + 1) + '–' + end + ' из ' + matched.length)
    : 'Ничего не найдено';
  prevPageButton.disabled = clientsPage <= 1 || mode === 'all';
  nextPageButton.disabled = clientsPage >= pages || mode === 'all';
}

search.addEventListener('input', () => paginateClients(true));
perPageSelect.addEventListener('change', () => paginateClients(true));
prevPageButton.addEventListener('click', () => { clientsPage -= 1; paginateClients(); });
nextPageButton.addEventListener('click', () => { clientsPage += 1; paginateClients(); });
paginateClients();
// Keyboard: «/» jumps to the search field, Escape clears it.
document.addEventListener('keydown',event=>{
  const typing=event.target instanceof HTMLElement&&(event.target.matches('input,textarea,select')||event.target.isContentEditable);
  if(event.key==='/'&&!typing){event.preventDefault();search.focus();search.select();return;}
  if(event.key==='Escape'&&document.activeElement===search&&search.value){search.value='';search.dispatchEvent(new Event('input'));}
});


const driverLicenseList = document.getElementById('driver-licenses-list');
const driverLicenseEditor = document.getElementById('driver-license-editor');
const driverLicenseEditorTitle = document.getElementById('driver-license-editor-title');
const driverLicenseError = document.getElementById('driver-license-error');
const driverLicenseForeign = document.getElementById('driver-license-foreign');
let editingDriverLicenseId = null;
let editingDriverLicenseCurrent = true;
let loadedDriverLicenses = [];
const countryInput = document.getElementById('driver-license-country');
const countrySuggestions = document.getElementById('driver-license-country-suggestions');
let countryTimer = null;

function syncDriverLicenseCountry() {
  const foreign = driverLicenseForeign.checked;
  countryInput.readOnly = !foreign;
  countryInput.classList.toggle('is-readonly', !foreign);
  if (!foreign) {
    countryInput.value = 'Россия';
    countrySuggestions.hidden = true;
    countrySuggestions.innerHTML = '';
  } else if (countryInput.value === 'Россия') {
    countryInput.value = '';
  }
}

function renderCountrySuggestions(names) {
  if (!names.length) {
    countrySuggestions.hidden = true;
    countrySuggestions.innerHTML = '';
    return;
  }
  countrySuggestions.hidden = false;
  countrySuggestions.innerHTML = names.map(name =>
    `<button class="relationship-candidate" type="button" data-country="${escapeHtml(name)}">${escapeHtml(name)}</button>`
  ).join('');
}

countryInput.addEventListener('input', () => {
  if (!driverLicenseForeign.checked) return;
  window.clearTimeout(countryTimer);
  const query = countryInput.value.trim();
  if (query.length < 2) {
    countrySuggestions.hidden = true;
    return;
  }
  countryTimer = window.setTimeout(async () => {
    try {
      const response = await fetch('/api/integrations/dadata/country?q=' + encodeURIComponent(query), {
        headers: { 'X-CRM-Token': crmToken },
      });
      if (!response.ok) { countrySuggestions.hidden = true; return; }
      const payload = await response.json();
      renderCountrySuggestions((payload.suggestions || []).filter(name => typeof name === 'string'));
    } catch (_) {
      countrySuggestions.hidden = true;
    }
  }, 250);
});

countrySuggestions.addEventListener('click', event => {
  const button = event.target.closest('[data-country]');
  if (!button) return;
  countryInput.value = button.dataset.country;
  countrySuggestions.hidden = true;
  countrySuggestions.innerHTML = '';
});

driverLicenseForeign.addEventListener('change', syncDriverLicenseCountry);

function driverLicenseField(id) {
  return document.getElementById(id);
}

function clearDriverLicenseEditor() {
  editingDriverLicenseId = null;
  editingDriverLicenseCurrent = true;
  driverLicenseEditorTitle.textContent = 'Новое ВУ';
  driverLicenseForeign.checked = false;
  ['country','series','number','issue-date','expiry-date','last-name','first-name','middle-name','cat-a','cat-b','cat-c','cat-d']
    .forEach(name => { driverLicenseField('driver-license-'+name).value = ''; });
  syncDriverLicenseCountry();
  driverLicenseError.hidden = true;
}

function renderDriverLicenses(licenses) {
  if (!licenses.length) {
    driverLicenseList.innerHTML = '<div class="muted">Водительские удостоверения ещё не добавлены.</div>';
    return;
  }
  driverLicenseList.innerHTML = licenses.map(license => {
    const categories = (license.categories || []).map(item => `${escapeHtml(item.category)} — с ${escapeHtml(item.experience_start_date)}`).join(', ') || 'Категории не указаны';
    const documentNumber = [license.series, license.number].filter(Boolean).join(' ');
    const country = license.is_foreign ? ` · ${escapeHtml(license.license_country || 'иностранное')}` : '';
    return `<div class="relationship-row"><div><strong>${license.is_current ? 'Текущее' : 'Историческое'} ВУ</strong><div>${escapeHtml(documentNumber || 'Без номера')}${country}</div><div class="field-hint">Выдано: ${escapeHtml(license.issue_date)} · Категории: ${categories}</div></div><div class="button-group"><button class="button button-secondary driver-license-edit" type="button" data-license-id="${license.id}">Изменить</button><button class="button button-secondary driver-license-delete" type="button" data-license-id="${license.id}">Удалить</button></div></div>`;
  }).join('');
}

async function loadDriverLicenses(clientId) {
  if (!driverLicenseList) return;
  driverLicenseEditor.hidden = true;
  clearDriverLicenseEditor();
  try {
    const response = await fetch(`/api/clients/${clientId}/driver-licenses`);
    if (!response.ok) throw new Error('Не удалось загрузить водительские удостоверения.');
    loadedDriverLicenses = await response.json();
    renderDriverLicenses(loadedDriverLicenses);
  } catch (error) {
    driverLicenseList.innerHTML = `<div class="field-hint">${escapeHtml(error.message)}</div>`;
  }
}

function openDriverLicenseEditor(license = null) {
  clearDriverLicenseEditor();
  editingDriverLicenseId = license?.id || null;
  editingDriverLicenseCurrent = license ? Boolean(license.is_current) : true;
  driverLicenseEditorTitle.textContent = license ? (license.is_current ? 'Изменить текущее ВУ' : 'Изменить историческое ВУ') : 'Новое ВУ';
  driverLicenseForeign.checked = Boolean(license?.is_foreign);
  const previous = license ? null : (loadedDriverLicenses.find(item => item.is_current) || loadedDriverLicenses[0] || null);
  const clientLastName = form.elements.last_name.value.trim();
  const clientFirstName = form.elements.first_name.value.trim();
  const clientMiddleName = form.elements.middle_name.value.trim();
  const values = {
    country: license?.license_country || (license?.is_foreign ? '' : 'Россия'),
    series: license?.series || '',
    number: license?.number || '',
    'issue-date': license?.issue_date || '',
    'expiry-date': license?.expiry_date || '',
    'last-name': license?.holder_last_name || (license ? '' : clientLastName),
    'first-name': license?.holder_first_name || (license ? '' : clientFirstName),
    'middle-name': license?.holder_middle_name || (license ? '' : clientMiddleName)
  };
  Object.entries(values).forEach(([name, value]) => { driverLicenseField('driver-license-'+name).value = value; });
  const categoriesToFill = license?.categories || previous?.categories || [];
  for (const category of categoriesToFill) {
    const input = driverLicenseField(`driver-license-cat-${category.category.toLowerCase()}`);
    if (input) input.value = category.experience_start_date || '';
  }
  syncDriverLicenseCountry();
  driverLicenseEditor.hidden = false;
}

function clearDriverLicenseFieldErrors() {
  document.querySelectorAll('#driver-license-editor .driver-license-invalid').forEach(input => input.classList.remove('driver-license-invalid'));
}
function markDriverLicenseFieldError(fieldId) {
  const input = driverLicenseField(fieldId);
  if (input) input.classList.add('driver-license-invalid');
}
function normalizeDriverLicenseDate(value) {
  const normalized = String(value || '').trim();
  const russianDate = normalized.match(/^([0-9]{2})\.([0-9]{2})\.([0-9]{4})$/);
  if (russianDate) return russianDate[3] + '-' + russianDate[2] + '-' + russianDate[1];
  return normalized;
}

function validateDriverLicenseDateField(fieldId) {
  const input = driverLicenseField(fieldId);
  if (!input.value) return true;
  return /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(normalizeDriverLicenseDate(input.value));
}

function validateDriverLicenseForm() {
  clearDriverLicenseFieldErrors();
  const errors = [];
  if (!driverLicenseField('driver-license-number').value.trim()) {
    markDriverLicenseFieldError('driver-license-number');
    errors.push('Укажите номер ВУ.');
  }
  if (!validateDriverLicenseDateField('driver-license-issue-date')) {
    markDriverLicenseFieldError('driver-license-issue-date');
    errors.push('Укажите корректную дату выдачи ВУ.');
  }
  if (!validateDriverLicenseDateField('driver-license-expiry-date')) {
    markDriverLicenseFieldError('driver-license-expiry-date');
    errors.push('Укажите корректную дату окончания ВУ.');
  }
  for (const category of ['a', 'b', 'c', 'd']) {
    const fieldId = 'driver-license-cat-' + category;
    if (!validateDriverLicenseDateField(fieldId)) {
      markDriverLicenseFieldError(fieldId);
      errors.push('Укажите корректную дату начала стажа категории ' + category.toUpperCase() + '.');
    }
  }
  if (!driverLicenseForeign.checked && !/^[0-9]{4}$/.test(driverLicenseField('driver-license-series').value.trim())) {
    markDriverLicenseFieldError('driver-license-series');
    errors.push('Серия российского ВУ должна содержать 4 цифры.');
  }
  if (!driverLicenseForeign.checked && !/^[0-9]{6}$/.test(driverLicenseField('driver-license-number').value.trim())) {
    markDriverLicenseFieldError('driver-license-number');
    errors.push('Номер российского ВУ должен содержать 6 цифр.');
  }
  if (driverLicenseForeign.checked && !driverLicenseField('driver-license-country').value.trim()) {
    markDriverLicenseFieldError('driver-license-country');
    errors.push('Для иностранного ВУ укажите страну выдачи.');
  }
  if (errors.length) {
    driverLicenseError.textContent = errors.join(' ');
    driverLicenseError.hidden = false;
    document.querySelector('#driver-license-editor .driver-license-invalid')?.focus();
    return false;
  }
  return true;
}

async function saveDriverLicense() {
  if (!editingClientId) return;
  driverLicenseError.hidden = true;
  if (!validateDriverLicenseForm()) return;
  const categories = ['A','B','C','D'].map(category => {
    const value = driverLicenseField(`driver-license-cat-${category.toLowerCase()}`).value;
    return value ? {category, experience_start_date: normalizeDriverLicenseDate(value)} : null;
  }).filter(Boolean);
  const payload = {
    is_current: editingDriverLicenseCurrent,
    is_foreign: driverLicenseForeign.checked,
    license_country: (driverLicenseForeign.checked ? driverLicenseField('driver-license-country').value.trim() : 'Россия') || null,
    series: driverLicenseField('driver-license-series').value.trim() || null,
    number: driverLicenseField('driver-license-number').value.trim(),
    issue_date: normalizeDriverLicenseDate(driverLicenseField('driver-license-issue-date').value) || null,
    expiry_date: normalizeDriverLicenseDate(driverLicenseField('driver-license-expiry-date').value) || null,
    holder_last_name: driverLicenseField('driver-license-last-name').value.trim() || null,
    holder_first_name: driverLicenseField('driver-license-first-name').value.trim() || null,
    holder_middle_name: driverLicenseField('driver-license-middle-name').value.trim() || null,
    categories
  };
  try {
    const response = await fetch(editingDriverLicenseId ? `/api/driver-licenses/${editingDriverLicenseId}` : `/api/clients/${editingClientId}/driver-licenses`, {
      method: editingDriverLicenseId ? 'PUT' : 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      let message = 'Не удалось сохранить ВУ.';
      try {
        const result = await response.json();
        if (Array.isArray(result.detail)) {
          const messages = result.detail.map(item => {
            const location = item.loc || [];
            if (location.includes('issue_date')) { markDriverLicenseFieldError('driver-license-issue-date'); return 'Укажите корректную дату выдачи ВУ.'; }
            if (location.includes('expiry_date')) { markDriverLicenseFieldError('driver-license-expiry-date'); return 'Укажите корректную дату окончания ВУ.'; }
            if (location.includes('number')) { markDriverLicenseFieldError('driver-license-number'); return 'Укажите корректный номер ВУ.'; }
            if (location.includes('series')) { markDriverLicenseFieldError('driver-license-series'); return 'Укажите корректную серию ВУ.'; }
            if (location.includes('categories')) {
              const categoryIndex = Number(location[location.indexOf('categories') + 1]);
              const category = Number.isInteger(categoryIndex) ? ['a', 'b', 'c', 'd'][categoryIndex] : null;
              if (category) {
                const fieldId = 'driver-license-cat-' + category;
                markDriverLicenseFieldError(fieldId);
                return 'Укажите корректную дату начала стажа категории ' + category.toUpperCase() + '.';
              }
              return 'Укажите корректные даты начала стажа.';
            }
            return item.msg;
          });
          message = messages.join(' ');
        } else message = result.detail || message;
      } catch (_) {}
      driverLicenseError.textContent = message;
      driverLicenseError.hidden = false;
      return;
    }
    await loadDriverLicenses(editingClientId);
  } catch (error) {
    driverLicenseError.textContent = error.message || 'Не удалось сохранить ВУ.';
    driverLicenseError.hidden = false;
  }
}

document.getElementById('new-driver-license')?.addEventListener('click', () => openDriverLicenseEditor());
document.getElementById('cancel-driver-license')?.addEventListener('click', () => {
  driverLicenseEditor.hidden = true;
  clearDriverLicenseEditor();
});
document.getElementById('save-driver-license')?.addEventListener('click', saveDriverLicense);
driverLicenseList?.addEventListener('click', async event => {
  const editButton = event.target.closest('.driver-license-edit');
  if (editButton) {
    const license = loadedDriverLicenses.find(item => item.id === editButton.dataset.licenseId);
    if (license) openDriverLicenseEditor(license);
    return;
  }
  const deleteButton = event.target.closest('.driver-license-delete');
  if (!deleteButton || !window.confirm('Точно удалить?')) return;
  try {
    const response = await fetch(`/api/driver-licenses/${deleteButton.dataset.licenseId}`, {method: 'DELETE'});
    if (!response.ok) {
      const result = await response.json().catch(() => ({}));
      throw new Error(result.detail || `Не удалось удалить ВУ (HTTP ${response.status}).`);
    }
    loadedDriverLicenses = loadedDriverLicenses.filter(item => item.id !== deleteButton.dataset.licenseId);
    renderDriverLicenses(loadedDriverLicenses);
  } catch (error) {
    driverLicenseError.textContent = error.message || 'Не удалось удалить ВУ.';
    driverLicenseError.hidden = false;
  }
});


const addressList = document.getElementById('client-addresses-list');
const addressEditor = document.getElementById('client-address-editor');
const addressFull = document.getElementById('client-address-full');
const addressSuggestions = document.getElementById('client-address-suggestions');
const addressOutageNote = document.createElement('p');
addressOutageNote.className = 'integration-hint address-outage';
addressOutageNote.textContent = 'Подсказки адресов временно недоступны — введите адрес вручную.';
addressOutageNote.hidden = true;
addressSuggestions.insertAdjacentElement('afterend', addressOutageNote);
const addressError = document.getElementById('client-address-error');
let editingAddressId = null;
let editingAddressRecord = null;
let clientAddresses = [];
let addressLookupTimer = null;
let addressLookupQuery = '';

function resetAddressEditor() {
  editingAddressId = null;
  editingAddressRecord = null;
  window.selectedAddressSuggestion = null;
  addressEditor.hidden = true;
  addressFull.value = '';
  ['postal','region','city','settlement','street','house','flat'].forEach(key => {
    document.getElementById('client-address-' + key).value = '';
  });
  document.getElementById('client-address-current').checked = true;
  addressSuggestions.hidden = true;
  addressSuggestions.innerHTML = '';
  addressError.hidden = true;
}
function renderClientAddresses() {
  if (!editingClientId) {
    addressList.innerHTML = '<div class="muted">Адрес можно добавить до сохранения клиента.</div>';
    return;
  }
  if (!clientAddresses.length) {
    addressList.innerHTML = '<div class="muted">Адреса ещё не добавлены.</div>';
    return;
  }
  addressList.innerHTML = clientAddresses.map(item => `<div class="relationship-item"><div><strong>${escapeHtml(item.full_address)}</strong><span class="tag">${item.is_current ? 'Текущий' : 'Исторический'}</span></div><div class="form-actions"><button type="button" class="button button-secondary address-edit" data-address-id="${item.id}">Изменить</button><button type="button" class="icon-button address-delete" data-address-id="${item.id}" title="Удалить адрес">×</button></div></div>`).join('');
}
async function loadClientAddresses() {
  if (!editingClientId) return;
  try {
    const response = await fetch(`/api/clients/${editingClientId}/addresses`);
    if (!response.ok) throw new Error();
    clientAddresses = await response.json();
    renderClientAddresses();
  } catch (error) {
    addressList.innerHTML = '<div class="muted">Не удалось загрузить адреса.</div>';
  }
}
function startAddressEdit(item = null) {
  resetAddressEditor();
  editingAddressId = item?.id || null;
  editingAddressRecord = item;
  window.selectedAddressSuggestion = null;
  addressFull.value = item?.full_address || '';
  const fields = {postal:'postal_code',region:'region',city:'city',settlement:'settlement',street:'street',house:'house',flat:'flat'};
  for (const [elementName, fieldName] of Object.entries(fields)) {
    document.getElementById('client-address-' + elementName).value = item?.[fieldName] || '';
  }
  document.getElementById('client-address-current').checked = item ? Boolean(item.is_current) : !clientAddresses.some(address => address.is_current);
  addressEditor.hidden = false;
  addressFull.focus();
}
document.getElementById('new-client-address').addEventListener('click', () => startAddressEdit());
document.getElementById('cancel-client-address').addEventListener('click', resetAddressEditor);
document.getElementById('save-client-address').addEventListener('click', async () => {
  const fullAddress = addressFull.value.trim();
  if (!fullAddress) {
    addressError.textContent = 'Укажите адрес.';
    addressError.hidden = false;
    addressFull.focus();
    return;
  }
  if (!editingClientId) {
    formError.hidden = true;
    insuranceContacts.querySelectorAll('.contact-value').forEach(updateContactValidity);
    if (!validateClientName()) {
      showFormError('Укажите имя или фамилию клиента.');
      form.elements.first_name.focus();
      return;
    }
    if (!form.checkValidity()) {
      showFormError('Заполните обязательные поля клиента перед сохранением адреса.');
      form.querySelector(':invalid')?.focus();
      return;
    }
    const formData = new FormData(form);
    const contacts = collectContacts();
    const insuranceTypes = contacts.filter(item => item.purpose === 'insurance').map(item => item.contact_type);
    if (!insuranceTypes.includes('phone') || !insuranceTypes.includes('email')) {
      showFormError('Укажите мобильный телефон и личный email для страхового оформления.');
      return;
    }
    const clientPayload = {
      client_type: 'person',
      last_name: formData.get('last_name').trim() || null,
      first_name: formData.get('first_name').trim() || null,
      middle_name: formData.get('middle_name').trim() || null,
      birth_date: formData.get('birth_date') || null,
      gender: formData.get('gender') || null,
      passport_series: formData.get('passport_series').trim() || null,
      passport_number: formData.get('passport_number').trim() || null,
      passport_issue_date: formData.get('passport_issue_date') || null,
      passport_issued_by: formData.get('passport_issued_by').trim() || null,
      passport_department_code: formData.get('passport_department_code').trim() || null,
      is_nonresident: form.elements.is_nonresident.checked,
      comment: formData.get('comment').trim() || null,
      contacts
    };
    const saveButton = document.getElementById('save-client-address');
    saveButton.disabled = true;
    try {
      const response = await fetch('/api/clients', {
        method: 'POST',
        headers: {'Content-Type':'application/json'},
        body: JSON.stringify(clientPayload)
      });
      const result = await response.json();
      if (!response.ok) {
        const message = Array.isArray(result.detail)
          ? result.detail.map(item => item.msg).join('; ')
          : (result.detail || 'Не удалось сохранить клиента.');
        throw new Error(message);
      }
      editingClientId = result.id;
      modalTitle.textContent = 'Карточка клиента';
      modalSubtitle.textContent = 'Редактирование основных данных и контактов';
      submitButton.textContent = 'Сохранить изменения';
      relationshipEditor.hidden = false;
      await loadRelationships();
      await loadDriverLicenses(editingClientId);
    } catch (error) {
      showFormError(error.message || 'Не удалось сохранить клиента перед добавлением адреса.');
      saveButton.disabled = false;
      return;
    }
  }
  const payload = {
    full_address: fullAddress,
    postal_code: document.getElementById('client-address-postal').value.trim() || null,
    region: document.getElementById('client-address-region').value.trim() || null,
    city: document.getElementById('client-address-city').value.trim() || null,
    settlement: document.getElementById('client-address-settlement').value.trim() || null,
    street: document.getElementById('client-address-street').value.trim() || null,
    house: document.getElementById('client-address-house').value.trim() || null,
    flat: document.getElementById('client-address-flat').value.trim() || null,
    fias_id: window.selectedAddressSuggestion?.data?.fias_id || editingAddressRecord?.fias_id || null,
    kladr_id: window.selectedAddressSuggestion?.data?.kladr_id || editingAddressRecord?.kladr_id || null,
    region_fias_id: window.selectedAddressSuggestion?.data?.region_fias_id || editingAddressRecord?.region_fias_id || null,
    city_fias_id: window.selectedAddressSuggestion?.data?.city_fias_id || editingAddressRecord?.city_fias_id || null,
    geo_lat: window.selectedAddressSuggestion?.data?.geo_lat || editingAddressRecord?.geo_lat || null,
    geo_lon: window.selectedAddressSuggestion?.data?.geo_lon || editingAddressRecord?.geo_lon || null,
    source: window.selectedAddressSuggestion ? 'dadata' : 'manual',
    is_current: document.getElementById('client-address-current').checked
  };
  const button = document.getElementById('save-client-address');
  button.disabled = true;
  try {
    const url = editingAddressId
      ? `/api/clients/${editingClientId}/addresses/${editingAddressId}`
      : `/api/clients/${editingClientId}/addresses`;
    const response = await fetch(url, {method: editingAddressId ? 'PUT' : 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(payload)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || 'Не удалось сохранить адрес.');
    window.selectedAddressSuggestion = null;
    resetAddressEditor();
    await loadClientAddresses();
    showToast('Адрес сохранён. Основные данные клиента сохраняются кнопкой внизу карточки.');
  } catch (error) {
    addressError.textContent = error.message || 'Не удалось сохранить адрес.';
    addressError.hidden = false;
  } finally {
    button.disabled = false;
  }
});
addressList.addEventListener('click', async event => {
  const edit = event.target.closest('.address-edit');
  const remove = event.target.closest('.address-delete');
  if (edit) {
    const item = clientAddresses.find(address => address.id === edit.dataset.addressId);
    if (item) startAddressEdit(item);
  } else if (remove && editingClientId && window.confirm('Точно удалить адрес?')) {
    const response = await fetch(`/api/clients/${editingClientId}/addresses/${remove.dataset.addressId}`, {method:'DELETE'});
    if (response.ok) await loadClientAddresses();
  }
});
addressFull.addEventListener('input', () => {
  window.selectedAddressSuggestion = null;
  const query = addressFull.value.trim();
  addressOutageNote.hidden = true;
  if (addressLookupTimer) clearTimeout(addressLookupTimer);
  if (query.length < 3) {
    addressSuggestions.hidden = true;
    addressSuggestions.innerHTML = '';
    return;
  }
  addressLookupTimer = setTimeout(async () => {
    addressLookupQuery = query;
    try {
      const response = await fetch('/api/integrations/dadata/address?q=' + encodeURIComponent(query), {
        headers: { 'X-CRM-Token': crmToken },
      });
      if (!response.ok) throw new Error();
      const result = await response.json();
      if (addressFull.value.trim() !== addressLookupQuery || !result.suggestions?.length) {
        addressSuggestions.hidden = true;
        addressSuggestions.innerHTML = '';
        return;
      }
      addressSuggestions.hidden = false;
      addressSuggestions.innerHTML = result.suggestions.map((suggestion, index) => `<button type="button" class="relationship-candidate address-suggestion" data-suggestion-index="${index}">${escapeHtml(suggestion.value || '')}</button>`).join('');
      addressSuggestions._suggestions = result.suggestions;
    } catch (error) {
      addressSuggestions.hidden = true;
      addressSuggestions.innerHTML = '';
      addressOutageNote.hidden = false;
    }
  }, 350);
});
addressSuggestions.addEventListener('click', event => {
  const button = event.target.closest('.address-suggestion');
  if (!button) return;
  const suggestion = addressSuggestions._suggestions?.[Number(button.dataset.suggestionIndex)];
  if (!suggestion) return;
  window.selectedAddressSuggestion = suggestion;
  addressFull.value = suggestion.value || '';
  const data = suggestion.data || {};
  const map = {postal:'postal_code',region:'region_with_type',city:'city_with_type',settlement:'settlement_with_type',street:'street_with_type',house:'house',flat:'flat'};
  for (const [elementName, fieldName] of Object.entries(map)) {
    const input = document.getElementById('client-address-' + elementName);
    if (input) input.value = data[fieldName] || '';
  }
  addressSuggestions.hidden = true;
  addressSuggestions.innerHTML = '';
});


const passportCodeInput = form.elements.passport_department_code;
const passportIssuerSuggestions = document.getElementById('passport-issuer-suggestions');
const passportOutageNote = document.createElement('p');
passportOutageNote.className = 'integration-hint passport-outage';
passportOutageNote.textContent = 'Подсказки по коду подразделения временно недоступны — заполните поле «Кем выдан» вручную.';
passportOutageNote.hidden = true;
passportIssuerSuggestions.insertAdjacentElement('afterend', passportOutageNote);
let passportLookupTimer = null;
let passportLookupQuery = '';
passportCodeInput.addEventListener('input', () => {
  if (passportLookupTimer) clearTimeout(passportLookupTimer);
  const query = passportCodeInput.value.trim();
  passportOutageNote.hidden = true;
  if (query.length < 3) {
    passportIssuerSuggestions.hidden = true;
    passportIssuerSuggestions.innerHTML = '';
    return;
  }
  passportLookupTimer = setTimeout(async () => {
    passportLookupQuery = query;
    try {
      const response = await fetch('/api/integrations/dadata/fms-unit?q=' + encodeURIComponent(query), {
        headers: { 'X-CRM-Token': crmToken },
      });
      if (!response.ok) throw new Error();
      const result = await response.json();
      if (passportCodeInput.value.trim() !== passportLookupQuery || !result.suggestions?.length) {
        passportIssuerSuggestions.hidden = true;
        passportIssuerSuggestions.innerHTML = '';
        return;
      }
      passportIssuerSuggestions.hidden = false;
      passportIssuerSuggestions.innerHTML = result.suggestions.map((item, index) => `<button type="button" class="relationship-candidate passport-issuer-suggestion" data-suggestion-index="${index}">${escapeHtml(item.value || '')}</button>`).join('');
      passportIssuerSuggestions._suggestions = result.suggestions;
    } catch (error) {
      passportIssuerSuggestions.hidden = true;
      passportIssuerSuggestions.innerHTML = '';
      passportOutageNote.hidden = false;
    }
  }, 350);
});
passportIssuerSuggestions.addEventListener('click', event => {
  const button = event.target.closest('.passport-issuer-suggestion');
  if (!button) return;
  const suggestion = passportIssuerSuggestions._suggestions?.[Number(button.dataset.suggestionIndex)];
  if (!suggestion) return;
  passportCodeInput.value = suggestion.data?.code || passportCodeInput.value;
  form.elements.passport_issued_by.value = suggestion.data?.name || suggestion.value || '';
  passportIssuerSuggestions.hidden = true;
  passportIssuerSuggestions.innerHTML = '';
});
