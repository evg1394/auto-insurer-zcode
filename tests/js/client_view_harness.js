// Behavioural harness for the clients page: runs the REAL theme.js and the REAL
// client-search handler from app.js against a tiny fake DOM and prints JSON.
// Used by tests/test_client_cards_view.py. No npm dependencies.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const STATIC = path.resolve(__dirname, "../../src/auto_insurer/web/static");

function makeElement(extra = {}) {
  const listeners = {};
  return Object.assign(
    {
      dataset: {},
      style: {},
      attributes: {},
      hidden: false,
      value: "",
      focus() {},
      setAttribute(name, value) {
        this.attributes[name] = String(value);
      },
      getAttribute(name) {
        return this.attributes[name] ?? null;
      },
      addEventListener(type, handler) {
        (listeners[type] = listeners[type] || []).push(handler);
      },
      dispatch(type, event = {}) {
        (listeners[type] || []).forEach((handler) => handler(event));
      },
      querySelector() {
        return makeElement();
      },
      querySelectorAll() {
        return [];
      },
    },
    extra,
  );
}

function runTheme(savedView, narrow = false) {
  const storageData = new Map();
  if (savedView) storageData.set("auto-insurer-client-view", savedView);
  const localStorage = {
    getItem: (key) => (storageData.has(key) ? storageData.get(key) : null),
    setItem: (key, value) => storageData.set(key, String(value)),
  };

  const root = makeElement();
  const panel = makeElement();
  const tableButton = makeElement({ dataset: { clientView: "table" } });
  const cardsButton = makeElement({ dataset: { clientView: "cards" } });
  let observers = 0;
  let observed = false;

  const document = {
    documentElement: root,
    body: makeElement(),
    querySelector: (selector) => (selector === "[data-theme-panel]" ? panel : null),
    querySelectorAll: (selector) =>
      selector === "[data-client-view]" ? [tableButton, cardsButton] : [],
    addEventListener() {},
  };
  class MutationObserver {
    constructor() {
      observers += 1;
    }
    observe() {
      observed = true;
    }
  }

  const source = fs.readFileSync(path.join(STATIC, "theme.js"), "utf8");
  let error = null;
  try {
    vm.runInNewContext(source, {
      document,
      localStorage,
      MutationObserver,
      window: {
        innerWidth: narrow ? 390 : 1280,
        matchMedia: (query) => ({ matches: narrow && query.includes("max-width") }),
      },
    });
  } catch (exc) {
    error = String(exc);
  }
  const snapshot = () => ({
    view: root.dataset.clientView || null,
    tablePressed: tableButton.getAttribute("aria-pressed"),
    cardsPressed: cardsButton.getAttribute("aria-pressed"),
    stored: storageData.get("auto-insurer-client-view") ?? null,
  });
  const initial = snapshot();
  cardsButton.dispatch("click");
  const afterCards = snapshot();
  tableButton.dispatch("click");
  const afterTable = snapshot();
  return { error, initial, afterCards, afterTable, observers, observed };
}

function runSearch() {
  const appSource = fs.readFileSync(path.join(STATIC, "app.js"), "utf8");
  const begin = appSource.indexOf("const search = document.getElementById('client-search')");
  if (begin < 0) return { error: "client-search handler not found in app.js" };
  const finish = appSource.indexOf("\npaginateClients();", begin);
  if (finish < 0) return { error: "paginateClients() not found in app.js" };
  const block = appSource.slice(begin, finish + "\npaginateClients();".length);

  const search = makeElement();
  const emptyMessage = makeElement({ hidden: true });
  const perPage = makeElement({ value: "50" });
  const pageInfo = makeElement();
  const prev = makeElement({ disabled: true });
  const next = makeElement({ disabled: true });
  const rows = [
    makeElement({ dataset: { search: "иванов пётр +79001112233" } }),
    makeElement({ dataset: { search: "петрова анна +79004445566" } }),
    makeElement({ dataset: { search: "сидоров олег" } }),
  ];
  const document = {
    getElementById: (id) =>
      ({
        "client-search": search,
        "client-search-empty": emptyMessage,
        "clients-per-page": perPage,
        "clients-page-info": pageInfo,
        "clients-prev": prev,
        "clients-next": next,
      })[id] ?? null,
    querySelectorAll: (selector) => (selector === ".client-row" ? rows : []),
  };
  let error = null;
  try {
    vm.runInNewContext(block, { document });
  } catch (exc) {
    error = String(exc);
  }
  const state = () => ({
    hidden: rows.map((row) => Boolean(row.hidden)),
    emptyHidden: Boolean(emptyMessage.hidden),
    pageInfo: pageInfo.textContent,
    prevDisabled: Boolean(prev.disabled),
    nextDisabled: Boolean(next.disabled),
  });
  const type = (text) => {
    search.value = text;
    search.dispatch("input");
    return state();
  };
  return {
    error,
    match: type("иванов"),
    phone: type("79004445566"),
    noMatch: type("qqqqzzz"),
    cleared: type(""),
  };
}

process.stdout.write(
  JSON.stringify({
    themeFresh: runTheme(null),
    themeSavedCards: runTheme("cards"),
    themeNarrow: runTheme(null, true),
    search: runSearch(),
  }),
);
