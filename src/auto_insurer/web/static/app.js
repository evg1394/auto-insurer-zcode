const modal = document.getElementById('client-modal');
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
let editingClientId = null;
let selectedRelatedClientId = null;
let allRelationshipCandidates = null;
const phoneSearchTimers = new WeakMap();

const EMAIL_PATTERN = /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z0-9]{2,}$/;

function normalizePhone(value) {
    let digits = String(value || '').replace(/\D/g, '');
    if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) {
        digits = digits.slice(1);
    }
    if (digits.length !== 10) return '';
    return `+7${digits}`;
}

function formatPhone(value) {
    let digits = String(value || '').replace(/\D/g, '');
    if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) {
        digits = digits.slice(1);
    }
    digits = digits.slice(0, 10);
    if (!digits) return '+7 ';

    let result = '+7 (' + digits.slice(0, 3);
    if (digits.length >= 3) result += ') ';
    if (digits.length > 3) result += digits.slice(3, 6);
    if (digits.length >= 6) result += '-';
    if (digits.length > 6) result += digits.slice(6, 8);
    if (digits.length >= 8) result += '-';
    if (digits.length > 8) result += digits.slice(8, 10);
    return result;
}

function phoneDigits(value) {
    let digits = String(value || '').replace(/\D/g, '');
    if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) {
        digits = digits.slice(1);
    }
    return digits.slice(0, 10);
}

function validateEmail(value) {
    const email = String(value || '').trim();
    return email.length > 0 && !email.includes('..') && EMAIL_PATTERN.test(email);
}

function updateContactValidity(input) {
    if (input.dataset.contactKind === 'phone') {
        input.setCustomValidity(normalizePhone(input.value) ? '' : 'Введите +7 и 10 цифр номера.');
    } else if (input.dataset.contactKind === 'email') {
        input.setCustomValidity(validateEmail(input.value) ? '' : 'Введите корректный email латиницей.');
    } else {
        input.setCustomValidity('');
    }
}

function resetInsuranceContacts() {
    insuranceContacts.innerHTML = `
        <div class="contact-row">
            <select class="contact-type" aria-label="Тип контакта"><option value="phone">Мобильный телефон</option></select>
            <div class="contact-input-wrap">
                <input class="contact-value phone-input" type="tel" inputmode="numeric" autocomplete="tel" placeholder="+7 (___) ___-__-__" maxlength="18" data-contact-kind="phone" value="+7 " required>
                <div class="phone-match-panel" hidden></div>
            </div>
            <label class="primary-contact"><input class="contact-primary" type="checkbox"> ★</label>
            <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
        </div>
        <div class="contact-row">
            <select class="contact-type" aria-label="Тип контакта"><option value="email">Личный email</option></select>
            <div class="contact-input-wrap">
                <input class="contact-value email-input" type="email" inputmode="email" autocomplete="email" placeholder="name@example.ru" data-contact-kind="email" required>
                <div class="field-hint" aria-live="polite"></div>
            </div>
            <label class="primary-contact"><input class="contact-primary" type="checkbox"> ★</label>
            <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
        </div>
    `;
    bindContactInputs(insuranceContacts);
}

function resetRelationshipState() {
    selectedRelatedClientId = null;
    allRelationshipCandidates = null;
    relationshipSearch.value = '';
    relationshipCandidates.hidden = true;
    relationshipCandidates.innerHTML = '';
    relationshipEditor.hidden = true;
    relationshipsList.innerHTML = '<div class="muted">Сохраните клиента, чтобы добавлять связи.</div>';
}

function resetFormState() {
    form.reset();
    resetInsuranceContacts();
    resetRelationshipState();
    editingClientId = null;
    modalTitle.textContent = 'Новый клиент';
    modalSubtitle.textContent = 'Основные данные и контакты для страхования';
    submitButton.textContent = 'Сохранить клиента';
    formError.hidden = true;
}

