// Bridge do WhatsApp da Kira: Baileys (protocolo do WhatsApp Web, sem navegador) + HTTP local.
// Contrato igual ao bridge antigo (porta 5050: /status, /send, /messages/new, /messages/new/agent, /log, /shutdown;
// porta 5100: /start_bridge) e mais /send-media, /messages/recent, /logout e, para a secretária,
// /messages/new/secretary e /reply. Tudo exceto /status pede o token interno da Kira no cabeçalho X-Kira-Internal.
import dns from 'node:dns';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import makeWASocket, { Browsers, DisconnectReason, downloadMediaMessage, fetchLatestBaileysVersion, isJidGroup, useMultiFileAuthState } from '@whiskeysockets/baileys';
import pino from 'pino';
import QRCode from 'qrcode';

import { MediaStore } from './media_store.mjs';
import { Inbox, epochSeconds, isKiraEcho, isOwnChat, isStatusKey, kiraCommand, revokedId, kiraContactFor, ownChatDecision, mediaKind, messageText, normalizePhone, phoneFromJid, phoneJid, quotedMessageInfo, quotedParts, reconnectPlan, SELF_NAMES, resolveContact, samePhone, shouldRouteSecretaryMessage } from './lib.mjs';

// libsignal escreve no console cada 'Bad MAC'/'Closing session' (o bridge_runtime.log chegou a 56 MB e escondia as
// quedas de verdade). Só essas linhas de ruído são caladas.
const SIGNAL_NOISE = /^(Session error|Failed to decrypt|Closing session|Closing open session|Removing old closed session|Decrypted message with closed session|Session already)/;
for (const level of ['log', 'info', 'warn', 'error']) {
  const original = console[level].bind(console);
  console[level] = (...args) => { if (typeof args[0] === 'string' && SIGNAL_NOISE.test(args[0])) return; original(...args); };
}

const HERE = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.join(HERE, 'data');
const AUTH_DIR = path.join(DATA_DIR, 'auth');
const MEDIA_IN_DIR = path.join(DATA_DIR, 'media_in'); // fotos/figurinhas/vídeos recebidos para a Kira ver
const CONTACTS_FILE = path.join(DATA_DIR, 'contacts.json');
const KIRA_CONTACTS_FILE = process.env.KIRA_WHATSAPP_CONTACTS || path.join(HERE, '..', 'configs', 'whatsapp_contacts.json');
const WHATSAPP_RUNTIME_FILE = process.env.KIRA_WHATSAPP_RUNTIME_CONFIG || path.join(HERE, '..', 'configs', 'whatsapp_runtime.json');
const TOKEN = process.env.KIRA_INTERNAL_TOKEN || '';
const PORT = Number(process.env.KIRA_WHATSAPP_PORT || 5050);
const ADMIN_PORT = Number(process.env.KIRA_WHATSAPP_ADMIN_PORT || 5100);
const MAX_MEDIA_BYTES = 64 * 1024 * 1024; // limite do WhatsApp para vídeo/arquivo comum
const AUDIO_MIME = { mp3: 'audio/mpeg', ogg: 'audio/ogg; codecs=opus', opus: 'audio/ogg; codecs=opus', m4a: 'audio/mp4', aac: 'audio/aac', wav: 'audio/wav' };
const REPLY_WINDOW_MS = 30 * 60 * 1000; // a secretária só responde no chat de quem escreveu nos últimos 30 min

const state = { status: 'starting', qr: null, me: null, lastError: null };
const logLines = [];
const uiInbox = new Inbox();
const agentInbox = new Inbox();
// instalador (passo 5): nome do dono vem do perfil (agent/data/user_profile.json, "nome_preferido"); antes era fixo
let userNameCache = { t: 0, v: '' };
function userName() {
  if (userNameCache.v && Date.now() - userNameCache.t < 5000) return userNameCache.v;
  let v = '';
  try { const p = JSON.parse(fs.readFileSync(path.join(HERE, '..', 'agent', 'data', 'user_profile.json'), 'utf8')); v = String(p.nome_preferido || p.nome_completo || '').trim(); } catch { v = ''; }
  userNameCache = { t: Date.now(), v: v || 'Usuário' };
  return userNameCache.v;
}
const journalInbox = new Inbox(500); // diário do dia da Kira (kira_app guarda só local): quem mandou e sobre o quê
// Mensagens destinadas à Secretária: contatos salvos e qualquer chat com /kira.
const secretaryInbox = new Inbox(1000);
const RECENT_FILE = path.join(DATA_DIR, 'recent.json');
// conversas recentes ficam em disco: reiniciar a ponte (ou o contato apagar) não some com o que já chegou
// 2026-11-26: histórico igual ao do celular: tudo que chega fica guardado; só some o que tem mais de 7 dias
const KEEP_MS = 7 * 24 * 3600 * 1000;
const recent = new Inbox(30000);
const fresh = (item) => Date.now() - Date.parse(item?.timestamp || 0) <= KEEP_MS;
const loadedRecent = loadJsonEarly(RECENT_FILE, []);
recent.items = loadedRecent.filter(fresh);
const recentIds = new Set(recent.items.map((item) => item.id));
function pruneExpiredMedia(expired, retained = recent.items) {
  const stillUsed = new Set(retained.map((item) => path.basename(String(item?.media || ''))).filter(Boolean));
  for (const item of expired) {
    const original = String(item?.media || '');
    const name = path.basename(original);
    if (!name || stillUsed.has(name) || name !== original) continue;
    const target = path.resolve(MEDIA_IN_DIR, name);
    if (path.dirname(target) !== path.resolve(MEDIA_IN_DIR)) continue;
    try { fs.rmSync(target, { force: true }); } catch { /* tenta de novo no próximo ciclo */ }
  }
}
pruneExpiredMedia(loadedRecent.filter((item) => !fresh(item)), recent.items);
let recentTimer = null;
function saveRecentSoon() {
  clearTimeout(recentTimer);
  recentTimer = setTimeout(() => {
    try {
      fs.mkdirSync(DATA_DIR, { recursive: true });
      fs.writeFileSync(RECENT_FILE, JSON.stringify(recent.items));
    } catch {
      // disco cheio/ocupado: tenta na próxima
    }
  }, 1500);
}
const pushRecent = recent.push.bind(recent);
recent.push = (item) => {
  if (item?.id && recentIds.has(item.id)) return; // histórico sincronizado de novo não duplica
  if (!fresh(item)) return;
  if (item?.id) recentIds.add(item.id);
  pushRecent(item);
  saveRecentSoon();
};
setInterval(() => {
  const kept = recent.items.filter(fresh);
  if (kept.length === recent.items.length) return;
  pruneExpiredMedia(recent.items.filter((item) => !fresh(item)), kept);
  recent.items = kept;
  recentIds.clear();
  for (const it of kept) recentIds.add(it.id);
  saveRecentSoon();
}, 3600 * 1000).unref();
// Secretária: só mensagens de quem está na lista da Kira (as outras nem chegam a ela) e o aviso de que o usuário
// respondeu pelo celular (aí ela sai da conversa).
const ownSent = new Set(); // ids do que esta ponte mandou; o resto "fromMe" foi o usuário, pelo celular
const ownSentText = new Set(); // textos que a ponte acabou de mandar (o eco no chat próprio pode chegar antes do id)
const synced = new Map(loadJson(CONTACTS_FILE, []));
const jidAliases = new Map(); // LID -> phone JID canonical
const mediaStore = new MediaStore(path.join(DATA_DIR, 'media_index.json'));
const historyWaiters = new Set(); // pedidos de histórico antigo esperando a resposta do celular
let sock = null;
let stopping = false;
let attempts = 0;
let saveTimer = null;
let generation = 0; // cada connect() ganha um número: evento de socket velho não reconecta de novo (duas conexões = 440/queda)
let reconnectTimer = null;
let lastOpenAt = Date.now();
const commandChats = new Map(); // jid -> quando mandou /kira (libera /reply e /presence mesmo vindo do próprio o usuário ou de grupo)
const lastMedia = new Map(); // jid -> { audio, image } última mídia crua da conversa (para '/kira transcreve' sem citar)
const groupNames = new Map();
const ownHandled = new Set(); // ids do chat próprio já tratados (o 'append' da reconexão pode repetir o 'notify')
const ownUndecrypted = []; // quando mensagens do chat próprio não decifraram
let lastOwnSessionReset = 0;

