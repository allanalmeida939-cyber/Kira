# 🗺️ MAPA COMPLETO — WhatsApp na Kira V8

> ⚠️ 2026-10-22: a "mão" mudou. O bridge Playwright (`WhatsApp Agent/`) foi trocado por
> `whatsapp_bridge/bridge.mjs` (Node + Baileys, sem navegador), mesmo contrato HTTP 5050/5100.
> Veja docs/DECISIONS.md (D61). O resto deste mapa (lado da Kira) continua valendo.
>
> Documento de referência do subsistema WhatsApp: arquitetura, arquivos, fluxo,
> logs, linhas-chave e como Kira + WhatsApp trabalham juntos.
> Última atualização: 2026-06-23.

---

## 1. Visão geral — a arquitetura é dividida em DOIS mundos

```
┌─────────────────────────────┐         HTTP          ┌──────────────────────────────┐
│   KIRA (cérebro + voz)      │  ◄──────────────────► │   WhatsApp Agent (a "mão")    │
│   kira_app + agent worker   │   POST /send (5050)   │   projeto standalone           │
│   decide / fala / confirma  │   GET /status,/log    │   Playwright dirige o          │
│                             │   GET /messages/new    │   WhatsApp Web invisível       │
└─────────────────────────────┘                       └──────────────────────────────┘
```

- **Kira** entende o pedido, conversa, pede confirmação e decide *o que* mandar.
- **WhatsApp Agent** (pasta `WhatsApp Agent/`) é um servidor HTTP separado que
  **realmente** digita e envia no WhatsApp Web (Chromium/Playwright invisível,
  logado no perfil `kira_session`).
- Eles conversam **só por HTTP** nas portas **5050** (bridge) e **5100** (admin).

> ⚠️ Existe uma pasta `whatsapp/` na raiz com 14 arquivos, mas **13 são STUBS
> no-op** (18 linhas cada, herança da limpeza de browser/wpp). O **único real**
> lá é `whatsapp/whatsapp_logger.py`. O código vivo está em `agent/`, `services/`
> e `WhatsApp Agent/`.

---

## 2. TODOS os arquivos envolvidos (e o que cada um faz)

### 🟢 Lado KIRA — a tool (o que o Gemini chama)
| Arquivo | Faz | Importância |
|---|---|---|
| `agent/kira_tools/whatsapp_mixin.py` | A **tool `enviar_whatsapp(contact, message, skip_confirmation)`** que o Gemini chama. Assina/condiciona o prefixo "Kira:", detecta 1ª pessoa, repassa pra `propose_whatsapp_reply`. Também `iniciar/parar/status_monitor`. | 🔴 Entrada do envio (tool-puro) |

### 🟢 Lado KIRA — o cérebro (orquestração)
| Arquivo | Faz | Importância |
|---|---|---|
| `agent/core/assistant.py` | **O coração.** `propose_whatsapp_reply` (prévia + pendência), `handle_outbound_whatsapp_intent` (gate), `process_whatsapp_confirmation` (confirma/cancela), `_send_confirmed_whatsapp_message` (envio + ack), prefilter, classificador de confirmação. | 🔴🔴🔴 Núcleo |
| `agent/core/whatsapp_outbound.py` | Parse do pedido ("manda pra X dizendo Y"), inferência de estilo/perspectiva (`build_whatsapp_message_by_style`). | 🟡 (re-style DESABILITADO no propose) |
| `agent/core/whatsapp_contact_autocorrect.py` | Corrige/encontra o nome do contato (fuzzy: "amy"→"Maria"). | 🟡 |
| `agent/core/whatsapp_context.py` | Monta as falas de notificação de mensagens recebidas. | 🟡 (inbound) |
| `agent/runtime/tool_action_result_manager.py` | Constrói os **acks** falados (`build_whatsapp_send_success_result`, `..._failed_result`) via `ToolActionResult` (should_speak etc.). | 🟠 |
| `agent/prompts.py` (SESSION_INSTRUCTION) | Ensina o Gemini a chamar a tool, a "Regra de Ouro" da mensagem (perspectiva, "Kira:"), quando pular confirmação. | 🔴 Comportamento |

