// Aba WhatsApp: números de hoje, envio rápido com confirmação e os contatos da Kira (adicionar e remover). Conta, QR,
// serviço e modo continuam com as funções da página (waUpdateLoginArea, waSetMode). Tudo por textContent: nomes vêm
// do WhatsApp e da agenda da Kira.

export const QUICK_REPLIES = Object.freeze(['Tô chegando', 'Já te ligo', 'Em reunião, falo depois', 'Ok! 👍', 'Bom dia!']);
const REFRESH_MS = 15000;
const CONFIRM_REMOVE_MS = 3000;
const SEARCH_REFRESH_MS = 500;

function el(doc, tag, className = '', text = '') {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

/** "Mãe" -> "M"; "+55 85 9…" -> "#". */
export function initial(name) {
  const letter = String(name || '').trim().match(/\p{L}/u);
  return letter ? letter[0].toUpperCase() : '#';
}

/** Só os dígitos; DDD + número (10 ou 11 dígitos, sem "+") ganha o 55 do Brasil. Com "+" é internacional como veio. */
export function contactDigits(value) {
  const raw = String(value || '').trim();
  const digits = raw.replace(/\D/g, '');
  return !raw.startsWith('+') && (digits.length === 10 || digits.length === 11) ? `55${digits}` : digits;
}

const plural = (count, one, many) => `${count} ${count === 1 ? one : many}`;
const searchKey = (value) => String(value || '').toLocaleLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

/** Mantém o trecho como texto e marca a ocorrência sem interpretar HTML vindo da mensagem. */
function appendHighlighted(doc, node, value, query) {
  const text = String(value || '');
  const q = searchKey(query);
  if (!q) { node.textContent = text; return; }
  let index = -1;
  let end = -1;
  for (let start = 0; start < text.length; start += 1) {
    let folded = '';
    for (let stop = start; stop < text.length && folded.length < q.length; stop += 1) {
      folded += searchKey(text[stop]);
      if (folded === q) { index = start; end = stop + 1; break; }
      if (!q.startsWith(folded)) break;
    }
    if (index >= 0) break;
  }
  if (index < 0) { node.textContent = text; return; }
  if (typeof doc.createTextNode !== 'function') { node.textContent = text; return; }
  node.append(doc.createTextNode(text.slice(0, index)));
  const mark = el(doc, 'mark', '', text.slice(index, end));
  node.append(mark, doc.createTextNode(text.slice(end)));
}

/** Linha da secretária (só com o modo ligado): com quem está falando e quantas respondeu hoje. null fora do modo. */
export function secretaryLine(data = {}) {
  if (!data.enabled || data.mode !== 'secretary') return null;
  const people = Number(data.contacts?.count) || (Array.isArray(data.contacts?.items) ? data.contacts.items.length : 0);
  if (!people) return { text: 'Ninguém em Contatos da Kira: ela não vai responder ninguém.', idle: true };
  const info = data.secretary || {};
  const replies = Number(info.replies_today) || 0;
  if (info.talking_to) return { text: `Conversando com ${info.talking_to} · ${plural(replies, 'resposta', 'respostas')} hoje`, idle: false };
  if (replies && info.last_contact) {
    const at = new Date(String(info.last_at || ''));
    const hour = Number.isNaN(at.getTime()) ? '' : ` às ${String(at.getHours()).padStart(2, '0')}:${String(at.getMinutes()).padStart(2, '0')}`;
    return { text: `${plural(replies, 'resposta', 'respostas')} hoje · a última para ${info.last_contact}${hour}`, idle: false };
  }
  return { text: 'Ligada: esperando alguém da lista escrever.', idle: true };
}

export function createWhatsappTab({ documentRef = globalThis.document, windowRef = globalThis.window } = {}) {
  const doc = documentRef;
  const $ = (id) => doc.getElementById(id);
  let token = '';
  let timer = 0;
  let overview = {};
  let conversationSearchTimer = 0;
  let searchRequest = 0;

  const post = async (path, body = null) => {
    const response = await windowRef.fetch(path, body
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), cache: 'no-store' }
      : { cache: 'no-store' });
    return response.json();
  };
  const call = async (path, body = null) => {
    const payload = await post(path, body);
    return payload?.data ?? payload;
  };
  const say = (id, text) => { const node = $(id); if (node) node.textContent = text; };
  const status = (text) => say('wa-quick-status', text);
  const contactStatus = (text) => say('wa-contact-status', text);
  const pickContact = (name) => {
    const select = $('wa-quick-to');
    if (select) select.value = name;
    $('wa-quick-text')?.focus?.();
  };

  function fillPeople(names) {
    const select = $('wa-quick-to');
    if (!select) return;
    const current = select.value;
    const options = [el(doc, 'option', '', 'Para quem?')];
    options[0].value = '';
    for (const name of names) {
      const option = el(doc, 'option', '', name);
      option.value = name;
      options.push(option);
    }
    select.replaceChildren(...options);
    if (names.includes(current)) select.value = current;
  }

  async function removeContact(person) {
    contactStatus('Removendo…');
    try {
      const result = await post('/api/whatsapp/contacts/delete', { id: person.id });
      contactStatus(result?.success ? `${person.name} saiu da lista.` : (result?.error || 'Não consegui remover agora.'));
    } catch (_) {
      contactStatus('Não consegui remover agora.');
    }
    await refresh();
  }

  // Remover pede um segundo clique ("Remover?") para não tirar alguém sem querer.
  function askRemove(button, person) {
    if (!button.classList.contains('is-confirming')) {
      button.classList.add('is-confirming');
      button.textContent = 'Remover?';
      windowRef.setTimeout(() => {
        button.classList.remove('is-confirming');
        button.textContent = '✕';
      }, CONFIRM_REMOVE_MS);
      return;
    }
    removeContact(person);
  }

  function renderContacts(items) {
    const list = $('wa-contact-list');
    if (!list) return;
    const rows = items.map((person) => {
      const row = el(doc, 'div', 'wa-contact-row');
      row.setAttribute('role', 'button');
      row.tabIndex = 0;
      row.title = `Escrever para ${person.name}`;
      const text = el(doc, 'span', 'wa-contact-text');
      text.append(el(doc, 'b', '', person.name), el(doc, 'span', '', [person.saved && person.saved !== person.name ? `salvo como ${person.saved}` : '', person.number].filter(Boolean).join(' · ') || 'sem número'));
      const remove = el(doc, 'button', 'wa-contact-remove', '✕');
      remove.type = 'button';
      remove.title = `Remover ${person.name}`;
      remove.setAttribute('aria-label', `Remover ${person.name}`);
      remove.addEventListener('click', (event) => {
        event?.stopPropagation?.();
        askRemove(remove, person);
      });
      const mood = el(doc, 'select', 'wa-contact-mood');
      mood.title = `Como a Kira trata ${person.name}`;
      mood.dataset.number = person.number || '';
      mood.addEventListener('click', (event) => event?.stopPropagation?.());
      mood.addEventListener('keydown', (event) => event?.stopPropagation?.());
      mood.addEventListener('change', () => {
        windowRef.fetch('/api/whatsapp/mood', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ number: person.number || '', preset: mood.value }) })
          .then(() => loadMoods()).catch(() => {});
      });
      if (!person.number) mood.disabled = true;
      row.append(el(doc, 'span', 'wa-contact-avatar', initial(person.name)), text, mood, remove);
      row.addEventListener('click', () => pickContact(person.name));
      row.addEventListener('keydown', (event) => { if (event?.key === 'Enter') pickContact(person.name); });
      return row;
    });
    if (!rows.length) rows.push(el(doc, 'div', 'kira-settings-help', 'Nenhum contato ainda: adicione abaixo.'));
    list.replaceChildren(...rows);
    loadMoods();
  }

  // Personalidade por contato: "Automático" segue como o contato trata a Kira (sem nota = a mesma das Configurações).
  function loadMoods() {
    windowRef.fetch('/api/whatsapp/moods', { cache: 'no-store' }).then((r) => r.json()).then((data) => {
      const presets = data?.presets || {};
      const moods = data?.moods || {};
      const keyOf = (n) => { const d = String(n || '').replace(/\D/g, ''); return d.length >= 8 ? d.slice(-8) : ''; };
      for (const select of $('wa-contact-list')?.querySelectorAll?.('select.wa-contact-mood') || []) {
        const m = moods[keyOf(select.dataset.number)] || {};
        const autoLabel = m.auto ? presets[m.auto] : 'igual à sua';
        const opts = [['auto', `Automático (${autoLabel})`], ...Object.entries(presets)];
        select.replaceChildren(...opts.map(([v, label]) => { const o = el(doc, 'option', '', label); o.value = v; return o; }));
        select.value = m.manual || 'auto';
      }
    }).catch(() => {});
  }

  function render(data = {}) {
    overview = data;
    const off = !data.enabled;
    for (const [id, value] of [['wa-today-received', data.today?.received], ['wa-today-sent', data.today?.sent], ['wa-today-chats', data.today?.chats]]) {
      say(id, off ? '–' : String(Number(value) || 0));
    }
    const people = (Array.isArray(data.contacts?.items) ? data.contacts.items : [])
      .filter((person) => person && person.name)
      .map((person) => ({ id: String(person.id || ''), name: String(person.name), number: String(person.number || ''), saved: String(person.whatsapp_name || '') }));
    known = new Set(people.map((person) => contactDigits(person.number).slice(-8)).filter(Boolean));
    renderContacts(people);
    say('wa-contact-count', String(Number(data.contacts?.count) || people.length));
    const line = secretaryLine(data);
    const secretary = $('wa-secretary-status');
    if (secretary) {
      secretary.hidden = !line;
      secretary.textContent = line?.text || '';
      secretary.classList.toggle('is-idle', Boolean(line?.idle));
    }
    // "Para quem?": contatos da Kira e quem falou com você hoje
    const recent = Array.isArray(data.recent) ? data.recent.map((item) => String(item?.contact || '')) : [];
    fillPeople([...new Set([...people.map((person) => person.name), ...recent].filter(Boolean))]);
    renderConversationSearch();
  }

  function renderConversationSearch() {
    const input = $('wa-conversation-search');
    const results = $('wa-conversation-search-results');
    if (!input || !results) return;
    const query = String(input.value || '').trim();
    const key = searchKey(query);
    const matches = Array.isArray(overview.search_results) ? overview.search_results : [];
    const recentChats = Array.isArray(overview.recent) ? overview.recent : [];
    const shown = (key ? matches : recentChats).slice(0, 100);
    results.replaceChildren(...shown.map((match) => {
      const row = el(doc, 'button', 'wa-search-result');
      row.type = 'button';
      if (key) {
        row.append(el(doc, 'b', '', match.contact));
        const snippet = el(doc, 'span');
        appendHighlighted(doc, snippet, `${match.mine ? 'Você: ' : ''}${match.text || 'Mídia'}`, query);
        row.append(snippet, el(doc, 'small', '', [match.date, match.time].filter(Boolean).join(' · ')));
        row.title = `${match.contact} · ${match.date} ${match.time}`;
      } else {
        const last = (match.mensagens || []).at(-1) || {};
        row.append(el(doc, 'b', '', match.contact));
        row.append(el(doc, 'span', '', `${last.eu ? 'Você: ' : ''}${last.texto || (last.midia ? '[mídia]' : 'Sem texto')}`));
        row.append(el(doc, 'small', '', [match.last, `${(match.mensagens || []).length} mensagens`].filter(Boolean).join(' · ')));
        row.title = `Abrir conversa com ${match.contact}`;
      }
      row.addEventListener('click', () => openConversation(match.contact));
      return row;
    }));
    const statusNode = $('wa-conversation-search-status');
    if (statusNode) {
      const available = overview.search_available !== false && overview.search_available !== undefined;
      statusNode.textContent = !available ? 'O histórico não está disponível agora.'
        : key ? `${Number(overview.search_total ?? matches.length)} resultado${Number(overview.search_total ?? matches.length) === 1 ? '' : 's'} nas conversas recentes${Number(overview.search_total ?? matches.length) > shown.length ? ' · mostrando os 100 mais novos' : ''}.`
          : `${recentChats.length} conversa${recentChats.length === 1 ? '' : 's'} recentes · selecione para ver mensagens enviadas e recebidas.`;
    }
  }

  async function openConversation(contact) {
    const results = $('wa-conversation-search-results');
    const statusNode = $('wa-conversation-search-status');
    if (statusNode) statusNode.textContent = `Abrindo ${contact}…`;
    try {
      const payload = await windowRef.fetch(`/api/whatsapp/overview?contact=${encodeURIComponent(contact)}`, { cache: 'no-store' }).then((r) => r.json());
      const data = payload?.data ?? payload;
      const chat = (Array.isArray(data?.recent) ? data.recent : []).find((entry) => entry.contact === contact) || data?.recent?.[0];
      if (!chat) { if (statusNode) statusNode.textContent = `Não achei mensagens recentes para ${contact}.`; return; }
      const rows = (chat.mensagens || []).map((message) => {
        const row = el(doc, 'div', 'wa-search-result wa-conversation-message');
        row.append(el(doc, 'b', '', `${message.eu ? 'Você' : contact} · ${message.dia || ''} ${message.hora || ''}`));
        const text = el(doc, 'span');
        text.textContent = String(message.texto || (message.midia ? '[mídia]' : ''));
        row.append(text);
        return row;
      });
      results.replaceChildren(...rows);
      if (statusNode) statusNode.textContent = `${contact} · ${rows.length} mensagens recentes (até 7 dias). Digite outra palavra para voltar à busca.`;
    } catch (_) {
      if (statusNode) statusNode.textContent = 'Não consegui abrir a conversa agora.';
    }
  }

  function searchConversationsSoon() {
    if (conversationSearchTimer) windowRef.clearTimeout(conversationSearchTimer);
    conversationSearchTimer = windowRef.setTimeout(() => {
      conversationSearchTimer = 0;
      const query = String($('wa-conversation-search')?.value || '').trim();
      const requestId = ++searchRequest;
      if (!query) { overview.search_results = []; overview.search_total = 0; renderConversationSearch(); return; }
      const statusNode = $('wa-conversation-search-status');
      if (statusNode) statusNode.textContent = 'Buscando…';
      windowRef.fetch(`/api/whatsapp/search?q=${encodeURIComponent(query)}`, { cache: 'no-store' })
        .then((r) => r.json()).then((payload) => {
          if (requestId !== searchRequest) return;
          const data = payload?.data ?? payload;
          overview.search_results = Array.isArray(data?.results) ? data.results : [];
          overview.search_total = Number(data?.total) || overview.search_results.length;
          overview.search_available = data?.available !== false;
          renderConversationSearch();
        }).catch(() => {
          if (requestId !== searchRequest) return;
          overview.search_results = [];
          overview.search_available = false;
          renderConversationSearch();
        });
    }, SEARCH_REFRESH_MS);
  }

  async function refresh() {
    try {
      render(await call('/api/whatsapp/overview'));
    } catch (_) {
      /* aba continua com o último resumo */
    }
  }

  async function addContact(event) {
    event?.preventDefault?.();
    const name = String($('wa-contact-name')?.value || '').trim();
    const saved = String($('wa-contact-saved')?.value || '').trim(); // nome na agenda do celular: é o que a Kira pesquisa
    const number = contactDigits($('wa-contact-number')?.value);
    if (!name || (!saved && number.length < 11) || number.length > 15 || (number && number.length < 11)) {
      contactStatus('Escreva o nome e o nome salvo no celular ou o número com DDD.');
      return;
    }
    contactStatus('Salvando…');
    try {
      const result = await post('/api/whatsapp/contacts', { name, number, whatsapp_name: saved || name });
      if (!result?.success) {
        contactStatus(result?.error || 'Não consegui salvar agora.');
        return;
      }
      for (const id of ['wa-contact-name', 'wa-contact-saved', 'wa-contact-number']) { const input = $(id); if (input) input.value = ''; }
      contactStatus(`${name} entrou na lista.`);
      const form = $('wa-contact-add'); if (form) form.hidden = true; // fecha a telinha do ⋮
      await refresh();
    } catch (_) {
      contactStatus('Não consegui salvar agora.');
    }
  }

  function showConfirm(show, text = '') {
    const box = $('wa-quick-confirm');
    if (box) box.hidden = !show;
    say('wa-quick-preview', text);
  }

  async function prepare() {
    const contact = String($('wa-quick-to')?.value || '').trim();
    const message = String($('wa-quick-text')?.value || '').trim();
    if (!contact || !message) {
      status(!contact ? 'Escolha para quem.' : 'Escreva a mensagem.');
      return;
    }
    status('Preparando…');
    try {
      // verbatim: sai do jeito que foi digitado, no nome do usuário (sem a pergunta de estilo dos pedidos por voz)
      const result = await call('/api/whatsapp/prepare-message', { contact, message, raw_text: message, verbatim: true });
      if (result?.confirm_token) {
        token = result.confirm_token;
        status('');
        showConfirm(true, `Enviar para ${result.contact || contact}: “${result.message || message}”?`);
        return;
      }
      status(result?.clarification_question || (result?.error === 'contact_not_found' ? 'Não achei esse contato.' : 'Não consegui preparar agora.'));
    } catch (_) {
      status('Não consegui preparar agora.');
    }
  }

  async function confirm() {
    if (!token) return;
    const sending = token;
    token = '';
    showConfirm(false);
    status('Enviando…');
    try {
      const result = await call('/api/whatsapp/confirm-send', { confirm_token: sending });
      status(result?.ok ? 'Enviado.' : 'Não foi enviado.');
      if (result?.ok) {
        const text = $('wa-quick-text');
        if (text) text.value = '';
        refresh();
      }
    } catch (_) {
      status('Não foi enviado.');
    }
  }

  async function cancel() {
    const canceled = token;
    token = '';
    showConfirm(false);
    status('Cancelado.');
    if (canceled) await call('/api/whatsapp/cancel-send', { confirm_token: canceled }).catch(() => null);
  }

  const replies = $('wa-quick-replies');
  if (replies) {
    replies.replaceChildren(...QUICK_REPLIES.map((reply) => {
      const chip = el(doc, 'button', 'kira-settings-chip', reply);
      chip.type = 'button';
      chip.addEventListener('click', () => { const text = $('wa-quick-text'); if (text) text.value = reply; });
      return chip;
    }));
  }
  $('wa-quick-prepare')?.addEventListener('click', prepare);
  $('wa-quick-confirm-btn')?.addEventListener('click', confirm);
  $('wa-quick-cancel-btn')?.addEventListener('click', cancel);
  $('wa-contact-add')?.addEventListener('submit', addContact);
  $('wa-conversation-search')?.addEventListener('input', searchConversationsSoon);

  // ⋮ = agenda do celular (2026-11-10, modelo A: lista com busca e + verde). No app lê direto do Android; no PC pede
  // ao app aberto no celular. Sem app: cai no formulário de antes ("Adicionar à mão").
  let known = new Set();
  let phoneBook = [];
  function closePicker() { $('wa-picker')?.remove(); }
  function manualForm() {
    closePicker();
    const form = $('wa-contact-add');
    if (form) { form.hidden = false; $('wa-contact-name')?.focus?.(); }
  }
  async function loadPhoneBook() {
    if (windowRef.KiraNative?.contacts) return windowRef.KiraNative.contacts();
    const r = await call('/api/phone/native', { metodo: 'contacts', timeout: 20 });
    return r?.ok ? r.result : { ok: false, error: r?.error || 'sem_app' };
  }
  function pickRow(person) {
    const digits = contactDigits(person.numero);
    const added = known.has(digits.slice(-8));
    const row = el(doc, 'div', 'wa-pick');
    const text = el(doc, 'span', '');
    text.style.minWidth = '0';
    const small = el(doc, 'small', '', person.numero);
    small.append(el(doc, 'span', 'wa-origin', person.origem || 'celular'));
    text.append(el(doc, 'b', '', person.nome), small);
    const add = el(doc, 'button', `wa-pick-add${added ? ' is-added' : ''}`, added ? '✓' : '+');
    add.type = 'button';
    add.setAttribute('aria-label', added ? `${person.nome} já é contato da Kira` : `Adicionar ${person.nome}`);
    add.disabled = added;
    add.addEventListener('click', async () => {
      add.disabled = true;
      add.textContent = '…';
      try {
        const result = await post('/api/whatsapp/contacts', { name: person.nome, number: digits, whatsapp_name: person.nome });
        if (!result?.success) throw new Error(result?.error || 'falhou');
        known.add(digits.slice(-8));
        add.textContent = '✓';
        add.classList.add('is-added');
        contactStatus(`${person.nome} entrou na lista.`);
        refresh();
      } catch (error) {
        add.disabled = false;
        add.textContent = '+';
        contactStatus(error?.message || 'Não consegui salvar agora.');
      }
    });
    row.append(el(doc, 'span', 'wa-contact-avatar', initial(person.nome)), text, add);
    return row;
  }
  function fillPicker(filter = '') {
    const list = $('wa-picker-list');
    if (!list) return;
    const q = String(filter).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    const qd = q.replace(/\D/g, '');
    const items = phoneBook.filter((p) => !q || String(p.nome).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').includes(q)
      || (qd && String(p.numero).replace(/\D/g, '').includes(qd)));
    list.replaceChildren(...(items.length ? items.slice(0, 400).map(pickRow) : [el(doc, 'div', 'kira-settings-help', q ? 'Ninguém com esse nome.' : 'Nenhum contato.')]));
  }
  async function openPicker() {
    closePicker();
    const card = doc.querySelector('#whatsapp-drawer .wa-contacts-card');
    if (!card) return manualForm();
    const box = el(doc, 'div', 'wa-picker');
    box.id = 'wa-picker';
    const top = el(doc, 'div', 'wa-picker-top');
    const close = el(doc, 'button', 'wa-picker-close', '×');
    close.type = 'button';
    close.setAttribute('aria-label', 'Fechar');
    close.addEventListener('click', closePicker);
    top.append(el(doc, 'b', '', 'CONTATOS DO CELULAR'), close);
    const search = el(doc, 'input', 'wa-picker-search');
    search.placeholder = 'Buscar nome ou número';
    search.setAttribute('aria-label', 'Buscar contato');
    search.addEventListener('input', () => fillPicker(search.value));
    const list = el(doc, 'div', 'wa-picker-list', 'Lendo a agenda do celular…');
    list.id = 'wa-picker-list';
    const manual = el(doc, 'button', 'wa-picker-manual', 'Adicionar à mão');
    manual.type = 'button';
    manual.addEventListener('click', manualForm);
    box.append(top, search, list, manual);
    card.append(box);
    const r = await loadPhoneBook().catch(() => ({ ok: false }));
    if (!$('wa-picker')) return;
    if (!r?.ok) {
      const why = r?.error === 'sem_permissao' ? 'Libere o acesso aos contatos no aviso do celular e toque no ⋮ de novo.'
        : r?.error === 'app_antigo' ? 'Atualize o app da Kira para ler a agenda.'
          : 'Abra o app da Kira no celular para ler a agenda.';
      list.replaceChildren(el(doc, 'div', 'kira-settings-help', why));
      return;
    }
    phoneBook = Array.isArray(r.contatos) ? r.contatos : [];
    fillPicker(search.value);
  }
  windowRef.kiraWaPicker = openPicker;

  // Só consulta com a aba aberta (e a janela à mostra), a cada 15 s.
  const drawer = $('whatsapp-drawer');
  const sync = () => {
    const open = Boolean(drawer?.classList?.contains('open'));
    if (open && !timer) {
      refresh();
      timer = windowRef.setInterval(() => { if (!doc.hidden) refresh(); }, REFRESH_MS);
    } else if (!open && timer) {
      windowRef.clearInterval(timer);
      timer = 0;
    }
  };
  if (drawer && windowRef.MutationObserver) new windowRef.MutationObserver(sync).observe(drawer, { attributes: true, attributeFilter: ['class'] });
  sync();
  return { refresh, render, prepare, confirm, cancel, addContact, renderConversationSearch };
}

if (globalThis.document?.getElementById?.('whatsapp-drawer') && globalThis.window && !globalThis.window.KiraWhatsappTab) {
  globalThis.window.KiraWhatsappTab = createWhatsappTab();
}
