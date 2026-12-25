// Partes puras do bridge (sem rede): achar o contato, montar o JID e o texto de uma mensagem recebida.

export function fold(value) {
  return String(value ?? '').normalize('NFKD').replace(/[̀-ͯ]/g, '').trim().toLowerCase();
}

/** "(85) 99999-1234" -> "5585999991234". Número brasileiro sem DDI ganha 55; null se não parece telefone. */
export function normalizePhone(value) {
  const digits = String(value ?? '').replace(/\D/g, '');
  if (digits.length < 8) return null;
  if (digits.length === 10 || digits.length === 11) return `55${digits}`;
  return digits;
}

/** Número da própria conta a partir do id do Baileys ("5585912345678:12@s.whatsapp.net"). */
export function phoneFromJid(jid) {
  return normalizePhone(String(jid ?? '').split(':')[0].split('@')[0]);
}

export const phoneJid = (digits) => `${digits}@s.whatsapp.net`;

/** Baileys can expose Unix seconds as a number or protobuf Long. Missing timestamps must not turn history into "now". */
export function epochSeconds(value, fallback = null) {
  let raw = value;
  if (value && typeof value === 'object') {
    try { raw = typeof value.toNumber === 'function' ? value.toNumber() : value.low; }
    catch { raw = null; }
  }
  const seconds = Number(raw);
  return Number.isFinite(seconds) && seconds > 0 ? seconds : fallback;
}

/** contextInfo da resposta + a mensagem citada (dentro de temporária/visualização). */
export function quotedParts(message) {
  const body = message?.ephemeralMessage?.message || message;
  const context = body?.extendedTextMessage?.contextInfo || body?.imageMessage?.contextInfo
    || body?.videoMessage?.contextInfo || body?.audioMessage?.contextInfo || body?.stickerMessage?.contextInfo || {};
  const quoted = context.quotedMessage?.ephemeralMessage?.message || context.quotedMessage || {};
  return { context, quoted };
}

/** Extract quoted content through Baileys' ephemeral wrapper without losing the reply metadata. */
export function quotedMessageInfo(message) {
  const { context, quoted } = quotedParts(message);
  return {
    id: String(context.stanzaId || ''),
    kind: quoted.audioMessage ? 'audio' : quoted.videoMessage ? 'video' : quoted.imageMessage ? 'image' : quoted.stickerMessage ? 'sticker' : '',
  };
}

/** Chat do usuário com o próprio número? No Baileys 7 ele pode vir como 'numero@s.whatsapp.net' ou '...@lid'. */
export function isOwnChat(key, user) {
  if (!key || !user?.id) return false;
  const phone = phoneFromJid(user.id);
  const lid = user.lid ? phoneFromJid(user.lid) : '';
  return [key.remoteJid, key.remoteJidAlt].some((jid) => {
    const value = String(jid || '');
    if (value.endsWith('@s.whatsapp.net')) return Boolean(phone) && phoneFromJid(value) === phone;
    if (value.endsWith('@lid')) return Boolean(lid) && phoneFromJid(value) === lid;
    return false;
  });
}

/** Mesmo celular? Compara os dígitos e aceita o 9 a mais ou a menos dos celulares brasileiros (contas antigas). */
export function samePhone(a, b) {
  const x = normalizePhone(a);
  const y = normalizePhone(b);
  if (!x || !y) return false;
  const without9 = (digits) => (digits.length === 13 && digits.startsWith('55') && digits[4] === '9' ? digits.slice(0, 4) + digits.slice(5) : digits);
  return x === y || without9(x) === without9(y);
}

/**
 * Quem da lista da Kira mandou a mensagem (o nome na lista) ou null. Contato com número na lista: pelo número.
 * Sem número: pelo nome salvo na agenda do celular do usuário, se só um contato da agenda bate. O nome que a própria
 * pessoa põe no WhatsApp ("notify") não vale: qualquer um pode se chamar "Maria".
 */