function log(line) {
  const stamped = `${new Date().toISOString().slice(11, 19)} ${line}`;
  logLines.push(stamped);
  if (logLines.length > 200) logLines.shift();
  console.log(`[bridge] ${line}`);
}

function loadJsonEarly(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return fallback;
  }
}

function loadJson(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch {
    return fallback;
  }
}

function kiraContacts() {
  const data = loadJson(KIRA_CONTACTS_FILE, {});
  return Array.isArray(data?.contacts) ? data.contacts : [];
}

function whatsappConfig() {
  return loadJson(WHATSAPP_RUNTIME_FILE, {});
}

function whatsappMode() {
  return String(whatsappConfig().mode || '').trim().toLowerCase();
}

function secretaryPrefixOnly() {
  const value = whatsappConfig().prefix_only;
  return value === undefined ? true : Boolean(value);
}

function shouldRouteToSecretary({ listed = false, explicitCommand = false, ownChat = false, group = false } = {}) {
  return shouldRouteSecretaryMessage({ mode: whatsappMode(), prefixOnly: secretaryPrefixOnly(), listed, explicitCommand, ownChat, group });
}

function rememberContacts(list) {
  for (const contact of list || []) {
    const contactId = String(contact.id || '');
    const lid = String(contact.lid || (contactId.endsWith('@lid') || contactId.endsWith('@hosted.lid') ? contactId : ''));
    const pn = String(contact.phoneNumber || (contactId.endsWith('@s.whatsapp.net') ? contactId : ''));
    if (lid && pn) rememberJidAlias(lid, pn);
    const id = contact.phoneNumber || contact.id;
    if (!id || isJidGroup(id)) continue;
    const old = synced.get(id) || {};
    synced.set(id, { name: contact.name || old.name || '', notify: contact.notify || contact.verifiedName || old.notify || '', last: old.last || 0 });
  }
  scheduleSave();
}

function rememberJidAlias(lid, pn) {
  const lidText = String(lid || '');
  const pnText = String(pn || '');
  if (!(lidText.endsWith('@lid') || lidText.endsWith('@hosted.lid')) || !pnText.endsWith('@s.whatsapp.net')) return;
  const domain = lidText.endsWith('@hosted.lid') ? '@hosted.lid' : '@lid';
  const stableLid = `${lidText.split('@')[0].split(':')[0]}${domain}`;
  const stablePn = phoneJid(phoneFromJid(pnText));
  if (!stablePn.endsWith('@s.whatsapp.net')) return;
  jidAliases.set(stableLid, stablePn);
  try {
    const repository = sock?.signalRepository;
    const store = repository?.lidMapping?.storeLIDPNMappings;
    if (typeof store === 'function') void store.call(repository.lidMapping, [{ lid: stableLid, pn: stablePn }]).catch(() => {});
  } catch { /* alias em memória basta até a próxima sincronização */ }
}

async function canonicalJid(value) {
  const jid = String(value || '');
  if (!(jid.endsWith('@lid') || jid.endsWith('@hosted.lid'))) return jid;
  const domain = jid.endsWith('@hosted.lid') ? '@hosted.lid' : '@lid';
  const stableLid = `${jid.split('@')[0].split(':')[0]}${domain}`;
  const known = jidAliases.get(stableLid);
  if (known) return known;
  try {
    const pn = await sock?.signalRepository?.lidMapping?.getPNForLID?.(jid);
    if (pn && pn.endsWith('@s.whatsapp.net')) {
      rememberJidAlias(stableLid, pn);
      return phoneJid(phoneFromJid(pn));
    }
  } catch { /* LID sem número conhecido continua com seu identificador */ }
  return jid;
}

/** Última conversa com cada contato (segundos): desempata dois contatos com o mesmo nome na agenda. */
function noteActivity(jid, seconds) {
  if (!jid?.endsWith('@s.whatsapp.net') || !seconds) return;
  const info = synced.get(jid) || { name: '', notify: '' };
  if (seconds <= (info.last || 0)) return;
  synced.set(jid, { ...info, last: seconds });
  scheduleSave();
}

async function onHistory({ chats, contacts, messages, syncType }) {
  if ((messages || []).length) log(`histórico recebido: ${messages.length} mensagens (tipo ${syncType})`);
  rememberContacts(contacts);
  await onMessages({ messages: messages || [], type: 'history' }); // histórico dos últimos 7 dias entra na conversa (e no índice de arquivos)
  if ((messages || []).length) for (const done of historyWaiters) done();
  for (const chat of chats || []) {
    const jid = chat.pnJid || chat.id;
    const ts = chat.conversationTimestamp;
    noteActivity(jid, Number(ts?.toNumber ? ts.toNumber() : ts || 0)); // pode vir como Long
  }
}

function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(CONTACTS_FILE, JSON.stringify([...synced.entries()]));
  }, 3000);
}

function nameFor(jid, pushName) {
  const info = synced.get(jid);
  if (info?.name) return info.name;
  const phone = normalizePhone(jid.split('@')[0]);
  const known = kiraContacts().find((contact) => normalizePhone(contact.phone) === phone);
  return known?.name || pushName || info?.notify || (phone ? `+${phone}` : jid);
}

function chatJid(msg) {
  return msg.key?.remoteJidAlt?.endsWith('@s.whatsapp.net') ? msg.key.remoteJidAlt : msg.key?.remoteJid;
}

