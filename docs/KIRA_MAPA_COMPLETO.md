# 🧠 KIRA V8 — Mapa Completo (para devs)

> Documento de onboarding. Descreve **o que a Kira é**, **a arquitetura**, **cada parte do código**, **o que ela faz hoje**, e a **stack** (LiveKit, Gemini, env, bridges). Última revisão: 2026-06.

---

## 1. O que é a Kira

Kira é uma **assistente pessoal de voz para Windows desktop**, conversacional e proativa, que:
- Conversa por **voz em tempo real** (full-duplex) e por **texto**.
- **Age no computador**: abre programas, controla volume/energia, gerencia arquivos, toca música.
- **Envia/lê WhatsApp**, cria **lembretes/agenda**, gera **documentos/artefatos** (via Manus AI), preenche formulários, monitora a tela (visão), e responde com **personalidade** (humor, sarcasmo, tom adaptável).
- Tem **memória** de longo prazo (mem0 + local) e **contexto** da conversa.

A "cara" da Kira é uma **interface web** (esfera/orb animada) servida localmente; o cérebro é um **modelo Gemini Live** (áudio nativo) orquestrado por um pipeline de voz próprio.

---

## 2. Arquitetura (visão geral)

A Kira roda como **2 processos Python principais** + **3 serviços externos**:

```
┌─────────────────────────────────────────────────────────────────────┐
│  NAVEGADOR / UI  (interface/index.html — esfera, chat, abas)          │
│        ↑ HTTP :3000          ↑ LiveKit (voz/dados) :7880              │
└────────┼────────────────────────┼───────────────────────────────────┘
         │                        │
┌────────┴───────────┐   ┌────────┴───────────────────────────────────┐
│  HOST: kira_app.py │   │  AGENTE: agent/agent.py                     │
│  (FastAPI :3000)   │   │  (LiveKit Worker = "cérebro" de voz)        │
│  - serve a UI      │◄─►│  - conecta no Gemini Live (áudio nativo)    │
│  - /api/chat/send  │   │  - pipeline de voz (speech_pipeline)        │
│  - boot/lifecycle  │   │  - roteamento de comandos + tools           │
│  - sobe LiveKit    │   │  - Assistant (core/assistant.py) = tools    │
│  - sobe os bridges │   └─────────┬──────────────────────────────────┘
└──────┬─────────────┘             │ chama serviços externos
       │ supervisiona              │
   ┌───┴──────────────┬────────────┴──────────┬──────────────────────┐
   ▼                  ▼                        ▼                      ▼
┌──────────┐   ┌─────────────────┐   ┌──────────────────┐   ┌──────────────┐
│ LiveKit  │   │ WhatsApp Agent  │   │ Browser Agent    │   │ Gemini API   │
│ server   │   │ (bridge :5050)  │   │ (externo :5120)  │   │ (nuvem)      │
│ :7880    │   │ Playwright/     │   │ Playwright/      │   │ + Mem0       │
│          │   │ Chromium → WA   │   │ Chromium         │   │ + Manus AI   │
│          │   │ Web (kira_sess) │   │                  │   │              │
└──────────┘   └─────────────────┘   └──────────────────┘   └──────────────┘
```

### Os dois mundos
- **HOST (`kira_app.py`, ~14.5k linhas):** servidor FastAPI na **porta 3000**. Serve a UI, orquestra o **boot** (sobe LiveKit, sobe o agente, sobe os bridges), expõe APIs (`/api/chat/send`, `/api/whatsapp/*`, `/api/browser/*`, status, telemetria), e **supervisiona o ciclo de vida** de tudo (healthchecks, restart, economy mode).
- **AGENTE (`agent/agent.py`, ~9.5k linhas):** é um **LiveKit Worker**. Conecta na sala LiveKit, recebe áudio do microfone (e texto via data channel), fala com o **Gemini Live**, roda o **pipeline de voz** e o **roteador de comandos**, e expõe as **tools** (capacidades) que o Gemini chama. O "cérebro de tools" é o `agent/core/assistant.py`.

### Como voz e texto fluem
- **Voz:** microfone → LiveKit → agente → Gemini Live → resposta em áudio → LiveKit → alto-falante. A transcrição (texto) é publicada junto.
- **Texto digitado:** a UI manda pelo **data channel do LiveKit** pro agente (mesmo fluxo da voz → resposta falada). Há também um endpoint legado `/api/chat/send` no host (texto-puro, sem voz) usado em fallback.

---

## 3. Stack técnica

