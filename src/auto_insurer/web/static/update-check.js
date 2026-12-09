(() => {
  const shown = () => {
    fetch('/api/system/update', { headers: { Accept: 'application/json' } })
      .then(response => response.ok ? response.json() : null)
      .then(data => {
        if (!data || !data.available || !data.latest || !data.url) return;
        if (localStorage.getItem('auto-insurer-update-dismissed') === data.latest) return;
        const banner = document.createElement('div');
        banner.className = 'update-banner';
        banner.innerHTML = '<span>Доступна новая версия AutoInsurer CRM <strong>' +
          String(data.latest).replaceAll('<', '&lt;') + '</strong>.</span>' +
          '<a class="button button-primary" href="' + String(data.url).replaceAll('"', '&quot;') +
          '" target="_blank" rel="noopener">Скачать</a>' +
          '<button class="button button-secondary" type="button" data-update-dismiss>Позже</button>';
        banner.querySelector('[data-update-dismiss]').addEventListener('click', () => {
          localStorage.setItem('auto-insurer-update-dismissed', data.latest);
          banner.remove();
        });
        document.body.appendChild(banner);
      })
      .catch(() => {});
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', shown);
  } else {
    shown();
  }
})();
