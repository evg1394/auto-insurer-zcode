/* Gantt of the «Задачи» page: a click on a bar opens its actions; drag moves or resizes the dates.

The timeline is a server-rendered table; this script only converts a pointer delta into whole columns and
calls the small task APIs. Dates are formatted locally on purpose: toISOString() shifts the day in Russia.
*/
(() => {
  const root = document.querySelector('[data-gantt]');
  if (!root) return;
  const table = root.querySelector('.gantt-table');
  if (!table) return;
  const scale = table.classList.contains('gantt-scale-day') ? 'day'
    : table.classList.contains('gantt-scale-month') ? 'month' : 'week';
  const stepDays = { day: 1, week: 7 };

  const menu = document.createElement('div');
  menu.className = 'gantt-menu';
  menu.hidden = true;
  menu.setAttribute('role', 'menu');
  document.body.appendChild(menu);

  const hint = document.createElement('div');
  hint.className = 'gantt-drag-hint';
  hint.hidden = true;
  document.body.appendChild(hint);

  function showToast(message) {
    document.querySelector('.gantt-toast')?.remove();
    const toast = document.createElement('div');
    toast.className = 'task-toast gantt-toast';
    toast.textContent = message;
    document.body.appendChild(toast);
    window.setTimeout(() => toast.remove(), 2400);
  }

  function detail(data, fallback) {
    if (Array.isArray(data.detail)) return data.detail.map((item) => item.msg).join('; ');
    return data.detail || fallback;
  }

  function pad(value) {
    return String(value).padStart(2, '0');
  }

  function localIso(date) {
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  }

  function addDays(iso, days) {
    const date = new Date(`${iso}T00:00:00`);
    date.setDate(date.getDate() + days);
    return localIso(date);
  }

  function addMonths(iso, months) {
    const [year, month, day] = iso.split('-').map(Number);
    const index = month - 1 + months;
    const targetYear = year + Math.floor(index / 12);
    const targetMonth = ((index % 12) + 12) % 12;
    const lastDay = new Date(targetYear, targetMonth + 1, 0).getDate();
    return `${targetYear}-${pad(targetMonth + 1)}-${pad(Math.min(day, lastDay))}`;
  }

  function step(iso, columns) {
    if (columns === 0) return iso;
    if (scale === 'month') return addMonths(iso, columns);
    return addDays(iso, columns * stepDays[scale]);
  }

  function shortDate(iso) {
    const parts = iso.split('-');
    return `${parts[2]}.${parts[1]}`;
  }

  function columnWidth() {
    const header = table.querySelector('thead th:nth-child(2)');
    return header ? header.getBoundingClientRect().width : 40;
  }

  function closeMenu() {
    menu.hidden = true;
    menu.dataset.taskId = '';
  }

  function openMenu(bar) {
    const id = bar.dataset.taskId;
    const status = bar.dataset.status;
    const items = [];
    if (status === 'open') items.push(['Начать', 'start', '']);
    if (status === 'in_progress') items.push(['Завершить', 'complete', '']);
    if (status === 'open' || status === 'in_progress') items.push(['Отменить', 'dismiss', 'gantt-menu-danger']);
    items.push(['Открыть задачу', 'open', '']);
    menu.replaceChildren(...items.map(([label, action, className]) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      if (className) button.className = className;
      button.addEventListener('click', () => {
        closeMenu();
        if (action === 'open') {
          if (typeof window.openTaskDetails === 'function') window.openTaskDetails(id);
          return;
        }
        runAction(action, id);
      });
      return button;
    }));
    menu.dataset.taskId = id;
    menu.dataset.openedAt = String(Date.now());
    const rect = bar.getBoundingClientRect();
    menu.hidden = false;
    const left = Math.min(Math.max(8, rect.left), window.innerWidth - menu.offsetWidth - 8);
    const top = Math.min(rect.bottom + 4, window.innerHeight - menu.offsetHeight - 8);
    menu.style.left = `${left}px`;
    menu.style.top = `${Math.max(8, top)}px`;
  }

  async function runAction(action, id) {
    try {
      const response = await fetch(`/api/tasks/${id}/${action}`, { method: 'POST' });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(detail(data, 'Не удалось изменить задачу.'));
      if (data.requires_confirmation) {
        if (typeof window.openTaskDetails === 'function') window.openTaskDetails(id);
        showToast('Сроки менялись вручную: подтвердите создание следующей задачи.');
        return;
      }
      const messages = {
        start: 'Задача взята в работу.',
        complete: 'Задача завершена.',
        dismiss: 'Задача отменена.',
      };
      showToast(messages[action] || 'Готово.');
      window.setTimeout(() => window.location.reload(), 450);
    } catch (error) {
      showToast(error.message || 'Не удалось изменить задачу.');
    }
  }

  async function saveSchedule(bar, startDate, dueDate) {
    try {
      const response = await fetch(`/api/tasks/${bar.dataset.taskId}/schedule`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ start_date: startDate, due_date: dueDate }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(detail(data, 'Не удалось изменить сроки.'));
      window.location.reload();
    } catch (error) {
      showToast(error.message || 'Не удалось изменить сроки.');
    }
  }

  function startDrag(event, bar, mode) {
    if (event.button !== 0) return;
    event.preventDefault();
    const width = columnWidth();
    const startX = event.clientX;
    const startDate = bar.dataset.startDate;
    const dueDate = bar.dataset.dueDate;
    const effectiveDue = bar.dataset.effectiveDue || dueDate;
    let delta = 0;
    bar.classList.add('is-dragging');
    if (bar.setPointerCapture) bar.setPointerCapture(event.pointerId);

    function preview(point) {
      if (mode === 'move') {
        bar.style.transform = `translateX(${delta * width}px)`;
        hint.textContent = `${shortDate(step(startDate, delta))} – ${shortDate(step(dueDate, delta))}`;
      } else if (mode === 'start') {
        bar.style.marginLeft = `${delta * width}px`;
        bar.style.width = `calc(100% - ${delta * width}px)`;
        hint.textContent = `с ${shortDate(step(startDate, delta))}`;
      } else {
        bar.style.width = `calc(100% + ${delta * width}px)`;
        hint.textContent = `до ${shortDate(step(effectiveDue, delta))}`;
      }
      hint.hidden = false;
      hint.style.left = `${point.clientX + 14}px`;
      hint.style.top = `${point.clientY + 14}px`;
    }

    function onMove(moveEvent) {
      delta = Math.round((moveEvent.clientX - startX) / width);
      preview(moveEvent);
    }

    function cleanup() {
      bar.classList.remove('is-dragging');
      bar.style.transform = '';
      bar.style.marginLeft = '';
      bar.style.width = '';
      hint.hidden = true;
      bar.removeEventListener('pointermove', onMove);
      bar.removeEventListener('pointerup', onUp);
      bar.removeEventListener('pointercancel', onUp);
      if (bar.releasePointerCapture) {
        try { bar.releasePointerCapture(event.pointerId); } catch (error) {}
      }
    }

    async function onUp() {
      cleanup();
      if (delta === 0) {
        openMenu(bar);
        return;
      }
      if (mode === 'move') {
        await saveSchedule(bar, step(startDate, delta), step(dueDate, delta));
      } else if (mode === 'start') {
        const nextStart = step(startDate, delta);
        await saveSchedule(bar, nextStart > dueDate ? dueDate : nextStart, dueDate);
      } else {
        const nextDue = step(effectiveDue, delta);
        await saveSchedule(bar, startDate, nextDue < startDate ? startDate : nextDue);
      }
    }

    bar.addEventListener('pointermove', onMove);
    bar.addEventListener('pointerup', onUp);
    bar.addEventListener('pointercancel', onUp);
  }

  root.querySelectorAll('.gantt-bar').forEach((bar) => {
    bar.addEventListener('pointerdown', (event) => {
      const rect = bar.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const mode = x <= 8 ? 'start' : (x >= rect.width - 8 ? 'end' : 'move');
      startDrag(event, bar, mode);
    });
  });

  root.querySelectorAll('.gantt-task[data-task-id]').forEach((button) => {
    button.addEventListener('click', () => {
      if (typeof window.openTaskDetails === 'function') window.openTaskDetails(button.dataset.taskId);
    });
  });

  menu.addEventListener('click', (event) => event.stopPropagation());
  document.addEventListener('click', (event) => {
    if (menu.hidden) return;
    if (Date.now() - Number(menu.dataset.openedAt || 0) < 500) return;
    // The click that follows pointerup on a bar is the same gesture that opened the menu: keep it open.
    if (event.target.closest('.gantt-bar')) return;
    if (!menu.contains(event.target)) closeMenu();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeMenu();
  });
})();