| Camada | Tecnologia |
|---|---|
| Linguagem | **Python 3.12.9** (roda do venv `agent/venv`) |
| Web/host | **FastAPI + Uvicorn** (porta 3000) |
| Voz tempo-real | **LiveKit** (Agents framework) — multi-cloud com fallback local (`ws://127.0.0.1:7880`) |
| Cérebro/IA | **Gemini Live** — modelo `gemini-2.5-flash-native-audio-preview` (áudio nativo, full-duplex) |
| Memória | **Mem0** (nuvem) + fallback **memória local** (`configs/memory/`) |
| Criação de artefatos | **Manus AI** (`api.manus.ai`) — documentos, tarefas longas |
| WhatsApp | **Playwright + Chromium** dirigindo o **WhatsApp Web** (bridge própria) |
| Navegador | **Playwright + Chromium** (Browser Agent externo) |
| Visão | **DXcam** (captura de tela) + **OmniParser** (mapeia elementos da UI) — desligado por padrão |
| Áudio (PC) | **pycaw + comtypes** (volume), **pyautogui/pywinauto** (teclado/mouse/programas) |
| UI | HTML/JS único (`interface/index.html`) — esfera animada, chat, abas |

**Multi-chave / resiliência:** tanto LiveKit (3 contas cloud + local) quanto Gemini (4 chaves) têm **rotação automática** — se uma falha/estoura quota, troca pra próxima. Há um **Economy Mode** que coloca o Gemini em standby quando ocioso pra economizar quota.

---

## 4. Estrutura de pastas

```
Kira V8/
├── kira_app.py                ← HOST (FastAPI :3000, boot, lifecycle, APIs)   [14.5k linhas]
├── boot_manager.py            ← orquestração de fases de boot
├── Kira.bat                   ← entrypoint (sobe tudo)
├── .env                       ← TODAS as chaves/config (ver seção 8)
│
├── agent/                     ← O AGENTE DE VOZ (cérebro)
│   ├── agent.py               ← LiveKit Worker, roteamento, pipeline   [9.5k linhas]
│   ├── prompts.py             ← prompts do sistema (personalidade, regras, WhatsApp)  [1.1k]
│   ├── venv/                  ← Python 3.12.9 + deps (É ESTE QUE RODA)
│   ├── core/                  ← cérebro: assistant + gates + engines (40 arquivos)
│   ├── runtime/               ← pipeline de voz (60 arquivos)
│   ├── kira_tools/            ← as CAPACIDADES (tools do Gemini)
│   ├── integrations/          ← WhatsApp, Manus, Gemini contextual
│   ├── services/              ← serviços do agente (agenda persistente, etc.)
│   ├── memory/                ← memória local
│   └── bootstrap/             ← cache/boot do agente
│
├── services/                  ← serviços do HOST (70 arquivos): mem0, whatsapp_data,
│                                 economy mode, system vitals, music, browser supervisor...
├── WhatsApp Agent/            ← BRIDGE do WhatsApp (Playwright → WA Web + sessão logada)
├── interface/                 ← UI (index.html — esfera, chat, abas)
├── livekit/                   ← binário/config do servidor LiveKit local
├── configs/                   ← JSONs de config (contatos, runtime whatsapp, memória...)
├── reminders/ + agent/reminders/ ← agendador de lembretes
├── runtime/                   ← perfis de browser, estado em disco
├── logs/ + logs_whatsapp/     ← logs de sessão + log do bridge
├── docs/                      ← documentação (este arquivo)
└── tools/ scripts/ tests/     ← utilitários, scripts, testes
```

---

## 5. Arquivos principais (o que cada um faz)

### Host
| Arquivo | O que faz |
|---|---|
| `kira_app.py` | **Servidor FastAPI (:3000).** Serve a UI; orquestra o boot (sobe LiveKit → agente → bridges); expõe `/api/chat/send`, `/api/whatsapp/*`, `/api/browser/*`, `/api/voice/status`, telemetria; **supervisiona** healthchecks, restarts, economy mode, autostart dos bridges. |
| `boot_manager.py` | Máquina de fases do boot (LIVEKIT_STARTING → READY → FUNCTIONAL_READY). |
| `Kira.bat` | Inicia tudo (host + dependências). |