/** Arquivo recebido (ou mandado) entra no índice em disco; a Kira baixa só quando o usuário pede. */
function noteMedia(msg, canonical = '') {
  const jid = canonical || chatJid(msg);
  if (!jid || isStatusKey(msg.key) || isJidGroup(jid)) return;
  try {
    mediaStore.note(msg, jid, nameFor(jid, msg.key?.fromMe ? '' : msg.pushName));
  } catch (error) {
    log(`índice de arquivos: ${error.message}`);
  }
}

async function onMessages({ messages, type }) {
  for (const msg of messages || []) {
    const rawJid = chatJid(msg);
    if (!rawJid || isStatusKey(msg.key)) continue; // status não vira aviso
    if (isJidGroup(rawJid)) { await onGroupMessage(msg, type); continue; } // grupo: só /kira (com a chave ligada)
    const gone = revokedId(msg.message);
    if (gone) { markDeleted(gone); continue; } // apagou "para todos": a Kira guarda a cópia
    const ownChat = isOwnChat(msg.key, sock?.user);
    const jid = ownChat ? rawJid : await canonicalJid(rawJid);
    const seconds = epochSeconds(msg.messageTimestamp, type === 'notify' ? Date.now() / 1000 : null);
    if (seconds === null) continue;
    noteMedia(msg, jid);
    noteLastMedia(jid, msg);
    const text = messageText(msg.message);
    if (!text) {
      if (ownChat) noteOwnChatUndecrypted(msg, type);
      continue;
    }
    if (msg.pushName && !msg.key.fromMe) rememberContacts([{ id: jid, notify: msg.pushName }]);
    // 2026-11-22: messageTimestamp pode vir como Long do protobuf; Number(Long) dava NaN e virava "agora" (mensagens
    // antigas do histórico apareciam como de hoje na aba WhatsApp)
    noteActivity(jid, seconds);
    const body = msg.message?.ephemeralMessage?.message || msg.message;
    const quoted = quotedMessageInfo(msg.message);
    // resposta da própria Kira ("Kira: ...") nunca vira comando: sem loop
    const command = isKiraEcho(text) || ownSent.has(msg.key.id) ? null : kiraCommand(text);
    const explicitKira = command !== null;
    const item = { id: msg.key.id, contact: nameFor(jid, msg.key.fromMe ? '' : msg.pushName), jid, text, fromMe: Boolean(msg.key.fromMe), ownerCommand: Boolean(msg.key.fromMe && explicitKira), quotedMessageId: quoted.id, quotedMessageKind: quoted.kind, timestamp: new Date(seconds * 1000).toISOString() };
    if (explicitKira) item.kiraText = `/kira ${command}`.trim();
    // foto, figurinha, vídeo e ÁUDIO (nunca visualização única) baixados para a Kira ver/ouvir; até 16 MB
    const media = body?.imageMessage || body?.stickerMessage || body?.videoMessage || body?.audioMessage;
    if (media && Date.now() / 1000 - seconds < 7 * 86400 && Number(media.fileLength || 0) < 16 * 1024 * 1024 && (!msg.key.fromMe || isOwnChat(msg.key, sock?.user) || body.imageMessage || body.audioMessage)) {
      item.mediaPending = downloadMediaMessage(msg, 'buffer', {}).then((buf) => {
        const ext = body.audioMessage ? 'ogg' : body.videoMessage ? 'mp4' : body.stickerMessage ? 'webp' : 'jpg';
        const file = path.join(MEDIA_IN_DIR, `${msg.key.id}.${ext}`);
        fs.mkdirSync(MEDIA_IN_DIR, { recursive: true });
        fs.writeFileSync(file, buf);
        return file;
      }).catch(() => '');
    }
    // conversa do usuário com o próprio número (bloco de notas): vira conversa com a Kira
    // (Baileys 7: o chat próprio pode chegar como '@lid'; a resposta vai sempre para numero@s.whatsapp.net)
    if (ownChat) {
      const echo = ownSent.has(msg.key.id) || ownSentText.has(text) || isKiraEcho(text); // resposta da Kira: sem loop
      const decision = ownChatDecision({ fromMe: Boolean(msg.key.fromMe), type, seconds, handled: ownHandled.has(msg.key.id), echo, explicitCommand: explicitKira });
      if (!echo) log(`chat próprio: ${body?.audioMessage ? 'áudio' : body?.imageMessage ? 'foto' : 'texto'} (${type}) -> ${decision}`);
      if (decision === 'skip') continue;
      ownHandled.add(msg.key.id);
      if (ownHandled.size > 500) ownHandled.delete(ownHandled.values().next().value);
      ownUndecrypted.length = 0; // decifrou: a sessão com o celular está boa
      const own = phoneJid(phoneFromJid(sock.user.id));
      const self = { ...item, jid: own, contact: userName(), fromMe: false, self: true };
      recent.push({ ...self, mediaPending: undefined }); // libera o replyTo (wroteRecently) no próprio número
      // o chat consigo mesmo aceita /kira em qualquer modo e ignora a lista de contatos; sem /kira vira anotação
      // (diário do dia; áudio é sempre escutado e, se falar com a Kira, vira pedido)
      if (decision === 'command') await queueForSecretary({ ...self, kira: userName(), listedContact: true }, msg, jid, command);
      else await queueForSecretary({ ...self, kira: userName(), listedContact: true, selfNote: true }, msg, jid, null);
      continue;
    }
    // histórico sincronizado (type 'append') não entra nas "conversas recentes": só o que chega/sai de verdade agora
    {
      const kept = { ...item, mediaPending: undefined };
      recent.push(kept);
      // 2026-11-26: foto/áudio baixado fica ligado à mensagem (a conversa na Kira mostra a foto e toca o áudio)
      if (item.mediaPending) item.mediaPending.then((file) => { if (file) { kept.media = path.basename(file); saveRecentSoon(); } });
    }
    // eco do que a própria ponte mandou (o id pode chegar antes do sendMessage devolver): não é o usuário respondendo
    if (type !== 'notify' || ownSent.has(msg.key.id) || (msg.key.fromMe && (ownSentText.has(text) || isKiraEcho(text)))) continue;
    const listed = kiraContactFor(jid, { kiraContacts: kiraContacts(), synced });
    if (shouldRouteToSecretary({ listed: Boolean(listed), explicitCommand: explicitKira })) {
      const secretaryName = listed || item.contact || phoneFromJid(jid) || 'Contato';
      await queueForSecretary({ ...item, kira: secretaryName, listedContact: Boolean(listed) }, msg, jid, command);
    }
    if (!msg.key.fromMe) {
      uiInbox.push(item);
      agentInbox.push(item);
      journalInbox.push({ ...item, mediaPending: undefined });
      log(`mensagem de ${item.contact}`);
    }
  }
}

