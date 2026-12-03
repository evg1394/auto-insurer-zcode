/* Gantt of the «Задачи» page: a click on a bar opens its actions; drag moves or resizes by whole days.

The header and the bars are drawn from day counts, so a drag changes the dates by one day on every scale
(day, week or month). Dates are formatted locally on purpose: toISOString() shifts the day in Russia.
*/
(() => {
  const root = document.querySelector('[data-gantt]');
  if (!root) return;
  const totalDays = Math.max(1, Number(root.dataset.totalDays) || 1);
  const linkButton = document.querySelector('[data-gantt-link]');
  const hintNode = document.querySelector('[data-gantt-hint]');
  const defaultHint = hintNode ? hintNode.textContent : '';
  const arrows = root.querySelector('.gantt-arrows');
  const linkNodes = Array.from(root.querySelectorAll('.gantt-link-data [data-from]'));
  let linkMode = false;
  let linkFrom = null;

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

  function shortDate(iso) {
    const parts = iso.split('-');
    return `${parts[2]}.${parts[1]}`;
  }

  function dayWidth() {
    const track = root.querySelector('.gantt-track');
    const width = track ? track.getBoundingClientRect().width : 0;
    return width > 0 ? width / totalDays : 8;
  }

  function initGeometry() {
    root.querySelectorAll('.gantt-bucket').forEach((bucket) => {
      const days = Number(bucket.dataset.days) || 1;
      bucket.style.flex = `${days} 1 0`;
    });
    root.querySelectorAll('.gantt-bar').forEach((bar) => {
      const start = Number(bar.dataset.startDay) || 1;
      const span = Number(bar.dataset.spanDays) || 1;
      bar.style.left = `${((start - 1) / totalDays) * 100}%`;
      bar.style.width = `${(span / totalDays) * 100}%`;
    });
  }

  function drawArrows() {
    if (!arrows) return;
    while (arrows.firstChild) arrows.removeChild(arrows.firstChild);
    const base = root.getBoundingClientRect();
    const width = root.offsetWidth;
    const height = root.offsetHeight;
    arrows.setAttribute('width', String(width));
    arrows.setAttribute('height', String(height));
    arrows.setAttribute('viewBox', `0 0 ${width} ${height}`);
    if (!linkNodes.length) return;
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    const marker = document.createElementNS('http://www.w3.org/2000/svg', 'marker');
    marker.setAttribute('id', 'gantt-arrowhead');
    marker.setAttribute('markerWidth', '8');
    marker.setAttribute('markerHeight', '8');
    marker.setAttribute('refX', '7');
    marker.setAttribute('refY', '4');
    marker.setAttribute('orient', 'auto');
    const head = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    head.setAttribute('d', 'M0,0 L8,4 L0,8 Z');
    marker.appendChild(head);
    defs.appendChild(marker);
    arrows.appendChild(defs);
    linkNodes.forEach((node) => {
      const from = root.querySelector(`.gantt-bar[data-task-id="${CSS.escape(node.dataset.from)}"]`);
      const to = root.querySelector(`.gantt-bar[data-task-id="${CSS.escape(node.dataset.to)}"]`);
      if (!from || !to) return;
      const a = from.getBoundingClientRect();
      const b = to.getBoundingClientRect();
      const startX = a.right - base.left;
      const startY = a.top + a.height / 2 - base.top;
      const barLeft = b.left - base.left;
      const barCenterY = b.top + b.height / 2 - base.top;
      const gapY = b.top - base.top - 4;
      const bendX = startX + 10;
      const entryX = Math.max(2, barLeft - 10);
      const tipX = Math.max(entryX + 1, barLeft - 2);
      const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      // Run above the target bar, then enter its left edge at the vertical centre.
      path.setAttribute(
        'd',
        `M ${startX} ${startY} H ${bendX} V ${gapY} H ${entryX} V ${barCenterY} H ${tipX}`,
      );
      path.setAttribute('marker-end', 'url(#gantt-arrowhead)');
      arrows.appendChild(path);
    });
  }

  function setLinkHint(text) {
    if (hintNode) hintNode.textContent = text;
  }

  function setLinkMode(enabled, fromId = null) {
    linkMode = enabled;
    linkFrom = enabled && fromId ? fromId : null;
    root.classList.toggle('is-linking', enabled);
    if (linkButton) linkButton.classList.toggle('is-active', enabled);
    root.querySelectorAll('.gantt-bar.is-link-source').forEach((bar) => bar.classList.remove('is-link-source'));
    if (enabled && fromId) {
      const source = root.querySelector(`.gantt-bar[data-task-id="${CSS.escape(fromId)}"]`);
      if (source) source.classList.add('is-link-source');
      setLinkHint('Выберите зависимую задачу.');
      return;
    }
    setLinkHint(enabled ? 'Выберите задачу предшественника.' : defaultHint);
  }

  async function readDependencies(taskId) {
    const response = await fetch(`/api/tasks/${taskId}/dependencies`);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(detail(data, 'Не удалось прочитать зависимости.'));
    return data;
  }

  async function writeDependencies(taskId, dependsOnIds, message) {
    const response = await fetch(`/api/tasks/${taskId}/dependencies`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ depends_on_ids: dependsOnIds }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(detail(data, 'Не удалось изменить связи.'));
    showToast(message);
    window.setTimeout(() => window.location.reload(), 450);
  }

  async function pickLink(bar) {
    if (!linkMode) return;
    const id = bar.dataset.taskId;
    if (!linkFrom) {
      linkFrom = id;
      bar.classList.add('is-link-source');
      setLinkHint('Выберите зависимую задачу.');
      return;
    }
    if (linkFrom === id) {
      linkFrom = null;
      bar.classList.remove('is-link-source');
      setLinkHint('Выберите задачу предшественника.');
      return;
    }
    const fromId = linkFrom;
    linkFrom = null;
    root.querySelectorAll('.gantt-bar.is-link-source').forEach((item) => item.classList.remove('is-link-source'));
    try {
      const data = await readDependencies(id);
      const current = (data.depends_on || []).map((item) => item.id);
      const exists = current.includes(fromId);
      const next = exists ? current.filter((value) => value !== fromId) : [...current, fromId];
      await writeDependencies(id, next, exists ? 'Связь убрана.' : 'Связь создана.');
    } catch (error) {
      showToast(error.message || 'Не удалось изменить связи.');
    }
    setLinkHint(linkMode ? 'Выберите задачу предшественника.' : defaultHint);
  }

  async function removeLink(taskId, kind, otherId) {
    try {
      if (kind === 'dependent') {
        const data = await readDependencies(otherId);
        const next = (data.depends_on || [])
          .map((item) => item.id)
          .filter((value) => value !== taskId);
        await writeDependencies(otherId, next, 'Связь убрана.');
        return;
      }
      const data = await readDependencies(taskId);
      const next = (data.depends_on || [])
        .map((item) => item.id)
        .filter((value) => value !== otherId);
      await writeDependencies(taskId, next, 'Связь убрана.');
    } catch (error) {
      showToast(error.message || 'Не удалось убрать связь.');
    }
  }

  function closeMenu() {
    menuToken += 1;
    menu.hidden = true;
    menu.dataset.taskId = '';
  }

  let menuToken = 0;

  async function openMenu(bar) {
    const id = bar.dataset.taskId;
    const status = bar.dataset.status;
    const token = ++menuToken;
    const items = [];
    if (status === 'open') items.push(['Начать', 'start', '']);
    if (status === 'in_progress') items.push(['Завершить', 'complete', '']);
    if (status === 'open' || status === 'in_progress') items.push(['Отменить', 'dismiss', 'gantt-menu-danger']);
    let links = [];
    try {
      const data = await readDependencies(id);
      if (token !== menuToken) return;
      (data.depends_on || []).forEach((item) => links.push({ id: item.id, title: item.title, kind: 'depends_on' }));
      (data.dependents || []).forEach((item) => links.push({ id: item.id, title: item.title, kind: 'dependent' }));
    } catch (error) {
      if (token !== menuToken) return;
    }
    if (links.length === 0) {
      items.push(['Связать', 'link', '']);
    } else if (links.length === 1) {
      items.push(['Отменить связь', `unlink|${links[0].kind}|${links[0].id}`, 'gantt-menu-danger']);
    } else {
      links.forEach((link) => {
        items.push([`Отменить связь: ${link.title}`, `unlink|${link.kind}|${link.id}`, 'gantt-menu-danger']);
      });
    }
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
        if (action === 'link') {
          setLinkMode(true, id);
          return;
        }
        if (action.startsWith('unlink|')) {
          const [, kind, otherId] = action.split('|');
          removeLink(id, kind, otherId);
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
    const width = dayWidth();
    const startX = event.clientX;
    const startDate = bar.dataset.startDate;
    const dueDate = bar.dataset.dueDate;
    const effectiveDue = bar.dataset.effectiveDue || dueDate;
    const initialWidth = bar.style.width;
    let deltaDays = 0;
    bar.classList.add('is-dragging');
    if (bar.setPointerCapture) bar.setPointerCapture(event.pointerId);

    function preview(point) {
      if (mode === 'move') {
        bar.style.transform = `translateX(${deltaDays * width}px)`;
        hint.textContent = `${shortDate(addDays(startDate, deltaDays))} – ${shortDate(addDays(dueDate, deltaDays))}`;
      } else if (mode === 'start') {
        bar.style.marginLeft = `${deltaDays * width}px`;
        bar.style.width = `calc(100% - ${deltaDays * width}px)`;
        hint.textContent = `с ${shortDate(addDays(startDate, deltaDays))}`;
      } else {
        bar.style.width = `calc(100% + ${deltaDays * width}px)`;
        hint.textContent = `до ${shortDate(addDays(effectiveDue, deltaDays))}`;
      }
      hint.hidden = false;
      hint.style.left = `${point.clientX + 14}px`;
      hint.style.top = `${point.clientY + 14}px`;
    }

    function onMove(moveEvent) {
      deltaDays = Math.round((moveEvent.clientX - startX) / width);
      preview(moveEvent);
    }

    function cleanup() {
      bar.classList.remove('is-dragging');
      bar.style.transform = '';
      bar.style.marginLeft = '';
      bar.style.width = initialWidth;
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
      if (deltaDays === 0) {
        openMenu(bar);
        return;
      }
      if (mode === 'move') {
        await saveSchedule(bar, addDays(startDate, deltaDays), addDays(dueDate, deltaDays));
      } else if (mode === 'start') {
        const nextStart = addDays(startDate, deltaDays);
        await saveSchedule(bar, nextStart > dueDate ? dueDate : nextStart, dueDate);
      } else {
        const nextDue = addDays(effectiveDue, deltaDays);
        await saveSchedule(bar, startDate, nextDue < startDate ? startDate : nextDue);
      }
    }

    bar.addEventListener('pointermove', onMove);
    bar.addEventListener('pointerup', onUp);
    bar.addEventListener('pointercancel', onUp);
  }

  initGeometry();
  drawArrows();
  let resizeTimer = null;
  window.addEventListener('resize', () => {
    window.clearTimeout(resizeTimer);
    resizeTimer = window.setTimeout(drawArrows, 120);
  });

  root.querySelectorAll('.gantt-bar').forEach((bar) => {
    bar.addEventListener('pointerdown', (event) => {
      if (linkMode) {
        event.preventDefault();
        pickLink(bar);
        return;
      }
      const rect = bar.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const mode = x <= 8 ? 'start' : (x >= rect.width - 8 ? 'end' : 'move');
      startDrag(event, bar, mode);
    });
  });

  if (linkButton) linkButton.addEventListener('click', () => setLinkMode(!linkMode));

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
    if (event.key === 'Escape') {
      closeMenu();
      if (linkMode) setLinkMode(false);
    }
  });
})();
