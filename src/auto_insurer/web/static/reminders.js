(() => {
  const ENDPOINT = '/api/reminders';
  const ENABLED_KEY = 'autoinsurer.reminders.enabled';
  const SHOWN_KEY = 'autoinsurer.reminders.shown';
  const POLL_MS = 5 * 60 * 1000;

  if (!('Notification' in window)) return;
  const footer = document.querySelector('.sidebar-footer');
  if (!footer) return;

  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'theme-open reminders-open';
  button.textContent = '🔔 Напоминания';
  const themeButton = footer.querySelector('[data-theme-open]');
  if (themeButton && themeButton.parentNode === footer) footer.insertBefore(button, themeButton);
  else footer.prepend(button);

  let counts = { overdue: 0, renewals: 0 };

  function storageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (_) {
      return null;
    }
  }

  function storageSet(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (_) {
      // Private mode: reminders still work for this page, without persistence.
    }
  }

  function enabled() {
    return storageGet(ENABLED_KEY) === '1';
  }

  function updateButton() {
    const total = counts.overdue + counts.renewals;
    button.textContent = '🔔 Напоминания' + (total ? ' (' + total + ')' : '');
    button.classList.toggle('is-active', enabled());
    button.title = enabled()
      ? 'Напоминания включены — нажмите, чтобы выключить'
      : 'Включить напоминания в браузере';
  }

  function shownKeys() {
    try {
      const parsed = JSON.parse(storageGet(SHOWN_KEY) || '[]');
      return new Set(Array.isArray(parsed) ? parsed : []);
    } catch (_) {
      return new Set();
    }
  }

  function saveShown(keys) {
    storageSet(SHOWN_KEY, JSON.stringify(Array.from(keys)));
  }

  function formatDate(value) {
    if (!value) return '';
    const date = new Date(value + 'T00:00:00');
    return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('ru-RU');
  }

  function notify(title, body, url) {
    if (!enabled() || Notification.permission !== 'granted') return;
    try {
      const notification = new Notification(title, { body, tag: title });
      notification.onclick = () => {
        window.focus();
        window.location.href = url;
      };
    } catch (_) {
      // Some browsers only allow notifications from a service worker.
    }
  }

  function notifyNew(payload) {
    if (!enabled() || Notification.permission !== 'granted') return;
    const shown = shownKeys();
    const fresh = [];
    payload.overdue.forEach((task) => {
      const key = 'task:' + task.id;
      if (!shown.has(key)) {
        fresh.push('— ' + task.title);
        shown.add(key);
      }
    });
    if (fresh.length) {
      notify('Просроченные задачи: ' + fresh.length, fresh.slice(0, 4).join('\n'), '/tasks');
    }
    const freshRenewals = [];
    payload.renewals.forEach((policy) => {
      const key = 'policy:' + policy.policy_id;
      if (!shown.has(key)) {
        freshRenewals.push(
          '— ' + policy.insurer_name +
          (policy.client_name ? ', ' + policy.client_name : '') +
          ', до ' + formatDate(policy.end_date),
        );
        shown.add(key);
      }
    });
    if (freshRenewals.length) {
      notify('Продления: ' + freshRenewals.length, freshRenewals.slice(0, 4).join('\n'), '/renewals');
    }
    const current = new Set();
    payload.overdue.forEach((task) => current.add('task:' + task.id));
    payload.renewals.forEach((policy) => current.add('policy:' + policy.policy_id));
    saveShown(new Set(Array.from(shown).filter((key) => current.has(key))));
  }

  async function check(notifyNewItems) {
    try {
      const response = await fetch(ENDPOINT, { headers: { Accept: 'application/json' } });
      if (!response.ok) return;
      const payload = await response.json();
      counts = payload.counts || { overdue: 0, renewals: 0 };
      updateButton();
      if (notifyNewItems) notifyNew(payload);
    } catch (_) {
      // Offline: keep the last counts and try again on the next poll.
    }
  }

  button.addEventListener('click', async () => {
    if (Notification.permission === 'denied') {
      window.alert(
        'Браузер заблокировал уведомления. Разрешите их в настройках сайта (значок замка в адресной строке).',
      );
      return;
    }
    if (Notification.permission !== 'granted') {
      const permission = await Notification.requestPermission();
      if (permission !== 'granted') return;
    }
    const wasEnabled = enabled();
    storageSet(ENABLED_KEY, wasEnabled ? '0' : '1');
    updateButton();
    if (!wasEnabled) await check(true);
  });

  updateButton();
  window.setTimeout(() => check(enabled()), 2000);
  window.setInterval(() => check(true), POLL_MS);
})();
