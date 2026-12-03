(() => {
  const backdrop = document.querySelector('[data-policy-drawer]');
  const body = backdrop?.querySelector('[data-policy-body]');
  const title = backdrop?.querySelector('#policy-drawer-title');
  if (!backdrop || !body) return;

  let current = null;

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  const formatDate = value => value
    ? new Date(value + 'T00:00:00').toLocaleDateString('ru-RU')
    : '—';

  const toast = (message, error = false) => {
    let box = document.querySelector('.policy-toast');
    if (!box) {
      box = document.createElement('div');
      box.className = 'policy-toast';
      document.body.appendChild(box);
    }
    box.textContent = message;
    box.classList.toggle('is-error', error);
    box.classList.add('is-visible');
    clearTimeout(box._timer);
    box._timer = setTimeout(() => box.classList.remove('is-visible'), 3200);
  };

  const money = (text, currency = 'RUB') => text ? text + (currency === 'RUB' ? ' ₽' : ' ' + currency) : '—';

  function termProgress(policy) {
    if (!policy.start_date || !policy.end_date) return null;
    const start = new Date(policy.start_date + 'T00:00:00').getTime();
    const end = new Date(policy.end_date + 'T00:00:00').getTime();
    if (end <= start) return 0;
    return Math.max(0, Math.min(100, Math.round(((Date.now() - start) / (end - start)) * 100)));
  }

  function render(policy) {
    current = policy;
    title.textContent = 'Полис ' + (policy.policy_number || 'без номера');
    const progress = termProgress(policy);
    const tone = policy.status === 'active' || policy.status === 'issued' ? 'mint'
      : policy.status === 'expired' ? 'gold' : 'burgundy';
    const urgent = policy.days_left <= 14;
    body.innerHTML =
      '<div class="policy-drawer-summary">' +
        '<div><span class="status-pill" data-tone="' + tone + '">' + escapeHtml(policy.status_label) + '</span>' +
          '<h3>' + escapeHtml(policy.insurer_name) + '</h3>' +
          '<p class="policy-drawer-sub">' + escapeHtml(policy.product_name || 'Продукт не указан') + ' · ' +
          escapeHtml(policy.policy_number || 'без номера') + '</p></div>' +
        '<div class="policy-drawer-money"><b>' + escapeHtml(money(policy.premium_text, policy.currency)) + '</b>' +
          '<span>КВ ' + escapeHtml(money(policy.commission_text, policy.currency)) + '</span></div>' +
      '</div>' +
      (progress !== null
        ? '<div class="policy-term"><div class="policy-term-bar"><span style="width:' + progress + '%"></span></div>' +
          '<div class="policy-term-meta"><span>' + formatDate(policy.start_date) + ' — ' + formatDate(policy.end_date) + '</span>' +
          '<span class="' + (urgent ? 'is-urgent' : '') + '">' +
          (policy.days_left >= 0 ? 'осталось ' + policy.days_left + ' дн.' : 'истёк ' + Math.abs(policy.days_left) + ' дн. назад') +
          '</span></div></div>'
        : '') +
      '<div class="policy-actions">' +
        '<button class="button button-primary" type="button" data-drawer-renew>Продлить в 1 клик</button>' +
        '<a class="button button-secondary" href="/print/policies/' + policy.id + '" target="_blank" rel="noopener">Печать полиса</a>' +
        (policy.request_url ? '<a class="button button-secondary" href="' + policy.request_url + '">Открыть заявку</a>' : '') +
        '<a class="button button-secondary" href="' + policy.client_url + '">Клиент</a>' +
        '<button class="button button-secondary" type="button" data-drawer-task>Задача по полису</button>' +
        '<button class="button button-secondary" type="button" data-drawer-edit>Изменить</button>' +
        '<button class="button button-danger" type="button" data-drawer-delete>Удалить</button>' +
      '</div>' +
      '<dl class="policy-facts">' +
        '<div><dt>Срок</dt><dd>' + formatDate(policy.start_date) + ' — ' + formatDate(policy.end_date) + '</dd></div>' +
        '<div><dt>Выдан</dt><dd>' + formatDate(policy.issued_at) + '</dd></div>' +
        '<div><dt>Оплата</dt><dd>' + escapeHtml(policy.payment_label) + '</dd></div>' +
        '<div><dt>Автомобиль</dt><dd>' + escapeHtml(policy.vehicle_name || 'Не указан') + '</dd></div>' +
        '<div><dt>Заявка</dt><dd>' + escapeHtml(policy.request_title || 'Не указана') + '</dd></div>' +
        '<div><dt>Клиент</dt><dd>' + escapeHtml(policy.client_name) + '</dd></div>' +
      '</dl>' +
      (policy.notes ? '<div class="policy-notes"><h4>Заметки</h4><p>' + escapeHtml(policy.notes) + '</p></div>' : '') +
      (policy.is_external
        ? '<div class="policy-notes"><h4>Источник</h4><p>Внешний полис: оформлен не у нас. ' +
          'CRM напомнит о продлении, когда подойдёт срок.</p></div>'
        : '');
    body.querySelector('[data-drawer-renew]').addEventListener('click', event => renew(policy, event.currentTarget));
    body.querySelector('[data-drawer-task]').addEventListener('click', event => createTask(policy, event.currentTarget));
    body.querySelector('[data-drawer-edit]').addEventListener('click', () => renderEdit(policy));
    body.querySelector('[data-drawer-delete]').addEventListener('click', () => deletePolicy(policy));
    backdrop.hidden = false;
    document.body.classList.add('policy-drawer-open');
  }

  const STATUS_OPTIONS = [
    ['issued', 'Выдан'], ['active', 'Действует'], ['expired', 'Истёк'], ['cancelled', 'Аннулирован'],
  ];
  const PAYMENT_OPTIONS = [
    ['unpaid', 'Не оплачен'], ['partial', 'Частично'], ['paid', 'Оплачен'], ['refunded', 'Возврат'],
  ];

  function selectOptions(options, selected) {
    return options.map(([value, label]) =>
      '<option value="' + value + '"' + (value === selected ? ' selected' : '') + '>' +
      escapeHtml(label) + '</option>').join('');
  }

  async function renderEdit(policy) {
    title.textContent = 'Изменить полис';
    body.innerHTML = '<p class="muted">Загружаю…</p>';
    let vehicles = [];
    try {
      const response = await fetch('/api/clients/' + policy.client_id + '/vehicles');
      vehicles = response.ok ? await response.json() : [];
    } catch (_) {
      vehicles = [];
    }
    const vehicleOptions = '<option value="">Без автомобиля</option>' + vehicles.map(vehicle =>
      '<option value="' + escapeHtml(vehicle.id) + '"' +
      (vehicle.id === policy.vehicle_id ? ' selected' : '') + '>' +
      escapeHtml([vehicle.make, vehicle.model, vehicle.registration_number].filter(Boolean).join(' ')) +
      '</option>').join('');
    body.innerHTML =
      '<div class="block-grid">' +
        '<label class="block-field">Страховая<input name="insurer_name" maxlength="255" value="' + escapeHtml(policy.insurer_name) + '"></label>' +
        '<label class="block-field">Продукт<input name="product_name" maxlength="255" value="' + escapeHtml(policy.product_name || '') + '"></label>' +
        '<label class="block-field">Номер полиса<input name="policy_number" maxlength="100" value="' + escapeHtml(policy.policy_number || '') + '"></label>' +
        '<label class="block-field">Статус<select name="status">' + selectOptions(STATUS_OPTIONS, policy.status) + '</select></label>' +
        '<label class="block-field">Оплата<select name="payment_status">' + selectOptions(PAYMENT_OPTIONS, policy.payment_status) + '</select></label>' +
        '<label class="block-field">Премия, ₽<input name="premium_amount" type="number" min="0.01" step="0.01" value="' + escapeHtml(policy.premium_text.replace(/\s/g, '').replace(',', '.')) + '"></label>' +
        '<label class="block-field">КВ, ₽<input name="commission_amount" type="number" min="0" step="0.01" value="' +
          (policy.commission_amount === null || policy.commission_amount === undefined
            ? ''
            : escapeHtml(String(policy.commission_amount))) + '"></label>' +
        '<label class="block-field">Дата выдачи<input name="issued_at" type="date" value="' + escapeHtml(policy.issued_at) + '"></label>' +
        '<label class="block-field">Начало<input name="start_date" type="date" value="' + escapeHtml(policy.start_date) + '"></label>' +
        '<label class="block-field">Окончание<input name="end_date" type="date" value="' + escapeHtml(policy.end_date) + '"></label>' +
        '<label class="block-field">Автомобиль<select name="vehicle_id">' + vehicleOptions + '</select></label>' +
      '</div>' +
      '<label class="block-field block-field-wide">Комментарий<textarea name="notes">' + escapeHtml(policy.notes || '') + '</textarea></label>' +
      '<div class="block-actions"><button class="button button-primary" type="button" data-edit-save>Сохранить</button>' +
      '<button class="button button-secondary" type="button" data-edit-cancel>Отмена</button></div>' +
      '<div class="form-error" data-edit-error hidden></div>';
    const form = body;
    body.querySelector('[data-edit-cancel]').addEventListener('click', () => render(policy));
    body.querySelector('[data-edit-save]').addEventListener('click', async event => {
      const button = event.currentTarget;
      const errorBox = form.querySelector('[data-edit-error]');
      const value = name => form.querySelector('[name="' + name + '"]').value.trim();
      const payload = {
        insurer_name: value('insurer_name'),
        product_name: value('product_name') || null,
        policy_number: value('policy_number') || null,
        status: value('status'),
        payment_status: value('payment_status'),
        premium_amount: value('premium_amount'),
        commission_amount: value('commission_amount') || null,
        issued_at: value('issued_at'),
        start_date: value('start_date'),
        end_date: value('end_date'),
        vehicle_id: value('vehicle_id') || null,
        notes: value('notes') || null,
      };
      button.disabled = true;
      try {
        const response = await fetch('/api/policies/' + policy.id, {
          method: 'PUT',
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
        close();
        window.setTimeout(() => window.location.reload(), 300);
      } catch (error) {
        errorBox.textContent = error.message;
        errorBox.hidden = false;
        button.disabled = false;
      }
    });
    backdrop.hidden = false;
    document.body.classList.add('policy-drawer-open');
  }

  async function deletePolicy(policy) {
    if (!window.confirm('Удалить полис ' + (policy.policy_number || 'без номера') +
      '? Это действие нельзя отменить; страховочная копия будет сохранена.')) return;
    try {
      const response = await fetch('/api/policies/' + policy.id + '/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm: true }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось удалить полис.');
      close();
      window.setTimeout(() => window.location.reload(), 300);
    } catch (error) {
      toast(error.message || 'Не удалось удалить полис.', true);
    }
  }

  async function openPolicy(policyId) {
    if (!policyId) return;
    body.innerHTML = '<p class="muted">Загружаю…</p>';
    backdrop.hidden = false;
    document.body.classList.add('policy-drawer-open');
    try {
      const response = await fetch('/api/policies/' + policyId);
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось открыть полис.');
      render(result);
    } catch (error) {
      body.innerHTML = '<div class="form-error">' + escapeHtml(error.message || 'Не удалось открыть полис.') + '</div>';
    }
  }

  function close() {
    backdrop.hidden = true;
    document.body.classList.remove('policy-drawer-open');
  }

  async function renew(policy, button) {
    if (!window.confirm('Создать заявку на продление полиса ' + (policy.policy_number || '') + '?')) return;
    button.disabled = true;
    try {
      const response = await fetch('/api/policies/' + policy.id + '/renew', { method: 'POST' });
      const result = await response.json().catch(() => ({}));
      if (!response.ok || !result.request_id) throw new Error(result.detail || 'Не удалось создать продление.');
      window.location.href = '/requests/' + result.request_id;
    } catch (error) {
      toast(error.message || 'Не удалось создать продление.', true);
      button.disabled = false;
    }
  }

  async function createTask(policy, button) {
    button.disabled = true;
    const today = new Date();
    const tomorrow = new Date(today.getTime() + 86400000);
    const iso = value => new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    try {
      const response = await fetch('/api/tasks', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client_id: policy.client_id,
          request_id: policy.request_id || null,
          policy_id: policy.id || null,
          title: 'Полис ' + (policy.policy_number || '') + ': связаться с клиентом',
          description: 'Создано из карточки полиса.',
          task_type: 'policy',
          start_date: iso(today),
          due_date: iso(tomorrow),
        }),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.detail || 'Не удалось создать задачу.');
      toast('Задача создана. Она появится в «Задачах».');
    } catch (error) {
      toast(error.message || 'Не удалось создать задачу.', true);
    } finally {
      button.disabled = false;
    }
  }

  document.addEventListener('click', event => {
    const open = event.target.closest('[data-policy-open]');
    if (open) {
      event.preventDefault();
      openPolicy(open.dataset.policyOpen);
      return;
    }
    const renewButton = event.target.closest('[data-renew-policy]');
    if (renewButton) {
      event.preventDefault();
      renew({ id: renewButton.dataset.renewPolicy, policy_number: '' }, renewButton);
      return;
    }
    if (event.target.closest('[data-policy-close]')) {
      close();
      return;
    }
    if (event.target === backdrop) close();
  });

  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !backdrop.hidden) close();
  });
})();