### Agente (voz/cérebro)
| Arquivo | O que faz |
|---|---|
| `agent/agent.py` | **LiveKit Worker.** Conecta na sala, recebe áudio/texto, fala com Gemini Live, roda o **roteador de comandos** (gates: safety, ui_panel, volume, whatsapp, browser, creation_task...), dispara as tools, gerencia turnos. |
| `agent/core/assistant.py` | **O "Assistant" — onde vivem as TOOLS e a lógica de domínio.** Mixin gigante com WhatsApp, agenda, arquivos, perfil, etc. É o `self` que o Gemini usa. |
| `agent/prompts.py` | `AGENT_INSTRUCTION` + `SESSION_INSTRUCTION`: personalidade da Kira, regras de conduta, regras de WhatsApp/perspectiva, formatação. |
| `agent/runtime/speech_pipeline.py` | **Pipeline de voz (~12k linhas).** Recebe o áudio do Gemini, gerencia fala (VoiceOutput), acks de tool, anti-truncamento, fallback degradado. O coração da voz. |
| `agent/core/realtime.py` | Conexão **Gemini Live** (realtime): conectar, reconectar, rotação de chave, degradação. |

### Núcleo de roteamento e personalidade (`agent/core/`)
- **Roteamento:** `command_router.py`, `command_intent.py`, `command_interceptor.py`, `local_command_gate.py`, `local_command_executor.py`, `safety_gate.py`, `ui_panel_commands.py`, `music_command_gate.py`, `screenshot_command_gate.py`.
- **Personalidade:** `personality.py`, `personality_response.py`, `humor_engine.py`, `sarcasm_engine.py`, `tone_engine.py`, `naturalness_engine.py`, `context_classifier.py`.
- **Proatividade:** `proactive_engine.py`, `social_proactivity_engine.py` (a Kira fala sozinha quando faz sentido).
- **WhatsApp (V9):** `whatsapp/` (ver seção 6), + `whatsapp_context.py`, `whatsapp_contact_autocorrect.py`, `whatsapp_outbound.py`.
- **Pendências/estado:** `pending_store.py`, `pending_system.py`, `operational_safety_net.py`.
- **Manus/artefatos:** `creation_task_commands.py`, `manus_action_commands.py`, `artifact_commands.py`.

### Pipeline de voz (`agent/runtime/`) — os 60 módulos, principais:
- **Saída de voz:** `speech_pipeline.py`, `voice_output_manager.py`, `voice_state_machine.py`, `speech_queue.py`, `audio_confirmation.py`.
- **Watchdogs/saúde:** `voice_watchdog.py`, `voice_health_probe.py`, `voice_sync_recovery.py`, `visual_watchdog.py`, `heartbeat.py`.
- **Entrada/turnos:** `turn_coordinator.py`, `voice_turn_admission.py`, `voice_activity_detector.py`, `event_handlers.py` (recebe texto digitado via data channel), `transcript_filter.py`, `transcript_normalizer.py`.
- **Gemini:** `gemini_economy_control.py`, `gemini_interceptor.py`, `gemini_output_filter.py`, `gemini_preventive_rotation.py`.
- **Áudio:** `audio_runtime.py`, `audio_denoiser.py`, `audio_enhancer.py`, `voice_recorder.py`.
- **Identificação de voz:** `voice_identifier.py` / `voice_identifier_v2.py` (quem está falando).
- **Boot/infra:** `session_start.py`, `startup.py`, `process_tracker.py`, `livekit_debug.py`.

### Libs de domínio (raiz, importadas pelo assistant)
`budget_planner.py` (orçamento), `daily_memory.py` (memória do dia), `document_builder.py` (documentos), `file_editor.py` + `file_manager.py` (arquivos), `smart_form_filler.py` (formulários), `visual_watchers.py` + `watcher.py` (monitoramento), `user_visible_output.py` (sanitização do que a Kira fala), `resilience.py`.

---

## 6. Subsistemas (o que a Kira faz hoje)

### 🎙️ Voz (Gemini Live + LiveKit)
Conversa full-duplex em áudio nativo. Pipeline próprio gerencia turnos, barge-in (interromper), anti-truncamento de áudio, recuperação de falhas e **acks determinísticos** (frases fixas faladas por um caminho "blindado" `speak_*_exact`, em vez de o modelo improvisar).

### 💬 WhatsApp (arquitetura V9 — `agent/core/whatsapp/`)
Fluxo **tool-puro**: o Gemini chama a tool `enviar_whatsapp` → **orchestrator** decide o fluxo.
- `orchestrator.py` — o cérebro (cria job, prévia, confirmação, envio).
- `job_store.py` — estado do envio (máquina de estados: created→waiting_confirmation→sending→sent/failed).
- `confirmation.py` — classifica a resposta ("pode mandar" = confirma).
- `sender.py` — faz o POST pro bridge (delega pro `integrations/whatsapp_runtime.send_whatsapp_message`).
- `speech_policy.py` — todas as falas do WhatsApp (prévia, "mandando", "mandei").
- **Bridge** (`WhatsApp Agent/`): processo Playwright separado que dirige o **WhatsApp Web** numa sessão logada persistente (`kira_session`), expondo HTTP em **:5050** (e admin **:5100**). O host supervisiona (autostart, healthcheck).
- Capacidades: enviar (com/sem confirmação/prévia, em 3ª pessoa "Kira:" ou 1ª pessoa "como se fosse eu/você"), ler mensagens novas (monitor/secretária).