/**
 * Mensagem do chat próprio que não decifrou (Bad MAC na sessão com o celular do usuário: 2026-12-18, 73 mil erros no log,
 * todos da sessão 106429776175110_1.0 = o próprio celular). O Baileys pede reenvio, mas com a sessão estragada o
 * reenvio falha de novo e o '/kira' some calado. Na segunda falha em 10 min a ponte apaga a sessão com o celular
 * dele: o próximo reenvio chega como pkmsg e abre uma sessão nova.
 */
function noteOwnChatUndecrypted(msg, type) {
  if (msg.messageStubType !== 2 && !msg.messageStubParameters?.length) return; // 2 = CIPHERTEXT
  const now = Date.now();
  ownUndecrypted.push(now);
  while (ownUndecrypted.length && now - ownUndecrypted[0] > 10 * 60 * 1000) ownUndecrypted.shift();
  log(`chat próprio: mensagem não decifrada (${type}, ${msg.messageStubParameters?.[0] || 'sem motivo'}); falhas em 10 min: ${ownUndecrypted.length}`);
  if (ownUndecrypted.length < 2 || now - lastOwnSessionReset < 5 * 60 * 1000) return;
  lastOwnSessionReset = now;
  const user = sock?.user || {};
  const jids = [user.lid && `${String(user.lid).split('@')[0].split(':')[0]}@lid`, user.id && phoneJid(phoneFromJid(user.id))].filter(Boolean);
  void Promise.resolve(sock?.signalRepository?.deleteSession?.(jids))
    .then(() => log('chat próprio: sessão com o celular apagada; o reenvio abre uma nova'))
    .catch((error) => log(`chat próprio: não deu para apagar a sessão: ${error.message}`));
}

/** Guarda a última foto/áudio crua de cada conversa: '/kira transcreve' sem citar usa o último áudio. */
function noteLastMedia(jid, msg) {
  const body = msg.message?.ephemeralMessage?.message || msg.message;
  if (!body || !jid) return;
  const slot = lastMedia.get(jid) || {};
  if (body.audioMessage) slot.audio = msg;
  else if (body.imageMessage) slot.image = msg;
  else return;
  lastMedia.delete(jid);
  lastMedia.set(jid, slot);
  if (lastMedia.size > 300) lastMedia.delete(lastMedia.keys().next().value);
}

const MEDIA_EXT = { audio: 'ogg', image: 'jpg', video: 'mp4', sticker: 'webp' };

/** Baixa a mídia de uma mensagem crua para media_in (até 16 MB). '' se não deu. */
async function saveMedia(raw, kind, id) {
  try {
    const body = raw.message?.ephemeralMessage?.message || raw.message || {};
    const media = body.audioMessage || body.imageMessage || body.videoMessage || body.stickerMessage;
    if (!media || Number(media.fileLength || 0) > 16 * 1024 * 1024) return '';
    const buf = await downloadMediaMessage(raw, 'buffer', {}, { logger: pino({ level: 'silent' }), reuploadRequest: sock?.updateMediaMessage });
    const file = path.join(MEDIA_IN_DIR, `${String(id || raw.key?.id || Date.now()).replace(/[^\w-]/g, '')}.${MEDIA_EXT[kind] || 'bin'}`);
    fs.mkdirSync(MEDIA_IN_DIR, { recursive: true });
    fs.writeFileSync(file, buf);
    return file;
  } catch (error) {
    log(`mídia do comando não baixou: ${error.message}`);
    return '';
  }
}

/**
 * Mídia que o /kira quer usar: a citada (resposta a um áudio/foto: vem inteira dentro da mensagem, serve em grupo
 * também) ou, sem citação, o último áudio (transcrever) / a última foto (figurinha) daquela conversa.
 */
async function commandMedia(msg, jid, command) {
  const { context, quoted } = quotedParts(msg.message);
  const kind = quoted.audioMessage ? 'audio' : quoted.imageMessage ? 'image' : quoted.stickerMessage ? 'sticker' : quoted.videoMessage ? 'video' : '';
  if (kind && context.stanzaId) {
    const raw = { key: { remoteJid: msg.key.remoteJid, id: context.stanzaId, fromMe: false, participant: context.participant }, message: quoted };
    const file = await saveMedia(raw, kind, context.stanzaId);
    if (file) return { file, kind };
  }
  const low = String(command || '').toLowerCase();
  const slot = lastMedia.get(jid) || lastMedia.get(msg.key.remoteJid) || {};
  if (/transcre|[aá]udio/.test(low) && slot.audio && slot.audio.key?.id !== msg.key.id) {
    const file = await saveMedia(slot.audio, 'audio', slot.audio.key.id);
    if (file) return { file, kind: 'audio' };
  }
  if (/figurinha|sticker/.test(low) && slot.image && slot.image.key?.id !== msg.key.id) {
    const file = await saveMedia(slot.image, 'image', slot.image.key.id);
    if (file) return { file, kind: 'image' };
  }
  return null;
}

/** Entrega para a Secretária: com a mídia da própria mensagem e a citada; libera a resposta naquele chat. */
async function queueForSecretary(message, msg, jid, command) {
  const { mediaPending, ...rest } = message;
  if (command !== null && command !== undefined) {
    commandChats.set(message.jid, Date.now());
    const extra = await commandMedia(msg, jid, command);
    if (extra) Object.assign(rest, { quotedMedia: extra.file, quotedMediaKind: extra.kind });
  }
  const file = mediaPending ? await mediaPending : '';
  secretaryInbox.push(file ? { ...rest, media: file } : rest);
}

/** Grupo: nada vira aviso; só '/kira ...' (com a chave "Responder só com /kira" ligada) chega à Secretária. */
async function onGroupMessage(msg, type) {
  const jid = msg.key.remoteJid;
  noteLastMedia(jid, msg);
  if (type !== 'notify' || ownSent.has(msg.key.id)) return;
  const text = messageText(msg.message);
  if (!text || isKiraEcho(text) || ownSentText.has(text)) return;
  const command = kiraCommand(text);
  if (command === null || !shouldRouteToSecretary({ explicitCommand: true, group: true })) return;
  const seconds = epochSeconds(msg.messageTimestamp, Date.now() / 1000);
  const quoted = quotedMessageInfo(msg.message);
  let subject = groupNames.get(jid);
  if (!subject) {
    try { subject = (await sock.groupMetadata(jid))?.subject || ''; } catch { subject = ''; }
    if (subject) groupNames.set(jid, subject);
  }
  const who = msg.key.fromMe ? userName() : (msg.pushName || phoneFromJid(msg.key.participantAlt || msg.key.participant) || 'alguém');
  const item = { id: msg.key.id, contact: subject || 'Grupo', jid, text, fromMe: Boolean(msg.key.fromMe), ownerCommand: Boolean(msg.key.fromMe), group: true,
    quotedMessageId: quoted.id, quotedMessageKind: quoted.kind, kiraText: `/kira ${command}`.trim(), timestamp: new Date(seconds * 1000).toISOString() };
  recent.push({ ...item, fromMe: false }); // libera o /reply neste grupo
  const body = msg.message?.ephemeralMessage?.message || msg.message;
  const own = body?.imageMessage || body?.audioMessage ? saveMedia(msg, body.imageMessage ? 'image' : 'audio', msg.key.id) : null;
  await queueForSecretary({ ...item, kira: `${subject || 'Grupo'} (${who})`, listedContact: false, mediaPending: own }, msg, jid, command);
  log(`/kira no grupo ${subject || jid}`);
}

