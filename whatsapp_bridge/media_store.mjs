// Arquivos recebidos no WhatsApp (documento, foto, vídeo, áudio), guardados em disco para a Kira achar e baixar
// depois — mesmo que a ponte tenha reiniciado. Guarda a mensagem inteira (sem o arquivo): o download é feito só
// quando o usuário pede (2026-11-16: "baixa o arquivo que a Ana me mandou ontem" não achava nada).
import fs from 'node:fs';
import path from 'node:path';

import { BufferJSON } from '@whiskeysockets/baileys';

const KINDS = [
  ['documentMessage', 'documento'], ['documentWithCaptionMessage', 'documento'], ['imageMessage', 'foto'],
  ['videoMessage', 'vídeo'], ['audioMessage', 'áudio'],
];
const EXT = { foto: 'jpg', 'vídeo': 'mp4', 'áudio': 'ogg', documento: 'bin' };
const MAX_ITEMS = 1500;

/** Tira o conteúdo de mídia de dentro dos invólucros (temporária, documento com legenda). */
export function mediaOf(message) {
  let m = message?.ephemeralMessage?.message || message;
  if (m?.documentWithCaptionMessage?.message) m = m.documentWithCaptionMessage.message;
  if (!m || m.viewOnceMessage || m.viewOnceMessageV2 || m.viewOnceMessageV2Extension) return null; // visualização única: nunca
  for (const [key, kind] of KINDS) {
    if (m[key]) return { kind, key, media: m[key] };
  }
  return null;
}

export class MediaStore {
  constructor(file) {
    this.file = file;
    this.items = [];
    this.anchors = {}; // jid -> mensagem mais antiga conhecida (para pedir histórico mais velho ao celular)
    this.timer = null;
    try {
      const data = JSON.parse(fs.readFileSync(file, 'utf8'), BufferJSON.reviver);
      this.items = Array.isArray(data.items) ? data.items : [];
      this.anchors = data.anchors && typeof data.anchors === 'object' ? data.anchors : {};
    } catch {
      // primeira vez
    }
  }

  /** Toda mensagem passa aqui: guarda a âncora do chat e, se for arquivo, entra na lista. */
  note(msg, jid, contact) {
    if (!msg?.key?.id || !jid) return;
    const seconds = Number(msg.messageTimestamp?.toNumber ? msg.messageTimestamp.toNumber() : msg.messageTimestamp || 0);
    const anchor = this.anchors[jid];
    if (seconds && (!anchor || seconds < anchor.ts)) {
      this.anchors[jid] = { key: msg.key, ts: seconds };
      this.save();
    }
    const found = mediaOf(msg.message);
    if (!found || this.items.some((item) => item.id === msg.key.id)) return;
    const { kind, media } = found;
    const name = media.fileName || '';
    this.items.push({
      id: msg.key.id, jid, contact, fromMe: Boolean(msg.key.fromMe), kind,
      timestamp: new Date((seconds || Date.now() / 1000) * 1000).toISOString(),
      fileName: name, caption: media.caption || '', mimetype: media.mimetype || '', size: Number(media.fileLength || 0),
      pages: Number(media.pageCount || 0) || undefined,
      raw: { key: msg.key, message: msg.message, messageTimestamp: seconds },
    });
    this.items.sort((a, b) => a.timestamp.localeCompare(b.timestamp));
    if (this.items.length > MAX_ITEMS) this.items.splice(0, this.items.length - MAX_ITEMS);
    this.save();
  }

  list({ jids = null, sinceMs = 0, kind = '', limit = 30 } = {}) {
    return this.items
      .filter((item) => (!jids || jids.some((j) => item.jid === j || item.jid.startsWith(j)))
        && (!sinceMs || Date.parse(item.timestamp) >= sinceMs) && (!kind || item.kind === kind))
      .slice(-limit)
      .map(({ raw, ...rest }) => rest);
  }

  get(id) {
    return this.items.find((item) => item.id === id) || null;
  }

  replaceRaw(id, raw) {
    const item = this.get(id);
    if (item) {
      item.raw = raw;
      this.save();
    }
  }

  static fileNameFor(item) {
    const base = (item.fileName || '').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').trim();
    if (base) return base;
    const sub = (item.mimetype || '').split(';')[0].split('/')[1];
    const ext = sub && sub.length <= 5 ? sub.replace('jpeg', 'jpg').replace('quicktime', 'mov') : EXT[item.kind] || 'bin';
    const when = item.timestamp.slice(0, 16).replace('T', '_').replace(':', 'h');
    return `${item.kind === 'documento' ? 'arquivo' : item.kind}_${item.contact || 'whatsapp'}_${when}.${ext}`.replace(/[<>:"/\\|?*\s]+/g, '_');
  }

  /** Nome livre na pasta (não sobrescreve "arquivo.pdf": vira "arquivo (2).pdf"). */
  static freePath(dir, name) {
    const ext = path.extname(name);
    const stem = name.slice(0, name.length - ext.length);
    let candidate = path.join(dir, name);
    for (let n = 2; fs.existsSync(candidate); n += 1) candidate = path.join(dir, `${stem} (${n})${ext}`);
    return candidate;
  }

  save() {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      fs.mkdirSync(path.dirname(this.file), { recursive: true });
      fs.writeFileSync(this.file, JSON.stringify({ items: this.items, anchors: this.anchors }, BufferJSON.replacer));
    }, 1500);
  }
}
