# KIRA — Notas de arquitetura (Fase 0)

> Levantamento realizado em 11/10/2026. Este documento é o gate da Fase 0 da refatoração da interface.

## 1. Resultado da descoberta

O projeto atual é uma aplicação desktop Python com uma interface web local:

```text
Kira.bat / Python
        |
        +-- kira_app.py
        |     +-- FastAPI/Uvicorn em 127.0.0.1:3000
        |     +-- LiveKit local/Cloud e gerenciamento de agentes
        |     +-- PyWebView (janela desktop)
        |
        +-- interface/index.html
        |     +-- HTML, CSS e JavaScript majoritariamente inline
        |     +-- LiveKit Client via CDN
        |     +-- Three.js + assets locais para o orb
        |     +-- WebSockets de status e transcrição
        |
        +-- agent/agent.py
              +-- LiveKit Agents / AgentSession
              +-- Gemini Live (áudio nativo)
              +-- TTS dedicado como fallback opcional
              +-- roteamento de comandos e ferramentas
```

O diretório de trabalho não contém `.git`. Portanto, não foi possível obter histórico, status ou criar commits de fase. Há backups manuais versionados por data/fase, mas eles não substituem um controle de versão real.

## 2. Entradas e responsabilidades

| Área | Arquivos principais | Responsabilidade observada |
|---|---|---|
| Launcher/backend | `kira_app.py` | Inicializa o backend, LiveKit, agente e janela desktop. Define `build_app()`, `run_server()` e `run_window()`. |
| Janela desktop | `kira_app.py` (`run_window`) | Cria a janela PyWebView em `http://127.0.0.1:3000`, com tamanho inicial 1100x700, mínimo 800x550 e armazenamento persistente em `configs/webview_storage`. |
| Shell visual atual | `interface/index.html` | Documento único com o shell principal, estilos inline, controles, painéis e scripts de runtime. |
| Orb/animação | `interface/assets/js/kira-3d.js` | Renderização e animação visual do núcleo/orb. |
| Janelas da nova UI | `interface/assets/js/ui/windowing/*` | Janelas opt-in dentro de `#kira-ui-root`, com registro de painéis e ciclo de vida isolado. |
| Agente | `agent/agent.py` | Worker LiveKit, conexão com Gemini Live, ciclo de sessão, saudação e entrega de áudio. |
| Lógica de conversa | `agent/core/assistant.py` | Rotas de resposta, comandos operacionais e ferramentas existentes. |
| Voz | `agent/core/realtime.py`, `agent/core/tts_factory.py`, `agent/runtime/speech_pipeline.py` | Configuração Gemini Live, áudio nativo e fallback TTS. |
| Chaves Gemini | `agent/gemini_key_manager.py` | Seleção/rotação de `GEMINI_API_KEY`/`GOOGLE_API_KEY`; valores não devem chegar ao frontend. |
| Estado/status | `services/runtime_status.py`, `services/transcription_bus.py`, `services/transcription_queue.py` | Estado de prontidão, saúde de voz e distribuição de transcrições. |
| LiveKit | `services/livekit_key_manager.py`, `services/livekit_provider_manager.py`, `livekit/` | Credenciais, seleção local/Cloud e servidor local quando aplicável. |
| Música/integrações | `services/youtube_music_service.py`, `services/music_runtime_service.py`, `agent/integrations/`, endpoints em `kira_app.py` | Funcionalidades existentes que precisam continuar isoladas da nova camada visual. |

## 3. Fluxo de inicialização

1. O entry point de `kira_app.py` inicia o servidor FastAPI em uma thread.
2. O servidor escuta apenas `127.0.0.1:3000` e serve `interface/index.html` na rota `/`; os assets são montados em `/assets`.
3. O launcher verifica/inicia o LiveKit, conforme o provider configurado.
4. O agente é iniciado como processo/worker separado a partir de `agent/agent.py`.
5. Depois da estabilização do backend e do worker, `run_window()` abre o PyWebView.
6. O frontend faz preflight/preparação da sessão e só deve declarar prontidão funcional depois de a sala LiveKit estar conectada e o microfone publicado.

Ponto importante: a prontidão do backend, a prontidão do worker Gemini e a conexão da sala do usuário são estados diferentes. A nova UI não deve usar apenas um polling de `/api/ready` para assumir que a voz está disponível.

## 4. Caminho de áudio e conversa

### Voz

