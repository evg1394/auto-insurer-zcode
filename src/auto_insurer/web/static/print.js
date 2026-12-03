(() => {
  const button = document.querySelector('[data-print]');
  if (!button) return;
  button.addEventListener('click', () => window.print());
})();