function openModal() {
    resetFormState();
    modal.hidden = false;
    setTimeout(() => form.querySelector('input[name="last_name"]').focus(), 0);
}

function closeModal() {
    modal.hidden = true;
    resetFormState();
}

document.querySelectorAll('[data-open-client-form]').forEach((button) => {
    button.addEventListener('click', openModal);
});
document.querySelectorAll('[data-close-client-form]').forEach((button) => {
    button.addEventListener('click', closeModal);
});
modal.addEventListener('click', (event) => {
    if (event.target === modal) closeModal();
});
document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !modal.hidden) closeModal();
});

function addInsuranceContact(contact = null) {
    const row = document.createElement('div');
    row.className = 'contact-row';
    const type = contact?.contact_type || 'phone';
    const value = contact?.value || '';
    row.innerHTML = `
        <select class="contact-type" aria-label="Тип контакта">
            <option value="phone" ${type === 'phone' ? 'selected' : ''}>Телефон</option>
            <option value="email" ${type === 'email' ? 'selected' : ''}>Email</option>
        </select>
        <div class="contact-input-wrap">
            <input class="contact-value" type="text" placeholder="Значение" value="${escapeHtml(value)}">
            <div class="phone-match-panel" hidden></div>
            <div class="field-hint" aria-live="polite"></div>
        </div>
        <label class="primary-contact"><input class="contact-primary" type="checkbox" ${contact?.is_primary ? 'checked' : ''}> ★</label>
        <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
    `;
    insuranceContacts.appendChild(row);
    configureContactRow(row, value);
}

document.querySelector('[data-add-insurance-contact]').addEventListener('click', () => addInsuranceContact());
insuranceContacts.addEventListener('click', (event) => {
    const button = event.target.closest('.remove-contact');
    if (button && insuranceContacts.querySelectorAll('.contact-row').length > 2) {
        button.closest('.contact-row').remove();
    }
});
insuranceContacts.addEventListener('change', (event) => {
    if (event.target.classList.contains('contact-type')) {
        configureContactRow(event.target.closest('.contact-row'));
    }
});

function escapeHtml(value) {
    return String(value)
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
}

function configureContactRow(row, initialValue = null) {
    const type = row.querySelector('.contact-type').value;
    const input = row.querySelector('.contact-value');
    const matchPanel = row.querySelector('.phone-match-panel');
    const hint = row.querySelector('.field-hint');

    if (type === 'phone') {
        input.type = 'tel';
        input.inputMode = 'numeric';
        input.autocomplete = 'tel';
        input.maxLength = 18;
        input.placeholder = '+7 (___) ___-__-__';
        input.dataset.contactKind = 'phone';
        input.classList.add('phone-input');
        input.classList.remove('email-input');
        input.value = formatPhone(initialValue ?? input.value);
        if (hint) hint.textContent = '';
        bindPhoneInput(input, matchPanel);
    } else {
        input.type = 'email';
        input.inputMode = 'email';
        input.autocomplete = 'email';
        input.maxLength = 255;
        input.placeholder = 'name@example.ru';
        input.dataset.contactKind = 'email';
        input.classList.add('email-input');
        input.classList.remove('phone-input');
        input.value = initialValue ?? input.value;
        if (matchPanel) {
            matchPanel.hidden = true;
            matchPanel.innerHTML = '';
        }
        bindEmailInput(input, hint);
    }
    updateContactValidity(input);
}

function bindContactInputs(container) {
    container.querySelectorAll('.contact-row').forEach((row) => configureContactRow(row));
}

function bindPhoneInput(input, panel) {
    if (input.dataset.phoneBound === 'true') return;
    input.dataset.phoneBound = 'true';
    input.addEventListener('focus', () => {
        if (!input.value) input.value = '+7 ';
    });
    input.addEventListener('input', () => {
        input.value = formatPhone(input.value);
        updateContactValidity(input);
        schedulePhoneLookup(input, panel);
    });
    input.addEventListener('blur', () => {
        updateContactValidity(input);
    });
}

