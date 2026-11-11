const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');
const a = src.indexOf('const renderQuote = quote =>');
const b = src.indexOf("return '<div class=\"section-title\"", a);
const snippet = src.slice(a, b);
const escapeHtml = s => String(s);
const quoteStatusLabels = {offered:'offered', selected:'selected'};
const fn = new Function('escapeHtml', 'quoteStatusLabels', snippet + '; return renderQuote;')(escapeHtml, quoteStatusLabels);
const base = {id:'q1', insurer_name:'Acme', product_name:'OSAGO', premium_amount:'1000', refusal_reason:null, valid_until:null};
const out = {};
for (const [name, q] of Object.entries({
  offeredNotSent: {...base, status:'offered', sent_to_client_at:null},
  offeredSent: {...base, status:'offered', sent_to_client_at:'2026-11-11T10:00:00Z'},
  selectedNotSent: {...base, status:'selected', sent_to_client_at:null},
  rejected: {...base, status:'rejected', sent_to_client_at:null},
})) {
  const html = fn(q);
  const m = html.match(/data-quote-sent="(true|false)"/);
  out[name] = {sentButton: m ? m[1] : null, hasSentText: html.includes('Передано клиенту:'), label: (html.match(/data-quote-sent="[a-z]+" data-quote-id="q1">([^<]*)</)||[])[1] || null};
}
console.log(JSON.stringify(out, null, 1));
