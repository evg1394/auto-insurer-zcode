const modal = document.getElementById('client-modal');
const form = document.getElementById('client-form');
const formError = document.getElementById('form-error');
const insuranceContacts = document.getElementById('insurance-contacts');

function openModal() {
    modal.hidden = false;
    formError.hidden = true;
    setTimeout(() => form.querySelector('input[name="last_name"]').focus(), 0);
}

function closeModal() {
    modal.hidden = true;
    form.reset();
    insuranceContacts.querySelectorAll('.contact-row').forEach((row, index) => {
        if (index > 1) row.remove();
    });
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

function addInsuranceContact() {
    const row = document.createElement('div');
    row.className = 'contact-row';
    row.innerHTML = `
        <select class="contact-type" aria-label="Тип контакта">
            <option value="phone">Телефон</option>
            <option value="email">Email</option>
        </select>
        <input class="contact-value" type="text" placeholder="Значение">
        <button class="icon-button remove-contact" type="button" title="Удалить">×</button>
    `;
    insuranceContacts.appendChild(row);
}

document.querySelector('[data-add-insurance-contact]').addEventListener('click', addInsuranceContact);
insuranceContacts.addEventListener('click', (event) => {
    const button = event.target.closest('.remove-contact');
    if (button && insuranceContacts.querySelectorAll('.contact-row').length > 2) {
        button.closest('.contact-row').remove();
    }
});

function collectContacts() {
    const contacts = [];
    insuranceContacts.querySelectorAll('.contact-row').forEach((row) => {
        const value = row.querySelector('.contact-value').value.trim();
        if (!value) return;
        contacts.push({
            contact_type: row.querySelector('.contact-type').value,
            value,
            purpose: 'insurance',
            is_primary: false,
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

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    formError.hidden = true;

    const data = new FormData(form);
    const contacts = collectContacts();
    const insuranceTypes = contacts.filter((contact) => contact.purpose === 'insurance').map((contact) => contact.contact_type);

    if (!insuranceTypes.includes('phone') || !insuranceTypes.includes('email')) {
        formError.textContent = 'Укажите мобильный телефон и личный email для страхового оформления.';
        formError.hidden = false;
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

    const response = await fetch('/api/clients', {
        method: 'POST',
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
        formError.textContent = message;
        formError.hidden = false;
        return;
    }

    closeModal();
    window.location.reload();
});

const search = document.getElementById('client-search');
search.addEventListener('input', () => {
    const query = search.value.trim().toLowerCase();
    document.querySelectorAll('.client-row').forEach((row) => {
        row.hidden = query && !row.dataset.search.includes(query);
    });
});