### 🟢 Lado KIRA — integração HTTP com o bridge
| Arquivo | Faz | Importância |
|---|---|---|
| `agent/integrations/whatsapp_runtime.py` | **`send_whatsapp_message`** (preflight + POST `5050/send`, retry 3×), `get_whatsapp_status` (lê `/status`, deriva `send_ready` de `connected`). | 🔴 Ponte de envio |
| `agent/integrations/whatsapp_monitor.py` | **Polling** de `5050/messages/new/agent` — mensagens recebidas → fala da Kira. | 🟠 inbound |
| `agent/integrations/whatsapp_secretary*.py` | Modo secretária (responder automático). | ⚪ (fora do envio manual) |

### 🟢 Lado KIRA — dados, flags, host (ciclo de vida)
| Arquivo | Faz | Importância |
|---|---|---|
| `services/whatsapp_runtime_service.py` | Dedupe/cooldown de envio (`check_send_dedupe`, `record_send_result`), status do runtime. | 🟠 |
| `services/whatsapp_data.py` | Carrega/resolve contatos (`load_whatsapp_contacts`, `resolve_whatsapp_contact`). | 🟠 |
| `services/kira_feature_flags.py` | `is_optional_enabled("whatsapp")` — liga/desliga o módulo. | 🔴 gate de ativação |
| `whatsapp/whatsapp_logger.py` | **`WhatsAppLogger`** — grava `logs_whatsapp/whatsapp_*.log` (intent, contato, ack, erro). | 🟠 logs |
| `kira_app.py` | **Sobe e vigia o bridge**: `start_whatsapp`, `_free_whatsapp_bridge_ports_if_stale`, `_schedule_whatsapp_autostart_after_functional_ready`, `_whatsapp_healthcheck_loop`, endpoint `/api/whatsapp/status`. | 🔴 ciclo de vida |
| `configs/whatsapp_contacts.json` | Contatos (Maria + aliases). | 🔴 |
| `configs/whatsapp_runtime.json` | `enabled`, `mode`. | 🔴 |

### 🔵 Lado BRIDGE — a "mão" (projeto standalone `WhatsApp Agent/`)
| Arquivo | Faz | Importância |
|---|---|---|
| `WhatsApp Agent/main.py` | Entry point. `--headless` (spawnado pela Kira) → `start_bridge(auto_connect=True)`. | 🔴 |
| `WhatsApp Agent/whatsapp_bridge_server.py` | **FastAPI**: 5050 (`/status`, `/send`, `/messages/new`, `/messages/new/agent`, `/log`) + 5100 admin (`/start_bridge`). | 🔴 |
| `WhatsApp Agent/whatsapp_controller.py` | **Playwright** dirige o WhatsApp Web invisível: login (`_wait_login`), busca (`_wait_search_ready`), envio (`_do_send`), monitor de novas msgs, esconde a janela (Win32 `SW_HIDE`). | 🔴🔴 |
| `WhatsApp Agent/kira_session/` | Perfil do Chromium **já logado** (QR só uma vez). | 🔴 |

---

## 3. Como está DIVIDIDO (camadas)

```
1. PROMPT (prompts.py) ............ ensina o Gemini a usar a tool e formatar a msg
2. TOOL (whatsapp_mixin) .......... o Gemini chama enviar_whatsapp(...)
3. CÉREBRO (assistant.py) ......... prévia, confirmação, decisão de enviar
4. PONTE HTTP (integrations) ...... preflight + POST /send
5. BRIDGE (WhatsApp Agent) ........ Playwright digita e envia no WhatsApp Web
6. CICLO DE VIDA (kira_app) ....... sobe / vigia / reinicia o bridge
```

---

## 4. O FLUXO completo

### 🔹 Boot (uma vez, automático)
1. `Kira.bat` sobe → kira_app (porta 3000) + agent worker + LiveKit.
2. Sessão chega em `FUNCTIONAL_READY`.
3. `_schedule_whatsapp_autostart_after_functional_ready`: checa `is_whatsapp_enabled()`
   → **espera ~12s** (assentamento, `KIRA_WHATSAPP_AUTOSTART_DELAY_S`) →
   `_free_whatsapp_bridge_ports_if_stale()` (mata bridge zumbi) → `start_whatsapp()`
   spawna `WhatsApp Agent/main.py --headless`.
4. Bridge sobe: HTTP 5050 → Playwright abre WhatsApp Web → `_wait_login` (perfil
   logado) → `_wait_search_ready` → **`connected=true`** (~10-16s).
5. `_whatsapp_healthcheck_loop` vigia (a cada 30s) — com graça de ~150s + cap de 2
   restarts (anti-espiral).

