const modal = document.getElementById('client-modal');
const form = document.getElementById('client-form');
const formError = document.getElementById('form-error');
const insuranceContacts = document.getElementById('insurance-contacts');
const modalTitle = document.getElementById('client-modal-title');
const modalSubtitle = document.getElementById('client-modal-subtitle');
const submitButton = form.querySelector('button[type="submit"]');
let editingClientId = null;

function resetInsuranceContacts() {
    insuranceContacts.innerHTML = `
        <div class="contact-row">
            <select class="contact-type" aria-label="Тип контакта"><option value="phone">Мобильный телефон</option></select>
            <input class="contact-value" type="tel" placeholder="+7 900 000-00-00" required>
            <label class="primary-contact"><input class="contact-primary" type="checkbox"> ★</label>
            <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
        </div>
        <div class="contact-row">
            <select class="contact-type" aria-label="Тип контакта"><option value="email">Личный email</option></select>
            <input class="contact-value" type="email" placeholder="name@example.ru" required>
            <label class="primary-contact"><input class="contact-primary" type="checkbox"> ★</label>
            <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
        </div>
    `;
}

function resetFormState() {
    form.reset();
    resetInsuranceContacts();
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
    row.innerHTML = `
        <select class="contact-type" aria-label="Тип контакта">
            <option value="phone" ${type === 'phone' ? 'selected' : ''}>Телефон</option>
            <option value="email" ${type === 'email' ? 'selected' : ''}>Email</option>
        </select>
        <input class="contact-value" type="text" placeholder="Значение" value="${escapeHtml(contact?.value || '')}">
        <label class="primary-contact"><input class="contact-primary" type="checkbox" ${contact?.is_primary ? 'checked' : ''}> ★</label>
        <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
    `;
    insuranceContacts.appendChild(row);
}

document.querySelector('[data-add-insurance-contact]').addEventListener('click', () => addInsuranceContact());
insuranceContacts.addEventListener('click', (event) => {
    const button = event.target.closest('.remove-contact');
    if (button && insuranceContacts.querySelectorAll('.contact-row').length > 2) {
        button.closest('.contact-row').remove();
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

function collectContacts() {
    const contacts = [];
    insuranceContacts.querySelectorAll('.contact-row').forEach((row) => {
        const value = row.querySelector('.contact-value').value.trim();
        if (!value) return;
        contacts.push({
            contact_type: row.querySelector('.contact-type').value,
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
        modal.hidden = false;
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
