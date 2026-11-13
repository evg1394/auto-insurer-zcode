# Browser assistant (СекретарЪ-like) — design

Owner's goal: enter client data once in the CRM; a browser extension fills the forms in the agent's own,
already logged-in insurer / aggregator cabinets, collects the prices and returns them to the request.
This is the realistic path to real calculations without API contracts.

## Flow
1. CRM → Интеграции → «Браузерное расширение» → «Создать код сопряжения» (shown once, stored encrypted).
2. Extension popup: paste the code once. The popup lists open requests from the CRM.
3. Agent picks a request and the sites → «Рассчитать». The extension fetches the **latest saved snapshot**
   of the request (`GET /api/extension/requests/{id}/job`) and opens one tab per adapter.
4. The content script of each site (an *adapter*) fills the form from the snapshot and waits for the result;
   the offers are read from the page and sent to the CRM (`POST /api/extension/requests/{id}/results`),
   which stores them as a calculation attempt with offers — or as a failed attempt with a readable reason.
5. Offers appear in the request; all existing steps (select, hand to client, record policy) continue as usual.

## Safety rules
- Only the background worker talks to the CRM, with the pairing code in `X-Extension-Token`; every
  `/api/extension/*` route returns 401 without a valid code. A new code invalidates the old one.
- The extension talks only to localhost (CRM) and to the sites that have an adapter. Content scripts run only
  on adapter sites (never `<all_urls>`). No remote code, no `eval`, no `innerHTML`.
- The agent's site passwords never pass through the CRM or the extension: it uses the browser's own session.
- Adapters fill forms but never press «Купить/Оформить»; sending a calculation is the only automatic action
  and is adapter-specific. Failures are reported, never hidden; manual entry always remains possible.
- The extension is **not** published in a store: it is installed by the owner as an unpacked extension.

## Adapter contract
`extension/adapters/registry.js` documents it: `code`, `title`, `providerType`, `startUrl`, `matches(url)`,
`fill(data)`, `collect()`. An adapter file registers itself and its site is added to the manifest
(`content_scripts` matches + `host_permissions`).

## Honest limits
- Real adapters can only be written against the real pages of the owner's cabinets, which require the
  owner's login. The popup therefore has a «снять структуру страницы» tool: it copies the *field list
  without any values* so an adapter can be written without seeing personal data.
- Insurer sites change; adapters need maintenance. Terms of use of each site should be checked by the owner.
- The demo adapter works with a local practice page (`extension/dev/fake-insurer.html`) only.

## Verified
End-to-end test in real Chromium (`tests/e2e`, local only; skipped when Playwright is missing): the
extension loads, lists requests, opens the practice page, fills it, reads two prices and delivers them to
the CRM API. Not verified: any real insurer site, Chrome/Yandex/Edge stores, long idle service-worker restarts.
