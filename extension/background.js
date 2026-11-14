// Service worker: the only part that talks to the CRM. Keeps the pairing code in extension storage.
importScripts('adapters/registry.js', 'adapters/demo.js', 'adapters/pampadu.js', 'adapters/elpolis.js');

const DEFAULT_CRM_URL = 'http://127.0.0.1:8765';

async function settings() {
  const stored = await chrome.storage.local.get(['crmUrl', 'token']);
  return { crmUrl: (stored.crmUrl || DEFAULT_CRM_URL).replace(/\/+$/, ''), token: stored.token || '' };
}

async function crm(path, options) {
  const { crmUrl, token } = await settings();
  if (!token) throw new Error('Сначала укажите код сопряжения (кнопка «Сохранить»).');
  let response;
  try {
    response = await fetch(crmUrl + path, {
      ...options,
      headers: { 'Content-Type': 'application/json', 'X-Extension-Token': token },
    });
  } catch (error) {
    throw new Error('CRM не отвечает по адресу ' + crmUrl + '. Запущено ли приложение и совпадает ли адрес?');
  }
  if (response.status === 401) throw new Error('Код сопряжения не подошёл. Создайте новый в CRM («Интеграции»).');
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error((body && body.detail) || 'Ошибка CRM ' + response.status);
  return body;
}

async function jobs() {
  return (await chrome.storage.session.get('jobs')).jobs || {};
}

async function startCalculation(requestId, adapterCodes) {
  const job = await crm('/api/extension/requests/' + encodeURIComponent(requestId) + '/job');
  const all = await jobs();
  let opened = 0;
  for (const code of adapterCodes) {
    const adapter = self.ADAPTERS[code];
    if (!adapter) continue;
    const tab = await chrome.tabs.create({ url: adapter.startUrl, active: false });
    all[tab.id] = { requestId, providerCode: code, data: job.data };
    opened += 1;
  }
  await chrome.storage.session.set({ jobs: all });
  return { opened };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  (async () => {
    try {
      if (message.type === 'listAdapters') {
        sendResponse({ ok: true, adapters: Object.values(self.ADAPTERS).map(a => ({ code: a.code, title: a.title, defaultSelected: a.defaultSelected !== false })) });
      } else if (message.type === 'ping') {
        sendResponse({ ok: true, result: await crm('/api/extension/ping') });
      } else if (message.type === 'listRequests') {
        sendResponse({ ok: true, requests: await crm('/api/extension/requests') });
      } else if (message.type === 'startCalculation') {
        sendResponse({ ok: true, ...(await startCalculation(message.requestId, message.adapterCodes)) });
      } else if (message.type === 'getJob') {
        const all = await jobs();
        sendResponse((sender.tab && all[sender.tab.id]) || null);
      } else if (message.type === 'clearJob') {
        if (sender.tab) {
          const all = await jobs();
          delete all[sender.tab.id];
          await chrome.storage.session.set({ jobs: all });
        }
        sendResponse({ ok: true });
      } else if (message.type === 'submitResults') {
        const body = {
          provider_code: message.providerCode,
          provider_type: message.providerType,
          offers: message.report.offers || [],
          error: message.report.error || null,
        };
        const result = await crm('/api/extension/requests/' + encodeURIComponent(message.requestId) + '/results', {
          method: 'POST', body: JSON.stringify(body),
        });
        if (sender.tab) {
          const all = await jobs();
          delete all[sender.tab.id];
          await chrome.storage.session.set({ jobs: all });
        }
        sendResponse({ ok: true, result });
      }
    } catch (error) {
      sendResponse({ ok: false, error: String((error && error.message) || error) });
    }
  })();
  return true;
});
