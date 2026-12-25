// Voz no celular: a página aberta pelo portão (window.KIRA_REMOTE) entra na mesma sala de voz do PC como o participante
// "Celular" (services/phone_api.py). Ao entrar, só ouve; o botão de microfone abre a escuta e a Kira passa a ouvir o
// celular (atributo "kira.talk", agent/agent.py). A voz da Kira toca aqui só com o celular como aparelho ativo; usar o PC
// devolve a voz para lá e fecha o microfone daqui. Microfone exige o link seguro (HTTPS); ouvir funciona em qualquer link.

const STATE_EVERY_MS = 6000; // 2026-11-10: era 3 s; o app fazia ~1 consulta por segundo somando tudo
const VOICE_BEAT_MS = 30000;
const MIC_TAIL_MS = 500; // cauda ao soltar o microfone: o fim da frase não é cortado

function isAgent(participant) {
  const kind = globalThis.LivekitClient?.ParticipantKind?.AGENT;
  return Boolean(participant?.isAgent || (kind !== undefined && participant?.kind === kind) || /^agent[-_]/i.test(String(participant?.identity || '')));
}

export function createRemoteVoice({ documentRef = globalThis.document, windowRef = globalThis.window, fetchRef = globalThis.fetch } = {}) {
  const doc = documentRef;
  const win = windowRef;
  let room = null;
  let joining = null;
  let micOn = false;
  let micBusy = null; // 2026-11-10: toque repetido enquanto o mic liga não inverte o pedido (antes: liga/desliga/liga)
  let active = true;
  let beat = null;
  const audioEls = new Set();

  const button = doc.createElement('button');
  button.type = 'button';
  button.id = 'remote-mic-btn';
  button.className = 'remote-mic';
  button.setAttribute('aria-label', 'Falar com a Kira');
  const label = doc.createElement('span');
  label.className = 'remote-mic-label';
  button.append(label);
  doc.body.append(button);

  let noteSeq = 0; // muda a cada aviso: o fim do toque não apaga um aviso dado no meio dele (ex.: "link seguro")
  const note = (text) => {
    noteSeq += 1;
    label.textContent = text;
    win.setComposerStatus?.(text === 'Falar' ? '' : text);
  };

  const post = (path, body) => fetchRef(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}), cache: 'no-store',
  }).then((response) => response.json()).catch(() => ({ ok: false }));

  function render() {
    button.classList.toggle('is-on', micOn);
    button.classList.toggle('is-joining', Boolean(joining || micBusy));
    button.setAttribute('aria-pressed', micOn ? 'true' : 'false');
    if (micBusy) note(micBusy === 'on' ? 'Ligando…' : 'Desligando…');
    else if (joining) note('Conectando…');
    else note(micOn ? 'Ouvindo…' : 'Falar');
  }

  function applyOutput() {
    // Celular ativo: a voz toca aqui. PC ativo: aqui fica mudo (só a transcrição).
    audioEls.forEach((el) => { el.muted = !active; });
  }

  // Som de verdade saindo agora? (2026-12-24) O canal de voz fica sempre "tocando", mesmo em silêncio, e o orbe do celular
  // animava como se ela falasse. true/false = medido no áudio; null = não dá para medir (contexto parado).
  let meter = null;
  let loudAt = 0;
  function listenLevel(track) {
    try {
      const context = win.kiraAnalyserAudio.get();
      const node = context.createAnalyser();
      node.fftSize = 512;
      const source = context.createMediaStreamSource(new win.MediaStream([track.mediaStreamTrack]));
      source.connect(node);
      meter = { context, node, source, data: new Uint8Array(node.fftSize) };
    } catch (_) { meter = null; }
  }
  function sounding() {
    if (!room || !meter) return false;
    if (meter.context.state !== 'running') return null;
    meter.node.getByteTimeDomainData(meter.data);
    if (meter.data.some((v) => Math.abs(v - 128) > 3)) loudAt = Date.now();
    return Date.now() - loudAt < 700; // pausa entre palavras não apaga
  }

  function attach(track, participant) {
    const LK = win.LivekitClient;
    if (!LK || track.kind !== LK.Track.Kind.Audio || !isAgent(participant)) return;
    const el = track.attach();
    el.autoplay = true;
    el.dataset.kiraPhoneVoice = '1';
    el.style.display = 'none';
    doc.body.append(el);
    audioEls.add(el);
    listenLevel(track);
    win.AkiraOrbVoiceAnimator?.connectAudioSource?.(el, 'phone_voice'); // o orbe reage à fala da Kira aqui também
    applyOutput();
  }

  function subscribeAgent(publication, participant) {
    const LK = win.LivekitClient;
    if (LK && publication.kind === LK.Track.Kind.Audio && isAgent(participant)) publication.setSubscribed(true);
    wantPcCam(publication, participant);
  }

  // Webcam do PC ao vivo no celular ("deixa eu ver a webcam do PC", 2026-11-08): a tela do PC publica a câmera e o
  // celular assina só esse vídeo, num painel flutuante. Abre/fecha pelo backend (phone_rpc alvo "webcam").
  let pcCamWanted = false;
  let pcCamBox = null;
  const isPcUser = (participant) => /^user/i.test(String(participant?.identity || ''));
  function wantPcCam(publication, participant) {
    const LK = win.LivekitClient;
    if (!LK || publication.source !== LK.Track.Source.Camera || !isPcUser(participant)) return;
    publication.setSubscribed(pcCamWanted);
  }
  function showPcCam(track) {
    if (!pcCamBox) {
      pcCamBox = win.document.createElement('div');
      pcCamBox.className = 'phone-pc-webcam';
      const label = win.document.createElement('span');
      label.textContent = '● Webcam do PC';
      const close = win.document.createElement('button');
      close.type = 'button';
      close.textContent = '×';
      close.setAttribute('aria-label', 'Fechar webcam do PC');
      close.addEventListener('click', () => { win.KiraPcWebcam.hide(); post('/api/webcam/ao-vivo', { onde: 'fechar' }); });
      pcCamBox.append(label, close);
      win.document.body.appendChild(pcCamBox);
    }
    pcCamBox.querySelector('video')?.remove();
    const video = track.attach();
    video.muted = true;
    video.playsInline = true;
    pcCamBox.appendChild(video);
  }
  win.KiraPcWebcam = {
    async show() {
      if (!win.KIRA_REMOTE) return { ok: false, error: 'so_no_celular' };
      pcCamWanted = true;
      const current = await join();
      current?.remoteParticipants.forEach((p) => p.trackPublications.forEach((pub) => wantPcCam(pub, p)));
      return { ok: Boolean(current) };
    },
    hide() {
      pcCamWanted = false;
      room?.remoteParticipants.forEach((p) => p.trackPublications.forEach((pub) => wantPcCam(pub, p)));
      pcCamBox?.remove();
      pcCamBox = null;
      return { ok: true };
    },
  };

  // Tela do PC ao vivo no celular (2026-11-10): "me mostra o monitor 1/2/os dois". Imagem ao vivo (~3 por segundo)
  // pelo mesmo link do app, sem depender da sala de voz. Mesmo painel da webcam; tocar no rótulo troca o monitor.
  let pcScreenBox = null;
  const SCREEN_LABEL = { 1: 'Monitor 1', 2: 'Monitor 2', ambos: 'Monitores 1 e 2' };
  function screenImg(m, w = 1280) {
    const img = win.document.createElement('img');
    img.alt = `Tela do PC, monitor ${m}`;
    img.src = `/api/phone/pc-screen.mjpg?m=${m}&w=${w}&t=${Date.now()}`;
    return img;
  }
  // Tela cheia deitada (2026-11-11): o painel gira 90° e ocupa o celular inteiro; pinça aproxima, um dedo arrasta,
  // toque duplo volta ao tamanho normal. Não usa a tela cheia do Android (no app ela não existe para imagens).
  function openFull(m) {
    win.document.querySelector('.phone-pc-screen-full')?.remove();
    const shell = win.document.createElement('div');
    shell.className = 'phone-pc-screen-full';
    const stage = win.document.createElement('div');
    stage.className = 'pc-full-stage';
    const img = screenImg(m, 1920); // tela cheia: mais nítida para a pinça
    stage.append(img);
    const close = win.document.createElement('button');
    close.type = 'button';
    close.className = 'pc-full-close';
    close.textContent = '×';
    close.setAttribute('aria-label', 'Sair da tela cheia');
    close.addEventListener('click', () => { img.src = ''; shell.remove(); });
    shell.append(stage, close);
    win.document.body.appendChild(shell);
    // monitor em pé (o 2 do usuário): fica em pé na tela cheia; só o deitado gira (2026-11-11)
    let portrait = false;
    img.addEventListener('load', () => { portrait = img.naturalHeight > img.naturalWidth; shell.classList.toggle('is-portrait', portrait); }, { once: true });
    let scale = 1, x = 0, y = 0, start = null;
    const pts = new Map();
    const apply = () => { img.style.transform = `translate(${x}px, ${y}px) scale(${scale})`; };
    // o palco está girado 90°: o arrasto na tela vira (dy, -dx) dentro dele
    shell.addEventListener('pointerdown', (e) => { pts.set(e.pointerId, [e.clientX, e.clientY]); start = { scale, x, y, pts: new Map(pts) }; });
    shell.addEventListener('pointermove', (e) => {
      if (!pts.has(e.pointerId) || !start) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      const now = [...pts.values()], was = [...start.pts.values()];
      if (now.length >= 2 && was.length >= 2) {
        const d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
        scale = Math.min(5, Math.max(1, start.scale * d(now[0], now[1]) / Math.max(1, d(was[0], was[1]))));
      } else if (now.length === 1 && was.length >= 1 && scale > 1) {
        if (portrait) { x = start.x + (now[0][0] - was[0][0]); y = start.y + (now[0][1] - was[0][1]); }
        else { x = start.x + (now[0][1] - was[0][1]); y = start.y - (now[0][0] - was[0][0]); }
      }
      apply();
    });
    const up = (e) => { pts.delete(e.pointerId); start = pts.size ? { scale, x, y, pts: new Map(pts) } : null; };
    shell.addEventListener('pointerup', up);
    shell.addEventListener('pointercancel', up);
    img.addEventListener('dblclick', () => { scale = 1; x = 0; y = 0; apply(); });
  }

  win.KiraPcScreen = {
    show(args = {}) {
      if (!win.KIRA_REMOTE) return { ok: false, error: 'so_no_celular' };
      const which = ['1', '2', 'ambos'].includes(String(args.monitor)) ? String(args.monitor) : '1';
      win.KiraPcScreen.hide();
      pcScreenBox = win.document.createElement('div');
      pcScreenBox.className = 'phone-pc-webcam is-screen';
      const label = win.document.createElement('span');
      label.textContent = `● ${SCREEN_LABEL[which]} · tocar troca`;
      label.addEventListener('click', () => win.KiraPcScreen.show({ monitor: which === '1' ? '2' : which === '2' ? 'ambos' : '1' }));
      const close = win.document.createElement('button');
      close.type = 'button';
      close.textContent = '×';
      close.setAttribute('aria-label', 'Fechar tela do PC');
      close.addEventListener('click', () => win.KiraPcScreen.hide());
      const full = win.document.createElement('button');
      full.type = 'button';
      full.className = 'pc-full-btn';
      full.textContent = '⤢';
      full.setAttribute('aria-label', 'Tela cheia deitada');
      full.addEventListener('click', () => openFull(which === 'ambos' ? '1' : which));
      const imgs = which === 'ambos' ? [screenImg(1), screenImg(2)] : [screenImg(which)];
      imgs.forEach((img, i) => img.addEventListener('dblclick', () => openFull(which === 'ambos' ? String(i + 1) : which)));
      pcScreenBox.append(label, full, close, ...imgs);
      win.document.body.appendChild(pcScreenBox);
      return { ok: true, monitor: which };
    },
    hide() {
      win.document.querySelector('.phone-pc-screen-full')?.remove();
      pcScreenBox?.querySelectorAll('img').forEach((img) => { img.src = ''; }); // fecha a transmissão no PC
      pcScreenBox?.remove();
      pcScreenBox = null;
      return { ok: true };
    },
  };

  async function join() {
    if (room) return room;
    if (joining) return joining;
    const LK = win.LivekitClient;
    if (!LK?.Room) {
      note('Voz indisponível neste navegador.');
      return null;
    }
    joining = (async () => {
      render();
      const access = await post('/api/phone/voice/join');
      if (!access?.ok) {
        note(access?.error || 'A voz pelo celular não abriu agora.');
        return null;
      }
      const next = new LK.Room({ adaptiveStream: true, dynacast: true });
      next.on(LK.RoomEvent.TrackPublished, subscribeAgent);
      next.on(LK.RoomEvent.TrackSubscribed, (track, publication, participant) => {
        if (track.kind === 'video' && pcCamWanted && isPcUser(participant)) { showPcCam(track); return; }
        attach(track, participant);
      });
      // a fala da Kira, trecho a trecho: o painel de imagens troca de foto conforme ela conta (no PC isto vem do
      // index.html; no celular faltava e a história ficava presa na 1ª imagem)
      next.on(LK.RoomEvent.TranscriptionReceived, (segments, participant) => {
        if (!isAgent(participant)) return;
        (segments || []).forEach((seg) => seg?.text && win.dispatchEvent(new win.CustomEvent('kira:spoken', { detail: { id: String(seg.id || ''), text: String(seg.text), final: Boolean(seg.final) } })));
      });
      next.on(LK.RoomEvent.TrackUnsubscribed, (track) => track.detach().forEach((el) => { audioEls.delete(el); el.remove(); }));
      // o próprio celular parou a tela (aviso do sistema): a Kira deixa de ver
      next.on(LK.RoomEvent.LocalTrackUnpublished, (publication) => {
        const source = publication?.source;
        if ((seeing === 'screen' && source === LK.Track.Source.ScreenShare) || (seeing === 'camera' && source === LK.Track.Source.Camera)) {
          seeing = null;
          showPreview();
          post('/api/phone/vision', { on: false });
        }
      });
      // "acordando" no celular também (index.html define window.KiraSetWaking; agent.py publica kira.waking)
      next.on(LK.RoomEvent.ParticipantAttributesChanged, (changed) => {
        if (changed && Object.prototype.hasOwnProperty.call(changed, 'kira.waking')) win.KiraSetWaking?.(String(changed['kira.waking']) === '1');
      });
      next.on(LK.RoomEvent.Disconnected, () => {
        win.KiraSetWaking?.(false);
        room = null;
        micOn = false;
        seeing = null;
        showPreview();
        render();
      });
      await next.connect(access.url, access.token, { autoSubscribe: false });
      next.remoteParticipants.forEach((participant) => participant.trackPublications.forEach((publication) => subscribeAgent(publication, participant)));
      room = next;
      try { await next.startAudio(); } catch (_) { /* sem toque ainda: o próximo toque libera o som */ }
      return next;
    })().catch(() => {
      note('A voz pelo celular não abriu agora.');
      return null;
    }).finally(() => {
      joining = null;
      render();
    });
    return joining;
  }

  async function setMic(on) {
    if (micBusy) return; // já está ligando/desligando: o toque extra não desfaz o anterior
    micBusy = on ? 'on' : 'off';
    render(); // resposta visual no mesmo toque
    const seq = noteSeq;
    let warned = false;
    try { await setMicNow(on); } finally {
      warned = noteSeq !== seq && !['Falar', 'Ouvindo…', 'Conectando…', 'Ligando…', 'Desligando…'].includes(label.textContent);
      micBusy = null;
      if (warned) button.classList.toggle('is-joining', false); else render();
    }
  }

  async function setMicNow(on) {
    if (on && !win.isSecureContext) {
      note('Microfone só pelo link seguro (https). Escreva ou abra pelo link fixo.');
      return;
    }
    const current = await join();
    if (!current) return;
    try { await current.startAudio(); } catch (_) { /* segue */ }
    // Soltar o botão no fim da palavra cortava a última sílaba: o microfone fica aberto mais meio segundo (2026-11-06).
    if (!on) await new Promise((resolve) => (typeof win.setTimeout === "function" ? win.setTimeout(resolve, MIC_TAIL_MS) : setTimeout(resolve, MIC_TAIL_MS)));
    try {
      // 2026-11-10: o áudio do celular chegava tão ruim que o Gemini "ouvia" romeno e russo. Agora: voz limpa
      // (cancelamento de eco, redução de ruído, ganho automático, mono 48 kHz), sem DTX (cortava o início das palavras)
      // e com mais qualidade. E o aviso "estou falando" vai ANTES do microfone: o agente troca para o celular a tempo
      // de ouvir a primeira palavra.
      if (on) await current.localParticipant.setAttributes({ 'kira.talk': '1' });
      const LKc = win.LivekitClient;
      await current.localParticipant.setMicrophoneEnabled(on, on ? {
        echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1, sampleRate: 48000,
      } : undefined, on ? { dtx: false, red: true, audioPreset: LKc?.AudioPresets?.music || undefined } : undefined);
      if (!on) await current.localParticipant.setAttributes({ 'kira.talk': '0' });
    } catch (_) {
      note('Não consegui abrir o microfone. Confira a permissão do navegador.');
      return;
    }
    micOn = on;
    if (on) {
      active = true;
      applyOutput();
    }
    win.clearInterval(beat);
    beat = on ? win.setInterval(() => post('/api/phone/voice', { on: true }), VOICE_BEAT_MS) : null;
    post('/api/phone/voice', { on });
    render();
  }

  // Câmera e tela do celular: publicadas na sala de voz, a Kira passa a ver (o agente pega o vídeo de quem publicar).
  // Uma prévia pequena no canto mostra o que ela está vendo, com trocar câmera e parar.
  let seeing = null; // 'camera' | 'screen' | null
  let facing = 'environment';
  const preview = doc.createElement('div');
  preview.className = 'remote-eye';
  preview.hidden = true;
  const video = doc.createElement('video');
  video.muted = true;
  video.playsInline = true;
  video.autoplay = true;
  video.setAttribute('playsinline', '');
  const eyeLabel = doc.createElement('span');
  eyeLabel.className = 'remote-eye-label';
  const flip = doc.createElement('button');
  flip.type = 'button';
  flip.className = 'remote-eye-flip';
  flip.setAttribute('aria-label', 'Trocar câmera');
  flip.addEventListener('click', () => flipCamera());
  const stop = doc.createElement('button');
  stop.type = 'button';
  stop.className = 'remote-eye-stop';
  stop.setAttribute('aria-label', 'Parar: a Kira deixa de ver');
  stop.textContent = '✕';
  stop.addEventListener('click', () => setVision(null));
  preview.append(video, eyeLabel, flip, stop);
  doc.body.append(preview);

  function showPreview() {
    const LK = win.LivekitClient;
    const source = seeing === 'screen' ? LK?.Track?.Source?.ScreenShare : LK?.Track?.Source?.Camera;
    const track = seeing && room?.localParticipant?.getTrackPublication?.(source)?.track;
    preview.hidden = !track;
    preview.classList.toggle('is-screen', seeing === 'screen');
    eyeLabel.textContent = seeing === 'screen' ? 'Kira vendo a tela' : 'Kira vendo';
    if (track) track.attach(video);
  }

  async function setVision(next) {
    const want = next === 'camera' || next === 'screen' ? next : null;
    if (want && !win.isSecureContext) {
      note('Câmera e tela só pelo link seguro (https).');
      return { ok: false };
    }
    // App Android: o navegador do app não compartilha tela; o app captura (ScreenService) e as imagens viram vídeo
    // de "compartilhar tela" na sala, igual ao do navegador (2026-11-08)
    const nativeScreen = Boolean(win.KiraAndroid?.startScreenShare);
    if (want === 'screen' && nativeScreen) return startNativeScreen();
    if (seeing === 'screen' && nativeTrack) await stopNativeScreen();
    if (want === 'screen' && !win.navigator?.mediaDevices?.getDisplayMedia) {
      note('Este celular não deixa o navegador compartilhar a tela. Use a câmera, ou o PC para mostrar a tela.');
      return { ok: false, error: 'screen_unsupported' };
    }
    const current = await join();
    if (!current) return { ok: false };
    const local = current.localParticipant;
    try {
      if (seeing === 'camera' && want !== 'camera') await local.setCameraEnabled(false);
      if (seeing === 'screen' && want !== 'screen') await local.setScreenShareEnabled(false);
      if (want === 'camera') await local.setCameraEnabled(true, { facingMode: facing, resolution: { width: 1280, height: 720 } });
      if (want === 'screen') await local.setScreenShareEnabled(true, { audio: false });
    } catch (_) {
      note(want === 'screen' ? 'Não consegui compartilhar a tela daqui.' : 'Não consegui abrir a câmera. Confira a permissão do navegador.');
      seeing = null;
      showPreview();
      post('/api/phone/vision', { on: false });
      return { ok: false };
    }
    seeing = want;
    showPreview();
    await post('/api/phone/vision', { on: Boolean(want), source: want || 'camera' });
    note(want ? (want === 'screen' ? 'A Kira está vendo a tela do celular.' : 'A Kira está vendo pela câmera.') : 'Falar');
    win.dispatchEvent?.(new win.CustomEvent('kira:phone-vision', { detail: { seeing } }));
    return { ok: true, seeing };
  }

  let nativeTrack = null;
  let nativeCanvas = null;
  async function startNativeScreen() {
    const current = await join();
    if (!current) return { ok: false };
    const LK = win.LivekitClient;
    if (seeing === 'camera') { try { await current.localParticipant.setCameraEnabled(false); } catch (_) { /* segue */ } }
    nativeCanvas = nativeCanvas || win.document.createElement('canvas');
    const ctx = nativeCanvas.getContext('2d');
    const img = new win.Image();
    let first = true;
    win.KiraScreenFrame = (b64) => {
      img.onload = async () => {
        if (nativeCanvas.width !== img.width) { nativeCanvas.width = img.width; nativeCanvas.height = img.height; }
        ctx.drawImage(img, 0, 0);
        if (first) {
          first = false;
          const stream = nativeCanvas.captureStream(2);
          nativeTrack = new LK.LocalVideoTrack(stream.getVideoTracks()[0]);
          await current.localParticipant.publishTrack(nativeTrack, { source: LK.Track.Source.ScreenShare, name: 'tela-do-celular' });
          seeing = 'screen';
          showPreview();
          await post('/api/phone/vision', { on: true, source: 'screen' });
          note('A Kira está vendo a tela do celular.');
          win.dispatchEvent?.(new win.CustomEvent('kira:phone-vision', { detail: { seeing } }));
        }
      };
      img.src = `data:image/jpeg;base64,${b64}`;
    };
    win.KiraScreenStopped = () => { stopNativeScreen(); };
    note('Toque em "Começar agora" para a Kira ver a tela.');
    win.KiraAndroid.startScreenShare();
    return { ok: true, seeing: 'screen' };
  }

  async function stopNativeScreen() {
    try { win.KiraAndroid?.stopScreenShare?.(); } catch (_) { /* já parou */ }
    if (nativeTrack && room) { try { await room.localParticipant.unpublishTrack(nativeTrack); } catch (_) { /* já saiu */ } }
    try { nativeTrack?.stop(); } catch (_) { /* ok */ }
    nativeTrack = null;
    if (seeing === 'screen') {
      seeing = null;
      showPreview();
      post('/api/phone/vision', { on: false });
      win.dispatchEvent?.(new win.CustomEvent('kira:phone-vision', { detail: { seeing } }));
    }
  }

  async function flipCamera() {
    if (seeing !== 'camera' || !room) return;
    facing = facing === 'environment' ? 'user' : 'environment';
    const LK = win.LivekitClient;
    const track = room.localParticipant.getTrackPublication?.(LK?.Track?.Source?.Camera)?.track;
    try { await track?.restartTrack?.({ facingMode: facing }); } catch (_) { note('Não consegui trocar a câmera.'); }
    showPreview();
  }

  async function poll() {
    if (win.document?.hidden && !micOn) return; // app em segundo plano: não fica perguntando
    try {
      const response = await fetchRef('/api/phone/state', { cache: 'no-store' });
      const state = await response.json();
      active = state?.device === 'celular';
      applyOutput();
      if (!active && micOn) setMic(false); // o usuário voltou para o PC
      if (!active && seeing) setVision(null);
    } catch (_) { /* sem rede por um instante: tenta de novo */ }
  }

  button.addEventListener('click', () => setMic(!micOn));
  win.setInterval(poll, STATE_EVERY_MS);
  if (/KiraApp/i.test(String(win.navigator?.userAgent || ''))) win.setTimeout?.(() => { join(); }, 300);
  render();
  return { join, sounding, setMic, setVision, flipCamera, poll, get micOn() { return micOn; }, get active() { return active; }, get seeing() { return seeing; } };
}

if (globalThis.window?.KIRA_REMOTE && globalThis.document?.body && !globalThis.window.KiraRemoteVoice) {
  globalThis.window.KiraRemoteVoice = createRemoteVoice();
}

// Botões da notificação fixa do app (2026-11-15): o Android chama KiraNativeControl('mic'|'camera'|'foto'|'tela').
// "Foto": a câmera traseira liga alguns segundos para a Kira ver e desliga sozinha.
if (globalThis.window && !globalThis.window.KiraNativeControl) {
  globalThis.window.KiraNativeControl = (what) => {
    const v = globalThis.window.KiraRemoteVoice;
    if (!v) return false;
    if (what === 'mic') v.setMic(!v.micOn);
    else if (what === 'camera') v.setVision(v.seeing === 'camera' ? null : 'camera');
    else if (what === 'tela') v.setVision(v.seeing === 'screen' ? null : 'screen');
    else if (what === 'foto') {
      Promise.resolve(v.setVision('camera')).then(() => setTimeout(() => { if (v.seeing === 'camera') v.setVision(null); }, 8000));
    } else return false;
    return true;
  };
}
