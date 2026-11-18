(() => {
  const policiesList = document.getElementById('client-policies-list');
  const historyList = document.getElementById('client-history-list');
  if (!policiesList || !historyList) return;

  const POLICY_STATUS = {
    issued: 'Выдан', active: 'Действует', expired: 'Истёк', cancelled: 'Отменён',
  };
  const POLICY_TONE = { issued: 'mint', active: 'mint', expired: 'gold', cancelled: 'burgundy' };
  const PAYMENT = {
    unpaid: 'Не оплачен', partial: 'Частично оплачен', paid: 'Оплачен', refunded: 'Возврат',
  };
  const PAYMENT_TONE = { unpaid: 'gold', partial: 'gold', paid: 'mint', refunded: 'burgundy' };
  const STATUS = {
    draft: 'Черновик', calculating: 'На расчёте', awaiting_documents: 'Ожидает документы',
    underwriting: 'Андеррайтинг', awaiting_payment: 'Ожидает оплаты',
    issued: 'Полис выпущен', refused: 'Отклонена агентом', cancelled: 'Отменена клиентом',
  };
  const SOURCE = {
    manual: 'вручную', automation: 'автоматически', connector: 'расчёт', import: 'импорт',
  };

  let clientId = null;
  let requestSeq = 0;

  function money(value, currency) {
    const number = Number(value);
    if (Number.isNaN(number)) return '';
    const text = number.toLocaleString('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return currency === 'RUB' || !currency ? `${text} ₽` : `${text} ${currency}`;
  }

  function isoDate(value) {
    if (!value) return '—';
    const [year, month, day] = String(value).slice(0, 10).split('-');
    return `${day}.${month}.${year}`;
  }

  function stamp(value) {
    if (!value) return '';
    const parsed = new Date(value);
    if (Number.isNaN(parsed.valueOf())) return '';
    return parsed.toLocaleString('ru-RU', {
      day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
    });
  }

  function daysText(days) {
    if (days === null || days === undefined) return '';
    if (days > 0) return `осталось ${days} дн.`;
    if (days === 0) return 'истекает сегодня';
    return `истёк ${Math.abs(days)} дн. назад`;
  }

  function policyRow(policy) {
    const row = document.createElement('div');
    row.className = 'client-policy';

    const head = document.createElement('div');
    head.className = 'client-policy-head';
    const title = document.createElement('strong');
    title.textContent = [policy.insurer_name, policy.product_name].filter(Boolean).join(' · ');
    const status = document.createElement('span');
    status.className = 'request-status';
    status.dataset.statusTone = POLICY_TONE[policy.status] || 'blue';
    status.textContent = POLICY_STATUS[policy.status] || policy.status;
    head.append(title, status);

    const meta = document.createElement('div');
    meta.className = 'client-policy-meta';
    const parts = [
      policy.policy_number ? `№ ${policy.policy_number}` : 'номер уточняется',
      `${isoDate(policy.start_date)} → ${isoDate(policy.end_date)}`,
    ];
    if (policy.vehicle_name) parts.push(policy.vehicle_name);
    meta.textContent = parts.join(' · ');

    const foot = document.createElement('div');
    foot.className = 'client-policy-foot';
    const price = document.createElement('span');
    price.textContent = money(policy.premium_amount, policy.currency);
    const payment = document.createElement('span');
    payment.className = 'request-status';
    payment.dataset.statusTone = PAYMENT_TONE[policy.payment_status] || 'blue';
    payment.textContent = PAYMENT[policy.payment_status] || policy.payment_status;
    const left = document.createElement('span');
    left.className = policy.days_left < 30 ? 'client-policy-days is-urgent' : 'client-policy-days';
    left.textContent = daysText(policy.days_left);
    foot.append(price);
    if (policy.commission_amount) {
      const commission = document.createElement('span');
      commission.className = 'client-policy-commission';
      commission.textContent = 'КВ ' + money(policy.commission_amount, policy.currency);
      foot.append(commission);
    }
    foot.append(payment, left);

    row.append(head, meta, foot);
    if (policy.request_id && clientId) {
      const link = document.createElement('a');
      link.className = 'button button-secondary';
      link.href = `/clients?open=${clientId}&request=${policy.request_id}`;
      link.textContent = 'Открыть заявку';
      row.append(link);
    }
    return row;
  }

  function historyRow(entry) {
    const row = document.createElement('div');
    row.className = 'client-history-row';
    const when = document.createElement('span');
    when.className = 'client-history-when';
    when.textContent = stamp(entry.changed_at);
    const what = document.createElement('span');
    what.className = 'client-history-what';
    const link = document.createElement('a');
    link.href = `/clients?open=${clientId}&request=${entry.request_id}`;
    link.textContent = entry.request_title || 'Заявка';
    const move = document.createElement('span');
    const from = entry.from_status ? (STATUS[entry.from_status] || entry.from_status) : 'начало';
    const to = STATUS[entry.to_status] || entry.to_status;
    const source = SOURCE[entry.source];
    move.textContent = ` ${from} → ${to}${source ? ' · ' + source : ''}`;
    what.append(link, move);
    row.append(when, what);
    return row;
  }

  function showEmpty(container, text) {
    container.replaceChildren();
    const note = document.createElement('div');
    note.className = 'muted';
    note.textContent = text;
    container.append(note);
  }

  async function loadPolicies(id) {
    const response = await fetch(`/api/clients/${id}/policies`);
    if (!response.ok) throw new Error();
    const policies = await response.json();
    if (!policies.length) {
      showEmpty(policiesList, 'Полисов пока нет. Он появится, когда вы запишете полис по заявке.');
      return;
    }
    policiesList.replaceChildren(...policies.map(policyRow));
  }

  async function loadHistory(id) {
    const response = await fetch(`/api/clients/${id}/history?limit=10`);
    if (!response.ok) throw new Error();
    const entries = await response.json();
    if (!entries.length) {
      showEmpty(historyList, 'История появится, когда заявки клиента начнут менять статус.');
      return;
    }
    historyList.replaceChildren(...entries.map(historyRow));
  }

  async function activate(id) {
    clientId = id;
    const seq = ++requestSeq;
    showEmpty(policiesList, 'Загружаю полисы…');
    showEmpty(historyList, 'Загружаю историю…');
    try {
      await Promise.all([loadPolicies(id), loadHistory(id)]);
    } catch (error) {
      if (seq !== requestSeq) return;
      showEmpty(policiesList, 'Не удалось загрузить полисы.');
      showEmpty(historyList, 'Не удалось загрузить историю.');
    }
  }

  async function refresh(id) {
    if (id !== clientId) clientId = id;
    try {
      await Promise.all([loadPolicies(id), loadHistory(id)]);
    } catch (error) {
      showEmpty(policiesList, 'Не удалось загрузить полисы.');
      showEmpty(historyList, 'Не удалось загрузить историю.');
    }
  }

  const baseOpenClient = window.openClient;
  if (typeof baseOpenClient === 'function') {
    window.openClient = async (id) => {
      await baseOpenClient(id);
      await activate(id);
    };
  }

  // The card can be opened straight from a URL (?open=…) before this script runs.
  const fromUrl = new URLSearchParams(window.location.search).get('open');
  if (fromUrl) {
    const modal = document.getElementById('client-modal');
    if (modal && !modal.hidden) activate(fromUrl);
  }

  // A policy just recorded in the request dialog must appear without reopening the card.
  document.addEventListener('request-policies-changed', () => {
    if (clientId) refresh(clientId);
  });
})();
