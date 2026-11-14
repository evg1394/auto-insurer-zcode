// Registry of site adapters. Every adapter file adds itself here.
// Adapter contract:
//   code          short id sent to the CRM as provider_code ([a-z0-9_.-])
//   title         name shown to the agent
//   providerType  'insurer' | 'aggregator'
//   origin        site origin (the content script waits here for matches(url) to become true)
//   defaultSelected  false = not ticked by default in the popup (parked adapters)
//   collectsResults  false = fill-only adapter (the agent presses «Рассчитать» themselves)
//   startUrl      page opened in a new tab
//   matches(url)  true when the page belongs to this adapter
//   fill(data)    async: fill the site form from the CRM snapshot `data`
//   collect()     async: wait for results; return { offers: [...] } or throw Error(readable text)
// An offer: { insurer_name, product_name?, premium_amount (number), valid_until?, external_quote_id? }
(function (root) {
  root.ADAPTERS = root.ADAPTERS || {};
  root.registerAdapter = function (adapter) {
    root.ADAPTERS[adapter.code] = adapter;
  };
})(typeof self !== 'undefined' ? self : globalThis);
