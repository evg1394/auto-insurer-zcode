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

  // Backup downloads live behind the same page token as the other sensitive API endpoints.
  document.querySelectorAll('a[href^="/api/backup"]').forEach((link) => {
    link.addEventListener('click', async (event) => {
      event.preventDefault();
      try {
        const response = await fetch(link.href, { headers: { 'X-CRM-Token': token } });
        if (!response.ok) throw new Error('download');
        const blob = await response.blob();
        const disposition = response.headers.get('Content-Disposition') || '';
        const match = /filename="([^"]+)"/.exec(disposition);
        const url = URL.createObjectURL(blob);
        const temporary = document.createElement('a');
        temporary.href = url;
        temporary.download = match ? match[1] : 'backup.zip';
        document.body.appendChild(temporary);
        temporary.click();
        temporary.remove();
        URL.revokeObjectURL(url);
      } catch (error) {
        const toast = document.createElement('div');
        toast.className = 'task-toast';
        toast.textContent = 'Не удалось скачать резервную копию.';
        document.body.appendChild(toast);
        window.setTimeout(() => toast.remove(), 2600);
      }
    });
  });
})();
