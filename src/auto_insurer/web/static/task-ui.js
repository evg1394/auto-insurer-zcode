(() => {
  const style = document.createElement('style');
  style.textContent = `
    .task-clickable{cursor:pointer;border-radius:8px;transition:background .12s ease}.task-clickable:hover{background:#f6f8fb}
    .task-item[hidden]{display:none!important}
    .task-badge{display:inline-flex;align-items:center;margin-left:8px;padding:3px 8px;border:0;border-radius:999px;background:#eef4fb;color:#1769aa;font:inherit;font-size:11px;font-weight:600;line-height:1.2;vertical-align:middle;cursor:pointer}.task-badge:hover{background:#dfeef9}.task-badge:focus-visible{outline:2px solid #8db9d9;outline-offset:2px}
    .task-filter-active{outline:2px solid #9ec5e8;outline-offset:2px;cursor:pointer}
    .task-toast{position:fixed;right:24px;bottom:24px;z-index:10000;background:#17212b;color:#fff;padding:12px 16px;border-radius:10px;box-shadow:0 8px 30px rgba(0,0,0,.18);font-size:14px}
    .task-detail-content{padding:0 25px}.task-detail-modal .task-detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:16px 0}.task-detail-field{padding:10px 12px;background:#f7f9fc;border-radius:8px}.task-detail-label{font-size:12px;color:#718096;margin-bottom:4px}.task-detail-value{font-weight:600}.task-detail-description{white-space:pre-wrap;margin-top:6px}.task-detail-actions{display:flex;gap:8px;justify-content:flex-end;padding:0 25px 25px;margin-top:0;flex-wrap:wrap}.task-danger{border-color:#efb3b3;color:#b42318}.task-edit-modal .modal{max-width:720px}.task-edit-form{padding:0 25px 25px}.task-edit-form .modal-actions{padding:0;margin-top:18px}.task-edit-form .date-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.task-edit-form .dashboard-select{width:100%;padding:10px;border:1px solid #d8e0ea;border-radius:8px;background:#fff}
    .client-task-list{display:flex;flex-direction:column;gap:8px}.client-task-item{display:flex;align-items:center;gap:12px;padding:10px 12px;border:1px solid #e1e7ef;border-radius:8px;cursor:pointer}.client-task-item:hover{background:#f7f9fc}.client-task-main{flex:1}.client-task-title{font-weight:600}.client-task-meta{font-size:12px;color:#718096;margin-top:3px}.client-task-empty{color:#718096;padding:8px 0}.client-task-section{margin-top:0}
    .action-menu{position:relative;display:inline-block}.action-menu-popover{position:absolute;right:0;top:calc(100% + 6px);z-index:50;min-width:190px;padding:6px;background:#fff;border:1px solid #e1e7ef;border-radius:10px;box-shadow:0 10px 28px rgba(31,41,55,.14)}.action-menu-popover[hidden]{display:none!important}.action-menu-popover button{display:block;width:100%;border:0;background:#fff;text-align:left;padding:9px 10px;border-radius:7px;color:#1d2733}.action-menu-popover button:hover:not(:disabled){background:#f6f8fb}.action-menu-popover button:disabled{color:#9aa5b1;cursor:default}
    .client-tasks-modal .modal{max-width:720px}
    @media(max-width:600px){.task-detail-modal .task-detail-grid{grid-template-columns:1fr}}
  `;
  document.head.appendChild(style);

  function escapeHtml(value) { return String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#039;'); }
  function formatDate(value) { return value ? new Date(`${value}T00:00:00`).toLocaleDateString('ru-RU') : '—'; }
  function formatTaskType(value) { return ({request:'По заявке',general:'Обычная',renewal:'Пролонгация',follow_up:'Связаться с клиентом'})[value] || value || '—'; }
  function showToast(message) { document.querySelector('.task-toast')?.remove(); const toast=document.createElement('div'); toast.className='task-toast'; toast.textContent=message; document.body.appendChild(toast); setTimeout(()=>toast.remove(),2200); }

  let taskEditReturnModal = null;

  function ensureTaskEditModal() {
    if (document.getElementById('task-edit-modal')) return;
    const el=document.createElement('div');
    el.id='task-edit-modal';
    el.className='modal-backdrop task-edit-modal';
    el.hidden=true;
    el.innerHTML='<div class="modal" role="dialog" aria-modal="true" aria-labelledby="task-edit-title"><div class="modal-header"><div><h2 id="task-edit-title">Редактирование задачи</h2><p>Изменения сроков учитываются в расписании ежегодной задачи.</p></div><button class="icon-button" type="button" data-close-task-edit aria-label="Закрыть окно">×</button></div><form id="task-edit-form" class="client-form task-edit-form"><section class="form-section"><div class="form-grid two-columns"><label>Название<input name="title" maxlength="255" required></label><label>Клиент<select class="dashboard-select" name="client_id"><option value="">Без клиента</option></select></label><label>Заявка<select class="dashboard-select" name="request_id"><option value="">Без заявки</option></select></label></div></section><section class="form-section"><div class="section-title">Срок</div><div class="date-grid"><label>Начало<input type="date" name="start_date" required></label><label>Окончание<input type="date" name="due_date" required></label></div></section><section class="form-section"><div class="form-grid two-columns"><label>Тип<select name="task_type"><option value="request">По заявке</option><option value="general">Обычная</option><option value="renewal">Пролонгация</option><option value="follow_up">Связаться с клиентом</option></select></label><label>Повторение<select name="recurrence"><option value="none">Не повторять</option><option value="annually">Ежегодно</option></select></label></div></section><section class="form-section"><label style="display:flex;align-items:center;gap:8px"><input type="checkbox" name="schedule_manually_edited"> Не менять сроки автоматически при смене этапа</label></section><section class="form-section"><label>Комментарий<textarea name="description" rows="3"></textarea></label></section><div id="task-edit-error" class="form-error" hidden></div><div class="modal-actions"><button class="button button-secondary" type="button" data-close-task-edit>Отмена</button><button class="button button-primary" type="submit">Сохранить изменения</button></div></form></div>';
    document.body.appendChild(el);
    el.addEventListener('click',e=>{if(e.target===el||e.target.closest('[data-close-task-edit]'))closeTaskEdit();});
    el.querySelector('#task-edit-form').addEventListener('submit',saveTaskEdit);
    el.querySelector('#task-edit-form').elements.client_id.addEventListener('change',()=>loadTaskRequests());
  }

  async function loadTaskRequests(selectedId=''){
  const form=document.getElementById('task-edit-form'); const select=form?.elements.request_id; if(!select)return;
  const clientId=form.elements.client_id.value; select.innerHTML='<option value="">Без заявки</option>'; if(!clientId)return;
  try{const r=await fetch('/api/clients/'+clientId+'/requests'); if(!r.ok)throw new Error(); const requests=await r.json(); select.innerHTML='<option value="">Без заявки</option>'+requests.map(x=>'<option value="'+x.id+'">'+escapeHtml(x.title)+'</option>').join(''); select.value=selectedId||'';}catch(_){}
}
async function loadTaskClients(selectedId) {
    const select=document.querySelector('#task-edit-form select[name="client_id"]');
    if(!select)return;
    if(select.dataset.loaded!=='true'){
      try{
        const r=await fetch('/api/clients?limit=500');
        if(!r.ok)throw new Error();
        const clients=await r.json();
        select.innerHTML='<option value="">Без клиента</option>'+clients.map(client=>{const name=[client.last_name,client.first_name,client.middle_name].filter(Boolean).join(' ')||'Без имени';return '<option value="'+client.id+'">'+escapeHtml(name)+'</option>';}).join('');
        select.dataset.loaded='true';
      }catch(e){select.innerHTML='<option value="">Не удалось загрузить клиентов</option>';}
    }
    select.value=selectedId||'';
    await loadTaskRequests(document.getElementById('task-edit-form').dataset.requestId||'');
  }

  function closeTaskEdit() {
    const editModal=document.getElementById('task-edit-modal');
    if(!editModal)return;
    editModal.hidden=true;
    const error=document.getElementById('task-edit-error');
    if(error)error.hidden=true;
    if(taskEditReturnModal){taskEditReturnModal.hidden=false;taskEditReturnModal=null;}
  }

  function openTaskEdit(task) {
    if(!task)return;
    ensureTaskEditModal();
    const detailModal=document.getElementById('task-detail-modal');
    const editModal=document.getElementById('task-edit-modal');
    const form=document.getElementById('task-edit-form');
    const error=document.getElementById('task-edit-error');
    taskEditReturnModal=detailModal;
    detailModal.hidden=true;
    error.hidden=true;
    form.elements.title.value=task.title||'';
    form.elements.start_date.value=task.start_date||'';
    form.elements.due_date.value=task.due_date||'';
    form.elements.task_type.value=task.task_type||'general';
    form.elements.recurrence.value=task.recurrence||'none';
    form.elements.description.value=task.description||'';
    form.elements.schedule_manually_edited.checked=Boolean(task.schedule_manually_edited);
    form.dataset.requestId=task.request_id||'';
    editModal.dataset.taskId=task.id;
    editModal.dataset.taskStatus=task.status||'open';
    editModal.dataset.policyId=task.policy_id||'';
    editModal.dataset.recurrenceYears=String(task.recurrence_years||1);
    editModal.hidden=false;
    loadTaskClients(task.client_id).then(()=>form.elements.title.focus());
  }

  async function saveTaskEdit(event) {
    event.preventDefault();
    const editModal=document.getElementById('task-edit-modal');
    const form=event.currentTarget;
    const error=document.getElementById('task-edit-error');
    error.hidden=true;
    if(form.elements.due_date.value < form.elements.start_date.value){error.textContent='Срок окончания задачи не может быть раньше начала.';error.hidden=false;return;}
    const payload={client_id:form.elements.client_id.value||null,request_id:form.elements.request_id.value||null,policy_id:editModal.dataset.policyId||null,title:form.elements.title.value.trim(),description:form.elements.description.value.trim()||null,task_type:form.elements.task_type.value,start_date:form.elements.start_date.value,due_date:form.elements.due_date.value,recurrence:form.elements.recurrence.value,recurrence_years:Number(editModal.dataset.recurrenceYears||1),status:editModal.dataset.taskStatus||'open',schedule_manually_edited:Boolean(form.elements.schedule_manually_edited.checked)};
    try{
      const r=await fetch('/api/tasks/'+editModal.dataset.taskId,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      const result=await r.json().catch(()=>({}));
      if(!r.ok)throw new Error(Array.isArray(result.detail)?result.detail.map(i=>i.msg).join('; '):(result.detail||'Не удалось сохранить изменения задачи.'));
      editModal.hidden=true;taskEditReturnModal=null;showToast('Задача изменена.');setTimeout(()=>location.reload(),500);
    }catch(e){error.textContent=e.message||'Не удалось сохранить изменения задачи.';error.hidden=false;}
  }

  async function deleteTaskFromUi(id,title='') {
    const label=title?' «'+title+'»':'';
    if(!window.confirm('Удалить задачу'+label+'? Это действие нельзя отменить.'))return;
    try{
      const r=await fetch('/api/tasks/'+id,{method:'DELETE'});
      const result=await r.json().catch(()=>({}));
      if(!r.ok)throw new Error(result.detail||'Не удалось удалить задачу.');
      const detailModal=document.getElementById('task-detail-modal');
      if(detailModal)detailModal.hidden=true;
      taskDetailReturnModal=null;taskEditReturnModal=null;
      showToast('Задача удалена.');setTimeout(()=>location.reload(),500);
    }catch(e){showToast(e.message||'Не удалось удалить задачу.');}
  }

  function ensureTaskDetailModal() {
    if (document.getElementById('task-detail-modal')) return;
    const el=document.createElement('div'); el.id='task-detail-modal'; el.className='modal-backdrop task-detail-modal'; el.hidden=true;
    el.innerHTML=`<div class="modal" role="dialog" aria-modal="true" aria-labelledby="task-detail-title"><div class="modal-header"><div><h2 id="task-detail-title">Задача</h2><p id="task-detail-subtitle"></p></div><button class="icon-button" type="button" data-close-task-detail aria-label="Закрыть окно">×</button></div><div id="task-detail-content" class="task-detail-content"></div><div class="task-detail-actions"><button class="button button-secondary" type="button" data-close-task-detail>Закрыть окно</button><button class="button button-secondary" type="button" data-edit-task-detail>Редактировать</button><button class="button task-danger" type="button" data-delete-task-detail>Удалить</button><button class="button button-secondary" type="button" data-cancel-task-detail>Отменить задачу</button><button class="button button-primary" type="button" data-start-task-detail>Взять в работу</button><button class="button button-primary" type="button" data-complete-task-detail>Завершить</button></div></div>`;
    document.body.appendChild(el);
    el.addEventListener('click',e=>{if(e.target===el||e.target.closest('[data-close-task-detail]'))closeTaskDetails();});
    el.querySelector('[data-complete-task-detail]').addEventListener('click',async()=>{const id=el.dataset.taskId;if(id)await completeTaskFromUi(id,el);});
    el.querySelector('[data-edit-task-detail]').addEventListener('click',()=>openTaskEdit(el._task));
    el.querySelector('[data-start-task-detail]').addEventListener('click',async()=>{const id=el.dataset.taskId;if(id)await startTaskFromUi(id,el);});
    el.querySelector('[data-cancel-task-detail]').addEventListener('click',async()=>{const id=el.dataset.taskId;if(id)await cancelTaskFromUi(id,el);});
    el.querySelector('[data-delete-task-detail]').addEventListener('click',()=>deleteTaskFromUi(el.dataset.taskId,el._task?.title));
  }

  let taskDetailReturnModal = null;
  function closeTaskDetails() {
    const modal=document.getElementById('task-detail-modal');
    if(!modal)return;
    modal.hidden=true;
    if(taskDetailReturnModal){taskDetailReturnModal.hidden=false;taskDetailReturnModal=null;}
  }

  async function openTaskDetails(taskId) {
    ensureTaskDetailModal(); const modal=document.getElementById('task-detail-modal'); const content=document.getElementById('task-detail-content');
    const clientTasksModal=document.getElementById('client-tasks-modal');
    if(clientTasksModal && !clientTasksModal.hidden){taskDetailReturnModal=clientTasksModal;clientTasksModal.hidden=true;}
    modal.dataset.taskId=taskId; content.innerHTML='<div class="empty-small">Загружаю задачу…</div>'; modal.hidden=false;
    try { const response=await fetch(`/api/tasks/${taskId}`); if(!response.ok)throw new Error(); const task=await response.json();
      modal._task=task; document.getElementById('task-detail-title').textContent=task.title; document.getElementById('task-detail-subtitle').textContent=({open:'Открытая задача',in_progress:'Задача в работе',completed:'Задача выполнена',cancelled:'Задача снята'})[task.status]||'Задача';
      content.innerHTML=`<div class="task-detail-grid"><div class="task-detail-field"><div class="task-detail-label">Клиент</div><div class="task-detail-value">${escapeHtml(task.client_name||'Без клиента')}</div></div><div class="task-detail-field"><div class="task-detail-label">Заявка</div><div class="task-detail-value">${escapeHtml(task.request_title||'Без заявки')}</div></div><div class="task-detail-field"><div class="task-detail-label">Тип</div><div class="task-detail-value">${escapeHtml(formatTaskType(task.task_type))}</div></div><div class="task-detail-field"><div class="task-detail-label">Начало</div><div class="task-detail-value">${formatDate(task.start_date)}</div></div><div class="task-detail-field"><div class="task-detail-label">Окончание</div><div class="task-detail-value">${formatDate(task.due_date)}</div></div></div><div class="form-section"><div class="section-title">Комментарий</div><div class="task-detail-description">${escapeHtml(task.description||'Нет комментария')}</div></div>`;
      const completeButton=modal.querySelector('[data-complete-task-detail]'); completeButton.hidden=task.status!=='in_progress'; modal.querySelector('[data-start-task-detail]').hidden=task.status!=='open'; modal.querySelector('[data-cancel-task-detail]').hidden=!['open','in_progress'].includes(task.status); modal.querySelector('[data-edit-task-detail]').hidden=false; modal.querySelector('[data-delete-task-detail]').hidden=false;
    } catch(e) { content.innerHTML='<div class="form-error">Не удалось загрузить задачу.</div>'; modal.querySelector('[data-complete-task-detail]').hidden=true; }
  }

  function bindTaskDetails() {
    document.querySelectorAll('.task-item[data-task-id], .client-task-item[data-task-id]').forEach(item=>{
      if(item.dataset.taskUiBound==='true')return; item.dataset.taskUiBound='true'; item.classList.add('task-clickable');
      item.addEventListener('click',e=>{if(e.target.closest('button,a'))return;openTaskDetails(item.dataset.taskId);});
    });
  }

  function bindMetricFilters() {
    const list=document.getElementById('task-list'); if(!list)return; const heading=document.querySelector('#tasks h2');
    const metrics=[['.metric-danger','overdue','Просрочено'],['.metric:nth-child(2)','today','На сегодня'],['.metric:nth-child(3)','week','Ближайшие 7 дней'],['.metric:nth-child(4)','open','Все активные']];
    metrics.forEach(([selector,mode,label])=>{const card=document.querySelector(selector);if(!card||card.dataset.filterBound==='true')return;card.dataset.filterBound='true';card.style.cursor='pointer';card.addEventListener('click',()=>{
      const items=[...list.querySelectorAll('.task-item[data-task-id][data-due]')]; const today=new Date();today.setHours(0,0,0,0);const isoLocal=d=>new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10);const todayIso=isoLocal(today);const week=new Date(today);week.setDate(week.getDate()+7);const weekIso=isoLocal(week);
      items.forEach(item=>{const due=item.dataset.due;let show=true;if(mode==='overdue')show=due<todayIso;if(mode==='today')show=due===todayIso;if(mode==='week')show=due>=todayIso&&due<=weekIso;if(mode==='open')show=true;item.hidden=!show;});
      document.querySelectorAll('.metric').forEach(x=>x.classList.remove('task-filter-active'));card.classList.add('task-filter-active');if(heading)heading.textContent=`${label} — задачи`;document.getElementById('tasks')?.scrollIntoView({behavior:'smooth',block:'start'});
    });});
  }

  async function completeTaskFromUi(id, modal=null) {
    try {
      const r=await fetch(`/api/tasks/${id}/complete`,{method:'POST'}); const result=await r.json().catch(()=>({}));
      if(!r.ok)throw new Error(result.detail||'Не удалось завершить задачу.');
      if(result.requires_confirmation){window.repeatTaskId=id; if(modal)modal.hidden=true; const repeat=document.getElementById('repeat-modal'); if(repeat)repeat.hidden=false; return;}
      if(modal)modal.hidden=true;
      showToast(result.next_task?'Задача завершена. Следующая задача создана.':'Задача завершена.');
      setTimeout(()=>location.reload(),700);
    } catch(err) { showToast(err.message); }
  }

  async function startTaskFromUi(id,modal=null) {
    try {
      const r=await fetch(`/api/tasks/${id}/start`,{method:'POST'});const result=await r.json().catch(()=>({}));
      if(!r.ok)throw new Error(result.detail||'Не удалось взять задачу в работу.');
      if(modal)modal.hidden=true;showToast('Задача взята в работу.');setTimeout(()=>location.reload(),600);
    } catch(err){showToast(err.message);}
  }

  async function cancelTaskFromUi(id,modal=null) {
    try {
      const r=await fetch(`/api/tasks/${id}/dismiss`,{method:'POST'});const result=await r.json().catch(()=>({}));
      if(!r.ok)throw new Error(result.detail||'Не удалось отменить задачу.');
      if(modal)modal.hidden=true;showToast('Задача отменена.');setTimeout(()=>location.reload(),600);
    } catch(err){showToast(err.message);}
  }

  function bindCompletionFeedback() {
    document.addEventListener('click',async e=>{
      const start=e.target.closest('.task-start');if(start){e.preventDefault();e.stopImmediatePropagation();start.disabled=true;await startTaskFromUi(start.dataset.taskId);return;}
      const cancel=e.target.closest('.task-cancel');if(cancel){e.preventDefault();e.stopImmediatePropagation();cancel.disabled=true;await cancelTaskFromUi(cancel.dataset.taskId);return;}
      const button=e.target.closest('.task-complete');if(!button)return;e.preventDefault();e.stopImmediatePropagation();const id=button.dataset.taskId;button.disabled=true;
      await completeTaskFromUi(id);button.disabled=false;
    },true);
    document.addEventListener('click',async e=>{
      const button=e.target.closest('[data-repeat-mode]');if(!button)return;e.preventDefault();e.stopImmediatePropagation();const id=window.repeatTaskId;const mode=button.dataset.repeatMode;button.disabled=true;
      try{const r=await fetch(`/api/tasks/${id}/complete?create_next=true&next_mode=${mode}`,{method:'POST'});const result=await r.json().catch(()=>({}));if(!r.ok)throw new Error(result.detail||'Не удалось создать следующую задачу.');document.getElementById('repeat-modal').hidden=true;showToast('Задача завершена. Следующая задача создана.');setTimeout(()=>location.reload(),700);}catch(err){button.disabled=false;showToast(err.message);}
    },true);
  }

  function ensureClientTasksModal() {
    if(document.getElementById('client-tasks-modal'))return;
    const el=document.createElement('div');el.id='client-tasks-modal';el.className='modal-backdrop client-tasks-modal';el.hidden=true;
    el.innerHTML=`<div class="modal" role="dialog" aria-modal="true"><div class="modal-header"><div><h2 id="client-tasks-title">Задачи клиента</h2><p id="client-tasks-subtitle"></p></div><button class="icon-button" type="button" data-close-client-tasks aria-label="Закрыть окно">×</button></div><div class="form-section" id="client-tasks-content"></div></div>`;
    document.body.appendChild(el);el.addEventListener('click',e=>{if(e.target===el||e.target.closest('[data-close-client-tasks]'))el.hidden=true;});
  }

  async function showClientTasks(clientId) {
    ensureClientTasksModal();const modal=document.getElementById('client-tasks-modal');const content=document.getElementById('client-tasks-content');modal.hidden=false;content.innerHTML='<div class="empty-small">Загружаю задачи…</div>';
    try{
      const r=await fetch(`/api/tasks?status=active&client_id=${clientId}&limit=100`);if(!r.ok)throw new Error();const tasks=await r.json();
      const row=document.querySelector(`.client-row[data-client-id="${CSS.escape(clientId)}"]`);const name=row?.querySelector('.client-name')?.childNodes[0]?.textContent?.trim()||'Клиент';document.getElementById('client-tasks-title').textContent=`Задачи: ${name}`;document.getElementById('client-tasks-subtitle').textContent=tasks.length?`Активных задач: ${tasks.length}`:'Активных задач нет';
      if(!tasks.length){content.innerHTML='<div class="client-task-empty">Активных задач нет.</div>';return;}
      content.innerHTML=`<div class="client-task-list">${tasks.map(t=>`<div class="client-task-item" data-task-id="${t.id}"><div class="client-task-main"><div class="client-task-title">${escapeHtml(t.title)}</div><div class="client-task-meta">${formatDate(t.start_date)} → ${formatDate(t.due_date)}${t.recurrence==='annually'?' · ежегодно':''}</div></div>${t.status==='open'?`<button class="button button-primary client-task-start" type="button" data-task-id="${t.id}">Взять в работу</button>`:`<button class="button button-secondary client-task-close" type="button" data-task-id="${t.id}">Завершить</button>`}</div>`).join('')}</div>`;
      bindTaskDetails();content.querySelectorAll('.client-task-close').forEach(b=>b.addEventListener('click',e=>{e.stopPropagation();completeTaskFromUi(b.dataset.taskId,modal);}));content.querySelectorAll('.client-task-start').forEach(b=>b.addEventListener('click',e=>{e.stopPropagation();startTaskFromUi(b.dataset.taskId,modal);}));
    }catch(e){content.innerHTML='<div class="form-error">Не удалось загрузить задачи клиента.</div>';}
  }

  function loadClientTaskBadges() {
    if(!document.querySelector('.client-row[data-client-id]'))return;
    fetch('/api/tasks?status=active&limit=500').then(r=>r.ok?r.json():[]).then(tasks=>{const counts={};tasks.forEach(t=>{if(t.client_id)counts[t.client_id]=(counts[t.client_id]||0)+1;});
      document.querySelectorAll('.client-row[data-client-id]').forEach(row=>{const id=row.dataset.clientId;const count=counts[id]||0;if(!count)return;const slot=row.querySelector('.client-type')||row.querySelector('.client-name');if(slot&&!slot.querySelector('.task-badge')){const badge=document.createElement('button');badge.type='button';badge.className='task-badge';badge.title='Открыть задачи клиента';badge.textContent=`Задач: ${count}`;badge.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();showClientTasks(id);});slot.appendChild(badge);}});
    }).catch(()=>{});
  }

  let originalOpenClient=null;
  async function openClientWithTasks(clientId){if(typeof originalOpenClient!=='function')originalOpenClient=window.openClient;if(typeof originalOpenClient!=='function')return;await originalOpenClient(clientId);try{const r=await fetch(`/api/tasks?status=open&client_id=${clientId}&limit=100`);if(r.ok)renderClientTasks(await r.json());}catch(e){}}

  function renderClientTasks(tasks) {
    const relationships=document.getElementById('relationships-section');if(!relationships)return;let section=document.getElementById('client-tasks-section');if(!section){section=document.createElement('section');section.id='client-tasks-section';section.className='form-section client-task-section';relationships.insertAdjacentElement('afterend',section);}section.innerHTML='<div class="section-title">Задачи клиента</div><div class="client-task-list"></div>';
    const list=section.querySelector('.client-task-list');if(!tasks.length){list.innerHTML='<div class="client-task-empty">Открытых задач нет.</div>';return;}list.innerHTML=tasks.map(t=>`<div class="client-task-item" data-task-id="${t.id}"><div class="client-task-main"><div class="client-task-title">${escapeHtml(t.title)}</div><div class="client-task-meta">${formatDate(t.start_date)} → ${formatDate(t.due_date)}${t.recurrence==='annually'?' · ежегодно':''}</div></div><button class="button button-secondary client-task-close" type="button" data-task-id="${t.id}">Завершить</button></div>`).join('');
    bindTaskDetails(); list.querySelectorAll('.client-task-close').forEach(b=>b.addEventListener('click',e=>{e.stopPropagation();completeTaskFromUi(b.dataset.taskId);}));
  }

  let clientTaskCreateModal = null;

  function ensureClientTaskCreateModal() {
    if (clientTaskCreateModal) return clientTaskCreateModal;
    const el=document.createElement('div');
    el.id='client-task-create-modal'; el.className='modal-backdrop task-edit-modal'; el.hidden=true;
    el.innerHTML='<div class="modal" role="dialog" aria-modal="true" aria-labelledby="client-task-create-title"><div class="modal-header"><div><h2 id="client-task-create-title">Новая задача</h2><p>Задача клиента</p></div><button class="icon-button" type="button" data-close-client-task aria-label="Закрыть окно">×</button></div><form id="client-task-create-form" class="client-form task-edit-form"><section class="form-section"><div class="form-grid two-columns"><label>Название<input name="title" maxlength="255" required placeholder="Например: Продлить ОСАГО"></label><label>Заявка<select class="dashboard-select" name="request_id"><option value="">Без заявки</option></select></label></div></section><section class="form-section"><div class="section-title">Срок</div><div class="date-grid"><label>Начало<input type="date" name="start_date" required></label><label>Окончание<input type="date" name="due_date" required></label></div></section><section class="form-section"><div class="form-grid two-columns"><label>Тип<select name="task_type"><option value="request">По заявке</option><option value="general">Обычная</option><option value="renewal">Пролонгация</option><option value="follow_up">Связаться с клиентом</option></select></label><label>Повторение<select name="recurrence"><option value="none">Не повторять</option><option value="annually">Ежегодно</option></select></label></div></section><section class="form-section"><label>Комментарий<textarea name="description" rows="3"></textarea></label></section><div id="client-task-create-error" class="form-error" hidden></div><div class="modal-actions"><button class="button button-secondary" type="button" data-close-client-task>Отмена</button><button class="button button-primary" type="submit">Создать задачу</button></div></form></div>';
    document.body.appendChild(el); clientTaskCreateModal=el;
    const form=el.querySelector('#client-task-create-form');
    const close=()=>{el.hidden=true;form.reset();el.dataset.clientId='';el.querySelector('#client-task-create-error').hidden=true;};
    el.addEventListener('click',e=>{if(e.target===el||e.target.closest('[data-close-client-task]'))close();});
    form.elements.request_id.addEventListener('change',()=>{
      const option=form.elements.request_id.selectedOptions[0]; const start=option?.dataset.startDate; if(!start)return;
      const base=new Date(start+'T00:00:00'); const s=new Date(base);s.setDate(s.getDate()-30);const d=new Date(base);d.setDate(d.getDate()-1);
      const iso=x=>new Date(x.getTime()-x.getTimezoneOffset()*60000).toISOString().slice(0,10);
      form.elements.start_date.value=iso(s);form.elements.due_date.value=iso(d);form.elements.task_type.value='renewal';form.elements.recurrence.value='annually';
    });
    form.addEventListener('submit',async e=>{
      e.preventDefault(); const error=form.querySelector('#client-task-create-error'); error.hidden=true;
      if(form.elements.due_date.value<form.elements.start_date.value){error.textContent='Срок окончания задачи не может быть раньше начала.';error.hidden=false;return;}
      const fd=new FormData(form); const payload={client_id:el.dataset.clientId||null,request_id:fd.get('request_id')||null,title:fd.get('title').trim(),description:fd.get('description').trim()||null,task_type:fd.get('task_type'),start_date:fd.get('start_date'),due_date:fd.get('due_date'),recurrence:fd.get('recurrence'),recurrence_years:1};
      try{const r=await fetch('/api/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const result=await r.json().catch(()=>({}));if(!r.ok)throw new Error(Array.isArray(result.detail)?result.detail.map(i=>i.msg).join('; '):(result.detail||'Не удалось создать задачу.'));close();showToast('Задача создана.');setTimeout(()=>location.reload(),400);}catch(err){error.textContent=err.message;error.hidden=false;}
    });
    return el;
  }

  async function openClientTaskCreate(clientId) {
    const el=ensureClientTaskCreateModal(); const form=el.querySelector('#client-task-create-form'); el.dataset.clientId=clientId; form.reset();
    const today=new Date();today.setHours(0,0,0,0);const iso=d=>new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,10);form.elements.start_date.value=iso(today);form.elements.due_date.value=iso(today);
    const select=form.elements.request_id;select.innerHTML='<option value="">Без заявки</option>';
    try{const r=await fetch('/api/clients/'+clientId+'/requests');const requests=await r.json().catch(()=>[]);if(r.ok)select.innerHTML='<option value="">Без заявки</option>'+requests.map(x=>'<option value="'+x.id+'" data-start-date="'+(x.start_date||'')+'">'+escapeHtml(x.title)+'</option>').join('');}catch(_){ }
    el.hidden=false;form.elements.title.focus();
  }

  function bindClientOpen(){
    if(!document.querySelector('.client-row[data-client-id]'))return;
    document.addEventListener('dblclick',e=>{const row=e.target.closest('.client-row[data-client-id]');if(!row)return;e.preventDefault();e.stopImmediatePropagation();openClientWithTasks(row.dataset.clientId);},true);
    const clientParam=new URLSearchParams(location.search).get('client');if(clientParam)setTimeout(()=>openClientWithTasks(clientParam),50);
    document.querySelectorAll('[data-action="open"]').forEach(b=>b.addEventListener('click',e=>{e.stopPropagation();window.location.href='/clients/'+encodeURIComponent(b.dataset.clientId);}));
    document.querySelectorAll('[data-action="task"]').forEach(b=>b.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();openClientTaskCreate(b.dataset.clientId);}));
  }

  window.openTaskDetails = openTaskDetails;
  document.addEventListener('DOMContentLoaded',()=>{ensureTaskDetailModal();ensureTaskEditModal();ensureClientTasksModal();bindTaskDetails();bindCompletionFeedback();loadClientTaskBadges();bindClientOpen();const taskParam=new URLSearchParams(location.search).get('task');if(taskParam)setTimeout(()=>openTaskDetails(taskParam),50);});
})();
