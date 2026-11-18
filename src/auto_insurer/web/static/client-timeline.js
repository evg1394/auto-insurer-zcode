(() => {
  const filters = document.querySelector('[data-timeline-filters]');
  const list = document.querySelector('[data-timeline-list]');
  if (!filters || !list) return;

  const empty = document.querySelector('[data-timeline-empty]');
  const events = [...list.querySelectorAll('[data-timeline-group]')];

  filters.addEventListener('click', event => {
    const button = event.target.closest('[data-timeline-filter]');
    if (!button) return;
    filters.querySelectorAll('[data-timeline-filter]').forEach(item => {
      item.classList.toggle('is-active', item === button);
    });
    const group = button.dataset.timelineFilter;
    let visible = 0;
    events.forEach(item => {
      const show = group === 'all' || item.dataset.timelineGroup === group;
      item.hidden = !show;
      if (show) visible += 1;
    });
    if (empty) empty.hidden = visible > 0;
  });
})();