/** Mensagem apagada pelo contato: fica na Kira, só marcada como apagada. */
function markDeleted(id) {
  const item = recent.items.find((it) => it.id === id);
  if (!item || item.deleted) return;
  item.deleted = true;
  item.deletedAt = new Date().toISOString();
  saveRecentSoon();
  log(`${item.contact} apagou uma mensagem (cópia guardada)`);
}

function withTimeout(promise, ms, fallback) {
  return Promise.race([promise, new Promise((resolve) => { const t = setTimeout(() => resolve(fallback), ms); t.unref?.(); })]);
}

let cachedVersion;
async function baileysVersion() {
  if (cachedVersion !== undefined) return cachedVersion || undefined;
  // sem limite, a busca da versão no GitHub segurava o QR por minutos com a internet lenta
  const found = await withTimeout(fetchLatestBaileysVersion().then((r) => r.version).catch(() => null), 4000, null);
  cachedVersion = found || null;
  return found || undefined; // sem resposta: usa a versão embutida no Baileys
}

async function networkOk() {
  return Boolean(await withTimeout(dns.promises.lookup('web.whatsapp.com').then(() => true).catch(() => false), 3000, false));
}

function scheduleConnect(delayMs) {
  clearTimeout(reconnectTimer); // nunca duas reconexões na fila
  reconnectTimer = setTimeout(() => {
    connect().catch((error) => {
      state.status = 'error';
      state.lastError = error.message;
      log(`falha ao reconectar: ${error.message}`);
      scheduleConnect(5000);
    });
  }, delayMs);
}

/** Sessão inutilizável: guarda a pasta velha (auth_old) e começa do zero, com QR novo. */
function resetAuth(reason) {
  const backup = path.join(DATA_DIR, 'auth_old');
  try {
    fs.rmSync(backup, { recursive: true, force: true });
    if (fs.existsSync(AUTH_DIR)) fs.renameSync(AUTH_DIR, backup);
  } catch {
    fs.rmSync(AUTH_DIR, { recursive: true, force: true });
  }
  log(`sessão descartada (${reason}): um QR novo vai aparecer`);
}

/** Pareado por QR deixa creds.registered=false; creds.me.id existe em qualquer sessão pareada. */
function isPaired(auth) {
  return Boolean(auth?.creds?.me?.id || auth?.creds?.registered);
}

async function connect() {
  const myGeneration = ++generation;
  const old = sock;
  sock = null;
  try { old?.end(undefined); } catch { /* já fechado */ }
  fs.mkdirSync(AUTH_DIR, { recursive: true });
  let authState;
  try {
    authState = await useMultiFileAuthState(AUTH_DIR);
  } catch (error) {
    if (!/corrupt or unreadable/i.test(error?.message || '')) throw error;
    // queda de energia zera o creds.json: tenta a cópia boa; sem ela, QR novo (antes ficava parado no erro)
    const creds = path.join(AUTH_DIR, 'creds.json');
    const good = path.join(DATA_DIR, 'creds.good.json');
    let restored = false;
    try { JSON.parse(fs.readFileSync(good, 'utf8')); fs.copyFileSync(good, creds); restored = true; } catch { /* sem cópia boa */ }
    if (restored) log('login estragado: restaurado da cópia boa');
    else { resetAuth('arquivo de login estragado'); fs.mkdirSync(AUTH_DIR, { recursive: true }); }
    authState = await useMultiFileAuthState(AUTH_DIR);
  }
  const { state: auth } = authState;
  const saveCreds = async (update) => {
    await authState.saveCreds(update);
    // cópia boa: só substitui se o arquivo salvo é JSON válido (escrita atômica: tmp + rename)
    try {
      const raw = fs.readFileSync(path.join(AUTH_DIR, 'creds.json'), 'utf8'); JSON.parse(raw);
      const tmp = path.join(DATA_DIR, 'creds.good.json.tmp'); fs.writeFileSync(tmp, raw); fs.renameSync(tmp, path.join(DATA_DIR, 'creds.good.json'));
    } catch { /* mantém a cópia anterior */ }
  };
  const version = await baileysVersion();
  if (myGeneration !== generation || stopping) return;
  state.status = isPaired(auth) ? 'connecting' : 'waiting_qr';
  sock = makeWASocket({
    auth,
    version,
    logger: pino({ level: 'silent' }),
    browser: Browsers.windows('Kira'),
    markOnlineOnConnect: false, // o celular continua recebendo as notificações
    syncFullHistory: false,
  });
  const current = sock;
  const live = () => myGeneration === generation && sock === current; // evento de socket substituído é ignorado
  sock.ev.on('creds.update', (update) => { if (live()) void Promise.resolve(saveCreds(update)).catch(() => {}); });
  sock.ev.on('contacts.upsert', rememberContacts);
  sock.ev.on('messaging-history.set', (event) => {
    void onHistory(event).catch((error) => log(`history handler failed: ${error.message}`));
  });
  sock.ev.on('contacts.update', rememberContacts);
  sock.ev.on('messages.upsert', (event) => {
    if (!live()) return;
    void onMessages(event).catch((error) => log(`message handler failed: ${error.message}`));
  });
  sock.ev.on('messages.update', (updates) => {
    for (const { key, update } of updates || []) if (key?.id && update?.messageStubType === 1) markDeleted(key.id); // 1 = REVOKE
  });
  // ligação recebida: avisa a secretária como ligação (antes podia virar '[figurinha]')
  sock.ev.on('call', (calls) => {
    for (const call of calls || []) {
      if (call.status !== 'offer' || !call.from || isJidGroup(call.from)) continue;
      const jid = call.from;
      const item = { id: `call-${call.id}`, contact: nameFor(jid, ''), jid, text: call.isVideo ? '[ligação de vídeo]' : '[ligação]', fromMe: false, timestamp: new Date().toISOString() };
      recent.push(item);
      const listed = kiraContactFor(jid, { kiraContacts: kiraContacts(), synced });
      if (shouldRouteToSecretary({ listed: Boolean(listed) })) secretaryInbox.push({ ...item, kira: listed, listedContact: true });
      uiInbox.push(item);
      journalInbox.push(item);
    }
  });
  sock.ev.on('connection.update', async (update) => {
    if (!live()) return;
    if (update.qr) {
      state.status = 'waiting_qr';
      state.qr = await QRCode.toDataURL(update.qr, { margin: 1, width: 288 });
      log('QR novo: escaneie em WhatsApp > Aparelhos conectados');
    }
    if (update.connection === 'open') {
      attempts = 0;
      lastOpenAt = Date.now();
      state.status = 'connected';
      state.qr = null;
      state.lastError = null;
      // o número vai para a aba WhatsApp mascarado (perfil sem nome, como ".", aparece pelo número)
      state.me = { name: sock.user?.name || '', phone: phoneFromJid(sock.user?.id) || '' };
      log('WhatsApp conectado');
    }
    if (update.connection === 'close' && !stopping) {
      const code = update.lastDisconnect?.error?.output?.statusCode;
      state.lastError = update.lastDisconnect?.error?.message || null;
      const registered = isPaired(auth); // QR pareado: creds.registered fica false; o que vale é ter creds.me
      attempts += 1;
      const checkNet = registered && attempts >= 5 ? await networkOk() : true;
      const plan = reconnectPlan({ code, registered, failures: attempts, networkOk: checkNet, sinceOpenMs: Date.now() - lastOpenAt });
      if (!live()) return;
      if (plan.action === 'reset') {
        sock = null;
        resetAuth(code === DisconnectReason.loggedOut ? 'encerrada no celular' : `${plan.reason}, código ${code ?? '-'}`);
        state.status = 'logged_out';
        state.qr = null;
        state.me = null;
        attempts = 0;
        lastOpenAt = Date.now();
        scheduleConnect(plan.delayMs);
        return;
      }
      if (plan.reason !== 'waiting_qr') {
        state.status = 'reconnecting';
        state.qr = null;
      }
      if (plan.reason === 'waiting_qr' || plan.reason === 'restart_required') attempts = 0;
      log(`conexão caiu (${code ?? 'sem código'}, ${plan.reason}, ${String(state.lastError || '').slice(0, 80)}); tentando de novo em ${(plan.delayMs / 1000).toFixed(1)}s`);
      scheduleConnect(plan.delayMs);
    }
  });
}