```text
Microfone do navegador/PyWebView
  -> LiveKit Room localParticipant.setMicrophoneEnabled(true)
  -> sala LiveKit
  -> AgentSession/RoomIO em agent/agent.py
  -> Gemini Live (áudio nativo)
  -> faixa de áudio remota do agente
  -> interface/index.html: TrackSubscribed / attachAgentAudio()
  -> elemento <audio> e animação do orb
```

O frontend registra eventos `RoomEvent.Connected`, `TrackSubscribed`, `TrackUnsubscribed`, `ActiveSpeakersChanged`, `TranscriptionReceived` e `DataReceived`. A publicação/estado do microfone também passa por `setMicrophoneEnabled()` e pelos endpoints de diagnóstico de sessão.

### Transcrição

O backend publica eventos no `services.transcription_bus`. A interface abre:

- `ws://<host>/ws/transcription` como fonte única de renderização da transcrição;
- `ws://<host>/ws/runtime-status` para estado operacional e prontidão.

Há uma fila persistente (`services/transcription_queue.py`) entre eventos e o bus. O código da interface explicitamente evita renderizar a mesma transcrição diretamente dos eventos LiveKit, para não duplicar mensagens.

### Texto

O compositor da interface (`#chat-input` e o campo do painel esquerdo) envia para `POST /api/chat/send`. O histórico visual atual é mantido no DOM do documento principal, com o painel de transcrição em `#kira-transcript-panel` e o modo de conversa em `#kira-transcript-mode`/`#chat-messages`.

Qualquer Chat novo deve compartilhar a mesma fonte de eventos/histórico com esse fluxo, sem criar uma segunda conexão LiveKit nem um segundo caminho de resposta.

## 5. Mapa da interface atual

- `interface/index.html`: documento principal e maior concentração de lógica; tem cerca de 26 mil linhas e vários blocos inline.
- Painel esquerdo: `#kira-transcript-panel`, mensagens em `#left-transcription-messages` e entrada `#left-transcription-input`.
- Chat central/alternativo: `#kira-transcript-mode`, `#chat-messages` e `#chat-input`.
- Orb central: estrutura no HTML + `interface/assets/js/kira-3d.js`.
- Status de APIs: `#kira-session-status-panel`, com indicadores `system-livekit-dot`, `system-gemini-dot` e `system-whatsapp-dot`.
- Scripts externos: LiveKit Client via jsDelivr, Three.js via cdnjs e fonte Orbitron via Google Fonts.
- Camada de janelas aditiva: carregada somente quando a nova UI está habilitada.

O layout atual é posicional e sensível a viewport. A migração deve preservar o estado inicial e os IDs/contratos usados pelo runtime até que cada painel seja migrado e validado.

## 6. Backend e contratos já existentes

Contratos relevantes encontrados em `kira_app.py`:

| Contrato | Uso |
|---|---|
| `GET /` | Entrega o HTML da interface. |
| `/assets/*` | Entrega scripts, CSS e imagens locais. |
| `POST /api/session/prepare` | Prepara sala/token/identidade de sessão. |
| `POST /api/session/start` | Inicia a sessão preparada. |
| `POST /api/session/stop` | Finaliza a sessão. |
| `POST /api/session/ui-room-connected` | Notifica que o usuário conectou a sala da UI. |
| `POST /api/session/mic-health` | Diagnóstico do microfone. |
| `GET /api/runtime-status` | Snapshot de runtime. |
| `POST /api/runtime/readiness` | Atualizações de prontidão publicadas por componentes. |
| `GET /api/ready`, `/api/boot/state` | Prontidão de boot/backend; não equivalem sozinhos à prontidão de voz. |
| `POST /api/chat/send` | Entrada de texto para a conversa. |
| `POST /api/transcription/publish` | Publicação controlada de transcrição. |
| `/api/ui/panel-visibility*` | Estado/visibilidade dos painéis atuais. |
| `/api/api-identity/snapshot` | Identidade/status das APIs mostradas no painel. |
| `/api/music/*`, `/api/whatsapp/*`, `/api/browser/*` | Integrações existentes; não devem ser chamadas diretamente pelo novo HTML com segredos. |

Há também muitos endpoints de saúde, visão, memória e integrações. A nova camada de UI deve consumir contratos pequenos e estáveis, sem importar a lógica inteira de `kira_app.py` para o navegador.

## 7. Configuração, chaves e segurança

