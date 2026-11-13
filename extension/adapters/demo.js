// Demo adapter for the local practice page (extension/dev/fake-insurer.html).
// It shows how an adapter is written; it never touches a real insurer.
(function (root) {
  const DEMO_ORIGIN = 'http://127.0.0.1:8799';

  function primary(data) {
    const client = (data && data.primary_client) || {};
    return { name: client.name || {}, identity: client.identity || {} };
  }

  function setValue(selector, value) {
    const input = document.querySelector(selector);
    if (!input) throw new Error('На странице нет поля ' + selector + ' — возможно, сайт изменился.');
    input.value = value == null ? '' : String(value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
    input.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function sleep(ms) { return new Promise(resolve => setTimeout(resolve, ms)); }

  root.registerAdapter({
    code: 'demo_page',
    title: 'Учебная страница (демо)',
    providerType: 'insurer',
    origin: DEMO_ORIGIN,
    startUrl: DEMO_ORIGIN + '/fake-insurer.html',
    matches: url => url.startsWith(DEMO_ORIGIN + '/'),

    async fill(data) {
      const who = primary(data);
      setValue('#last-name', who.name.last_name);
      setValue('#first-name', who.name.first_name);
      setValue('#birth-date', who.name.birth_date);
      setValue('#passport', [who.identity.passport_series, who.identity.passport_number].filter(Boolean).join(' '));
      const button = document.querySelector('#calculate');
      if (button) button.click();
    },

    async collect() {
      for (let attempt = 0; attempt < 60; attempt += 1) {
        const rows = Array.from(document.querySelectorAll('[data-offer]'));
        if (rows.length) {
          return {
            offers: rows.map(row => ({
              insurer_name: row.dataset.insurer,
              product_name: row.dataset.product || null,
              premium_amount: Number(row.dataset.premium),
              details_json: { source: 'demo_page' },
            })),
          };
        }
        await sleep(250);
      }
      throw new Error('Страница не показала предложений за 15 секунд.');
    },
  });
})(typeof self !== 'undefined' ? self : globalThis);
