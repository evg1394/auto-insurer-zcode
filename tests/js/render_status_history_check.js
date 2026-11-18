const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const grab = (start, end) => src.slice(src.indexOf(start), src.indexOf(end, src.indexOf(start)));
const labels = grab('const statusLabels = {', '};') + '};';
const sources = grab('const statusSourceLabels = {', '};') + '};';
const render = grab('function renderStatusHistory(rows) {', '\n  async function loadRequestStatusHistory');
const escapeHtml = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const renderStatusHistory = new Function('escapeHtml', labels + sources + render + '; return renderStatusHistory;')(escapeHtml);
const rows = [
  {changed_at: '2026-11-11T10:05:00Z', from_status: 'calculating', to_status: 'awaiting_payment', source: 'quote_sent'},
  {changed_at: '2026-11-11T09:00:00Z', from_status: null, to_status: 'draft', source: 'something_new'},
];
const html = renderStatusHistory(rows);
console.log(JSON.stringify({
  empty: renderStatusHistory([]),
  itemCount: (html.match(/request-item/g) || []).length,
  transition: html.includes('На расчёте → <strong>Ожидает оплаты</strong>'),
  sourceLabel: html.includes('передано клиенту'),
  nullFromShown: html.includes('— → <strong>Черновик</strong>'),
  unknownSourceKept: html.includes('something_new'),
}));