function bindEmailInput(input, hint) {
    if (input.dataset.emailBound === 'true') return;
    input.dataset.emailBound = 'true';
    input.addEventListener('input', () => {
        updateContactValidity(input);
        if (hint) {
            hint.textContent = input.value && !validateEmail(input.value)
                ? 'Формат: name@example.ru; только латиница, один @, без двух точек подряд.'
                : '';
        }
    });
}

function schedulePhoneLookup(input, panel) {
    const previousTimer = phoneSearchTimers.get(input);
    if (previousTimer) clearTimeout(previousTimer);
    const digits = phoneDigits(input.value);
    if (digits.length < 4) {
        panel.hidden = true;
        panel.innerHTML = '';
        return;
    }

    panel.hidden = false;
    panel.innerHTML = '<div class="phone-match-loading">Проверяю номер…</div>';
    const timer = setTimeout(() => lookupPhoneMatches(input, panel, digits), 180);
    phoneSearchTimers.set(input, timer);
}

async function lookupPhoneMatches(input, panel, digits) {
    const params = new URLSearchParams({ q: digits });
    if (editingClientId) params.set('exclude_client_id', editingClientId);
    try {
        const response = await fetch(`/api/clients/phone-matches?${params}`);
        if (!response.ok) throw new Error('Не удалось проверить номер.');
        const matches = await response.json();
        if (!phoneDigits(input.value) || phoneDigits(input.value) !== digits) return;

        if (!matches.length) {
            panel.innerHTML = '<div class="phone-match-empty">Совпадений не найдено</div>';
            return;
        }

        const title = digits.length === 10
            ? `Найдено совпадений: ${matches.length}`
            : `Совпадения по введённым цифрам: ${matches.length}`;
        panel.innerHTML = `
            <div class="phone-match-title">${title}</div>
            <ul>
                ${matches.map((match) => `<li><strong>${escapeHtml(match.name)}</strong><span>${escapeHtml(match.phone)}</span></li>`).join('')}
            </ul>
        `;
    } catch (error) {
        panel.hidden = true;
    }
}

function collectContacts() {
    const contacts = [];
    insuranceContacts.querySelectorAll('.contact-row').forEach((row) => {
        const input = row.querySelector('.contact-value');
        const type = row.querySelector('.contact-type').value;
        const rawValue = input.value.trim();
        if (!rawValue) return;
        const value = type === 'phone' ? normalizePhone(rawValue) : rawValue;
        if (!value) return;
        contacts.push({
            contact_type: type,
            value,
            purpose: 'insurance',
            is_primary: row.querySelector('.contact-primary').checked,
        });
    });

    document.querySelectorAll('[data-channel]').forEach((input) => {
        const value = input.value.trim();
        if (!value) return;
        contacts.push({
            contact_type: input.dataset.channel,
            value,
            purpose: 'communication',
            is_primary: true,
        });
    });
    return contacts;
}

function showFormError(message) {
    formError.textContent = message;
    formError.hidden = false;
}

function fillContactRows(contacts) {
    insuranceContacts.innerHTML = '';
    const insurance = contacts.filter((contact) => contact.purpose === 'insurance');
    const communication = contacts.filter((contact) => contact.purpose === 'communication');

    insurance.forEach((contact) => addInsuranceContact(contact));
    if (!insurance.length) resetInsuranceContacts();

    const channels = { telegram: '', max: '', whatsapp: '' };
    communication.forEach((contact) => {
        if (Object.hasOwn(channels, contact.contact_type)) channels[contact.contact_type] = contact.value;
    });
    document.querySelectorAll('[data-channel]').forEach((input) => {
        input.value = channels[input.dataset.channel] || '';
    });
}

async function loadRelationships() {
    if (!editingClientId) return;
    try {
        const response = await fetch(`/api/clients/${editingClientId}/relationships`);
        if (!response.ok) throw new Error('Не удалось загрузить связи.');
        const relationships = await response.json();
        renderRelationships(relationships);
    } catch (error) {
        relationshipsList.innerHTML = '<div class="muted">Не удалось загрузить связанные клиенты.</div>';
    }
}