/** Contato -> chats (número e o @lid dele, quando a ponte já viu). */
async function chatsFor(contact) {
  if (SELF_NAMES.test(String(contact || '').trim()) && sock?.user?.id) {
    const own = phoneJid(phoneFromJid(sock.user.id));
    const lid = sock.user.lid ? `${sock.user.lid.split('@')[0].split(':')[0]}@lid` : '';
    return { jids: [own, lid].filter(Boolean), name: userName() };
  }
  const to = resolveContact(contact, { kiraContacts: kiraContacts(), synced });
  if (to.error) return { error: `${to.error}: ${contact}`, candidates: to.candidates };
  const phone = to.phone || normalizePhone(String(to.jid || '').split('@')[0]);
  const jids = new Set([to.jid, phone && phoneJid(phone)].filter(Boolean));
  for (const item of mediaStore.items) if (item.contact === to.name) jids.add(item.jid); // @lid com o mesmo nome
  for (const item of recent.items) if (item.contact === to.name) jids.add(item.jid);
  // O nome do contato do celular pode ter sido renomeado; associe o LID antigo pelo telefone salvo na Kira.
  // Assim, ao abrir pelo nome atual do WhatsApp, o histórico guardado sob o nome anterior também aparece.
  const savedAliases = new Set();
  for (const saved of kiraContacts()) {
    if (!phone || !samePhone(saved.phone || saved.number, phone)) continue;
    for (const value of [saved.name, saved.whatsapp_name, ...(Array.isArray(saved.aliases) ? saved.aliases : [])]) {
      const folded = String(value || '').trim().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase();
      if (folded) savedAliases.add(folded);
    }
  }
  if (savedAliases.size) {
    for (const item of [...mediaStore.items, ...recent.items]) {
      const folded = String(item.contact || '').trim().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase();
      if (savedAliases.has(folded) && (item.jid?.endsWith('@lid') || item.jid?.endsWith('@hosted.lid'))) jids.add(item.jid);
    }
  }
  try { // Baileys 7: o mesmo contato também tem um @lid
    const pn = phone && phoneJid(phone);
    const lid = pn && await sock?.signalRepository?.lidMapping?.getLIDForPN?.(pn);
    if (lid) jids.add(`${String(lid).split('@')[0].split(':')[0]}@lid`);
  } catch {
    // sem o mapa de lid
  }
  return { jids: [...jids], name: to.name };
}


async function target(contact) {
  // "manda pro meu número / salva na minha conversa": o chat do usuário com ele mesmo
  if (SELF_NAMES.test(String(contact || '').trim()) && sock?.user?.id) return { jid: phoneJid(phoneFromJid(sock.user.id)), name: 'Você (meu número)' };
  const found = resolveContact(contact, { kiraContacts: kiraContacts(), synced });
  if (found.error) return found;
  if (found.phone) {
    const [check] = (await sock.onWhatsApp(found.phone)) || [];
    if (!check?.exists) return { error: 'esse número não tem WhatsApp', candidates: [] };
    return { ...found, jid: check.jid || phoneJid(found.phone) };
  }
  return found;
}

async function send(contact, content, label) {
  if (state.status !== 'connected' || !sock) return [503, { success: false, message: 'WhatsApp não está conectado.' }];
  const to = await target(contact);
  if (to.error) {
    // contato ambíguo: a mensagem já traz as opções ("Pedro final 1234, Pedro final 5678")
    return [404, { success: false, message: to.candidates.length ? to.error : `${to.error}: ${contact}`, candidates: to.candidates }];
  }
  noteSentText(content?.text || content?.caption);
  remember(await sock.sendMessage(to.jid, content));
  recent.push({ id: `out-${Date.now()}`, contact: to.name, jid: to.jid, text: label, fromMe: true, timestamp: new Date().toISOString() });
  log(`enviado para ${to.name}`);
  return [200, { success: true, message: 'Mensagem enviada.', contact: to.name }];
}

/** Texto recém-enviado vale 2 min como "foi a Kira" (evita loop no chat próprio). */
function noteSentText(text) {
  if (!text) return;
  ownSentText.add(text);
  setTimeout(() => ownSentText.delete(text), 120000).unref?.();
}

/** Guarda o id do que a ponte mandou (para não confundir com o usuário respondendo pelo celular). */
function remember(sent) {
  if (!sent?.key?.id) return;
  ownSent.add(sent.key.id);
  if (ownSent.size > 500) ownSent.delete(ownSent.values().next().value);
}

/** Resposta da secretária: só no chat de quem escreveu há pouco (nunca puxa conversa com outro número). */
function wroteRecently(jid) {
  const since = Date.now() - REPLY_WINDOW_MS;
  // /kira mandado pelo próprio o usuário (fromMe) ou num grupo também libera a resposta naquele chat
  if ((commandChats.get(jid) || 0) >= since) return true;
  return recent.items.some((item) => item.jid === jid && !item.fromMe && Date.parse(item.timestamp) >= since);
}

