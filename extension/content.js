// Runs on pages matched by an adapter. Asks the background worker whether this tab has a job,
// fills the form, collects the offers and reports back. Nothing is sent anywhere except to the CRM
// (through the background worker).
(async function () {
  const adapter = Object.values(self.ADAPTERS || {}).find(item => item.matches(location.href));
  if (!adapter) return;
  const job = await chrome.runtime.sendMessage({ type: 'getJob' });
  if (!job || job.providerCode !== adapter.code) return;
  let report;
  try {
    await adapter.fill(job.data);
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