export function kiraContactFor(jid, { kiraContacts = [], synced = new Map() } = {}) {
  const id = String(jid ?? '');
  const phone = id.endsWith('@s.whatsapp.net') ? phoneFromJid(id) : null;
  let saved = null;
  for (const contact of kiraContacts) {
    const name = String(contact?.name ?? '').trim();
    if (!name) continue;
    const listed = contact.phone || contact.number;
    if (listed) {
      if (phone && samePhone(listed, phone)) return name;
      continue;
    }
    saved ||= [...synced.entries()].map(([key, info]) => [key, fold(info?.name)]).filter(([, value]) => value);
    const names = new Set([contact.name, contact.whatsapp_name, ...(contact.aliases || [])].map(fold).filter(Boolean));
    let found = saved.filter(([, value]) => names.has(value));
    if (!found.length) found = saved.filter(([, value]) => names.has(value.split(/\s+/)[0])); // "Maria ❤️" na agenda
    if (found.length === 1 && found[0][0] === id) return name;
  }
  return null;
}

/**
 * Procura quem é "contact": telefone direto, a lista da Kira (configs/whatsapp_contacts.json, com apelidos) ou os
 * contatos sincronizados do WhatsApp. Devolve {jid?, phone?, name} ou {error, candidates}.
 */
export function resolveContact(query, { kiraContacts = [], synced = new Map() } = {}) {
  // 2026-12-18: estrito. Antes um pedaço do nome ("ana" dentro de "Mariana"), o nome que a própria pessoa põe no
  // perfil ("Mãe") e a "conversa mais recente" escolhiam sozinhos o destino: mensagem ia para o número errado.
  // Agora só vale nome/apelido inteiro; duas opções = pergunta (candidates), nunca chute.
  const raw = String(query ?? '').trim();
  if (!raw) return { error: 'contato vazio', candidates: [] };
  if (/^[\d\s()+-]+$/.test(raw)) {
    const phone = normalizePhone(raw);
    return phone ? { phone, jid: phoneJid(phone), name: raw } : { error: 'número inválido', candidates: [] };
  }
  const wanted = fold(raw);
  const listed = [];
  for (const contact of kiraContacts) {
    const names = [contact.name, contact.whatsapp_name, ...(contact.aliases || [])].map(fold).filter(Boolean);
    if (names.includes(wanted) && !listed.includes(contact)) listed.push(contact);
  }
  if (listed.length > 1) {
    const phones = new Set(listed.map((c) => normalizePhone(c.phone || c.number) || fold(c.whatsapp_name || c.name)));
    if (phones.size > 1) {
      const labels = listed.slice(0, 5).map((c) => String(c.name || c.whatsapp_name || '').trim()).filter(Boolean);
      return { error: `tem mais de um contato da Kira com esse nome (${labels.join(', ')}); diga qual`, candidates: labels };
    }
  }
  if (listed.length) {
    const contact = listed[0];
    const phone = normalizePhone(contact.phone || contact.number);
    if (phone) return { phone, jid: phoneJid(phone), name: contact.name };
    // sem número: pesquisa na agenda do celular pelo nome salvo lá ("Carla" está como "Sol")
    if (contact.whatsapp_name && fold(contact.whatsapp_name) !== wanted) return resolveContact(contact.whatsapp_name, { synced });
  }
  // "Pedro final 1234" / "Pedro 1234": o final do número separa contatos com o mesmo nome
  const suffix = wanted.match(/^(.*?)\s+(?:final\s+)?(\d{3,})$/);
  const name = suffix ? suffix[1].trim() : wanted;
  // só o nome salvo na AGENDA do usuário: o "notify" é escolhido pela própria pessoa (qualquer um vira "Mãe")
  const entries = [...synced.entries()].map(([jid, info]) => ({ jid, name: info?.name || '', folded: fold(info?.name || '') }))
    .filter((entry) => entry.folded && (!suffix || entry.jid.split('@')[0].endsWith(suffix[2])));
  const exact = entries.filter((entry) => entry.folded === name);
  // palavra inteira: "pedro" acha "Pedro Silva", mas "ana" não acha "Mariana"
  const words = name.split(/\s+/).filter(Boolean);
  const byWords = entries.filter((entry) => {
    const tokens = entry.folded.split(/\s+/);
    return words.length > 0 && words.every((word) => tokens.includes(word));
  });
  const found = exact.length ? exact : byWords;
  const distinct = [...new Map(found.map((entry) => [entry.jid, entry])).values()];
  if (distinct.length === 1) return { jid: distinct[0].jid, name: distinct[0].name };
  if (distinct.length > 1) {
    const labels = distinct.slice(0, 5).map((entry) => `${entry.name} final ${entry.jid.split('@')[0].slice(-4)}`);
    return { error: `tem mais de um contato com esse nome (${labels.join(', ')}); diga o final do número`, candidates: labels };
  }
  return { error: 'contato não encontrado', candidates: [] };
}