/** "digitando..." / "gravando áudio..." enquanto a secretária prepara a resposta (só em quem escreveu há pouco). */
async function presence(jid, kind) {
  if (!jid || !wroteRecently(jid) || state.status !== 'connected' || !sock) return [403, { success: false }];
  await sock.sendPresenceUpdate(kind === 'recording' ? 'recording' : kind === 'paused' ? 'paused' : 'composing', jid);
  return [200, { success: true }];
}

/** Foto, figurinha ou áudio da Secretária (só para o chat de quem escreveu há pouco). */
async function replyMedia(jid, file, kind, caption = '') {
  if (!jid || !file) return [400, { success: false, message: 'faltou o chat ou o arquivo' }];
  if (!wroteRecently(jid)) return [403, { success: false, message: 'só respondo a quem escreveu há pouco' }];
  if (state.status !== 'connected' || !sock) return [503, { success: false, message: 'WhatsApp não está conectado.' }];
  const bad = checkFile(file);
  if (bad) return [400, { success: false, message: bad }];
  const content = kind === 'sticker' ? { sticker: { url: file } }
    : kind === 'audio' ? { audio: { url: file }, mimetype: 'audio/ogg; codecs=opus', ptt: true }
      : { image: { url: file }, caption };
  if (caption) noteSentText(caption);
  remember(await sock.sendMessage(jid, content));
  const label = kind === 'sticker' ? '[figurinha]' : kind === 'audio' ? '[áudio]' : `[foto] ${caption}`.trim();
  recent.push({ id: `out-${Date.now()}`, contact: nameFor(jid, ''), jid, text: label, fromMe: true, timestamp: new Date().toISOString() });
  log(`secretária mandou ${kind}`);
  return [200, { success: true }];
}

async function replyTo(jid, text, audio = '') {
  if (!jid || !text) return [400, { success: false, message: 'faltou o chat ou o texto' }];
  if (!wroteRecently(jid)) return [403, { success: false, message: 'só respondo a quem escreveu há pouco' }];
  if (state.status !== 'connected' || !sock) return [503, { success: false, message: 'WhatsApp não está conectado.' }];
  // áudio da Kira (.ogg Opus) vai como mensagem de voz; o texto fica só no histórico
  const bad = audio ? checkFile(audio) || (path.extname(audio).toLowerCase() === '.ogg' ? null : 'áudio precisa ser .ogg') : null;
  if (bad) return [400, { success: false, message: bad }];
  noteSentText(text);
  remember(await sock.sendMessage(jid, audio ? { audio: { url: audio }, mimetype: 'audio/ogg; codecs=opus', ptt: true } : { text }));
  const name = nameFor(jid, '');
  recent.push({ id: `out-${Date.now()}`, contact: name, jid, text, fromMe: true, timestamp: new Date().toISOString() });
  log(`secretária respondeu ${name}`);
  return [200, { success: true }];
}

function mediaContent(file, caption) {
  const kind = mediaKind(file);
  const ext = path.extname(file).slice(1).toLowerCase();
  if (kind === 'image') return { image: { url: file }, caption };
  if (kind === 'video') return { video: { url: file }, caption };
  if (kind === 'audio') return { audio: { url: file }, mimetype: AUDIO_MIME[ext] || 'audio/mpeg' };
  return { document: { url: file }, fileName: path.basename(file), mimetype: 'application/octet-stream', caption };
}

function checkFile(file) {
  if (!file || !path.isAbsolute(file)) return 'caminho do arquivo precisa ser completo';
  let info;
  try {
    info = fs.statSync(file);
  } catch {
    return 'arquivo não encontrado';
  }
  if (!info.isFile()) return 'não é um arquivo';
  if (info.size > MAX_MEDIA_BYTES) return 'arquivo maior que 64 MB';
  return null;
}

function readJson(req) {
  return new Promise((resolve, reject) => {
    let body = '';
    req.setEncoding('utf8');
    req.on('data', (chunk) => {
      body += chunk;
      if (body.length > 1_000_000) reject(new Error('corpo grande demais'));
    });
    req.on('end', () => {
      try {
        resolve(body ? JSON.parse(body) : {});
      } catch {
        reject(new Error('JSON inválido'));
      }
    });
  });
}

function reply(res, code, payload) {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(payload));
}

function statusPayload() {
  const connected = state.status === 'connected';
  return {
    connected, controller_active: Boolean(sock), state: state.status, engine: 'baileys', qr: state.qr, me: state.me,
    last_error: state.lastError, window_visible: false, window_state: 'headless',
  };
}

async function shutdown(code = 0) {
  stopping = true;
  try {
    sock?.end(undefined);
  } catch {
    // já fechado
  }
  clearTimeout(reconnectTimer);
  setTimeout(() => process.exit(code), 1200); // dá tempo de gravar as credenciais (corte no meio corrompia a sessão)
}