function renderRelationships(relationships) {
    if (!relationships.length) {
        relationshipsList.innerHTML = '<div class="muted">Пока нет связанных клиентов.</div>';
        return;
    }
    relationshipsList.innerHTML = relationships.map((item) => `
        <div class="relationship-item">
            <div>
                <strong>${escapeHtml(item.related_client_name)}</strong>
                <span class="tag">${item.relationship_type === 'family' ? 'Семья' : 'Связанный клиент'}</span>
            </div>
            <button class="icon-button relationship-remove" type="button" data-relationship-id="${item.id}" title="Удалить связь">×</button>
        </div>
    `).join('');
}

async function loadRelationshipCandidates() {
    if (allRelationshipCandidates) return allRelationshipCandidates;
    const response = await fetch('/api/clients?limit=500');
    if (!response.ok) throw new Error('Не удалось загрузить список клиентов.');
    allRelationshipCandidates = await response.json();
    return allRelationshipCandidates;
}

function renderRelationshipCandidates(query) {
    const normalized = query.trim().toLowerCase();
    if (!normalized) {
        relationshipCandidates.hidden = true;
        relationshipCandidates.innerHTML = '';
        selectedRelatedClientId = null;
        return;
    }

    const candidates = (allRelationshipCandidates || [])
        .filter((client) => client.id !== editingClientId)
        .map((client) => ({
            id: client.id,
            name: [client.last_name, client.first_name, client.middle_name].filter(Boolean).join(' ') || 'Без имени',
        }))
        .filter((client) => client.name.toLowerCase().includes(normalized))
        .slice(0, 8);

    if (!candidates.length) {
        relationshipCandidates.hidden = false;
        relationshipCandidates.innerHTML = '<div class="muted">Совпадений не найдено.</div>';
        selectedRelatedClientId = null;
        return;
    }

    relationshipCandidates.hidden = false;
    relationshipCandidates.innerHTML = candidates.map((client) => `
        <button class="relationship-candidate" type="button" data-client-id="${client.id}">${escapeHtml(client.name)}</button>
    `).join('');
}

relationshipSearch.addEventListener('focus', async () => {
    if (!editingClientId) return;
    relationshipEditor.hidden = false;
    try {
        await loadRelationshipCandidates();
        renderRelationshipCandidates(relationshipSearch.value);
    } catch (error) {
        relationshipCandidates.hidden = false;
        relationshipCandidates.innerHTML = '<div class="muted">Не удалось загрузить клиентов.</div>';
    }
});

relationshipSearch.addEventListener('input', async () => {
    selectedRelatedClientId = null;
    try {
        await loadRelationshipCandidates();
        renderRelationshipCandidates(relationshipSearch.value);
    } catch (error) {
        relationshipCandidates.hidden = false;
        relationshipCandidates.innerHTML = '<div class="muted">Не удалось загрузить клиентов.</div>';
    }
});

relationshipCandidates.addEventListener('click', (event) => {
    const candidate = event.target.closest('.relationship-candidate');
    if (!candidate) return;
    selectedRelatedClientId = candidate.dataset.clientId;
    relationshipSearch.value = candidate.textContent.trim();
    relationshipCandidates.hidden = true;
});