/** "eu", "meu próprio WhatsApp", "comigo mesmo": a conversa do usuário com o próprio número. */
export const SELF_NAMES = /^((pra|para|pro) )?(eu( mesmo)?|mim( mesmo)?|comigo( mesmo)?|meu (pr[oó]prio )?(n[uú]mero|whatsapp|zap|chat|contato)( (do|de) whatsapp)?|minha (pr[oó]pria )?conversa( comigo( mesmo)?)?|minhas notas|bloco de notas|voce|você)$/i;

/** "/kira ..." no começo do texto ou da legenda ("[foto] /kira faz figurinha"). Devolve o pedido (pode ser '') ou null. */
export function kiraCommand(text) {
  const match = String(text ?? '').match(/^\s*(?:\[[^\]]{1,40}\]\s*)?\/kira\b[\s,:;.!-]*([\s\S]*)$/i);
  return match ? match[1].trim() : null;
}

/** Mensagem que a própria Kira mandou (assinatura "Kira:"): nunca vira comando nem pausa (sem loop). */
export function isKiraEcho(text) {
  return /^\s*kira\s*:/i.test(String(text ?? ''));
}

/**
 * O que fazer quando a conexão cai (2026-12-18). Antes: tudo que não era 401 esperava 2, 4, 8, 16, 30 s; no QR isso
 * apagava o código por até 30 s a cada troca (o QR do WhatsApp vence em ~20 s e chega como 408) e sessão corrompida
 * (500 / Bad MAC, ou 408 sem fim com credencial velha) nunca mostrava QR.
 * Devolve { action: 'reset' | 'retry', delayMs, reason }.
 */
export function reconnectPlan({ code, registered = true, failures = 0, networkOk = true, sinceOpenMs = 0 } = {}) {
  const fatal = new Set([401, 403, 411]); // loggedOut, forbidden, multideviceMismatch
  if (fatal.has(code)) return { action: 'reset', delayMs: 300, reason: 'logged_out' };
  if (code === 515) return { action: 'retry', delayMs: 200, reason: 'restart_required' };
  if (!registered) return { action: 'retry', delayMs: 300, reason: 'waiting_qr' }; // QR venceu: outro na hora
  if (code === 440) return { action: 'retry', delayMs: 60000, reason: 'replaced' }; // outra ponte usando a conta
  // credencial salva mas o servidor não aceita mais (500 repetido / 408 sem fim com internet boa): QR novo
  if (networkOk && failures >= 5 && sinceOpenMs >= 90000 && (code === 500 || code === 408 || code === 428)) {
    return { action: 'reset', delayMs: 300, reason: 'broken_session' };
  }
  const delay = Math.min(10000, 1000 * 2 ** Math.min(Math.max(failures - 1, 0), 4));
  return { action: 'retry', delayMs: delay, reason: 'retry' };
}

/** Texto de uma mensagem do Baileys; mídia vira uma etiqueta ("[foto] legenda"). null para o que não interessa. */
export function messageText(message) {
  // visualização única é só para o usuário ver: a Kira nem abre (2026-11-07)
  if (message?.viewOnceMessage || message?.viewOnceMessageV2 || message?.viewOnceMessageV2Extension) return '[visualização única: só você pode ver]';
  const m = message?.ephemeralMessage?.message || message;
  if (!m) return null;
  if (m.call || m.bcallMessage || m.callLogMesssage || m.callLogMessage) return '[ligação]';
  if (m.conversation) return m.conversation;
  if (m.extendedTextMessage?.text) return m.extendedTextMessage.text;
  const tagged = [
    ['imageMessage', '[foto]'], ['videoMessage', '[vídeo]'], ['audioMessage', '[áudio]'],
    ['documentMessage', '[arquivo]'], ['stickerMessage', '[figurinha]'], ['contactMessage', '[contato]'],
    ['locationMessage', '[localização]'],
  ];
  for (const [key, tag] of tagged) {
    if (m[key]) {
      const extra = m[key].caption || m[key].fileName || '';
      return extra ? `${tag} ${extra}` : tag;
    }
  }
  return null;
}