const routes = {
  'GET /status': async () => [200, statusPayload()],
  // O agente manda o número que achou na lista da Kira; sem ele, o nome é procurado aqui.
  'POST /send': async (body) => send(body.number || body.contact, { text: String(body.message || '') }, String(body.message || '')),
  'POST /send-media': async (body) => {
    const problem = checkFile(body.path);
    if (problem) return [400, { success: false, message: `${problem}: ${body.path}` }];
    return send(body.contact, mediaContent(body.path, String(body.caption || '')), `[${mediaKind(body.path)}] ${path.basename(body.path)}`);
  },
  'GET /messages/new': async () => [200, { messages: uiInbox.drain() }],
  'GET /messages/new/agent': async () => [200, { messages: agentInbox.drain() }],
  'GET /messages/new/secretary': async () => [200, { messages: secretaryInbox.drain() }],
  'GET /messages/new/journal': async () => [200, { messages: journalInbox.drain() }],
  'POST /reply': async (body) => (body.media
    ? replyMedia(String(body.jid || ''), String(body.media || ''), String(body.kind || 'image'), String(body.message || '').trim())
    : replyTo(String(body.jid || ''), String(body.message || '').trim(), String(body.audio || ''))),
  'POST /presence': async (body) => presence(String(body.jid || ''), String(body.kind || '')),
  'GET /messages/recent': async (_, query) => {
    const limit = query.get('all') ? 30000 : Math.min(Number(query.get('limit')) || 10, 250); // all=1: overview; chat fetches a bounded recent slice
    const wanted = query.get('contact');
    let items = recent.items;
    if (wanted) {
      const label = String(wanted).trim().toLocaleLowerCase();
      const exact = items.filter((item) => String(item.contact || '').trim().toLocaleLowerCase() === label);
      const targets = new Set(exact.map((item) => item.jid).filter(Boolean));
      const to = await chatsFor(wanted);
      if (!to.error) for (const jid of to.jids) targets.add(jid);
      else if (!exact.length) return [404, { messages: [], message: to.error, candidates: to.candidates || [] }];
      items = items.filter((item) => targets.has(item.jid) || exact.includes(item));
    }
    return [200, { messages: items.slice(-limit) }];
  },
  // arquivos recebidos de um contato (ou de todos): lista sem baixar
  'GET /media/list': async (_, query) => {
    const wanted = query.get('contact');
    let jids = null;
    let name = '';
    if (wanted) {
      const to = await chatsFor(wanted);
      if (to.error) return [404, { items: [], message: to.error, candidates: to.candidates || [] }];
      ({ jids, name } = to);
    }
    const days = Number(query.get('days')) || 0;
    const sinceMs = days ? Date.now() - days * 86400000 : 0;
    const items = mediaStore.list({ jids, sinceMs, kind: query.get('kind') || '', limit: Math.min(Number(query.get('limit')) || 30, 100) });
    return [200, { items, contact: name }];
  },
  // baixa um arquivo da lista para uma pasta do PC (o WhatsApp reenvia o arquivo se o link antigo venceu)
  'POST /media/download': async (body) => {
    const item = mediaStore.get(String(body.id || ''));
    if (!item) return [404, { success: false, message: 'arquivo não está na lista' }];
    const dir = String(body.dir || '');
    if (!dir || !path.isAbsolute(dir)) return [400, { success: false, message: 'pasta precisa ser caminho completo' }];
    if (state.status !== 'connected' || !sock) return [503, { success: false, message: 'WhatsApp não está conectado.' }];
    let buffer;
    try {
      buffer = await downloadMediaMessage(item.raw, 'buffer', {}, { logger: pino({ level: 'silent' }), reuploadRequest: sock.updateMediaMessage });
    } catch (error) {
      try { // link vencido: pede ao celular para reenviar e tenta de novo
        const fresh = await sock.updateMediaMessage(item.raw);
        mediaStore.replaceRaw(item.id, { key: fresh.key, message: fresh.message, messageTimestamp: item.raw.messageTimestamp });
        buffer = await downloadMediaMessage(fresh, 'buffer', {});
      } catch (again) {
        return [502, { success: false, message: `o WhatsApp não entregou o arquivo (${again.message || error.message})` }];
      }
    }
    fs.mkdirSync(dir, { recursive: true });
    const file = MediaStore.freePath(dir, String(body.name || '') || MediaStore.fileNameFor(item));
    fs.writeFileSync(file, buffer);
    log(`arquivo de ${item.contact} salvo`);
    return [200, { success: true, path: file, size: buffer.length, item: { ...item, raw: undefined } }];
  },
  // pede ao celular mensagens mais antigas da conversa (arquivo de ontem que a ponte não viu chegar)
  'POST /media/history': async (body) => {
    if (state.status !== 'connected' || !sock) return [503, { success: false, message: 'WhatsApp não está conectado.' }];
    const to = await chatsFor(String(body.contact || ''));
    if (to.error) return [404, { success: false, message: to.error, candidates: to.candidates || [] }];
    const anchorJid = to.jids.find((j) => mediaStore.anchors[j]);
    // sem mensagem conhecida da conversa: começa "de agora" (o celular devolve as últimas mensagens do chat)
    const anchor = anchorJid ? mediaStore.anchors[anchorJid]
      : { key: { remoteJid: to.jids.find((j) => j.endsWith('@s.whatsapp.net')) || to.jids[0], id: '', fromMe: false }, ts: Math.floor(Date.now() / 1000) };
    const before = mediaStore.items.length;
    const wait = new Promise((resolve) => {
      const done = () => { historyWaiters.delete(done); resolve(); };
      historyWaiters.add(done);
      setTimeout(done, 6000);
    });
    const { key, ts } = anchor;
    log(`pedindo histórico de ${to.name} ao celular`);
    // o celular guarda a conversa pelo número OU pelo @lid: pede pelos dois
    const count = Math.min(Number(body.count) || 50, 50);
    for (const jid of new Set([key.remoteJid, ...to.jids])) {
      await sock.fetchMessageHistory(count, { ...key, remoteJid: jid }, ts * 1000).catch((error) => log(`histórico ${jid.split('@')[1]}: ${error.message}`));
    }
    await wait;
    await new Promise((resolve) => setTimeout(resolve, 800));
    const got = mediaStore.items.length - before;
    return [200, { success: true, new_files: got, anchored: Boolean(anchorJid) }];
  },
  'GET /log': async () => [200, { log: [...logLines] }],
  'POST /logout': async () => {
    try {
      await sock?.logout();
    } catch {
      // a sessão pode já ter caído
    }
    return [200, { ok: true, state: 'logged_out' }];
  },
  'POST /shutdown': async () => {
    shutdown(0);
    return [200, { ok: true, state: 'stopped' }];
  },
};

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1');
  const route = routes[`${req.method} ${url.pathname}`];
  if (!route) return reply(res, 404, { error: 'rota não existe' });
  if (url.pathname !== '/status' && TOKEN && req.headers['x-kira-internal'] !== TOKEN) {
    return reply(res, 403, { error: 'ação interna não autorizada' });
  }
  try {
    const body = req.method === 'POST' ? await readJson(req) : {};
    const [code, payload] = await route(body, url.searchParams);
    reply(res, code, payload);
  } catch (error) {
    log(`erro em ${url.pathname}: ${error.message}`);
    reply(res, 500, { success: false, message: error.message });
  }
});

// Porta 5100: o kira_app chama /start_bridge depois de subir o processo.
const admin = http.createServer((req, res) => {
  if (req.url !== '/start_bridge') return reply(res, 404, { error: 'rota não existe' });
  reply(res, 200, { status: state.status === 'connected' ? 'already_connected' : 'started', state: state.status });
});

for (const signal of ['SIGINT', 'SIGTERM', 'SIGBREAK']) process.on(signal, () => shutdown(0));
process.on('unhandledRejection', (error) => log(`erro não tratado: ${error?.message || error}`));

// Só conecta ao WhatsApp depois de ficar com a porta: uma segunda ponte (porta ocupada) usando a mesma sessão
// derrubava a primeira (440) e podia corromper as credenciais.
server.on('error', (error) => {
  log(`porta ${PORT} indisponível (${error.code || error.message}): outra ponte já está rodando; saindo sem conectar`);
  process.exit(3);
});
admin.on('error', (error) => log(`porta ${ADMIN_PORT} indisponível (${error.code || error.message})`));
server.listen(PORT, '127.0.0.1', () => {
  log(`HTTP em 127.0.0.1:${PORT}`);
  connect().catch((error) => {
    state.status = 'error';
    state.lastError = error.message;
    log(`falha ao iniciar: ${error.message}`);
    scheduleConnect(5000);
  });
});
admin.listen(ADMIN_PORT, '127.0.0.1');
if (!TOKEN) log('aviso: KIRA_INTERNAL_TOKEN ausente; rotas abertas a qualquer processo local');


