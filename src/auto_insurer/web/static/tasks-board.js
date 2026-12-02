/* Kanban of the «Задачи» page: drag a card to the next column; the buttons stay for touch screens.

The columns are the task statuses: Новые → В работе → Выполнено. A drag repeats what the buttons do, so
the same API endpoints are used and nothing new is invented server-side.
*/
(() => {
  const board = document.querySelector('[data-task-board]');
  if (!board) return;
  let draggedId = null;
  let draggedStatus = null;

  function showToast(message) {
    document.querySelector('.task-toast')?.remove();
    const toast = document.createElement('div');
    toast.className = 'task-toast';
    toast.textContent = message;
    document.body.appendChild(toast);
    window.setTimeout(() => toast.remove(), 2400);
  }

  function clearTargets() {
    board.querySelectorAll('.is-drop-target').forEach((zone) => zone.classList.remove('is-drop-target'));
  }

  async function call(url) {
    const response = await fetch(url, { method: 'POST' });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Не удалось изменить задачу.');
    return data;
  }

  async function moveTask(id, from, to) {
    if (!from || from === to) return false;
    if (to === 'in_progress' && from === 'open') {
      await call(`/api/tasks/${id}/start`);
      return true;
    }
    if (to === 'completed' && from === 'in_progress') {
      const result = await call(`/api/tasks/${id}/complete`);
      if (result.requires_confirmation) {
        if (typeof window.openTaskDetails === 'function') window.openTaskDetails(id);
        showToast('Сроки задачи менялись вручную: подтвердите создание следующей.');
        return false;
      }
      return true;
    }
    showToast(to === 'completed' ? 'Сначала возьмите задачу в работу.' : 'Так задачу переместить нельзя.');
    return false;
  }

  board.querySelectorAll('.task-card[draggable="true"]').forEach((card) => {
    card.addEventListener('dragstart', (event) => {
      draggedId = card.dataset.taskId;
      draggedStatus = card.dataset.status;
      card.classList.add('is-dragging');
      if (event.dataTransfer) {
        event.dataTransfer.setData('text/plain', draggedId);
        event.dataTransfer.effectAllowed = 'move';
      }
    });
    card.addEventListener('dragend', () => {
      draggedId = null;
      draggedStatus = null;
      card.classList.remove('is-dragging');
      clearTargets();
    });
  });

  board.querySelectorAll('.task-board-dropzone').forEach((zone) => {
    zone.addEventListener('dragover', (event) => {
      event.preventDefault();
      zone.classList.add('is-drop-target');
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'move';
    });
    zone.addEventListener('dragleave', (event) => {
      if (!zone.contains(event.relatedTarget)) zone.classList.remove('is-drop-target');
    });
    zone.addEventListener('drop', async (event) => {
      event.preventDefault();
      zone.classList.remove('is-drop-target');
      const id = (event.dataTransfer && event.dataTransfer.getData('text/plain')) || draggedId;
      const target = zone.dataset.boardStatus;
      if (!id || !target) return;
      const card = board.querySelector(`.task-card[data-task-id="${CSS.escape(id)}"]`);
      const from = card ? card.dataset.status : draggedStatus;
      try {
        if (await moveTask(id, from, target)) window.location.reload();
      } catch (error) {
        showToast(error.message || 'Не удалось изменить задачу.');
      }
    });
  });
})();
