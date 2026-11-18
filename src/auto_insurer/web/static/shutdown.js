(() => {
  const meta = document.querySelector('meta[name="crm-shutdown-token"]');
  const button = document.querySelector('[data-exit]');
  if (!meta || !button) return;
  const token = meta.content || '';

  function hasOpenDialog() {
    return document.querySelector('.modal-backdrop:not([hidden]), .theme-backdrop:not([hidden])') !== null;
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

  button.addEventListener('click', async () => {
    const question = hasOpenDialog()
      ? 'В открытом окне могут быть несохранённые данные. Закрыть CRM и потерять их?'
      : 'Закрыть CRM? Приложение остановится, вкладку можно будет закрыть.';
    if (!window.confirm(question)) return;
    button.disabled = true;
    try {
      const response = await fetch('/api/system/shutdown', {
        method: 'POST',
        headers: { 'X-CRM-Token': token },
      });
      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        window.alert(result.detail || 'Не удалось закрыть CRM.');
        button.disabled = false;
        return;
      }
      farewell();
    } catch (error) {
      // The server may close the connection before the answer arrives — that is still success.
      farewell();
    }
  });

  // Accidental tab close with a dialog open: let the browser ask first. The app sets
  // window.__crmAllowUnload before a deliberate navigation (for example after saving a client),
  // so its own redirects never trigger the browser's «Leave site?» prompt.
  window.addEventListener('beforeunload', (event) => {
    if (window.__crmAllowUnload || !hasOpenDialog()) return;
    event.preventDefault();
    event.returnValue = '';
  });
})();
