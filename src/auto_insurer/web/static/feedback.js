/* Floating feedback entry: a plain external link, no CRM service involved. */
(() => {
  const FORM_URL = 'https://forms.yandex.ru/u/6b250de6aeb3520efceac0bf';
  if (document.querySelector('[data-feedback-link]')) return;

  const link = document.createElement('a');
  link.className = 'feedback-fab';
  link.href = FORM_URL;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  link.dataset.feedbackLink = '';
  link.title = 'Сообщить об ошибке / Предложить идею';
  link.setAttribute('aria-label', 'Обратная связь: сообщить об ошибке или предложить идею');

  const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  icon.setAttribute('viewBox', '0 0 24 24');
  icon.setAttribute('class', 'feedback-fab-icon');
  icon.setAttribute('aria-hidden', 'true');
  icon.setAttribute('fill', 'none');
  icon.setAttribute('stroke', 'currentColor');
  icon.setAttribute('stroke-width', '1.8');
  icon.setAttribute('stroke-linecap', 'round');
  icon.setAttribute('stroke-linejoin', 'round');
  const bubble = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  bubble.setAttribute('d', 'M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v7a2.5 2.5 0 0 1-2.5 2.5H11l-4.5 4v-4H6.5A2.5 2.5 0 0 1 4 12.5z');
  icon.append(bubble);

  const label = document.createElement('span');
  label.className = 'feedback-fab-label';
  const title = document.createElement('span');
  title.className = 'feedback-fab-title';
  title.textContent = 'Обратная связь';
  const hint = document.createElement('span');
  hint.className = 'feedback-fab-hint';
  hint.textContent = 'Сообщить об ошибке / Предложить идею';
  label.append(title, hint);
  link.append(icon, label);

  document.body.append(link);
})();