### 🔹 ENVIO (quando você manda o comando)
```
VOCÊ: "manda mensagem pra Maria dizendo pra ela ir tomar banho"
  │
[1] command_router (agent.py): força intent=whatsapp se há pendência; senão a
    iniciação NÃO é interceptada (tool-puro) → vai pro Gemini
  │
[2] GEMINI decide e chama a TOOL enviar_whatsapp(contact="Maria", message="o Alan pediu...")
  │
[3] whatsapp_mixin: assina "Kira:" (condicional à perspectiva) → propose_whatsapp_reply
  │
[4] assistant.propose_whatsapp_reply:
      • resolve "Maria" (whatsapp_data + contacts.json)
      • monta a prévia, seta _pending_whatsapp_confirmation (SEM expiração)
      • retorna "Vou mandar pra Maria: '...'. Posso mandar?"
  │
[5] KIRA FALA a prévia (o Gemini fala o retorno da tool)
```

### 🔹 CONFIRMAÇÃO (quando você confirma)
```
VOCÊ: "pode mandar" (ou manda / vai / ok / isso)
  │
[6] transcript_filter aceita a palavra (whitelist generosa de confirmações)
  │
[7] command_router: há _pending_whatsapp_confirmation → força intent=whatsapp
    → NÃO pula o roteador → gate de whatsapp roda
  │
[8] process_whatsapp_confirmation: classifica → "confirm"
      • PRÉ-ACK: fala "Beleza, mandando pra Maria agora..." (na hora, caminho robusto)
      • _send_confirmed_whatsapp_message → integrations.send_whatsapp_message
          → preflight (connected/send_ready) → POST 127.0.0.1:5050/send
  │
[9] BRIDGE /send → controller._do_send → acha o contato, digita, envia (~13-18s)
  │
[10] KIRA fala o ACK: "Mandei pra Maria: o Alan pediu pra você ir tomar banho."
     + injeta context note (o Gemini fica ciente do envio)
```

- **Se NÃO for confirmação** ("que horas são?") → cancela o envio e segue conversa.
- **Confirmação repetida** depois do envio → "Já mandei pra Maria, chefe" (não "tem pendente").
- **`skip_confirmation`** (você diz "manda direto / sem confirmar") → pula 6-7 e envia na hora.

### 🔹 DEPOIS do comando
- `record_send_result` (dedupe/cooldown ~5s pra não duplicar).
- Context note no Gemini ("Mensagem enviada para Maria") → ela fica ciente.
- O healthcheck continua vigiando o bridge.
- **Recebimento (inbound):** `whatsapp_monitor` faz polling de `/messages/new/agent`
  → "Chefe, a Maria mandou: …".

---

## 5. LOGS — onde ficam e como se formam

| Log | Onde | Quem escreve | Conteúdo |
|---|---|---|---|
| **Backend** | `logs/Backend/backend_<data>.log` + `backend_output_<data>.log` (stdout bruto) | kira_app | Boot, autostart, healthcheck, `WHATSAPP_*`, e o stdout do bridge prefixado `[WPP]` |
| **Sessão/agente** | `logs/Kira/kira_session_<data>.log` | agent worker (core.assistant, speech_pipeline) | Confirmação, send, prévia, fala, `WHATSAPP_SEND_CONFIRMED`, acks |
| **Comandos** | `logs/Kira/kira_commands_<data>.log` | command_router | Roteamento (`COMMAND_ROUTE_BEGIN`, `WHATSAPP_INTENT`) |
| **WhatsApp (lado Kira)** | `logs_whatsapp/whatsapp_<data>.log` | `WhatsAppLogger` | `[INTENT]`, `[CONTACT_RESOLVED]`, `[TOOL_ACK_*]`, `[ERROR]` |
| **Bridge (a "mão")** | `logs_whatsapp/bridge_runtime.log` | kira_app `_watch` (drena stdout do bridge) | `[bridge] Abrindo WhatsApp Web / ✅ Autenticado / Campo de busca pronto / erro` |

**Formato:** logging padrão Python (`2026-... [LEVEL] modulo: MENSAGEM`). O bridge em
headless loga via `_append_log` (que também faz `print` → vira `[WPP]`/`[bridge]`).

