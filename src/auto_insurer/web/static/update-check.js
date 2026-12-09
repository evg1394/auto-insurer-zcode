(() => {
  const dismissed = () => localStorage.getItem('auto-insurer-update-dismissed');

  function toast(text) {
    const old = document.querySelector('.update-toast');
    if (old) old.remove();
    const node = document.createElement('div');
    node.className = 'update-toast';
    node.textContent = text;
    document.body.appendChild(node);
    setTimeout(() => node.remove(), 4500);
  }

  function showBanner(data, force) {
    if (!data || !data.available || !data.latest || !data.url) return false;
    if (!force && dismissed() === data.latest) return false;
    const old = document.querySelector('.update-banner');
    if (old) old.remove();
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
    return true;
  }

  async function request(force) {
    const response = await fetch('/api/system/update' + (force ? '?force=true' : ''), {
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) throw new Error('update request failed');
    return response.json();
  }

  const shown = async () => {
    try { showBanner(await request(false), false); } catch (_) { /* offline is fine */ }
  };

  document.querySelectorAll('[data-check-update]').forEach(button => {
    button.addEventListener('click', async () => {
      button.disabled = true;
      toast('Проверяю обновления…');
      try {
        const data = await request(true);
        if (!showBanner(data, true)) {
          toast(data && data.latest ? 'Установлена последняя версия.' : 'Не удалось проверить обновления.');
        }
      } catch (_) {
        toast('Не удалось проверить обновления — нет связи с GitHub.');
      } finally {
        button.disabled = false;
      }
    });
  });

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', shown);
  } else {
    shown();
  }
})();