const MEDIA_KINDS = {
  image: ['jpg', 'jpeg', 'png', 'webp', 'gif'],
  video: ['mp4', 'mov', 'mkv', 'webm', '3gp'],
  audio: ['mp3', 'ogg', 'm4a', 'wav', 'opus', 'aac'],
};

/** Tipo de envio pelo arquivo; o resto vai como documento. */
export function mediaKind(path) {
  const ext = String(path).split('.').pop().toLowerCase();
  return Object.entries(MEDIA_KINDS).find(([, list]) => list.includes(ext))?.[0] || 'document';
}

/** Fila com limite: mensagens novas para a interface e para o agente (cada um consome a sua). */
export class Inbox {
  constructor(limit = 200) {
    this.limit = limit;
    this.items = [];
  }

  push(item) {
    this.items.push(item);
    if (this.items.length > this.limit) this.items.splice(0, this.items.length - this.limit);
  }

  drain() {
    return this.items.splice(0, this.items.length);
  }
}

/** Política pura da fila da Secretária, usada pela ponte e pelos testes. */
// Chave "Responder só com /kira" LIGADA: qualquer conversa (contato salvo ou não, grupo, o próprio o usuário) que começa
// com /kira recebe resposta, em qualquer modo. DESLIGADA: Assistente e Secretária respondem só os Contatos da Kira.
// O chat do usuário consigo mesmo aceita /kira sempre.
export function shouldRouteSecretaryMessage({ mode = 'assistant', prefixOnly = true, listed = false, explicitCommand = false, ownChat = false, group = false } = {}) {
  if (ownChat) return Boolean(explicitCommand);
  if (prefixOnly) return Boolean(explicitCommand);
  if (group) return false;
  return Boolean(['assistant', 'secretary'].includes(String(mode).toLowerCase()) && listed);
}

/** Status (stories) chegam como 'status@broadcast' e, no Baileys 7, com remoteJidAlt = número de quem postou:
 * olhar só o chat "alternativo" fazia o status parecer conversa (2026-11-26). */
export function isStatusKey(key) {
  return [key?.remoteJid, key?.remoteJidAlt].some((jid) => String(jid || '').endsWith('@broadcast'));
}

/** Id da mensagem apagada "para todos" (protocolMessage REVOKE = tipo 0), ou ''. */
export function revokedId(message) {
  const proto = (message?.ephemeralMessage?.message || message)?.protocolMessage;
  if (!proto || !proto.key?.id) return '';
  const type = proto.type;
  return type === 0 || type === 'REVOKE' || type == null ? proto.key.id : '';
}

/**
 * Chat do usuário consigo mesmo (2026-12-18): o que fazer com uma mensagem que chegou ali.
 * 'skip' = eco da própria Kira, repetida ou velha; 'command' = '/kira ...' (qualquer modo); 'note' = anotação dele
 * (texto, foto ou áudio sem /kira): a Kira guarda no diário do dia e, se for áudio, escuta e vê se é com ela.
 * Antes só valia type 'notify': o que ele mandou enquanto a ponte reconectava chegava como 'append' e sumia.
 */
export function ownChatDecision({ fromMe = false, type = 'notify', seconds = 0, nowSeconds = Date.now() / 1000, handled = false,
  echo = false, explicitCommand = false } = {}) {
  if (!fromMe || echo || handled) return 'skip';
  if (type !== 'notify' && !(type === 'append' && nowSeconds - Number(seconds || 0) <= 15 * 60)) return 'skip';
  return explicitCommand ? 'command' : 'note';
}
