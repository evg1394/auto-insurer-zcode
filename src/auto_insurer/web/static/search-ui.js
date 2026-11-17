(() => {
  const input = document.getElementById('global-client-search');
  const results = document.getElementById('global-client-search-results');
  if (!input || !results) return;

  const KIND_TITLES = { client: 'Клиенты', request: 'Заявки', policy: 'Полисы' };
  const KIND_ORDER = ['client', 'request', 'policy'];
  let timer = null;
  let requestId = 0;
  let activeIndex = -1;

  function resultNodes() {
    return Array.from(results.querySelectorAll('a.global-search-result'));
  }

  function clearActive() {
    activeIndex = -1;
    resultNodes().forEach(node => node.classList.remove('is-active'));
  }

  function close() {
    results.hidden = true;
    results.replaceChildren();
    clearActive();
  }

  function showMessage(text, className) {
    results.replaceChildren();
    const node = document.createElement('div');
    node.className = className;
    node.textContent = text;
    results.append(node);
    results.hidden = false;
  }

  function resultLink(item) {
    const link = document.createElement('a');
    link.className = 'global-search-result';
    link.href = item.url;
    const name = document.createElement('div');
    name.className = 'global-search-result-name';
    name.textContent = item.title;
    const meta = document.createElement('div');
    meta.className = 'global-search-result-meta';
    meta.textContent = item.subtitle || (item.match_type ? `${item.match_type}: ${item.match_value}` : '');
    link.append(name);
    if (meta.textContent) link.append(meta);
    return link;
  }

  function render(items) {
    results.replaceChildren();
    if (!items.length) {
      showMessage('Ничего не найдено.', 'global-search-empty');
      return;
    }
    for (const kind of KIND_ORDER) {
      const group = items.filter(item => item.kind === kind);
      if (!group.length) continue;
      const heading = document.createElement('div');
      heading.className = 'global-search-group-title';
      heading.textContent = KIND_TITLES[kind] || kind;
      results.append(heading);
      group.forEach(item => results.append(resultLink(item)));
    }
    results.hidden = false;
    activeIndex = -1;
  }

  async function search() {
    const query = input.value.trim();
    if (query.length < 2) {
      close();
      return;
    }

    const current = ++requestId;
    showMessage('Ищу…', 'global-search-empty');

    try {
      const response = await fetch('/api/search?q=' + encodeURIComponent(query));
      const data = await response.json().catch(() => []);
      if (current !== requestId) return;
      if (!response.ok) throw new Error(data.detail || 'Не удалось выполнить поиск.');
      render(Array.isArray(data) ? data : []);
    } catch (error) {
      if (current !== requestId) return;
      showMessage(error.message || 'Ошибка поиска.', 'global-search-error');
    }
  }

  input.addEventListener('input', () => {
    clearTimeout(timer);
    timer = setTimeout(search, 220);
  });

  input.addEventListener('focus', () => {
    if (input.value.trim().length >= 2) search();
  });

  input.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      input.value = '';
      close();
      input.blur();
      return;
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      const nodes = resultNodes();
      if (!nodes.length) return;
      event.preventDefault();
      const step = event.key === 'ArrowDown' ? 1 : -1;
      if (activeIndex === -1) {
        activeIndex = step === 1 ? 0 : nodes.length - 1;
      } else {
        activeIndex = Math.min(Math.max(activeIndex + step, 0), nodes.length - 1);
      }
      nodes.forEach((node, index) => node.classList.toggle('is-active', index === activeIndex));
      nodes[activeIndex].scrollIntoView({ block: 'nearest' });
      return;
    }
    if (event.key === 'Enter') {
      const nodes = resultNodes();
      if (!nodes.length) return;
      event.preventDefault();
      const target = nodes[activeIndex >= 0 ? activeIndex : 0];
      if (target) window.location.href = target.href;
    }
  });

  document.addEventListener('click', event => {
    if (!event.target.closest('.global-client-search')) results.hidden = true;
  });

  // Ctrl+K (Cmd+K on a Mac) focuses the search from anywhere on the page.
  document.addEventListener('keydown', event => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      input.focus();
      input.select();
    }
  });
})();
