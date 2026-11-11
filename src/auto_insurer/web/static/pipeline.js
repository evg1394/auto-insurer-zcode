(() => {
  const board = document.getElementById('pipeline-board');
  if (!board) return;
  const search = document.getElementById('pipeline-search');
  const message = document.getElementById('pipeline-message');
  const stages = [
    {id:'new',label:'Новая',tone:'blue'},
    {id:'data_collection',label:'Сбор данных',tone:'blue'},
    {id:'calculation',label:'Расчёт',tone:'violet'},
    {id:'offer_sent',label:'Предложение отправлено',tone:'mint'},
    {id:'awaiting_decision',label:'Ожидание решения',tone:'gold'},
    {id:'issuance',label:'Оформление',tone:'blue'},
    {id:'issued',label:'Выпущено',tone:'mint'},
    {id:'refused',label:'Отказ',tone:'burgundy'},
    {id:'cancelled',label:'Отменена',tone:'burgundy'},
  ];
  let requests = [];
  let draggedId = null;
  const escape = value => String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
  const date = value => { if (!value) return 'Дата не указана'; const parsed = new Date(`${value}T00:00:00`); return Number.isNaN(parsed.valueOf()) ? '' : parsed.toLocaleDateString('ru-RU'); };
  const stageLabel = id => stages.find(stage => stage.id === id)?.label || id;
  function announce(text, isError=false) { message.hidden = !text; message.textContent = text; message.dataset.kind = isError ? 'error' : 'success'; }
  function filteredRequests() { const q = search.value.trim().toLocaleLowerCase('ru-RU'); return requests.filter(r => !q || `${r.title} ${r.client_name} ${r.insurance_type}`.toLocaleLowerCase('ru-RU').includes(q)); }
  function render() {
    const items = filteredRequests();
    const active = requests.filter(r => !['issued','refused','cancelled'].includes(r.status)).length;
    const offers = requests.filter(r => ['offer_sent','awaiting_decision'].includes(r.status)).length;
    const closed = requests.length - active;
    document.getElementById('pipeline-total').textContent = requests.length;
    document.getElementById('pipeline-active').textContent = active;
    document.getElementById('pipeline-offers').textContent = offers;
    document.getElementById('pipeline-closed').textContent = closed;
    board.innerHTML = stages.map(stage => {
      const cards = items.filter(r => r.status === stage.id);
      return `<section class="pipeline-column" data-pipeline-status="${stage.id}" aria-label="${stage.label}"><header class="pipeline-column-head"><span class="pipeline-stage-dot tone-${stage.tone}"></span><h2>${stage.label}</h2><span class="pipeline-count">${cards.length}</span></header><div class="pipeline-dropzone" data-pipeline-status="${stage.id}">${cards.length ? cards.map(renderCard).join('') : '<div class="pipeline-empty">Перетащите заявку сюда</div>'}</div></section>`;
    }).join('');
    board.querySelectorAll('[draggable="true"]').forEach(card => {
      card.addEventListener('dragstart', event => { draggedId = card.dataset.requestId; card.classList.add('is-dragging'); event.dataTransfer?.setData('text/plain', draggedId); if(event.dataTransfer) event.dataTransfer.effectAllowed='move'; });
      card.addEventListener('dragend', () => { draggedId = null; card.classList.remove('is-dragging'); board.querySelectorAll('.is-drop-target').forEach(el=>el.classList.remove('is-drop-target')); });
    });
    board.querySelectorAll('.pipeline-dropzone').forEach(zone => {
      zone.addEventListener('dragover', event => { event.preventDefault(); zone.classList.add('is-drop-target'); if(event.dataTransfer)event.dataTransfer.dropEffect='move'; });
      zone.addEventListener('dragleave', event => { if(!zone.contains(event.relatedTarget))zone.classList.remove('is-drop-target'); });
      zone.addEventListener('drop', async event => { event.preventDefault(); zone.classList.remove('is-drop-target'); const id=event.dataTransfer?.getData('text/plain')||draggedId; if(id)await moveRequest(id,zone.dataset.pipelineStatus); });
    });
    board.querySelectorAll('[data-pipeline-move]').forEach(select=>select.addEventListener('change',()=>moveRequest(select.dataset.requestId,select.value)));
    board.querySelectorAll('[data-pipeline-open]').forEach(button=>button.addEventListener('click',()=>{const item=requests.find(r=>r.id===button.dataset.pipelineOpen);if(item)location.href='/clients?open='+encodeURIComponent(item.client_id)+'&request='+encodeURIComponent(item.id);}));
  }
  function renderCard(r) {
    const stage = stages.find(item=>item.id===r.status)||stages[0];
    const type = r.insurance_type==='osago'?'ОСАГО':r.insurance_type==='kasko'?'КАСКО':r.insurance_type;
    return `<article class="pipeline-card tone-${stage.tone}" draggable="true" data-request-id="${escape(r.id)}" aria-label="${escape(r.title)}"><div class="pipeline-card-top"><span class="pipeline-product">${escape(type)}</span><span class="pipeline-grip" aria-hidden="true">⠿</span></div><h3>${escape(r.title||'Заявка')}</h3><p class="pipeline-client">${escape(r.client_name||'Клиент не указан')}</p><div class="pipeline-dates"><span>${date(r.start_date)}</span><span aria-hidden="true">→</span><span>${date(r.end_date)}</span></div><div class="pipeline-card-footer"><button class="pipeline-open" type="button" data-pipeline-open="${escape(r.id)}">Открыть клиента</button><label class="pipeline-move-label"><span class="sr-only">Переместить заявку на этап</span><select data-pipeline-move data-request-id="${escape(r.id)}" aria-label="Переместить ${escape(r.title)} на этап">${stages.map(s=>`<option value="${s.id}" ${s.id===r.status?'selected':''}>${s.label}</option>`).join('')}</select></label></div></article>`;
  }
  async function moveRequest(id,nextStatus) {
    const item=requests.find(r=>r.id===id); if(!item||item.status===nextStatus)return;
    if(nextStatus==='awaiting_decision'&&!window.confirm('Подтверждаете, что предложение действительно отправлено клиенту и теперь ожидается его решение?')){render();return;}
    if(['issued','refused','cancelled'].includes(nextStatus)&&!window.confirm(`Перевести заявку в финальный статус «${stageLabel(nextStatus)}»?`)){render();return;}
    const previous=item.status; announce('Сохраняю изменение этапа…');
    try {
      const response=await fetch(`/api/requests/${id}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({insurance_type:item.insurance_type,source:item.source||'manual',title:item.title,start_date:item.start_date,end_date:item.end_date,comment:item.comment,product_data_json:item.product_data_json,status:nextStatus})});
      const result=await response.json().catch(()=>null);
      if(!response.ok)throw new Error(typeof result?.detail==='string'?result.detail:'Не удалось изменить этап заявки.');
      requests=requests.map(r=>r.id===id?result:r); render(); announce(`Заявка перемещена: ${stageLabel(previous)} → ${stageLabel(nextStatus)}.`);
    } catch(error) { render(); announce(error.message||'Ошибка сохранения этапа.',true); }
  }
  async function load() { board.innerHTML='<div class="pipeline-loading">Загружаю заявки…</div>'; try { const response=await fetch('/api/requests?limit=500'); const result=await response.json().catch(()=>[]); if(!response.ok)throw new Error('Не удалось загрузить заявки.'); requests=result; render(); announce(requests.length?'':'Пока нет заявок. Создайте первую из раздела клиентов.'); } catch(error) { board.innerHTML=`<div class="pipeline-error">${escape(error.message||'Не удалось загрузить заявки.')}</div>`; } }
  search.addEventListener('input',render); document.getElementById('pipeline-refresh').addEventListener('click',load); load();
})();