### 🌐 Navegador (Browser Agent externo, :5120)
Processo Playwright/Chromium dedicado pra navegar/pesquisar/YouTube. O host tem um **proxy `/api/browser/*`** e supervisor. *(Em reestruturação — ver seção 10.)*

### 📦 Manus AI (criação de artefatos/tarefas longas)
`integrations/manus_*` + `core/creation_task_commands.py`. Quando o usuário pede "cria um documento/currículo/planilha", a Kira despacha pro Manus (tarefa assíncrona) e avisa quando fica pronto.

### 🧠 Memória
- **Mem0** (nuvem) — memória semântica de longo prazo.
- **Fallback local** (`configs/memory/kira_memory.json`).
- `services/memory_retriever.py` busca contexto a cada turno (com **circuit-breaker** pra 429).

### 👁️ Visão (desligada por padrão)
DXcam captura a tela + OmniParser mapeia elementos. Permite a Kira "ver" a tela e orientar. Ligável via `ENABLE_VISION_MODE=true`.

### 🎵 Música
`services/*music*` + `core/music_command_gate.py` — toca música (YouTube/local).

### 🖥️ Controle do PC
Volume (pycaw), abrir/fechar programas, controle de energia, mídia — via `agent/pc_control.py` e as tools `controlar_*`, `utilidade_sistema`.

### 📅 Agenda / Lembretes
`reminders/` + tools `criar_lembrete*`, `criar_evento_agenda*`, `consultar_agenda`, `avisar_reunioes`.

### 📊 System Vitals
`services/system_vitals*` — CPU/RAM/etc. quando a aba está visível.

### ⚡ Economy Mode
`services/economy_*` + `core/realtime.py` — coloca o Gemini em standby quando ocioso (economiza quota), e acorda na próxima fala.

---

## 7. Capacidades (tools que o Gemini pode chamar)

Definidas em `agent/kira_tools/` como `@function_tool`. Principais:

**Lembretes/Agenda:** `criar_lembrete`, `criar_lembrete_natural`, `criar_lembrete_recorrente(_natural)`, `criar_evento_agenda(_natural)`, `consultar_agenda`, `cancelar_evento_agenda`, `cancelar_lembrete`, `avisar_reunioes`, `atualizar_status_evento`.

**WhatsApp:** `enviar_whatsapp`, `iniciar_monitor_whatsapp`, `parar_monitor_whatsapp`, `status_whatsapp`, `resumir_mensagens_novas_whatsapp`.

**Arquivos/Documentos:** `gerenciar_arquivos`, `criar_item`, `abrir_item`, `excluir_item`, `renomear_item`, `mover_ou_copiar_item`, `gerenciar_documento`.

**Perfil/Formulários/Memória:** `atualizar_perfil_pessoal`, `consultar_perfil_pessoal`, `preencher_formulario_inteligente`, `preparar_dados_formulario`, `lembrar_contexto_diario`.

**Sistema/PC:** `controlar_programa`, `controlar_energia`, `utilidade_sistema`, `utilidade_tempo`, `gerenciar_orcamento_mensal`.

**Monitoramento/Visão:** `iniciar_monitoramento`, `iniciar_monitoramento_visual`, `parar_monitoramento`, `listar_monitoramentos`, `detectar_atraso_ou_esquecimento`, `avisar_tempo_restante`.

---

## 8. Configuração (`.env`) — chaves principais

> Há um `.env.example` completo na raiz. Resumo por bloco:

**LiveKit (multi-conta + local):**
`LIVEKIT_PROVIDER=auto|cloud|local`, `LIVEKIT_CLOUD_{1,2,3}_EMAIL/URL/API_KEY/API_SECRET`, `LIVEKIT_LOCAL_URL=ws://127.0.0.1:7880`, `LIVEKIT_LOCAL_API_KEY=devkey`.

**Gemini (voz/conversa, 4 chaves):**
`GEMINI_{1,2,3,4}_API_KEY`, `GEMINI_REALTIME_VOICE=Kore`, `GEMINI_REALTIME_TEMPERATURE=0.6`, `GEMINI_REALTIME_MODEL`. Aliases: `GEMINI_API_KEY`, `GOOGLE_API_KEY`.

