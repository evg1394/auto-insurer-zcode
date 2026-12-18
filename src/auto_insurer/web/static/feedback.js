/* Compact feedback entry: a bright «!» that expands into an external Yandex form link. */
(() => {
  const FORM_URL = 'https://forms.yandex.ru/u/6b250de6aeb3520efceac0bf';
  if (document.querySelector('[data-feedback-link]')) return;

  const widget = document.createElement('div');
  widget.className = 'feedback-widget';
  widget.dataset.feedbackLink = '';

  const panel = document.createElement('div');
  panel.className = 'feedback-panel';
  panel.id = 'feedback-panel';
  panel.hidden = true;

  const title = document.createElement('span');
  title.className = 'feedback-panel-title';
  title.textContent = 'Обратная связь';
  const hint = document.createElement('span');
  hint.className = 'feedback-fab-hint';
  hint.textContent = 'Сообщить об ошибке / Предложить идею';
  const link = document.createElement('a');
  link.className = 'feedback-panel-link';
  link.href = FORM_URL;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.textContent = 'Открыть форму';
  panel.append(title, hint, link);

  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'feedback-fab';
  button.title = 'Обратная связь — сообщить об ошибке или предложить идею';
  button.setAttribute('aria-label', 'Обратная связь: сообщить об ошибке или предложить идею');
  button.setAttribute('aria-expanded', 'false');
  button.setAttribute('aria-controls', 'feedback-panel');
  const icon = document.createElement('span');
  icon.className = 'feedback-fab-icon';
  icon.setAttribute('aria-hidden', 'true');
  icon.textContent = '!';
  button.append(icon);

  widget.append(panel, button);
  document.body.append(widget);

  function close() {
    panel.hidden = true;
    button.classList.remove('is-open');
    button.setAttribute('aria-expanded', 'false');
  }

  button.addEventListener('click', () => {
    if (panel.hidden) {
      panel.hidden = false;
      button.classList.add('is-open');
      button.setAttribute('aria-expanded', 'true');
    } else {
      close();
    }
  });
  link.addEventListener('click', close);
  document.addEventListener('click', (event) => {
    if (!widget.contains(event.target)) close();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') close();
  });
})();