**Marcadores úteis:** `WHATSAPP_AUTOSTART_*`, `WHATSAPP_STALE_BRIDGE_*`,
`WHATSAPP_BRIDGE_ALIVE_AFTER_SPAWN`, `WHATSAPP_HEALTHCHECK_*`,
`WHATSAPP_SEND_PREFLIGHT_STATUS`, `WHATSAPP_SEND_CONFIRMED`, `MESSAGE_SENT_OK`,
`send_failed`, `WHATSAPP_SEND_PREACK_DISPATCHED`, `WHATSAPP_REDUNDANT_CONFIRM_AFTER_SEND`.

---

## 6. Linhas/funções IMPORTANTÍSSIMAS

- `agent/kira_tools/whatsapp_mixin.py` — `enviar_whatsapp` (a tool).
- `agent/core/assistant.py`:
  - `propose_whatsapp_reply` — monta prévia + pendência + envio direto (skip).
  - `process_whatsapp_confirmation` — só "confirm" envia; resto cancela; pré-ack.
  - `_send_confirmed_whatsapp_message` — POST + ack + context note.
  - `_whatsapp_prefilter_passed` — gate só engata em pendência.
- `agent/agent.py` — `_log_conversation_fast_path` + intent forçado (não pula o roteador na confirmação).
- `agent/integrations/whatsapp_runtime.py` — `send_whatsapp_message` (preflight + POST + retry), `get_whatsapp_status`.
- `kira_app.py` — `start_whatsapp` / `_free_whatsapp_bridge_ports_if_stale` / `_whatsapp_healthcheck_loop` / `/api/whatsapp/status`.
- `WhatsApp Agent/whatsapp_controller.py` — `_connected=True` só após login + busca pronta (≈ linhas 200-214).
- `WhatsApp Agent/whatsapp_bridge_server.py` — `/send` (recebe e dispara o envio).

---

## 7. Como a Kira "pensa" o WhatsApp (modelo mental)

- **Tool-puro:** a Kira NÃO usa regex pra iniciar envio — ela **deixa o Gemini
  decidir** chamar `enviar_whatsapp`. O Gemini entende "manda pra Maria…", formata a
  mensagem (perspectiva) e chama a tool.
- **O gate (regex) só existe pra a CONFIRMAÇÃO** — capturar "pode mandar/manda/vai"
  e disparar o envio de verdade (determinístico, não depende do Gemini acertar).
- **A confirmação espera indefinidamente** (sem expiração); só "confirm" envia,
  qualquer outra coisa cancela e segue a conversa.
- **O envio real é sempre a "mão" (bridge)** — a Kira nunca digita direto; ela manda
  um POST e o Playwright faz no WhatsApp Web logado.
- **Perspectiva da mensagem** (Regra de Ouro no prompt):
  - Padrão (recado/aviso): "Kira: o Alan pediu/disse que…".
  - "como se fosse VOCÊ falando" → voz da Kira ("Kira: para de mexer no celular…").
  - "como se fosse EU falando" → 1ª pessoa do Alan, SEM "Kira:" ("tô na calçada, já te falo").
- **Resiliência:** porta zumbi é limpa antes de subir; bridge travado é reiniciado
  (com graça de ~150s + limite de 2); status `connected` é a fonte da verdade
  (login + busca prontos).

---

## 8. Resumo de uma linha

> Você fala → **Gemini** chama a tool → **assistant** monta a prévia e pede ok → você
> confirma → o **gate** captura e dispara → **integrations** faz POST → o
> **bridge (WhatsApp Agent)** digita e envia no WhatsApp Web logado → a Kira **fala**
> que mandou. O **kira_app** sobe e vigia o bridge; tudo é logado em 5 lugares.

---

## 9. Pontos de manutenção conhecidos

- **Truncamento da fala da prévia/ack:** quirk de TTS/transcript do Gemini Live
  (model-side); mitigado por prévia curta + pré-ack, mas não 100%.
- **Envio lento (~13-18s):** o `_do_send` busca o contato + digita; por isso o pré-ack
  "mandando…" (evita reenvio/overlap).
- **`connected=false` persistente:** ver `bridge_runtime.log` — "Autenticado" = OK;
  parado em "Aguardando autenticação" = perfil `kira_session` deslogou (reescanear QR).
- **Sobrecarga/lag** (`job executor unresponsive`, `event loop lag`): turnos sobrepostos;
  confirmar uma vez e aguardar.
- **Não-WhatsApp que aparecem no log:** `dxcam` ausente (visão), `mem0 429` (memória
  rate-limited) — não afetam o envio.
