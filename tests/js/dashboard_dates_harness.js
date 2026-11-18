// Runs the real updateDashboard() from index.html with a fake DOM and a frozen "now".
// Task due dates are generated from the LOCAL calendar day, so the expected counts are the same
// in every time zone; the old UTC-based code gave different results outside UTC.
const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');
const start = html.indexOf('function isoLocal');
const iso = html.indexOf('function isoToday');
const begin = start >= 0 ? start : iso;
const fnStart = html.indexOf('function updateDashboard(){');
const fnEnd = html.indexOf('\nasync function completeTask');
const helpers = html.slice(begin, html.indexOf('\n', iso) + 1);
const updateSrc = html.slice(fnStart, fnEnd);

const FIXED = new Date('2026-11-11T22:30:00Z').getTime();
const RealDate = Date;
class FakeDate extends RealDate {
  constructor(...args) { if (args.length === 0) super(FIXED); else super(...args); }
  static now() { return FIXED; }
}
const local = new RealDate(FIXED);
const pad = n => String(n).padStart(2, '0');
const dayOffset = off => { const d = new RealDate(local.getFullYear(), local.getMonth(), local.getDate() + off);
  return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); };

const makeItem = (id, due, status = 'open') => ({
  dataset: {taskId: id, due, start: due, status}, hidden: false,
  cloneNode() { return {dataset: this.dataset, hidden: false}; },
});
const offsets = [-1, 0, 1, 2, 3, 4, 5, 6, 7, 8];
const items = offsets.map(off => makeItem('t' + off, dayOffset(off)));
items.push(makeItem('inwork-today', dayOffset(0), 'in_progress'));
items.push(makeItem('inwork-week', dayOffset(3), 'in_progress'));
const els = {};
const el = id => els[id] || (els[id] = {id, textContent: '', innerHTML: '', hidden: false, children: [], appendChild(c) { this.children.push(c); }});
const document = {
  querySelectorAll: sel => sel === '#task-list>.task-item[data-task-id]' ? items : [],
  getElementById: el,
};
const run = new Function('Date', 'document', 'bindDashboardTaskActions',
  helpers + updateSrc + '; updateDashboard();');
run(FakeDate, document, () => {});
const dueOf = list => (els[list] ? els[list].children.map(c => c.dataset.due) : []);
console.log(JSON.stringify({
  today: dayOffset(0),
  overdue: els['overdue-count'].textContent,
  todayCount: els['today-count'].textContent,
  weekCount: els['week-count'].textContent,
  todayList: dueOf('today-task-list'),
  nextList: dueOf('next-task-list'),
  attention: items.filter(i => !i.hidden).map(i => i.dataset.taskId),
  expectedNext: [1, 2, 3, 3, 4, 5, 6, 7].map(dayOffset),
  expectedToday: [dayOffset(0), dayOffset(0)],
}));
