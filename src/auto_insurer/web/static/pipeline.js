(() => {
  const board = document.getElementById('pipeline-board');
  if (!board) return;
  const search = document.getElementById('pipeline-search');
  const message = document.getElementById('pipeline-message');
  const archive = document.getElementById('pipeline-archive');
  const archiveList = document.getElementById('pipeline-archive-list');
  const taskModal = document.getElementById('pipeline-task-modal');
  const taskForm = document.getElementById('pipeline-task-form');
  const taskTitle = document.getElementById('pipeline-task-title');
  const taskDue = document.getElementById('pipeline-task-due');
  const stages = [
    {id:'draft',label:'Новая',tone:'blue'},
    {id:'awaiting_documents',label:'Документы',tone:'gold'},
    {id:'calculating',label:'Расчёт',tone:'violet'},
    {id:'quote_sent',label:'КП отправлено',tone:'violet'},
    {id:'underwriting',label:'Андеррайтинг',tone:'violet'},
    {id:'awaiting_payment',label:'Оформление',tone:'gold'},
    {id:'issued',label:'Полис оформлен',tone:'mint'},
  ];
  const archiveStages = [
    {id:'refused',label:'Отказ',tone:'burgundy'},
    {id:'cancelled',label:'Отмена',tone:'burgundy'},
  ];
  const allStages = [...stages, ...archiveStages];
  const archiveStatuses = new Set(archiveStages.map(stage => stage.id));
  const finalStatuses = new Set(['issued', ...archiveStages.map(stage => stage.id)]);
  const ISSUED_PREVIEW = 10;
  const ARCHIVE_PREVIEW = 12;
  let requests = [];
  let boardCounts = {};
  let boardTotal = 0;
  let draggedId = null;
  const escape = value => String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const date = value => { if (!value) return 'Дата не указана'; const parsed = new Date(`${value}T00:00:00`); return Number.isNaN(parsed.valueOf()) ? '' : parsed.toLocaleDateString('ru-RU'); };
  const stageLabel = id => allStages.find(stage => stage.id === id)?.label || id;
  function announce(text, isError=false) { message.hidden = !text; message.textContent = text; message.dataset.kind = isError ? 'error' : 'success'; }
  function filteredRequests() { const q = search.value.trim().toLocaleLowerCase('ru-RU'); return requests.filter(r => !q || `${r.title} ${r.client_name} ${r.insurance_type}`.toLocaleLowerCase('ru-RU').includes(q)); }
  function nearestKey(request) { return request.start_date || request.end_date || '9999-12-31'; }
  function latestKey(request) { return request.closed_at || request.created_at || ''; }
  function byLatest(a, b) { return String(latestKey(b)).localeCompare(String(latestKey(a))); }
  function byNearest(a, b) {
    const first = nearestKey(a);
    const second = nearestKey(b);
    if (first !== second) return first < second ? -1 : 1;
    return String(a.end_date || '').localeCompare(String(b.end_date || ''));
  }
  function render() {
    const items = filteredRequests();
    const total = boardTotal || requests.length;
    const closedCount = (boardCounts.issued || 0) + (boardCounts.refused || 0) + (boardCounts.cancelled || 0);
    const active = Math.max(total - closedCount, 0);
    const sent = boardCounts.quote_sent || 0;
    document.getElementById('pipeline-total').textContent = total;
    document.getElementById('pipeline-active').textContent = active;
    document.getElementById('pipeline-offers').textContent = sent;
    document.getElementById('pipeline-closed').textContent = closedCount;
    board.innerHTML = stages.map(stage => {
      const cards = items.filter(r => r.status === stage.id).sort(stage.id === 'issued' ? byLatest : byNearest);
      const visible = stage.id === 'issued' ? cards.slice(0, ISSUED_PREVIEW) : cards;
      const stageTotal = boardCounts[stage.id] ?? cards.length;
      const more = stage.id === 'issued' && stageTotal > visible.length
        ? `<div class="pipeline-more">Показано ${visible.length} из ${stageTotal} · <a href="/policies">Все оформленные</a></div>`
        : '';
      return `<section class="pipeline-column" data-pipeline-status="${stage.id}" aria-label="${stage.label}"><header class="pipeline-column-head"><span class="pipeline-stage-dot tone-${stage.tone}"></span><h2>${stage.label}</h2><span class="pipeline-count">${stageTotal}</span></header><div class="pipeline-dropzone" data-pipeline-status="${stage.id}">${visible.length ? visible.map(renderCard).join('') : '<div class="pipeline-empty">Перетащите заявку сюда</div>'}</div>${more}</section>`;
    }).join('');
    const archived = items.filter(r => archiveStatuses.has(r.status)).sort(byLatest);
    if (archive && archiveList) {
      archive.hidden = archived.length === 0;
      archiveList.innerHTML = archived.slice(0, ARCHIVE_PREVIEW).map(r => renderCard(r, true)).join('');
      archive.querySelector('.pipeline-archive-more')?.remove();
      const archiveTotal = (boardCounts.refused || 0) + (boardCounts.cancelled || 0);
      if (archiveTotal > archived.length) {
        archive.insertAdjacentHTML('beforeend', `<p class="pipeline-archive-more">Показано ${archived.length} из ${archiveTotal}. Остальные доступны в карточках клиентов.</p>`);
      }
    }
    board.querySelectorAll('[draggable="true"]').forEach(card => {
      card.addEventListener('dragstart', event => { draggedId = card.dataset.requestId; card.classList.add('is-dragging'); event.dataTransfer?.setData('text/plain', draggedId); if(event.dataTransfer) event.dataTransfer.effectAllowed='move'; });
      card.addEventListener('dragend', () => { draggedId = null; card.classList.remove('is-dragging'); board.querySelectorAll('.is-drop-target').forEach(el=>el.classList.remove('is-drop-target')); });
    });
    board.querySelectorAll('.pipeline-dropzone').forEach(zone => {
      zone.addEventListener('dragover', event => { event.preventDefault(); zone.classList.add('is-drop-target'); if(event.dataTransfer)event.dataTransfer.dropEffect='move'; });
      zone.addEventListener('dragleave', event => { if(!zone.contains(event.relatedTarget))zone.classList.remove('is-drop-target'); });
      zone.addEventListener('drop', async event => { event.preventDefault(); zone.classList.remove('is-drop-target'); const id=event.dataTransfer?.getData('text/plain')||draggedId; if(id)await moveRequest(id,zone.dataset.pipelineStatus); });
    });
    document.querySelectorAll('[data-pipeline-move]').forEach(select=>select.addEventListener('change',()=>moveRequest(select.dataset.requestId,select.value)));
    document.querySelectorAll('[data-pipeline-open]').forEach(button=>button.addEventListener('click',()=>{const item=requests.find(r=>r.id===button.dataset.pipelineOpen);if(item)location.href='/requests/'+encodeURIComponent(item.id);}));
  }
  function renderCard(r, archived=false) {
    const stage = allStages.find(item=>item.id===r.status)||stages[0];
    const type = r.insurance_type==='osago'?'ОСАГО':r.insurance_type==='kasko'?'КАСКО':r.insurance_type==='other'?'Другое':r.insurance_type;
    return `<article class="pipeline-card tone-${stage.tone}" ${archived?'':'draggable="true"'} data-request-id="${escape(r.id)}" aria-label="${escape(r.title)}"><div class="pipeline-card-top"><span class="pipeline-product">${escape(type)}</span>${archived?'':'<span class="pipeline-grip" aria-hidden="true">⠿</span>'}</div><h3>${escape(r.title||'Заявка')}</h3><p class="pipeline-client">${escape(r.client_name||'Клиент не указан')}</p><div class="pipeline-dates"><span>${date(r.start_date)}</span><span aria-hidden="true">→</span><span>${date(r.end_date)}</span></div><div class="pipeline-card-footer"><button class="pipeline-open" type="button" data-pipeline-open="${escape(r.id)}">Открыть заявку</button><label class="pipeline-move-label"><span class="sr-only">Переместить заявку на этап</span><select data-pipeline-move data-request-id="${escape(r.id)}" aria-label="Переместить ${escape(r.title)} на этап">${allStages.map(s=>`<option value="${s.id}" ${s.id===r.status?'selected':''}>${s.label}</option>`).join('')}</select></label></div></article>`;
  }
  function closeTaskModal() { if (taskModal) taskModal.hidden = true; }
  async function openNextTask(id) {
    if (!taskModal) return;
    try {
      const response = await fetch('/api/requests/' + id + '/next-task');
      if (!response.ok) return;
      const task = await response.json().catch(() => null);
      if (!task) return;
      taskModal.dataset.taskId = task.id;
      taskModal.dataset.startDate = task.start_date || '';
      taskTitle.textContent = task.title;
      taskDue.value = task.due_date || '';
      taskModal.hidden = false;
    } catch (_) { /* the stage change is already saved */ }
  }
  async function moveRequest(id,nextStatus) {
    const item=requests.find(r=>r.id===id); if(!item||item.status===nextStatus){render();return;}
    if(nextStatus==='issued'&&!window.confirm('Перевести заявку в статус «Полис оформлен»? Полис должен быть уже записан.')){render();return;}
    if(archiveStatuses.has(nextStatus)&&!window.confirm(`Перевести заявку в архив: «${stageLabel(nextStatus)}»?`)){render();return;}
    const previous=item.status; announce('Сохраняю изменение этапа…');
    try {
      const response=await fetch(`/api/requests/${id}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({insurance_type:item.insurance_type,source:item.source||'manual',title:item.title,start_date:item.start_date,end_date:item.end_date,comment:item.comment,product_data_json:item.product_data_json,status:nextStatus})});
      const result=await response.json().catch(()=>null);
      if(!response.ok)throw new Error(typeof result?.detail==='string'?result.detail:'Не удалось изменить этап заявки.');
      requests=requests.map(r=>r.id===id?result:r);
      if (boardCounts[previous] !== undefined) boardCounts[previous] = Math.max(0, boardCounts[previous] - 1);
      boardCounts[nextStatus] = (boardCounts[nextStatus] || 0) + 1;
      render(); announce(`Заявка перемещена: ${stageLabel(previous)} → ${stageLabel(nextStatus)}.`);
      if (!finalStatuses.has(nextStatus)) await openNextTask(id);
    } catch(error) { render(); announce(error.message||'Ошибка сохранения этапа.',true); }
  }
  async function load() { board.innerHTML='<div class="pipeline-loading">Загружаю заявки…</div>'; try { const response=await fetch('/api/requests/board'); const data=await response.json().catch(()=>null); if(!response.ok||!data)throw new Error('Не удалось загрузить заявки.'); requests=[...(data.active||[]),...(data.issued||[]),...(data.archive||[])]; boardCounts=data.counts||{}; boardTotal=data.total||requests.length; render(); announce(requests.length?'':'Пока нет заявок. Создайте первую из раздела клиентов.'); } catch(error) { board.innerHTML=`<div class="pipeline-error">${escape(error.message||'Не удалось загрузить заявки.')}</div>`; } }
  if (taskForm) {
    taskForm.addEventListener('submit', async event => {
      event.preventDefault();
      const id = taskModal.dataset.taskId;
      const start = taskModal.dataset.startDate || taskDue.value;
      try {
        const response = await fetch('/api/tasks/' + id + '/schedule', {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({start_date:start, due_date:taskDue.value})});
        if (!response.ok) throw new Error('Не удалось сохранить срок задачи.');
        closeTaskModal();
        announce('Срок следующей задачи сохранён.');
      } catch (error) { announce(error.message, true); }
    });
  }
  document.querySelectorAll('[data-pipeline-task-close]').forEach(button => button.addEventListener('click', closeTaskModal));
  search.addEventListener('input',render); document.getElementById('pipeline-refresh').addEventListener('click',load); load();
})();
