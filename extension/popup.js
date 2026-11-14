const $ = id => document.getElementById(id);

function say(text, isError) {
  const node = $('status');
  node.textContent = text || '';
  node.className = isError ? 'error' : '';
}

function send(message) {
  return chrome.runtime.sendMessage(message).then(answer => {
    if (!answer || !answer.ok) throw new Error((answer && answer.error) || 'Нет ответа расширения.');
    return answer;
  });
}

async function loadRequests() {
  const select = $('request');
  select.replaceChildren();
  const { requests } = await send({ type: 'listRequests' });
  if (!requests.length) {
    select.append(new Option('Нет открытых заявок', ''));
    return;
  }
  requests.forEach(item => select.append(new Option(item.client_name + ' · ' + item.title, item.id)));
}

async function loadAdapters() {
  const box = $('adapters');
  box.replaceChildren();
  const { adapters } = await send({ type: 'listAdapters' });
  adapters.forEach(adapter => {
    const label = document.createElement('label');
    label.className = 'adapter';
    const check = document.createElement('input');
    check.type = 'checkbox'; check.value = adapter.code; check.checked = adapter.defaultSelected !== false;
    label.append(check, document.createTextNode(adapter.title));
    box.append(label);
  });
}

async function connect() {
  say('Проверяю связь…');
  await send({ type: 'ping' });
  await loadRequests();
  say('Связь с CRM есть.');
}

$('save').addEventListener('click', async () => {
  try {
    await chrome.storage.local.set({ crmUrl: $('crm-url').value.trim(), token: $('token').value.trim() });
    $('token').value = '';
    await connect();
  } catch (error) { say(error.message, true); }
});

$('run').addEventListener('click', async () => {
  const requestId = $('request').value;
  const codes = Array.from(document.querySelectorAll('#adapters input:checked')).map(item => item.value);
  if (!requestId) return say('Выберите заявку.', true);
  if (!codes.length) return say('Отметьте, где считать.', true);
  try {
    const { opened } = await send({ type: 'startCalculation', requestId, adapterCodes: codes });
    say('Открыто вкладок: ' + opened + '. Предложения появятся в заявке в CRM.');
  } catch (error) { say(error.message, true); }
});

$('recon').addEventListener('click', async () => {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !/^https?:/.test(tab.url || '')) throw new Error('Откройте страницу сайта в активной вкладке.');
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ['recon.js'] });
    const [{ result }] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => describePage(document) });
    $('recon-out').value = JSON.stringify(result, null, 1);
    $('recon-out').select();
    say('Описание готово — скопируйте его (Ctrl+C) и пришлите разработчику.');
  } catch (error) { say(error.message, true); }
});

(async function init() {
  const stored = await chrome.storage.local.get(['crmUrl', 'token']);
  if (stored.crmUrl) $('crm-url').value = stored.crmUrl;
  try {
    await loadAdapters();
    if (stored.token) await connect();
    else say('Укажите код сопряжения из CRM.');
  } catch (error) { say(error.message, true); }
})();
