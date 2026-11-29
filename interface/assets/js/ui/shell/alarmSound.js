const DEFAULT_ALARM_MS = 60_000;
const VOLUME_KEY = 'kiraAlarmVolume'; // aba Áudio, "Avisos sonoros": 0-200 (%)
const STYLE_KEY = 'kiraAlarmStyle'; // 2026-11-26: som escolhido (o mesmo para lembrete e alarme)

// Cada estilo = notas { f: Hz, t: início (s), d: duração (s), w: forma, v: volume, to: Hz final (deslize) }; every = repetição do alarme (ms)
export const ALARM_STYLES = {
  classico: { label: 'Clássico', every: 1800, notes: [{ f: 740, t: 0, d: 0.2 }, { f: 1040, t: 0.26, d: 0.22 }] },
  suave: { label: 'Suave', every: 2600, notes: [{ f: 523, t: 0, d: 0.5 }, { f: 659, t: 0.18, d: 0.5 }, { f: 784, t: 0.36, d: 0.7 }] },
  sino: { label: 'Sino', every: 2400, notes: [{ f: 880, t: 0, d: 1.4, w: 'triangle' }, { f: 1760, t: 0, d: 0.9, v: 0.4 }, { f: 2637, t: 0, d: 0.5, v: 0.2 }] },
  digital: { label: 'Digital', every: 1200, notes: [0, 0.14, 0.28, 0.42].map((t) => ({ f: 2000, t, d: 0.08, w: 'square', v: 0.45 })) },
  despertador: { label: 'Despertador', every: 900, notes: Array.from({ length: 8 }, (_, i) => ({ f: i % 2 ? 1250 : 1150, t: i * 0.07, d: 0.06, w: 'square', v: 0.5 })) },
  marimba: { label: 'Marimba', every: 2200, notes: [{ f: 784, t: 0, d: 0.25 }, { f: 988, t: 0.15, d: 0.25 }, { f: 1175, t: 0.3, d: 0.25 }, { f: 988, t: 0.45, d: 0.35 }].map((n) => ({ ...n, w: 'triangle' })) },
  sonar: { label: 'Sonar', every: 2500, notes: [{ f: 1320, t: 0, d: 1.6, v: 0.8 }] },
  subindo: { label: 'Subindo', every: 2000, notes: [523, 659, 784, 1047, 1319].map((f, i) => ({ f, t: i * 0.11, d: 0.16 })) },
  sirene: { label: 'Sirene suave', every: 1800, notes: [{ f: 600, to: 1100, t: 0, d: 0.7, w: 'triangle' }, { f: 1100, to: 600, t: 0.7, d: 0.7, w: 'triangle' }] },
  gotas: { label: 'Gotas', every: 2300, notes: [{ f: 1800, to: 900, t: 0, d: 0.12 }, { f: 1600, to: 800, t: 0.35, d: 0.12 }, { f: 2000, to: 1000, t: 0.6, d: 0.12 }] },
};

function currentStyle(windowRef) {
  try {
    const name = windowRef?.localStorage?.getItem(STYLE_KEY) || 'classico';
    return ALARM_STYLES[name] || ALARM_STYLES.classico;
  } catch (_) {
    return ALARM_STYLES.classico;
  }
}

function volumeFactor(windowRef) {
  try {
    const raw = windowRef?.localStorage?.getItem(VOLUME_KEY);
    const value = raw == null ? 100 : Number(raw);
    return Number.isFinite(value) ? Math.max(0, Math.min(200, value)) / 100 : 1;
  } catch (_) {
    return 1;
  }
}

function getAudioContext(windowRef) {
  const AudioContextRef = windowRef?.AudioContext || windowRef?.webkitAudioContext;
  if (!AudioContextRef) return null;
  try { return new AudioContextRef(); } catch (_) { return null; }
}

export class AlarmSound {
  constructor({ windowRef = globalThis.window, logger = globalThis.console } = {}) {
    this.window = windowRef;
    this.logger = logger;
    this.context = null;
    this.timer = null;
    this.stopTimer = null;
  }

  ensureContext() {
    if (!this.context) this.context = getAudioContext(this.window);
    return this.context;
  }

  async resume() {
    const context = this.ensureContext();
    if (!context) return false;
    try {
      if (context.state === 'suspended') await context.resume();
      return context.state === 'running';
    } catch (error) {
      this.logger?.debug?.('[Kira] som de lembrete indisponível', error);
      return false;
    }
  }

  async beep({ frequency = 880, duration = 0.18, volume = 0.035, wave = 'sine', delay = 0, to = 0 } = {}) {
    const level = volume * volumeFactor(this.window);
    if (level <= 0) return true; // avisos sonoros no zero: silêncio
    const context = this.ensureContext();
    if (!context || !(await this.resume())) return false;
    try {
      const oscillator = context.createOscillator();
      const gain = context.createGain();
      const now = context.currentTime + delay;
      oscillator.type = wave;
      oscillator.frequency.setValueAtTime(frequency, now);
      if (to) oscillator.frequency.exponentialRampToValueAtTime(to, now + duration);
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(Math.max(level, 0.001), now + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
      oscillator.connect(gain);
      gain.connect(context.destination);
      // Contexto parado fica renderizando silêncio sem parar (CPU): suspende quando o último bipe acaba.
      this.pending = (this.pending || 0) + 1;
      oscillator.onended = () => {
        this.pending -= 1;
        if (!this.pending && this.timer == null) context.suspend?.().catch?.(() => {});
      };
      oscillator.start(now);
      oscillator.stop(now + duration + 0.03);
      return true;
    } catch (error) {
      this.logger?.debug?.('[Kira] falha ao emitir som de lembrete', error);
      return false;
    }
  }

  async playStyle(style = currentStyle(this.window), base = 0.045) {
    const done = await Promise.all(style.notes.map((n) => this.beep({ frequency: n.f, duration: n.d, volume: base * (n.v ?? 1), wave: n.w || 'sine', delay: n.t || 0, to: n.to || 0 })));
    return done.every(Boolean);
  }

  playReminder() {
    // lembrete = o som escolhido uma vez (o alarme repete)
    return this.playStyle(currentStyle(this.window), 0.04);
  }

  startAlarm(maxMs = DEFAULT_ALARM_MS) {
    this.stop();
    const style = currentStyle(this.window);
    const play = () => this.playStyle(style, 0.045);
    play();
    const setIntervalRef = this.window?.setInterval || setInterval;
    this.timer = setIntervalRef(play, style.every || 1800);
    const setTimeoutRef = this.window?.setTimeout || setTimeout;
    this.stopTimer = setTimeoutRef(() => this.stop(), Math.min(Math.max(maxMs, 1000), DEFAULT_ALARM_MS));
  }

  stop() {
    if (this.timer != null) (this.window?.clearInterval || clearInterval)(this.timer);
    if (this.stopTimer != null) (this.window?.clearTimeout || clearTimeout)(this.stopTimer);
    this.timer = null;
    this.stopTimer = null;
  }
}

export default AlarmSound;
