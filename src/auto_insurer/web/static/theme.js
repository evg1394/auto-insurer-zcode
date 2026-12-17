(() => { const root=document.documentElement, panel=document.querySelector('[data-theme-panel]'); if(!panel)return; const theme=panel.querySelector('[data-theme-choice]'),accent=panel.querySelector('[data-accent-choice]'),background=panel.querySelector('[data-background-choice]'); const store={get(k,d){try{return localStorage.getItem(k)||d}catch{return d}},set(k,v){try{localStorage.setItem(k,v)}catch{}}};  const statusTones=new Map([['Новая','blue'],['Расчёт','violet'],['Документы','gold'],['Андеррайтинг','violet'],['Оформление','gold'],['Полис оформлен','mint'],['Отказ','burgundy'],['Отмена','burgundy'],['Предложение','mint'],['Выбрано','mint'],['Отменено','burgundy'],['Истекло','gold'],['Отклонено','burgundy'],['Завершён','mint'],['Ошибка','burgundy'],['Ожидает выполнения','blue']]); function decorateStatuses(scope=document){scope.querySelectorAll('.request-status').forEach(el=>{const label=el.textContent.trim();const tone=statusTones.get(label);if(tone)el.dataset.statusTone=tone;});} function apply(){root.dataset.theme=theme.value;root.dataset.accent=accent.value;root.dataset.background=background.value;root.dataset.motion='off';root.style.colorScheme=['gloss','obsidian','deep-emerald','carbon-blue'].includes(theme.value)?'dark':'light';store.set('auto-insurer-theme',theme.value);store.set('auto-insurer-accent',accent.value);store.set('auto-insurer-background',background.value);store.set('auto-insurer-motion','off')} theme.value=store.get('auto-insurer-theme','standard');accent.value=store.get('auto-insurer-accent','blue');background.value=store.get('auto-insurer-background','midnight');apply();document.querySelectorAll('[data-theme-open]').forEach(b=>b.addEventListener('click',()=>{panel.hidden=false;theme.focus()}));panel.querySelectorAll('[data-theme-close]').forEach(b=>b.addEventListener('click',()=>panel.hidden=true));panel.addEventListener('click',e=>{if(e.target===panel)panel.hidden=true});document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!panel.hidden)panel.hidden=true});[theme,accent,background].forEach(c=>c.addEventListener('change',apply)); decorateStatuses();
  const clientViewButtons = [...document.querySelectorAll('[data-client-view]')];
  if (clientViewButtons.length) {
    const viewKey = 'auto-insurer-client-view';
    // On a phone the table needs sideways scrolling, so cards are the sane default there.
    const narrowScreen = typeof window !== 'undefined'
      && typeof window.matchMedia === 'function'
      && window.matchMedia('(max-width: 700px)').matches;
    const savedView = store.get(viewKey, narrowScreen ? 'cards' : 'table');
    function applyClientView(view) {
      root.dataset.clientView = view === 'cards' ? 'cards' : 'table';
      clientViewButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.clientView === root.dataset.clientView)));
      store.set(viewKey, root.dataset.clientView);
    }
    applyClientView(savedView);
    clientViewButtons.forEach(button => button.addEventListener('click', () => applyClientView(button.dataset.clientView)));
  }
  const statusObserver=new MutationObserver(records=>records.forEach(record=>{record.addedNodes.forEach(node=>{if(node.nodeType===1){if(node.matches?.('.request-status')){const tone=statusTones.get(node.textContent.trim());if(tone)node.dataset.statusTone=tone;}decorateStatuses(node);}})})); statusObserver.observe(document.body,{childList:true,subtree:true});
  // The browser may restore a page from the back/forward cache: a list of requests, tasks or the
  // archive must show what was saved on the previous page, not the old snapshot.
  if (window.addEventListener) window.addEventListener('pageshow', event => { if (event.persisted) window.location.reload(); });
})();
