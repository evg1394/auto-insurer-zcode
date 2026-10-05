(() => {
  const input = document.getElementById('global-client-search');
  const results = document.getElementById('global-client-search-results');
  if (!input || !results) return;

  let timer = null;
  let requestId = 0;

  const escapeHtml = value => String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');

  function render(items) {
    if (!items.length) {
      results.innerHTML = '<div class="global-search-empty">Ничего не найдено.</div>';
      results.hidden = false;
      return;
    }
    results.innerHTML = items.map(item => `
      <a class="global-search-result" href="/clients?open=${encodeURIComponent(item.id)}">
        <div class="global-search-result-name">${escapeHtml(item.name)}</div>
        <div class="global-search-result-meta">${escapeHtml(item.match_type)}: ${escapeHtml(item.match_value)}</div>
      </a>
    `).join('');
    results.hidden = false;
  }

  async function search() {
    const query = input.value.trim();
    if (query.length < 2) {
      results.hidden = true;
      results.innerHTML = '';
      return;
    }

    const currentRequest = ++requestId;
    results.innerHTML = '<div class="global-search-empty">Ищу…</div>';
    results.hidden = false;

    try {
      const response = await fetch('/api/clients/search?q=' + encodeURIComponent(query));
      const data = await response.json().catch(() => []);
      if (currentRequest !== requestId) return;
      if (!response.ok) throw new Error(data.detail || 'Не удалось выполнить поиск.');
      render(Array.isArray(data) ? data : []);
    } catch (error) {
      if (currentRequest !== requestId) return;
      results.innerHTML = '<div class="global-search-error">' + escapeHtml(error.message || 'Ошибка поиска.') + '</div>';
      results.hidden = false;
    }
  }

  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(search, 220);
  });

  input.addEventListener('focus', () => {
    if (input.value.trim().length >= 2) search();
  });

  document.addEventListener('click', event => {
    if (!event.target.closest('.global-client-search')) results.hidden = true;
  });

  input.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      input.value = '';
      results.hidden = true;
      results.innerHTML = '';
      input.blur();
    }
  });
})();