- Configuração principal: `.env`, `.env.example` e arquivos em `configs/`.
- Gemini: `GEMINI_API_KEY`, `GOOGLE_API_KEY` e slots de e-mail/configuração. O `agent/gemini_key_manager.py` controla seleção/rotação.
- LiveKit: `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, URL/provider e slots administrados pelo backend.
- YouTube: `YOUTUBE_API_KEY` aparece como configuração opcional. Sem ela, a busca de vídeos não deve ser tratada como falha do app.
- Não foram encontrados `PEXELS`, `BRAVE` ou `WIKIMEDIA` como provedores implementados no caminho principal atual.
- Não foi encontrado um meta/header CSP estrito no documento atual. Os scripts CDN existentes e qualquer futuro iframe precisam de uma política explícita/allowlist antes da entrada em produção.
- O FastAPI está configurado com CORS `allow_origins=["*"]`; isso é aceitável apenas no escopo local atual e deve ser revisto caso o backend deixe de ser estritamente local.
- Segredos não foram copiados para este documento. O navegador deve receber apenas tokens/snapshots mínimos e nunca chaves de provedor.

Para mídia e pesquisa, o desenho seguro é: frontend pede ao backend; backend usa a chave/provedor; backend normaliza e valida o resultado; frontend renderiza texto/URL validada. HTML externo não deve ser inserido com `innerHTML` sem sanitização. Iframes, se usados, devem ter `sandbox` restrito e origem allowlisted.

## 8. Riscos de regressão

| Risco | Por que é crítico | Estratégia de adaptação |
|---|---|---|
| Duplicar `session/prepare` ou reconectar LiveKit | Pode conectar UI e agente em salas diferentes e deixar microfone/transcrição aparentemente ativos, porém sem resposta. | Manter um único ciclo de sessão; compartilhar o estado; testar uma única preparação por tentativa. |
| Mover o painel de transcrição | O DOM atual é usado por várias rotinas de renderização e diagnóstico. | Criar adaptador de store/eventos antes de remover IDs existentes. |
| Alterar o orb/áudio | A animação observa elementos `<audio>` e estados de fala. | Preservar `attachAgentAudio()` e os hooks atuais. |
| Misturar status de boot com status de voz | A janela pode parecer pronta antes de Gemini/microfone. | Usar estados distintos: backend, worker, sala, mic e voz. |
| Reescrever o HTML monolítico | Elevado risco de quebrar música, WhatsApp, visão, notificações e controles. | Refatoração aditiva, módulos pequenos, ativação por feature flag. |
| Conteúdo de pesquisa/mídia | URLs/HTML externos podem introduzir XSS ou iframes abusivos. | Sanitização, validação de URL, proxy/backend e allowlist. |
| Estado persistido da UI | Posições antigas podem sobrepor controles ou ficar fora da viewport. | Schema versionado, limites de viewport e reset explícito. |
| Ausência de Git | Não há rollback/commit por fase confiável. | Não avançar com grandes mudanças sem o usuário inicializar um repositório ou aceitar snapshots manuais. |

## 9. Plano de integração aprovado para as próximas fases

1. Criar um núcleo pequeno de ações/eventos/estado, sem tocar no caminho de voz.
2. Fazer o `WindowManager` operar somente dentro de um root opt-in, com limite de cinco janelas e sem persistência inicial.
3. Criar shell/drawer/telas como camada sobre o documento existente; a tela Main continuará sendo o default.
4. Migrar primeiro transcrição e status, mantendo os elementos atuais como compatibilidade durante a transição.
5. Adicionar painéis de conteúdo com dados tipados e renderização segura.
6. Só depois conectar comandos de UI/media vindos da Kira, com validação de schema, deduplicação e limite de ações.
7. Validar cada fase com sintaxe, testes unitários e smoke test da sessão de voz antes de ativar a seguinte.

## 10. Gate da Fase 0

- [x] Stack e entry points identificados.
- [x] Caminho de áudio, transcrição e texto mapeado.
- [x] Localização de chaves e risco de exposição registrado sem revelar valores.
- [x] Criação de janela desktop e servidor local identificados.
- [x] CSP/iframes e riscos de segurança registrados.
- [x] Mapa de dependências e zonas de risco registrado.
- [x] Plano incremental de adaptação registrado.
- [x] Nenhum código de produção foi alterado nesta Fase 0.

Próximo passo autorizado pelo plano: Fase 1, somente após revisar este documento e escolher o mecanismo de versionamento/rollback (Git ou snapshots manuais).