**Gemini Browser (navegador):** `GEMINI_BROWSER_API_KEY_{1..4}`, `GEMINI_BROWSER_MODEL=gemini-2.5-flash`.

**Memória:** `KIRA_MEMORY_PROVIDER=auto|mem0|local|none`, `MEM0_API_KEY`, `MEM0_USER_ID`, `KIRA_LOCAL_MEMORY_FILE`.

**Manus:** `MANUS_ENABLED`, `MANUS_API_KEY{,_1..5}`, `MANUS_BASE_URL`, `MANUS_KEY_STRATEGY=fallback`.

**WhatsApp:** `WHATSAPP_ENABLED=true`, `WHATSAPP_AUTOSTART=false`, `WHATSAPP_REQUIRE_CONFIRMATION_BEFORE_SEND=true`, `WHATSAPP_PROFILE_DIR`.

**Visão:** `ENABLE_VISION_MODE=false`, `OMNIPARSER_API_URL`, `SCREEN_CAPTURE_MONITOR_ID`, `ACTION_CONTROLLER_ENABLED`.

**Navegador:** `BROWSER_HEADLESS=true`, `BROWSER_PROFILE_DIR`, viewport/idle.

**Música/Vitals/Voz/Logs:** `MUSIC_*`, `SYSTEM_VITALS_*`, `VOICE_WATCHDOG_SPEAKING_TIMEOUT`, `GENERATION_TIMEOUT_S`, `KIRA_LOG_*`.

---

## 9. Portas / como roda

| Porta | Serviço |
|---|---|
| **3000** | Host FastAPI + UI |
| **7880** | LiveKit server (voz/dados) |
| **5050** | WhatsApp Agent bridge (HTTP/status/send) |
| **5100** | WhatsApp Agent admin (start_bridge) |
| **5120** | Browser Agent (externo) |
| **8081** | Agent ready/healthcheck |

**Rodar:** `Kira.bat` (sobe host → LiveKit → agente → bridges). O Python que roda é **`agent/venv` (3.12.9)** — toda dependência tem que estar nesse venv.

---

## 10. Estado atual / pontos de atenção (para os devs)

- **WhatsApp foi migrado pro V9** (`agent/core/whatsapp/`, tool-puro). A lógica antiga no `assistant.py` (`propose_whatsapp_reply`, `handle_outbound_whatsapp_intent`) foi **desativada** (estava causando confirmação dupla/conflito). Há código legado inerte que pode ser apagado.
- **Atalho legado de texto do host** (`_chat_send_handle_whatsapp_command` em `kira_app.py`) foi **desativado** — WhatsApp agora é só pelo agente/V9.
- **Bridge do WhatsApp** depende da pasta `WhatsApp Agent/` com a sessão `kira_session` (logada). Se sumir, dá `WinError 267`. O bridge é lento pra conectar sob carga do boot (~40s limpo, mais sob carga); o healthcheck tem graça de ~300s.
- **Abas "Em manutenção":** Internet (browser) e WhatsApp foram marcadas como manutenção na UI numa limpeza anterior; o **navegador (Browser Agent gen-1/2 legado)** está em reestruturação por fases.
- **Área frágil = pipeline de voz** (`speech_pipeline.py`, 12k linhas): truncamento de áudio do Gemini Live, timeouts de primeiro chunk, recuperação de sessão. Mexer com cuidado e **testar ao vivo** (não dá pra validar voz só com teste unitário).
- **mem0** costuma estourar **429** (limite da conta) — há circuit-breaker que pula a busca por um cooldown pra não travar o turno.
- **Boot mínimo:** a Kira sobe em `profile=minimal` e **adia** extras (whatsapp, browser, vision, manus, music, vitals) até `FUNCTIONAL_READY`, depois promove/lazy-load.

---

### TL;DR para os devs
Kira = **host FastAPI (kira_app.py)** + **agente de voz LiveKit (agent/agent.py)** falando com **Gemini Live**, com **tools** (`agent/kira_tools/`) que dão as capacidades (WhatsApp, agenda, arquivos, PC, Manus, visão, música). WhatsApp e navegador rodam como **bridges Playwright separados**. Tudo configurado via `.env` (LiveKit multi-cloud, Gemini multi-key, mem0, Manus). Roda do `agent/venv` (Py 3.12.9) via `Kira.bat`. Os pontos mais delicados são o **pipeline de voz** e a **sessão do bridge do WhatsApp**.
