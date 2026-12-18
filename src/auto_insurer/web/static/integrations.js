(function () {
  'use strict';
  const list = document.getElementById('integrations-list');
  const message = document.getElementById('integrations-message');
  const tokenMeta = document.querySelector('meta[name="crm-shutdown-token"]');
  const crmToken = tokenMeta ? tokenMeta.content : '';

  function say(text, isError) {
    message.textContent = text;
    message.hidden = !text;
    message.classList.toggle('is-error', Boolean(isError));
  }

  async function api(method, url, body) {
    const response = await fetch(url, {
      method,
      headers: {
        ...(body ? { 'Content-Type': 'application/json' } : {}),
        'X-CRM-Token': crmToken,
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw new Error('Ошибка ' + response.status);
    return response.json();
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function statusText(item) {
    if (!item.enabled) return 'Выключено';
    if (!item.configured) return 'Включено, ключ не задан';
    return 'Готово к работе';
  }

  function checkText(item) {
    if (!item.last_check_at) return 'Проверка ещё не выполнялась.';
    const when = new Date(item.last_check_at).toLocaleString('ru-RU');
    return (item.last_check_ok ? '✓ ' : '✗ ') + item.last_check_message + ' (' + when + ')';
  }

  function render(items) {
    list.replaceChildren();
    items.forEach((item) => list.appendChild(card(item)));
  }

  function card(item) {
    const box = el('section', 'integration-card');
    box.dataset.provider = item.provider;
    box.appendChild(el('h2', '', item.title));
    box.appendChild(el('p', 'integration-status', statusText(item)));

    const toggleLabel = el('label', 'integration-toggle');
    const toggle = document.createElement('input');
    toggle.type = 'checkbox';
    toggle.checked = item.enabled;
    toggleLabel.append(toggle, document.createTextNode('Включена'));
    toggle.addEventListener('change', () => save(item.provider, { enabled: toggle.checked }, 'Настройка сохранена.'));
    box.appendChild(toggleLabel);

    if (item.needs_secret === false) {
      if (item.provider === 'auto_renewal_task') {
        const backfill = el('button', 'button button-secondary', 'Создать недостающие задачи на продление');
        backfill.type = 'button';
        backfill.addEventListener('click', async () => {
          try {
            const result = await api('POST', '/api/automation/renewal-backfill');
            say(result.created ? 'Создано задач: ' + result.created + '.' : 'Недостающих задач нет.');
          } catch (error) {
            say('Не удалось создать задачи. Включена ли настройка?', true);
          }
        });
        box.appendChild(backfill);
      }
      box.appendChild(el('p', 'integration-check', checkText(item)));
      return box;
    }
    if (item.generated_secret) {
      const isAutomation = item.provider === 'automation';
      box.appendChild(el('p', 'integration-hint', isAutomation
        ? (item.configured
          ? 'API-токен создан. Новый токен отключит старые сценарии, пока вы не обновите его в n8n.'
          : 'API-токен ещё не создан. Он нужен n8n и другим локальным сценариям.')
        : (item.configured
          ? 'Код сопряжения создан. Новый код отключит расширение, пока вы не введёте его там.'
          : 'Код сопряжения ещё не создан.')));
      if (isAutomation) {
        box.appendChild(el('p', 'integration-check',
          'Заголовок Authorization: Bearer <токен>. Чтение событий: GET /api/automation/events, проверка: GET /api/automation/ping.'));
      }
      const codeBox = el('div', 'integration-code');
      codeBox.hidden = true;
      const makeButton = el('button', 'button button-primary', isAutomation
        ? (item.configured ? 'Создать новый API-токен' : 'Создать API-токен')
        : (item.configured ? 'Создать новый код' : 'Создать код сопряжения'));
      makeButton.type = 'button';
      makeButton.addEventListener('click', async () => {
        try {
          const result = await api('POST', '/api/integrations/' + item.provider + '/token');
          codeBox.replaceChildren(el('p', 'integration-hint', isAutomation
            ? 'Скопируйте токен и вставьте его в n8n. Он показывается один раз:'
            : 'Скопируйте код и вставьте его в расширение. Он показывается один раз:'));
          const field = document.createElement('input');
          field.readOnly = true; field.value = result.token; field.size = 48;
          field.addEventListener('focus', () => field.select());
          codeBox.appendChild(field);
          codeBox.hidden = false;
        } catch (error) {
          say(isAutomation ? 'Не удалось создать токен.' : 'Не удалось создать код.', true);
        }
      });
      box.append(makeButton, codeBox);
      box.appendChild(el('p', 'integration-check', checkText(item)));
      return box;
    }
    const keyLabel = el('label', 'integration-key', 'Ключ (API-токен)');
    const key = document.createElement('input');
    key.type = 'password';
    key.autocomplete = 'off';
    key.placeholder = item.configured ? 'Ключ сохранён — введите новый, чтобы заменить' : 'Вставьте ключ';
    keyLabel.appendChild(key);
    box.appendChild(keyLabel);
    if (item.secret_source === 'env') {
      box.appendChild(el('p', 'integration-hint', 'Сейчас используется ключ из файла .env.'));
    }

    const actions = el('div', 'integration-actions');
    const saveButton = el('button', 'button button-primary', 'Сохранить ключ');
    saveButton.type = 'button';
    saveButton.addEventListener('click', () => {
      if (!key.value.trim()) return say('Введите ключ.', true);
      save(item.provider, { secret: key.value }, 'Ключ сохранён.');
    });
    const checkButton = el('button', 'button button-secondary', 'Проверить');
    checkButton.type = 'button';
    checkButton.addEventListener('click', async () => {
      checkButton.disabled = true;
      try {
        await api('POST', '/api/integrations/' + item.provider + '/check');
        await load();
        say('Проверка выполнена.');
      } catch (error) {
        say('Не удалось выполнить проверку.', true);
      } finally {
        checkButton.disabled = false;
      }
    });
    const clearButton = el('button', 'button button-secondary', 'Удалить сохранённый ключ');
    clearButton.type = 'button';
    clearButton.addEventListener('click', async () => {
      try {
        await api('DELETE', '/api/integrations/' + item.provider + '/secret');
        await load();
        say('Сохранённый ключ удалён.');
      } catch (error) {
        say('Не удалось удалить ключ.', true);
      }
    });
    actions.append(saveButton, checkButton, clearButton);
    box.appendChild(actions);
    box.appendChild(el('p', 'integration-check', checkText(item)));
    return box;
  }

  async function save(provider, body, okText) {
    try {
      await api('PUT', '/api/integrations/' + provider, body);
      await load();
      say(okText);
    } catch (error) {
      say('Не удалось сохранить. Повторите попытку.', true);
    }
  }

  async function load() {
    try {
      render(await api('GET', '/api/integrations'));
    } catch (error) {
      list.replaceChildren(el('p', 'integration-hint', 'Не удалось загрузить список интеграций.'));
    }
  }

  load();
})();
