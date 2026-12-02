/* Gantt of the «Задачи» page: a click on a task name or a bar opens the existing task dialog.

The timeline is server-rendered as a table with colspan bars, so no chart library and no client-side date
maths are needed; this script only connects a click to task-ui.js.
*/
(() => {
  const root = document.querySelector('[data-gantt]');
  if (!root) return;

  root.addEventListener('click', (event) => {
    const target = event.target.closest('[data-task-id]');
    if (!target || typeof window.openTaskDetails !== 'function') return;
    event.preventDefault();
    window.openTaskDetails(target.dataset.taskId);
  });
})();
