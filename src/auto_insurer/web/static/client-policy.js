(() => {
  const backdrop = document.querySelector('[data-policy-add-drawer]');
  if (!backdrop) return;

  const clientId = backdrop.dataset.clientId || '';
  const form = backdrop.querySelector('[data-policy-add-form]');
  const status = backdrop.querySelector('[data-policy-add-status]');

  const iso = value => new Date(value.getTime() - value.getTimezoneOffset() * 60000)
    .toISOString().slice(0, 10);

  function showStatus(text, error = false) {
    status.textContent = text;
    status.hidden = false;
    status.classList.toggle('is-error', error);
  }

  function defaults() {
    const today = new Date();
    const end = new Date(today.getFullYear() + 1, today.getMonth(), today.getDate() - 1);
    form.elements.issued_at.value = iso(today);
    form.elements.start_date.value = iso(today);
    form.elements.end_date.value = iso(end);
  }

  function open() {
    status.hidden = true;
    form.reset();
    defaults();
    backdrop.hidden = false;
    document.body.classList.add('message-drawer-open');
    form.elements.insurer_name.focus();
  }

  function close() {
    backdrop.hidden = true;
    document.body.classList.remove('message-drawer-open');
  }

  async function submit(event) {
    event.preventDefault();
    status.hidden = true;
    const data = Object.fromEntries(new FormData(form).entries());
    const payload = {
      insurer_name: data.insurer_name.trim(),
      product_name: data.product_name.trim() || null,
      policy_number: data.policy_number.trim() || null,
      premium_amount: data.premium_amount,
      commission_amount: data.commission_amount || null,
      payment_status: data.payment_status,
      issued_at: data.issued_at,
      start_date: data.start_date,
      end_date: data.end_date,
      vehicle_id: data.vehicle_id || null,
      notes: data.notes.trim() || null,
    };
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      const response = await fetch('/api/clients/' + clientId + '/policies', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = Array.isArray(result.detail)
          ? result.detail.map(item => item.msg).join('; ')
          : result.detail;
        throw new Error(detail || 'Не удалось сохранить полис.');
      }
      showStatus('Полис добавлен. Напоминание о продлении появится в задачах.');
      window.setTimeout(() => window.location.reload(), 700);
    } catch (error) {
      showStatus(error.message, true);
      button.disabled = false;
    }
  }

  document.addEventListener('click', event => {
    if (event.target.closest('[data-policy-add]')) {
      event.preventDefault();
      open();
      return;
    }
    if (event.target.closest('[data-policy-add-close]') || event.target.closest('[data-policy-add-cancel]')) {
      close();
      return;
    }
    if (event.target === backdrop) close();
  });

  form.addEventListener('submit', submit);

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !backdrop.hidden) close();
  });
})();
