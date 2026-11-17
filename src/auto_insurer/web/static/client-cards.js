(() => {
  const table = document.getElementById('clients-table');
  if (!table) return;

  const MONTHS = 86400000;

  function plural(count, one, few, many) {
    const mod10 = count % 10;
    const mod100 = count % 100;
    if (mod10 === 1 && mod100 !== 11) return one;
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
    return many;
  }

  function isoToDate(value) {
    if (!value) return null;
    const parsed = new Date(`${String(value).slice(0, 10)}T00:00:00`);
    return Number.isNaN(parsed.valueOf()) ? null : parsed;
  }

  function formatDate(value) {
    const parsed = isoToDate(value);
    if (!parsed) return '';
    return parsed.toLocaleDateString('ru-RU');
  }

  function daysLeft(value) {
    const parsed = isoToDate(value);
    if (!parsed) return null;
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return Math.round((parsed - today) / MONTHS);
  }

  function chip(text, extraClass) {
    const node = document.createElement('span');
    node.className = 'client-stat' + (extraClass ? ` ${extraClass}` : '');
    node.textContent = text;
    return node;
  }

  function statsFor(data) {
    const box = document.createElement('div');
    box.className = 'client-card-stats';
    if (!data || !data.policies_total) {
      box.append(chip('Полисов нет', 'is-quiet'));
    } else {
      const left = daysLeft(data.next_policy_end);
      const until = data.next_policy_end ? ` · до ${formatDate(data.next_policy_end)}` : '';
      const text = `${data.policies_total} ${plural(data.policies_total, 'полис', 'полиса', 'полисов')}${until}`;
      box.append(chip(text, left !== null && left <= 30 ? 'is-urgent' : ''));
    }
    if (data && data.open_requests > 0) {
      box.append(chip(
        `${data.open_requests} ${plural(data.open_requests, 'заявка', 'заявки', 'заявок')} в работе`,
      ));
    }
    return box;
  }

  async function decorate() {
    let stats = [];
    try {
      const response = await fetch('/api/clients/stats');
      if (!response.ok) return;
      stats = await response.json();
    } catch (error) {
      return;
    }
    const byClient = new Map(stats.map(item => [item.client_id, item]));
    document.querySelectorAll('.client-row[data-client-id]').forEach(row => {
      const cell = row.querySelector('td:first-child');
      if (!cell || cell.querySelector('.client-card-stats')) return;
      cell.append(statsFor(byClient.get(row.dataset.clientId)));
    });
  }

  decorate();
})();
