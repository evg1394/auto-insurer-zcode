// "Reconnaissance": describes the form structure of the current page WITHOUT any values, so a developer
// can write an adapter for a site. Password fields, hidden fields and typed text are never included.
function describePage(doc) {
  const textOf = node => (node && node.textContent ? node.textContent.replace(/\s+/g, ' ').trim().slice(0, 80) : '');
  // Button/menu texts can contain the agent's own name, e-mail or id: never copy those.
  function safe(text) {
    return /@|\d{4,}/.test(text) || text.length > 60 ? '[скрыто]' : text;
  }
  function labelFor(field) {
    if (field.id) {
      const explicit = doc.querySelector('label[for="' + field.id.replace(/"/g, '') + '"]');
      if (explicit) return textOf(explicit);
    }
    const wrapping = field.closest('label');
    if (wrapping) return textOf(wrapping);
    return field.getAttribute('aria-label') || '';
  }
  const fields = [];
  doc.querySelectorAll('input, select, textarea, button').forEach(field => {
    const type = (field.getAttribute('type') || field.tagName).toLowerCase();
    if (type === 'password' || type === 'hidden') return;
    const entry = {
      tag: field.tagName.toLowerCase(),
      type,
      id: field.id || null,
      name: field.getAttribute('name') || null,
      label: safe(labelFor(field) || (field.tagName === 'BUTTON' ? textOf(field) : '')),
      placeholder: field.getAttribute('placeholder') || null,
      required: field.required === true,
    };
    if (field.tagName === 'SELECT') entry.options = Array.from(field.options).slice(0, 40).map(o => textOf(o));
    fields.push(entry);
  });
  return { page: doc.location.origin + doc.location.pathname, title: textOf(doc.querySelector('title')), fields };
}
