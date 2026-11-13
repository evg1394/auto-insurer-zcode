// Runs on pages of sites that have an adapter. Asks the background worker whether this tab has a job,
// fills the form, collects the offers and reports back. Nothing is sent anywhere except to the CRM
// (through the background worker).
(async function () {
  const adapter = Object.values(self.ADAPTERS || {}).find(item => item.origin === location.origin);
  if (!adapter) return;
  const job = await chrome.runtime.sendMessage({ type: 'getJob' });
  if (!job || job.providerCode !== adapter.code) return;
  // Single-page sites change the address without reloading (e.g. after login): wait for the right page.
  for (let i = 0; i < 300 && !adapter.matches(location.href); i += 1) {
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  if (!adapter.matches(location.href)) return;
  let report;
  try {
    await adapter.fill(job.data);
    if (adapter.collectsResults === false) {
      await chrome.runtime.sendMessage({ type: 'clearJob' });
      return;
    }
    const collected = await adapter.collect();
    report = { offers: collected.offers };
  } catch (error) {
    report = { offers: [], error: String((error && error.message) || error).slice(0, 300) };
  }
  await chrome.runtime.sendMessage({
    type: 'submitResults',
    requestId: job.requestId,
    providerCode: adapter.code,
    providerType: adapter.providerType,
    report,
  });
})();