addRelationshipButton.addEventListener('click', async () => {
    if (!editingClientId || !selectedRelatedClientId) {
        relationshipCandidates.hidden = false;
        relationshipCandidates.innerHTML = '<div class="muted">Сначала выберите клиента из списка.</div>';
        return;
    }
    addRelationshipButton.disabled = true;
    try {
        const response = await fetch(`/api/clients/${editingClientId}/relationships`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                related_client_id: selectedRelatedClientId,
                relationship_type: relationshipType.value,
            }),
        });
        if (!response.ok) {
            const result = await response.json().catch(() => ({}));
            throw new Error(result.detail || 'Не удалось добавить связь.');
        }
        relationshipSearch.value = '';
        selectedRelatedClientId = null;
        relationshipCandidates.hidden = true;
        relationshipCandidates.innerHTML = '';
        await loadRelationships();
    } catch (error) {
        relationshipCandidates.hidden = false;
        relationshipCandidates.innerHTML = `<div class="field-hint">${escapeHtml(error.message)}</div>`;
    } finally {
        addRelationshipButton.disabled = false;
    }
});

relationshipsList.addEventListener('click', async (event) => {
    const button = event.target.closest('.relationship-remove');
    if (!button || !editingClientId) return;
    const relationshipId = button.dataset.relationshipId;
    const response = await fetch(`/api/clients/${editingClientId}/relationships/${relationshipId}`, { method: 'DELETE' });
    if (response.ok) await loadRelationships();
});

async function openClient(clientId) {
    resetFormState();
    try {
        const response = await fetch(`/api/clients/${clientId}`);
        if (!response.ok) throw new Error('Не удалось загрузить клиента.');
        const client = await response.json();
        editingClientId = client.id;
        modalTitle.textContent = 'Карточка клиента';
        modalSubtitle.textContent = 'Редактирование основных данных и контактов';
        submitButton.textContent = 'Сохранить изменения';
        form.elements.last_name.value = client.last_name || '';
        form.elements.first_name.value = client.first_name || '';
        form.elements.middle_name.value = client.middle_name || '';
        form.elements.birth_date.value = client.birth_date || '';
        form.elements.gender.value = client.gender || '';
        form.elements.comment.value = client.comment || '';
        fillContactRows(client.contacts || []);
        relationshipEditor.hidden = false;
        relationshipsList.innerHTML = '<div class="muted">Загружаю связи…</div>';
        modal.hidden = false;
        await loadRelationships();
        setTimeout(() => form.querySelector('input[name="last_name"]').focus(), 0);
    } catch (error) {
        window.alert(error.message || 'Не удалось открыть клиента.');
    }
}

document.querySelectorAll('.client-row[data-client-id]').forEach((row) => {
    row.addEventListener('dblclick', () => openClient(row.dataset.clientId));
});

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    formError.hidden = true;

    insuranceContacts.querySelectorAll('.contact-value').forEach((input) => updateContactValidity(input));
    if (!form.checkValidity()) {
        showFormError('Проверьте телефон и email: телефон должен быть +7 и 10 цифр, email — корректного латинского формата.');
        form.querySelector(':invalid')?.focus();
        return;
    }

    const data = new FormData(form);
    const contacts = collectContacts();
    const insuranceTypes = contacts.filter((contact) => contact.purpose === 'insurance').map((contact) => contact.contact_type);

    if (!insuranceTypes.includes('phone') || !insuranceTypes.includes('email')) {
        showFormError('Укажите мобильный телефон и личный email для страхового оформления.');
        return;
    }

    const payload = {
        client_type: 'person',
        last_name: data.get('last_name').trim() || null,
        first_name: data.get('first_name').trim() || null,
        middle_name: data.get('middle_name').trim() || null,
        birth_date: data.get('birth_date') || null,
        gender: data.get('gender') || null,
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
                if (Array.isArray(result.detail)) {
                    message = result.detail.map((item) => item.msg).join('; ');
                } else if (result.detail) {
                    message = result.detail;
                }
            } catch (_) {}
            showFormError(message);
            return;
        }

        closeModal();
        window.location.reload();
    } catch (error) {
        showFormError('Нет связи с локальным сервером CRM.');
    }
});

const search = document.getElementById('client-search');
search.addEventListener('input', () => {
    const query = search.value.trim().toLowerCase();
    document.querySelectorAll('.client-row').forEach((row) => {
        row.hidden = query && !row.dataset.search.includes(query);
    });
});
