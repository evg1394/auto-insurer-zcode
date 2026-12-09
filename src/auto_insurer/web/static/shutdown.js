(() => {
  const meta = document.querySelector('meta[name="crm-shutdown-token"]');
  const button = document.querySelector('[data-exit]');
  if (!meta) return;
  const token = meta.content || '';
  let closed = false;
  let heartbeat = null;

  function request(path) {
    return fetch(path, {
      method: 'POST',
      headers: { 'X-CRM-Token': token },
      keepalive: true,
    });
  }

  function farewell() {
    const box = document.createElement('div');
    box.className = 'farewell';
    const title = document.createElement('h1');
    title.textContent = 'CRM закрыта';
    const hint = document.createElement('p');
    hint.textContent = 'Все данные сохранены. Это окно можно закрыть.';
    box.append(title, hint);
    document.body.replaceChildren(box);
    document.body.className = 'farewell-page';
  }

  function beat() {
    if (!closed) request('/api/system/heartbeat').catch(() => {});
  }

  beat();
  heartbeat = window.setInterval(beat, 3000);

  if (button) {
    button.addEventListener('click', async () => {
      if (closed) return;
      closed = true;
      button.disabled = true;
      window.clearInterval(heartbeat);
      try {
        await request('/api/system/shutdown');
      } catch (error) {
        // The server may close the connection before the response arrives — that is success.
      }
      farewell();
    });
  }

  // Internal navigation and reload immediately open a new page, whose heartbeat cancels the
  // pending shutdown. Closing the tab/browser sends «leaving» and no heartbeat follows.
  window.addEventListener('pagehide', (event) => {
    if (closed || event.persisted) return;
    request('/api/system/leaving').catch(() => {});
  });
})();
