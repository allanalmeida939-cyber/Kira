# KIRA — Decisões da refatoração

## 2026-10-11 — Fase 0

### D1. Preservar o caminho de voz existente

O LiveKit, `AgentSession`, Gemini Live, microfone, áudio remoto, transcrição e saudação são contratos críticos. A refatoração visual será aditiva e não criará um segundo ciclo de sessão.

### D2. Não migrar de stack nesta etapa

Não haverá troca de PyWebView, FastAPI, LiveKit, Gemini, Three.js ou introdução obrigatória de framework/bundler. A primeira entrega deve caber na arquitetura atual para reduzir risco.

### D3. Camada de janelas opt-in (superseded by D21)

A camada experimental de janelas permanecia desativada por padrão até que o shell e o gerenciamento de janelas fossem validados. Esta decisão histórica foi substituída por D21.

### D4. Chaves somente no backend

YouTube, Gemini, LiveKit e outros provedores serão acessados pelo backend. A interface recebe apenas dados normalizados, tokens de sessão e snapshots sem segredos.

### D5. Transcrição com fonte única

`/ws/transcription` permanece a fonte única para renderização de transcrição. Eventos LiveKit podem alimentar o runtime, mas não devem gerar uma segunda mensagem visual.

### D6. Versionamento pendente na Fase 0

Na Fase 0 o diretório ainda não era um repositório Git. A decisão foi manter a implementação bloqueada até existir um mecanismo de rollback; essa condição foi resolvida antes da Fase 1.

### D7. Versionamento por fase

O repositório Git foi disponibilizado antes da implementação das Fases 1 e 2. Cada fase terá um commit separado, com mensagens `feat(ui): fase 1 - ...` e `feat(ui): fase 2 - ...`. `.env`, chaves, backups de segredos e `configs/webview_storage` ficam fora dos commits.

### D8. JavaScript modular sem build

Os módulos novos usam JavaScript puro com ES modules em `interface/assets/js/ui/`, JSDoc para contratos e `node --test` sem dependências. O `package.json` local apenas informa `type: module`; não há instalação npm necessária para executar a aplicação.

### D9. Reuso controlado da camada experimental (superseded by D21)

A camada experimental foi lida e serviu de referência para clamp, foco por z-index, ciclo de vida, gesto de ponteiro, conteúdo via `textContent` e tratamento de erro. O gerenciador modular usa o root `#kira-ui-root` e classes `kui-*`; a camada histórica foi removida conforme D21.

### D10. Feature flag desligada por padrão

A nova camada só é inicializada com `?kiraui=1` ou `localStorage['kira.ui.enabled'] === '1'`. Sem a flag, o módulo retorna sem alterar o DOM, não abre WebSocket, não cria janela e não interfere em LiveKit, transcrição ou nos painéis existentes.

### D11. Principal permanece montada

A tela Principal nunca é desmontada. Orb, `attachAgentAudio`, relógio, controles, botões laterais e runtime continuam no DOM e em execução enquanto o Chat é overlay; não usamos `display:none` ou `visibility:hidden` no orb nem nos controles.

### D12. Chat sem segundo WebSocket

O Chat não abre conexão de transcrição. O único handler existente de `/ws/transcription`, em `interface/index.html`, publica no máximo um `CustomEvent('kira:transcript')` normalizado. O store escuta esse evento; a conexão continua sendo responsabilidade do fluxo legado.

### D13. Histórico de sessão em memória

`session.messages` é efêmero e é alimentado somente por `kira:transcript`. Ao ativar a nova UI, o store hidrata uma vez o DOM de `#left-transcription-messages` usando `textContent`; essa limitação é documentada e não implica leitura de outro transporte.

### D14. Chat usa o endpoint existente

O composer do Chat envia para `POST /api/chat/send` com o mesmo formato do fallback HTTP do compositor atual: `text`, `source`, `input_type` e `message_type`. Não existe endpoint paralelo nem segunda rota de envio.

## 2026-10-11 — Fase 3: anexos de pré-liberação

### Evidência 1. Diff exato do `interface/index.html`

O commit da Fase 3 é `a47ef85` (`feat(ui): fase 3 - shell, telas e chat`). O comando `git show a47ef85 -- interface/index.html` contém somente estas duas inserções:

```diff
@@ -9327,6 +9327,7 @@
   <link rel="stylesheet" href="assets/css/windowing.css" />
+  <link rel="stylesheet" href="assets/css/shell.css" />
@@ -21342,6 +21343,7 @@
       console.info('FRONTEND_TRANSCRIPT_MESSAGE_RECEIVED speaker=' + (speaker || rawSpeaker || 'unknown') + ' final=' + String(isFinal) + ' source=' + source);
+      if (text) window.dispatchEvent(new CustomEvent('kira:transcript', { detail: { id: replyId || requestId || (turnId ? `${speaker}:${turnId}` : undefined), turnId, role: speaker, source: /voice|voz|mic|speech|audio|realtime|livekit|transcript_final/i.test(String(data?.message_type || data?.messageType || source)) ? 'voice' : /text|texto|typed|api_chat_send|data_channel/i.test(String(data?.message_type || data?.messageType || source)) ? 'text' : 'system', text, timestamp: Date.now(), partial: !isFinal } }));
       if (!text) return;
```

Não houve alteração de transporte, saudação, LiveKit ou ciclo de sessão nesse arquivo pela Fase 3.

### Evidência 2. Camadas visuais e z-index

| Elemento | z-index | Observação |
| --- | ---: | --- |
| Chat overlay | 500 | Overlay abaixo das janelas do gerenciador (`340+`) e acima do conteúdo base. |
| Botão hambúrguer | 8200 | Acima das janelas comuns. |
| Sidebar | 8190 | Abaixo do botão e acima das janelas comuns. |
| Command palette | 8300 | Acima da sidebar e do botão. |
| Janelas `kui-*` | 340–8000 | Faixa do `WindowManager`; janelas fixadas usam a faixa alta existente. |
| Overlays legados críticos | 9999, 10000, 100000, 100010 | Já existentes no `index.html`; permanecem acima da nova shell. |

Referências: `interface/assets/css/shell.css:6`, `:38`, `:69` e `:76`, além do `WindowManager` da Fase 2. Não foi criado z-index acima dos overlays legados críticos.

### Evidência 3. Atalhos e conflitos

Os atalhos novos são `Ctrl+1` Principal, `Ctrl+2` Chat e `Ctrl+F` busca do Chat. O menu enxuto não expõe uma paleta de comandos; os handlers legados relevantes são Enter/Escape locais em campos, música, configurações e overlays; o handler global novo ignora `input`, `textarea`, `select` e `contenteditable`. `Ctrl+F` só é tratado pelo Chat e foca a busca quando o Chat está montado.

### D21. A tela Workspace deixa de existir

O produto mantém apenas as telas `main` e `chat`. A tela histórica, seus arquivos, atalhos e registros foram removidos; `ViewId` é `'main' | 'chat'`.

### D22. Chat é overlay opaco de tela cheia

O Chat cobre visualmente e torna inerte a tela Principal sem desmontá-la; o orb, o áudio e o LiveKit permanecem montados e em execução.

### D23. Persistência de layout autorizada

Posições e tamanhos dos painéis da Principal podem ser salvos em `localStorage['kira.ui.layout.v1']` com schema versionado e limites de viewport.

### D24. Menu enxuto

A paleta de comandos, a lista de painéis futuros, presets e Nova sessão não fazem parte do menu enxuto. Podem voltar somente sob novo pedido.

### D25. Lembretes vivem no backend

Lembretes são persistidos em `configs/reminders.json` com escrita atômica; o agendador roda no backend e não depende da UI aberta.

### D26. Voz de lembrete

Com sessão ativa, o agente fala o aviso pelo pipeline existente. Sem sessão, o aviso permanece pendente e a UI usa notificação/alarme até a próxima sessão.

### D27. Sino como caixa de entrada

O sino mostra somente avisos recebidos. A criação e o gerenciamento de lembretes ficam no menu e no painel próprio.

### D28. Edição de layout explícita

Arrastar e redimensionar só ficam ativos no modo explícito “Organizar painéis”, evitando conflito com rolagem e seleção.

### Evidência 4. Validação de inicialização

`Kira.bat` foi executado sem modificar o backend. A porta 3000 ficou ouvindo e `GET /api/ready` respondeu 200. No primeiro snapshot, antes do clique, o sistema ainda estava em pré-sessão (`gemini_ready=false`, `voice_pipeline_ready=false`, `room_ready=false` e `functional_ready=false`), o que explica a tela inicial sem conversa.

O fluxo normal foi então testado: clicar em `INICIAR SESSÃO` levou a `functional_ready=true`, `gemini_ready=true`, `voice_pipeline_ready=true`, `room_connected=true` e `voice_status=online`. A captura da janela mostrou a interface Principal com a saudação da Kira na transcrição. O controle `POST /api/kira-ui/control` para `mic=true` retornou `ok=true`, `session_connected=true` e `mic_enabled=true` antes e depois. Um envio de texto de conectividade para `POST /api/chat/send` também respondeu `status=ok` com `reply="teste de conectividade."`.

Esse endpoint de texto retornou `voice_mode=text_only`, coerente com o contrato atual: mensagem digitada é respondida na transcrição, enquanto a voz física pertence ao pipeline LiveKit/microfone. Isso confirma inicialização, saudação, microfone conectado e resposta textual, mas não confirma que mensagens digitadas devam ser faladas automaticamente.

A validação manual com a flag ligada, cliques no hambúrguer, atalhos, deduplicação visual e dez trocas de tela ainda não foi aprovada: não foi possível automatizar o DevTools/localStorage do WebView nesta sessão e a captura do surface Qt retornou uma janela preta. O log também não foi usado como prova dessas trocas. A Fase 4 permanece bloqueada até uma validação visual/manual explícita.

## 2026-10-13 — Correções de regressão antes da Fase 4

### D29. Nova UI desktop ligada por padrão

O commit `4a1d818` reverteu a regra de default ligado introduzida por `272acb0`: alterou `.env.example` para `KIRA_UI_ENABLED=0` e fez `run_window` exigir exatamente o valor `1`. Isso fez o hambúrguer desaparecer no uso normal quando a variável não existia.

`run_window` agora acrescenta `?kiraui=1&kira.desktop=1` por padrão. Somente `KIRA_UI_ENABLED=0`, `false` ou `off`, sem distinção de maiúsculas/minúsculas e ignorando espaços, gera `?kiraui=0&kira.desktop=1`. A opção “Desativar nova UI” continua gravando `localStorage['kira.ui.enabled']='0'`; com `kira.desktop=1`, esse valor local desativa a shell mesmo quando a URL contém `kiraui=1`.

O drag e o redimensionamento continuam condicionados exclusivamente ao modo explícito “Organizar painéis”, disponível no menu. O teste `scripts/test_kira_ui_flag_defaults.py` cobre a tabela de decisão de `KIRA_UI_ENABLED` e impede a repetição desta regressão.

### D30. Prontidão visível durante inicialização lenta

As medições instrumentadas em 5 partidas frias (4 concluídas e 1 sem chegar a `FUNCTIONAL_READY`) e 3 partidas aquecidas concluídas mostraram preparo/token e conexão da sala em aproximadamente 1–3 s, mas `FUNCTIONAL_READY` em aproximadamente 61–64 s. Não há evidência suficiente para alterar a conexão LiveKit, `attachAgentAudio()`, o watchdog ou a rotação de chaves.

Como a latência restante é de prontidão do agente/pipeline, a nova UI exibe o selo discreto “Kira iniciando…” durante os estados de conexão e “Kira pronta” somente quando o snapshot recebe `FUNCTIONAL_READY`/`ui_ready`. O selo não expõe erro interno e não altera o fluxo de sessão.

### D31. APIs Ativas continuam no painel original

Transcrição e APIs Ativas não migram para o `WindowManager`. O painel legado permanece responsável por esses dados e continua sendo movido e redimensionado pelo modo explícito “Organizar painéis”. O plano antigo de `TranscriptPanel`/`ApisPanel` fica fora do escopo.

O snapshot de `/api/api-identity/snapshot` é sanitizado no ponto de apresentação: chaves com `key`, `token`, `secret`, `password`, `authorization`, `credential` ou `private` são descartadas recursivamente; e-mails aparecem mascarados e o valor completo fica somente no atributo `title`. O renderer usa apenas `textContent`/atributos, nunca `innerHTML` com dados do snapshot.

### D32. Sistema Vital único

Não existe painel `system` no `WindowManager`: o Sistema Vital (painel legado `#kira-vitals-panel`) é a única visão de CPU, RAM, disco, rede e GPU. Ele consulta `GET /api/ui/system-stats` a cada 1 s somente enquanto está visível; o backend lê `psutil` em thread, sem bloquear o event loop, e métricas indisponíveis são sinalizadas só na própria linha.

### D33. Polling cooperativo

Painéis que consultam dados usam intervalo de 2 segundos somente quando estão abertos, visíveis e o documento não está oculto. `AbortController`, timers e listeners são encerrados em `unmount`; minimizar, trocar de tela ou fechar dispara a pausa por meio do ciclo de visibilidade do `WindowManager`.

### D34. Conteúdo externo hostil

Dados externos dos painéis são inseridos somente com `textContent` e `createElement`. Links e imagens passam por parser que aceita apenas `https:`; a fonte do artigo usa abertura externa com `noopener,noreferrer`. O vídeo aceita somente `videoId` de 11 caracteres e monta a origem fixa `youtube-nocookie.com/embed` com sandbox restrito. Ações que mudariam estado não são expostas nesta fase.

### D35. CSP fica para uma fase futura

Não foi adicionada CSP global nesta fase para não alterar o legado. A proposta futura deve cobrir os hosts hoje usados pelo app: `self`, fontes do Google, `cdn.jsdelivr.net`, `cdnjs.cloudflare.com`, `unpkg.com`, `upload.wikimedia.org`, `commons.wikimedia.org`, `www.youtube-nocookie.com`, `www.youtube.com`, `w.soundcloud.com` e o backend local `127.0.0.1:3000`, com `frame-src` e `connect-src` revisados por origem antes da ativação.

## 2026-10-14 — Fase 6: mídia autônoma dentro da janela

> A solicitação da Fase 6 usava D34–D40, mas D34 e D35 já registravam decisões da Fase 4. Os registros abaixo continuam a sequência para preservar o histórico existente.

### D36. Ações Kira → UI passam pelo backend local

O agente envia ações por `POST /api/ui/actions` ao backend local; o backend valida o schema e publica pelo único WebSocket novo `/ws/ui-actions`. O fluxo não usa canal de dados LiveKit nem cria uma segunda conexão de voz.

### D37. Provedores e allowlist de mídia

Artigos usam Wikipedia, imagens priorizam Wikimedia Commons e Openverse é opcional. Vídeos usam YouTube Data API somente quando `YOUTUBE_API_KEY` está configurada; sem a chave o painel de vídeo não abre. URLs externas são aceitas apenas em HTTPS e em hosts allowlisted pelo backend.

### D38. Modo seguro de pesquisa

`KIRA_MEDIA_SAFE_MODE=1` é o padrão. YouTube usa `safeSearch=strict`, Openverse usa `mature=false` e o Commons não é tratado como filtro nativo. A galeria começa com miniaturas e amplia somente após interação.

### D39. Interruptor de mídia automática

`KIRA_MEDIA_ENABLED=1` é o padrão e pode ser alternado pelo menu. Desligado, `show_media` responde que a mídia foi desativada pelo usuário e nenhuma pesquisa é iniciada.

### D40. Status de pesquisa não sobrescreve o status de voz

A ação `status` aceita `scope: "media"`. O `StatusBar` usa esse escopo para mostrar etapas de pesquisa sem substituir o estado de voz existente.

### D41. Conteúdo de pesquisa é normalizado antes da UI

O backend descarta resultados sem fonte/licença válida e URLs fora da allowlist. A UI renderiza conteúdo externo com `textContent`/`createElement`; somente o clique explícito em “Abrir fonte” pode abrir um navegador externo.

### D42. Falhas de pesquisa são parciais e não bloqueiam a conversa

Cada fonte tem timeout assíncrono curto; falhas parciais produzem status amigável e não stack trace na interface. `show_media` retorna rapidamente enquanto a busca continua em background.

### D43. Janelas satélite (Janela → Nova janela)

A janela 1 (`w1`) é a única que mantém LiveKit, microfone, `session/prepare` e `attachAgentAudio`. Uma janela satélite é outra janela real do Windows criada em tempo de execução com `webview.create_window` (PyWebView/Qt: janelas filhas são criadas na thread principal do Qt por sinal) e abre `/?kiraui=1&window=<id>&role=satellite`, servida como `interface/satellite.html`: uma página leve, sem o orbe, sem LiveKit e sem token interno, que só lê `/ws/transcription`, `/ws/runtime-status` e `/ws/ui-actions` (ações filtradas por `windowId`; sem `windowId` vale a janela 1) e consulta `/api/ui/system-stats` e `/api/api-identity/snapshot` apenas enquanto o conteúdo está visível. Conteúdos: relógio, transcrição, APIs ativas, Sistema Vital e painéis de mídia. O orbe fica fora de escopo: exigiria um segundo contexto WebGL e tocar em `kira-3d.js`.

`services/ui_windows.py` guarda o registro (windowId `^[a-z0-9_-]{1,32}$`, máximo 3 janelas extras, geometria lembrada por janela) e expõe `POST/GET /api/ui/windows`, `PATCH/DELETE /api/ui/windows/{id}`, restritos à origem local ou ao token interno. A persistência em `configs/windows.json` é opcional (`KIRA_WINDOWS_PERSIST=1`, escrita atômica; padrão desligado). Fechar a janela 1 (que vai para a bandeja) fecha os satélites; `setQuitOnLastWindowClosed(False)` impede que fechar o último satélite encerre o app Qt.

Limitações: a posição vem do Qt (monitores com coordenadas negativas funcionam); o título nativo usa travessão (“Kira — Janela N”); janelas satélite compartilham o perfil do WebEngine, mas não recebem permissões de mídia porque nunca pedem microfone.

### D44. Janelas fixas, widgets e galeria

O menu Janela tem um único botão "Nova janela": cria uma janela fixa (perfil em `configs/windows.json`, schema v2, escrita atômica; máximo de 5 perfis e 3 janelas abertas) com nome editável no próprio cartão. O menu ⋯ de cada cartão oferece Focar, Renomear, Duplicar, Início automático e Excluir; o clique "fora" do menu lateral usa `composedPath()` porque o redesenho da lista removia o alvo do clique antes do tratador do documento. `services/ui_windows.py` mantém também janelas temporárias (usadas por `open_window`), validação de widgets (tipos conhecidos, geometria limitada, opções JSON de até 8 KB) e descarte do layout antigo.

A janela satélite nasce vazia. Cada widget vive em `interface/assets/js/ui/widgets/` agrupado por categoria (tempo, calendário, informação, notícias, sistema, Kira, produtividade); a galeria monta o widget real em miniatura com cada variação de estilo. Widgets "sem container" mostram só o conteúdo (arraste segurando e movendo, alças e ⋯ só no hover); a moldura é opção por widget. Os widgets só atualizam com a janela visível e dados externos passam pelo backend (`services/ui_widgets_api.py`: timeout, limite de 1,5 MB, cache, hosts públicos https).

### D45. Sistema por stream

`SystemCollector` (`services/ui_system_stats.py`) é o único coletor: inicia no primeiro assinante de `GET /api/ui/system-stream` (SSE, 1 quadro por segundo), reaproveita a coleta para todos e para quando o último assinante sai. A lista de processos (nome, CPU e memória agregados por nome, sem caminhos nem linha de comando) e os aplicativos com janela só são calculados quando algum assinante pede `top=true`, a cada 2 s. A GPU é consultada em intervalo próprio e nunca bloqueia o quadro. O Sistema Vital da janela principal usa o mesmo stream.

### D46. Interesses locais para notícias

`configs/interests.json` guarda termos com peso, aprendidos de falas do usuário, pesquisas e pedidos de mídia, com decaimento; é editável e pode ser limpo pelo widget (`/api/ui/interests`). O ranking das notícias combina interesse e recência e remove títulos repetidos. Nada além das consultas RSS e de busca sai da máquina.

### D47. Fala cortada: causas medidas e o que mudou

Os cortes vinham de quatro pontos, provados com o rastreio `runtime.gemini_trace` (conteúdo enviado ao Gemini, tool calls, `interrupted`, `generation_complete`/`turn_complete`, uso de tokens):

1. O plugin do Google emite `input_speech_started` antes de toda geração que o usuário não pediu (continuação depois de tool). O LiveKit lia como "usuário falou", cortava a fala e o agente segurava a continuação esperando uma transcrição que nunca vinha. `KiraRealtimeSession` suprime esse evento sintético; só o `interrupted` real do servidor conta (log `BARGE_IN`).
2. Tools de interface bloqueantes partiam o turno: o Gemini pausava, o LiveKit só devolvia a resposta da tool depois de tocar o áudio e a continuação vinha curta, vazia ou falando o nome da tool. As tools de interface (`plan_visuals`, `show_media`, `show_videos`, `briefing_section`...) são `NON_BLOCKING` e a sessão responde "ok" com `scheduling=SILENT` no mesmo instante em que a chamada chega; o efeito roda em paralelo e a tool termina com `StopResponse`, para o LiveKit não esperar a fala acabar nem mandar uma segunda resposta (essa espera travava o turno).
3. O agente bloqueava (e tentava cancelar) a geração que continua a resposta depois de uma tool (`GEMINI_NO_TURN_ID_BLOCKED`). A sessão marca essas gerações (`is_tool_continuation`) e o agente as aceita como a mesma resposta.
4. Dois `wait_for` de 30 s envolviam a espera da reprodução; ao estourar, cancelavam a espera do `SpeechHandle` e a fala parava exatamente em 30 s. O limite agora vale para a resposta começar; fala com áudio saindo nunca é cancelada. O destravamento de "falando" (`VOICE_SPEECH_LOCK`) passou a olhar o tempo sem áudio, não a duração da fala.

Também: a transcrição de saída do Gemini chega depois do áudio e o texto sincronizado do LiveKit perdia o final; o texto publicado espera a geração terminar e usa o texto gerado completo. Barge-in fica ligado com início de fala de sensibilidade baixa e 400 ms de fala mínima (`KIRA_GEMINI_BARGE_IN`, `KIRA_GEMINI_BARGE_IN_MIN_SPEECH_MS`). Toda fala encerrada no meio da frase gera `SPEECH_CUT reason=...`.

Ajustes medidos depois: o `turn_complete` do Gemini chega segundos depois do `generation_complete`, então, passados 3 s, só o canal de áudio é fechado (o turno continua aberto até o servidor confirmar). O limite de 5 s do plugin para a geração começar virou 15 s (`KIRA_GEMINI_GENERATION_CREATED_TIMEOUT_SECONDS`), e o vigia `ready_to_speak` não dispara enquanto uma tool de dados (clima, notícias) ainda não respondeu. Nenhuma limpeza de "fala pendente" roda enquanto há áudio saindo (`speech_playing`). O casamento aproximado de comandos ignora frases longas (evitava "fala de novo" dentro de uma pergunta comum) e "sistema" só conta como palavra inteira. Um pedido de apresentação passa a ser o turno atual mesmo que o aviso de turno novo não tenha chegado (o painel de notícias não abria por isso).

### D48. Imagens acompanham a narração

A Kira declara de 3 a 6 momentos com `plan_visuals` (uma imagem boa por momento, na ordem da fala). O visualizador mostra uma imagem grande por vez, sem faixa de miniaturas (⋯ "ver todas"), legenda curta em português e avança quando as palavras do momento aparecem no texto que a Kira está falando (`TranscriptionReceived` do LiveKit, sincronizado com o áudio, vira o evento de janela `kira:spoken`). Não há avanço por tempo. Uma tool para avançar manualmente foi testada e removida: o modelo disparava todas as chamadas de uma vez.

### D49. Pesquisa e apresentação

`ResearchController` cria um `requestId` por pedido, publica estados reais (sem percentual), entrega as seções conforme ficam prontas, cancela o pedido anterior e descarta resultados atrasados. O contrato `present`/`present_patch` é validado no backend e no front (allowlist de tipos de seção, links só https, imagens só pelo proxy, `textContent` sempre). `ConversationPresentationCoordinator` usa o `turn_id` existente do agente: turno novo invalida apresentações anteriores e interrupção congela a narração até o próprio usuário pedir para continuar. O painel `presentation` aplica patch por seção sem recriar o que não mudou.

### D50. Fontes de dados

Clima pelo Open-Meteo (cidade dita ou cidade autorizada em `configs/location.json`; sem cidade, a Kira pergunta). Notícias por RSS e busca no Google News RSS, com agrupamento do mesmo acontecimento, marca de "preliminar" e rótulos automáticos de tecnologia; ao Gemini vai só um resumo sem links dentro de `<dados_nao_confiaveis>`. Eleição pelo TSE, com tipo do dado, status da apuração e conferência de coerência antes de qualquer gráfico. Vídeos pelo YouTube Data API (uma implementação só, usada também pelo `media_search`), player carregado no clique, destruído ao fechar e voz da Kira abaixada enquanto toca. Gráficos validados (`validate_chart`): lacuna fica lacuna, unidades iguais, rosca só quando soma 100%.

### D51. Agenda, e-mail e saúde desligados por padrão

Agenda e e-mail usam OAuth do Google para app de computador (PKCE, retorno no próprio backend, escopos somente leitura) e só ligam com `KIRA_CALENDAR_ENABLED=1`/`KIRA_EMAIL_ENABLED=1` e credencial do app em `KIRA_GOOGLE_CLIENT_ID`/`KIRA_GOOGLE_CLIENT_SECRET`. Tokens e dados de saúde ficam cifrados com a DPAPI do Windows em `configs/secure/` (fora do git). Saúde só lê arquivos que o usuário importa depois de consentir e pode ser revogada e apagada por botão ou por voz com confirmação. O briefing junta clima, agenda, notícias e lembretes em paralelo; e-mail só com autorização em `configs/briefing.json`.

### D52. Sala antiga, desempenho da interface e tempo de resposta

A Kira ficava "pronta" e muda quando o LiveKit Cloud entregava ao worker o job de uma sala da sessão anterior (o app fechado deixa a sala viva); o agente aceitava esse job e recusava o da sala certa como duplicado. O worker agora pergunta ao backend qual sala a UI preparou (`/api/session/debug`) e recusa as outras (`AGENT_JOB_REJECTED_STALE_ROOM`); se o backend não responde, aceita como antes.

Interface: a GPU (GTX 550 Ti, driver antigo) está na blocklist do Chromium e toda a pintura era feita na CPU; trocar de aba nas configurações levava ~1 s (2,6 fps). O QtWebEngine sobe com `--ignore-gpu-blocklist --enable-gpu-rasterization --num-raster-threads=4` (59 fps na mesma troca). `KIRA_GPU_RASTER=0` volta ao raster por software se o driver der problema.

Tempo de resposta (texto, medido do envio até o som na UI: de 5 a 8 s para 3 a 4,5 s):
- a busca no mem0 rodava síncrona dentro do loop do agente e criava conexão nova a cada turno (1,4 a 3 s); agora usa provider compartilhado com keep-alive, roda fora do loop e espera no máximo 0,8 s (`KIRA_MEM0_REPLY_TIMEOUT_SECONDS`);
- `thinking_budget` do Gemini Live passou a 0 por padrão (primeiro áudio ~0,7 s antes; `KIRA_GEMINI_THINKING_BUDGET=auto` volta ao padrão do modelo);
- `web_search` só para fatos que mudam com o tempo; conhecimento geral é respondido direto;
- com Gemini Live, os atalhos locais (conta simples, cache) não são mais falados pelo TTS separado: a cota gratuita dele estoura (429), a fala ficava presa 15 s e o erro era lido como cota do LiveKit, pondo a voz em modo texto. O classificador ignora o nome do plugin (`livekit.plugins...`) ao procurar "livekit" no erro;
- clima e notícias reaproveitam a conexão HTTP e as cidades geocodificadas (de ~3 s para ~0,6 s por consulta repetida).

Boot: o import de `core.realtime` (plugin Google, torch) levava de 9 a 25 s dentro do job. O torch só é importado se o VAD/denoiser estiverem ligados (estão desligados), e os módulos de voz são pré-carregados numa thread quando o worker sobe; do job à sala conectada caiu de 18 s para 7 s.

Limitação conhecida: um texto novo enviado enquanto a Kira ainda gera uma resposta longa espera o servidor terminar a geração anterior (até ~12 s). Com detecção automática de atividade, o Gemini Live só aceita interrupção vinda de áudio (barge-in por voz funciona).

### D53. Microfone, saudação, fim da fala, imagens e painéis (sessão de 2026-10-21)

Causas medidas nos logs da sessão do usuário e correções:
- Microfone: a detecção de início de fala estava em sensibilidade LOW com 400 ms de fala mínima (escolha minha na D47 para evitar barge-in falso); o Gemini transcreveu 1 de ~10 falas. Voltou para HIGH com 200 ms (`KIRA_GEMINI_START_SENSITIVITY=low` restaura a anterior). Efeito colateral: voz de quem está perto do microfone também é ouvida.
- Saudação muda e turnos vazios: o `generate_reply` do plugin mandava a instrução como fala do próprio modelo e um usuário dizendo "."; o modelo de áudio respondia vazio. A instrução vai como nota interna no turno do usuário.
- Fala cortada no fim: o Gemini envia o áudio mais rápido que o tempo real; sem pedaço novo por 3 s, o pipeline declarava a fala terminada e a "sincronização de estado" chamava `session.interrupt(force=True)` com áudio ainda no buffer (notícia: 11 de 18 s tocados; história: 16 de 34 s). Essas verificações agora consultam `speech_playing` (duração do áudio recebido). Os logs `GEMINI_AUDIO_RECEIVED` e `AUDIO_PLAYBACK_FINISHED` comparam recebido x tocado.
- Imagens da história: a busca de cada momento juntava o assunto ("descoberta do Brasil primeira missa") e o Commons, que exige todos os termos, voltava vazio; todo momento caía nas imagens genéricas do assunto. Cada momento é buscado sozinho, depois pelo artigo da Wikipédia em português e só então com o assunto. O gatilho automático de imagens do texto (`story.start`) não substitui mais um plano declarado durante a busca dele.
- Notícias sem imagem: o RSS de busca do Google News não traz imagem. Pedido genérico usa os feeds dos veículos; busca específica junta busca e feeds, resolve o link do Google News para o endereço real e usa a `og:image` da página do veículo (redirecionamentos seguidos à mão, guarda de SSRF a cada salto).
- Painéis: apresentações (notícias, clima, briefing) não passavam pelo registro de painéis, então nunca expiravam nem apareciam em `list_active_panels`. Agora passam; painel aberto pela Kira expira 45 s depois de aberto/atualizado e só sai 20 s após ela parar de falar; um painel novo da Kira substitui o anterior. `list_active_panels` descreve painéis (assunto, legendas das imagens) e janelas extras.
- Cabeçalho das janelas: ícone de contorno pelo conteúdo (jornal, livro, nuvem, calendário...) no traço da barra lateral.
- Clima: sem cidade na frase, usa a última cidade consultada na sessão (só em memória).
- História contada duas vezes: o Gemini às vezes fala tudo e só no fim chama `plan_visuals`; qualquer resposta à tool (até "não repita") abria uma continuação repetindo a fala inteira. Tool de interface chamada depois de 120+ caracteres falados não recebe resposta (é NON_BLOCKING; o efeito roda igual).
- Ruído virando ação: com sensibilidade alta, um "." transcrito gerava tool aleatória (placar, música, câmera). Tool chamada num turno de voz cuja transcrição não tem nenhuma palavra é recusada (`GEMINI_TOOL_CALL_REJECTED_NOISE`).
- "O que está aparecendo na tela?": o roteador de visão respondia um texto pronto e falso ("tela compartilhada...") pelo TTS separado, que travava. Com a visão de tela desligada, a pergunta vai ao Gemini, que consulta `list_active_panels`.
- O prazo dos painéis conta do fim da fala: o registro anota a cada 2 s, enquanto há painel, se a Kira está falando.

### D54. Voz: respostas duplas e voz que parava de ser ouvida (teste com microfone falso)

Testado com `--use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<wav>` (voz Maria do Windows) e o log `GEMINI_INPUT_AUDIO` (quadros e dBFS a cada 10 s):
- Voz que parava: a tool de interface chamada tarde ficava sem resposta (D53) e o Gemini, esperando por ela, ignorava toda fala seguinte. A resposta silenciosa agora é enviada quando o turno fecha; a continuação que o Gemini abre sozinho depois da tool tardia é silenciada (`GEMINI_LATE_TOOL_CONTINUATION_MUTED`), então a história não se repete.
- Resposta dupla: o Gemini responde sozinho ao áudio e, quando um portão do agente (memória, comando) também responde à transcrição, a resposta automática ou a continuação dela virava segunda fala. Geração automática para uma fala já respondida pelo agente é bloqueada (`GEMINI_AUTO_REPLY_DUPLICATE_BLOCKED`).
- "7 x 8" abria o X (Twitter): o "x" isolado só conta como site com contexto ("abre o x", "no x").

### D55. Aba Kira, briefing em palco, painéis saindo da orbe, Windows e lembretes

- Aba "Kira" nas configurações (`configs/kira_settings.json`, fora do git; API `/api/ui/settings`, só origem local): cidade, agenda, e-mail, saúde, WhatsApp, música, visão de tela, avisos por voz, proatividade, horário de silêncio, seções do briefing, temas de notícia e interesses. O `.env` continua valendo (ligado lá fica ligado). Durante o silêncio os lembretes não são falados (o sininho mostra) e saem depois.
- Briefing em palco (`mode: "stage"` no contrato): só entram seções ligadas e com fonte; a seção que a Kira está narrando aparece grande, as anteriores encolhem para o lado e, 4 s depois de ela parar de falar na última, todas se juntam no resumo (`stage: "summary"`). O que falhou ou está desligado não é citado na fala.
- Painéis abertos pela Kira nascem da orbe (centro da tela) e voltam para ela ao fechar; respeita `prefers-reduced-motion`.
- Windows: listar janelas e apps em segundo plano, minimizar/maximizar/restaurar/focar, fechar a janela (WM_CLOSE) separado de encerrar o processo, apps instalados (`Get-StartApps`), brilho (WMI, só monitores que aceitam). Processos do sistema e da própria Kira são protegidos.
- Lembretes: repetição a cada N horas por D dias (remédio de 8 em 8 h por 10 dias); lembrete perdido pergunta se o usuário fez.
- Imagens: objetos homônimos (moeda com Cabral, avião "Pero Vaz de Caminha") são descartados; prioridade para títulos com as palavras do momento.

### D56. Painel congelado, briefing interrompido, lembrete cortado e animações

- Painel em "Pesquisando" e briefing parando no clima: pela voz o Gemini chama a tool antes de a transcrição chegar; o turno da fala era registrado depois e o coordenador descartava os resultados como de turno antigo. Pedido feito há menos de 12 s passa a ser do turno novo.
- Briefing: `briefing_section` não é mais tratado como tool tardia (a continuação dele é o resto do briefing). O palco também segue a fala: ao dizer "clima", "notícias", "lembretes", a seção aparece mesmo que a ferramenta venha atrasada.
- Lembrete cortado no primeiro segundo: a geração pedida pelo próprio lembrete era bloqueada como "geração sem turno". Liberada para o dono atual da fala; lembrete e alarme não esperam a pausa de 12 s depois de uma resposta; o texto do lembrete entra no contexto do Gemini uma vez só; a espera de reprodução respeita o áudio ainda no buffer.
- "Me lembra às 11:19…" caía no portão de consulta de memória ("o que você lembra sobre a Kira"). Pedido de lembrete (com horário) não é consulta de memória.
- Duas agendas de lembrete: as tools antigas (`criar_lembrete*`, `cancelar_lembrete`) gravavam numa agenda que não aparece no sininho nem fala. Removidas; tudo vai para `create_reminder` (agora também mensal).
- Animações: o Windows com animações desligadas fazia o Chromium pedir movimento reduzido e os painéis apareciam sem efeito. Aba Kira: "Animações" Sempre (padrão) / Seguir o Windows / Desligadas.
- "Mostra de novo" (janela) abria imagens do tema "novo": o gatilho automático ignora "de novo/de volta" e temas genéricos (janela, notícias, clima...).


### D57. Latência da voz, fala duplicada, lembretes, painéis, notícias e visão de tela (2026-10-21)

- Latência medida por turno (`TURN_LATENCY user_end_to_first_audio_ms vad_ms gemini_ms playout_ms`): mediana 4,3 s → 3,1 s, pior 4,9 s → 4,0 s. `send_queue` local sempre 0 e playout no agente ~0 ms; jitter do cliente ~120 ms. O Gemini Live nativo puro, na mesma rede e chave, leva 2,0–3,1 s: a meta de 1,2 s fica abaixo do piso do modelo. Único ajuste: silêncio de fim de fala 700 → 500 ms (`KIRA_GEMINI_END_SILENCE_MS`).
- Fala duplicada: fala de ação passava pelo roteador visual e o pipeline manual pedia outra resposta enquanto a automática do Gemini já tocava. Se o Gemini já responde à fala (12 s), o pipeline não pede outra; duplicada bloqueada é silenciada no áudio, não só na transcrição.
- Lembrete: estilo sorteado sem repetir, últimas 5 falas como "já dito", abertura diferente da anterior; texto do usuário só como dado. Sem fala em 4 s (`KIRA_REMINDER_CREATIVE_TIMEOUT_SECONDS`) cancela e fala uma de 13 frases prontas. A transcrição não publica mais "Lembrete: X" antes da fala real.
- Painéis: margem de 24 px, altura máx. 85%, reposicionados um quadro depois de montar e no resize (só os que o usuário não moveu). Satélite encaixa widgets e layouts salvos maiores que ela.
- Notícias: og:image repetida entre matérias é a imagem genérica do site (páginas de placar do ge) e é descartada; miniatura WebP de 480 px no proxy (`&w=480`); cartão sem foto mostra o selo do veículo.
- Visão de tela: captura por `ImageGrab` (sem `mss`), visão por chamada separada do Gemini (2.5 Flash) com segundo olhar ampliado no melhor candidato (`KIRA_SCREEN_REFINE`); erro do centro 0,5–2,9 px no teste real, ~8 s com os dois olhares. A tool é bloqueante no Gemini: declarada NON_BLOCKING, a Kira dizia "achei" antes do resultado. "Onde está/cadê" não passa mais pelo pipeline visual antigo. `KIRA_SCREEN_VISION_ENABLED` + interruptor "Visão de tela".
- Windows: Calculadora e outros apps UWP (janela do ApplicationFrameHost) apareciam como "não encontrados"; a proteção de processo do sistema agora vale só para encerrar, não para listar/minimizar/fechar janela.

### D58. Visão dos monitores, seletor de tela, briefing em cartões e atalhos globais (2026-10-21, noite)

- A Kira só via a própria interface: o pywebview liga `--use-fake-ui-for-media-stream`, que faz o compartilhamento escolher sozinho a tela principal (onde fica a janela da Kira). A flag é filtrada; `services/screen_share_picker.py` trata `desktopMediaRequested` (todos os monitores, um monitor ou uma janela) e libera microfone, câmera e tela em `permissionRequested`. `ScreenCaptureEnabled` precisa estar ligado.
- "Todos os monitores": a página pede uma captura por monitor (as extras são respondidas sem perguntar), junta lado a lado num canvas e publica um único vídeo de compartilhamento no LiveKit.
- `locate_on_screen` só funciona com a visão ligada e só no que foi compartilhado. O "ligado" vem de `vision_mode_enabled` + compartilhamento ativo (o `effective_active` do backend fica falso porque os quadros chegam só ao agente).
- Pergunta visual: modelos descontinuados (404) saíram da rotação; troca de chave sem espera; a resposta é falada no próprio turno (pela fila ela esperava o pedido que a chamou e travava 30 s); se a análise não volta, o Gemini Live responde olhando o vídeo.
- Briefing em palco sem moldura: cartões soltos, o anterior vira miniatura no canto superior esquerdo. Notícias contadas ficam 6 h fora do briefing.
- Atalhos globais por `RegisterHotKey` (o app em foco não recebe a combinação); microfone "alternar" ou "segurar para falar".
- Fechamento repentino às 19:29: violação de acesso dentro de `Qt6WebEngineCore.dll` no python.exe (Visualizador de Eventos). Causa não provada pelos logs; suspeitos: raster forçado na GPU que está na blocklist (`KIRA_GPU_RASTER=0` desliga) e a autocaptura da própria tela, que deixou de existir com o seletor.

### D59. Aparência (três orbes, fundos) e CPU com a janela parada ou minimizada (2026-10-22)

- Orbes "Círculo" e "Partículas" em canvas 2D (`interface/assets/js/ui/appearance/`); a galáxia continua sendo o `kira-3d.js`, só pausada quando outro orbe está na tela. Pontos e traços desenhados em lotes por cor e o brilho guardado como imagem: ~1–2 ms por quadro.
- CPU medida no processo do navegador (sessão aberta, Kira quieta): o renderizador ficava em 35–39% de um núcleo mesmo com tudo parado e 30% minimizado (83% sem sessão). Causa: AudioContext que nunca fechavam (um por áudio/stream do animador do orbe; 6 vivos após uma sessão), cada um na taxa da placa de som, 192 kHz nesta máquina. Agora um só contexto de análise, a 48 kHz (taxa em que os limiares foram calibrados), suspenso com a janela oculta; o som de lembrete suspende o seu ao terminar.
- Laços de animação pediam quadro a cada refresh (121 por segundo) mesmo desenhando 10–20: parados, o analisador de voz lê 10×/s e os orbes esperam por timer. Resultado: renderizador parado 39% → ~20%, galáxia 72% → 43%, minimizada 30% → ~9%; a voz continua tocando minimizada.
- Interesses das notícias: só pedidos de assunto ensinam ("notícias sobre X", "história de X", "quem foi X", pesquisas); antes toda fala ensinava cada palavra.

### D60. Reconhecimento de voz: só o dono dá comandos (2026-10-22)

- O identificador (Resemblyzer, já previsto no requirements) nunca rodava: a biblioteca não estava instalada. Instalada no venv do agente com numpy 1.26.4 preservado; o modelo (PyTorch, ~270 MB) só carrega depois que existe voz cadastrada.
- Cada trecho de fala é identificado quando termina (0,7 s de silêncio), numa thread; o áudio enquanto a Kira fala é ignorado (eco). Sem cache (devolvia o último falante por 10 s) e sem o auto-aprendizado a partir de 0,85 (pôs a voz de outra pessoa no perfil do dono no teste); só aprende com 0,90+ e no máximo a cada 5 min.
- Bloqueio em `_handle_tool_calls`: voz que não é a do dono (`KIRA_OWNER_NAME`, padrão Alan; mínimo `KIRA_OWNER_MIN_SIMILARITY` 0,80) só usa ferramentas de informação e exibição; as outras recebem "BLOQUEADO" e a Kira pergunta quem é. Texto digitado não é bloqueado. Sem voz do dono cadastrada, nada muda.
- Cadastro e lista pelas tools `registrar_voz` / `vozes_cadastradas`. O fluxo antigo (gravar 5 s, frases prontas no pipeline manual) foi removido: falava junto com o Gemini ("Beleza, cancelei o cadastro" repetido).
- O buffer de áudio da fala crescia sem limite com o VAD próprio desligado (~78 KB/s no agente); agora guarda só 8 s de trechos com voz.
- Teste com vozes sintéticas (Maria x Helena): similaridade 0,62–0,73 entre pessoas diferentes, 0,85–0,90 do dono. Não validado com vozes humanas reais nem com duas pessoas falando ao mesmo tempo.

### D61. WhatsApp sem navegador: bridge Baileys no lugar do Playwright (2026-10-22)

- Avaliado o WA-AKG (Next.js 15 + Prisma + Baileys): exige MySQL/PostgreSQL, painel e login próprios — pesado para este PC (6 GB) e duplica a interface da Kira. Aproveitado só o motor dele, o Baileys (`@whiskeysockets/baileys` 7.0.0-rc14), num bridge Node enxuto (`whatsapp_bridge/`), com o mesmo contrato HTTP do antigo (5050/5100); o lado da Kira (orquestrador, confirmação, "Kira:") não mudou.
- O antigo (Chromium invisível via Playwright, ~500 MB em disco com o perfil) tinha erros de thread (greenlet) e só achava contatos digitando na busca; foi apagado do disco (continua recuperável pelo índice do git). O bridge novo manda pelo número (lista da Kira ou contatos sincronizados do WhatsApp), em ~1 s.
- Novo: QR na própria aba WhatsApp, "Desconectar conta", envio de foto/vídeo/áudio/arquivo (`enviar_arquivo_whatsapp`), print da tela (`enviar_print_whatsapp`) e leitura das últimas mensagens (`ler_whatsapp`, marcadas como conteúdo de terceiros). Grupos e status não viram aviso.
- Todas as rotas do bridge, exceto `/status`, exigem o `KIRA_INTERNAL_TOKEN`. Um interruptor só (aba WhatsApp); desligado, nada sobe no boot. `node_modules` é instalado sozinho na primeira vez.
- Não validado: login real e envio/recebimento (precisam do QR escaneado pelo celular do Alan). Testado: conexão com os servidores do WhatsApp e QR em ~1 s, rotas, token, liga/desliga e limpeza de processo.

### D62. Baixar vídeo por voz (motor do yoinks) (2026-10-22)

- O yoinks é um app de terminal interativo sem API; usa o yt-dlp. A Kira usa o yt-dlp direto (`agent/runtime/video_download.py`), com ffmpeg embutido (`imageio-ffmpeg`) e `curl_cffi` para sites que exigem se passar por navegador.
- Link: o dito no pedido, senão o copiado, senão a barra de endereço do navegador mais à frente (acessibilidade do Windows via pywinauto, ~0,1 s, sem roubar o foco). Qualidade perguntada antes (melhor/1080/720/480/áudio mp3); H.264+AAC preferidos (tocam no WhatsApp). Pasta `Downloads\Kira` (`KIRA_DOWNLOAD_DIR`). Roda em segundo plano e a Kira avisa ao terminar; "baixa e manda pro X" envia pelo WhatsApp (até 64 MB).
- YouTube: este IP recebe "confirme que não é um robô" e o yt-dlp não lê cookies do Chrome/Edge no Windows (DPAPI/app-bound). Funciona com cookies exportados em `configs/secure/ytdlp_cookies.txt` (`KIRA_YTDLP_COOKIES`). Testado de verdade: archive.org (vídeo 360p, 62 MB) e Dailymotion (mp3).

### D63. Criar imagens por voz (2026-10-22)

- Fooocus (SDXL local) precisa de GPU com 4 GB+; a GTX 550 Ti (1 GB, Fermi) não roda. O modelo de imagem do Gemini tem cota zero no plano gratuito ("limit: 0") — só com cobrança. Padrão: Pollinations (Flux na nuvem, grátis, sem chave), 1 imagem a cada 45 s por IP (a Kira espera e tenta de novo uma vez); `POLLINATIONS_TOKEN` opcional tira o limite. Pequena marca d'água no plano gratuito.
- `services/image_creation.py`: gera, salva em `Imagens\Kira` (`KIRA_CREATIONS_DIR`) e abre o painel "Criação" (título, abrir pasta, gerar outra, enviar no WhatsApp). Arquivo servido só para origem local e só com nome no formato gerado; o validador de ações da UI aceita esse único caminho local.
- Tools `criar_imagem` (prompt em inglês, título, formato) e `enviar_imagem_criada`.
- Visto no app: o Gemini Live às vezes responde 1011 (erro interno) logo após um pedido de imagem e cada reconexão reenvia o mesmo turno (3 de 6 tentativas). Isolado, com as mesmas 102 tools, instruções, NON_BLOCKING, Google Search e registro da conversa: 0 de 12. Não resolvido; a reconexão está fora do que pode ser alterado sem autorização.

### D64. Música estilo Spotify e mini player (2026-10-22)

- Aba Música reorganizada (mesmos IDs, todo o JS antigo intacto): biblioteca/playlists à esquerda, busca e listas no centro com gradiente, player fixo embaixo (capa e nome | controles e progresso | volume). Mini player no canto (capa, nome, tempo, barra, ⏮ ⏯ ⏭) quando há música tocando ou já tocada e a aba está fechada; espelha o player da aba, sem estado próprio.
- Encontrado: nesta rede o YouTube trata o IP como robô — todo vídeo dá erro 150 no player embutido (até os mais comuns) e o plano B (yt-dlp) recebe "confirme que não é um robô". O plano B agora usa os mesmos cookies do download (`configs/secure/ytdlp_cookies.txt`); sem eles, música do YouTube não toca. Não validado com áudio real por causa disso.

### D65. Olho de Deus (2026-10-22)

- Modo secreto: a frase do Alan (`KIRA_GODS_EYE_PHRASE`, padrão "protocolo olho de Deus") faz a Kira chamar a tool `olho_de_deus`; a interface esmaece e um globo (three.js já carregado, textura noturna local de 158 KB, imagem da NASA via exemplos MIT do three-globe) toma a tela. Voz: "mostra terremotos", "aviões sobre Fortaleza", "tira os satélites", "fecha". Mouse arrasta/aproxima, teclas 1–3 ligam camadas, setas giram, Esc sai.
- Fontes sem chave, buscadas pelo backend (`services/gods_eye.py`) com cache: terremotos USGS (2 min), aviões adsb.lol num raio de 20–460 km do lugar (15 s), satélites CelesTrak TLE (6 h, posição calculada no navegador com satellite.js carregado só ao ligar a camada), lugares por Open-Meteo. Dados viram números e textos curtos (texto só via `textContent`). Navios: sem fonte aberta sem chave — aparece desativado.
- Comando do agente vai por `POST /api/godseye/command` (token interno) e é validado (ações e camadas fixas, raio limitado) antes de virar `KiraGodsEye.command(...)`.
- Ao abrir, a galáxia pausa; ao fechar, o renderizador WebGL é descartado. Lugar pedido fica parado no centro até o Alan mexer. Medido aberto: renderizador ~11% da CPU (4 núcleos), abaixo da galáxia sozinha.

### D66. Pastas e arquivos por voz; Manus (2026-10-22)

- Checagem do Manus: a chave configurada é recusada (HTTP 401 em `MANUS_CLIENT_CREATE_TASK_FAILED`). Criação de PDF/slides/planilha pelo Manus não funciona até trocar a chave no `.env`; a Kira já avisa sem fingir que criou.
- As ferramentas de arquivo já existiam (`criar_item`, `abrir_item`, `renomear_item`, `mover_ou_copiar_item`, `excluir_item` com confirmação). Estendidas em vez de duplicadas: `criar_item` com `conteudo` grava a nota (nunca sobrescreve) e abre no Bloco de Notas; sem local, cria na Área de Trabalho (antes caía na pasta do projeto); renomear mantém a extensão; novas `compactar_item` (.rar pelo WinRAR, ou .zip) e `descompactar_item` (zip com bloqueio de caminho para fora da pasta, rar pelo UnRAR sem pedir senha, 7z/tar pelo tar do Windows), sempre numa pasta nova ao lado.
- Achados no app: "cria uma pasta… na área de trabalho" ia para o Manus ("trabalho" = documento) — pasta, nota, txt e compactação não são mais tarefa do Manus. "Kira, renomeia…" era tratado como conversa pelo filtro de comando explícito (faltavam renomear/mover/copiar e "pode/consegue + infinitivo"). A busca por nome gastava os 3 s na pasta do projeto antes da Área de Trabalho — pastas do usuário vêm primeiro. "Abre a pasta Teste Kira" era confundido com a pasta do projeto Kira.

### D67. Sessão longa: correções achadas no teste único (2026-10-22)

- Uma sessão com 17 pedidos seguidos (hora, clima, piada, notícias, 2 lembretes, pasta, nota, zip, música, imagem, Olho de Deus abrir/filtrar/fechar, WhatsApp, download, memória do dia).
- Tool longa trava o turno de voz: aos 30 s o pipeline desiste do turno, a fala seguinte (ex.: lembrete) entra por cima e o Gemini reconecta. Regra: tool que pode passar de ~5 s responde na hora e termina em segundo plano. `criar_imagem` (limite grátis do Pollinations, até ~50 s) e `tocar_musica` seguem isso; `baixar_video` espera até 6 s e, se terminou, já responde "baixei" (antes: "comecei" + aviso + eco).
- Avisos de tarefa pedida (DOWNLOAD, CRIACAO, MUSICA) não caem mais na pausa de 12 s pós-resposta (eram descartados) e são falados sem entrar no contexto do Gemini (`add_to_chat_ctx=False`), que às vezes os repetia.
- "Baixa esse vídeo em 480" era comando de volume ("baixa" = abaixar; 480 virava volume 100%). Download direto de .mp4 falhava em "480": teto de resolução agora por ordenação (`res:480`).
- Música: não havia tool para tocar pelo nome (o gate antigo nunca era chamado; o Gemini só abria a aba). `tocar_musica` busca, prefere faixa ≥ 90 s e só diz "tocando" se o player confirmar; se o YouTube recusar, avisa e aponta os cookies. O plano B usava o yt-dlp velho do PATH do sistema — agora o do venv.
- Visto e não alterado (área protegida): se o botão de iniciar for clicado no mesmo segundo em que acende, a UI cria outra sala enquanto a sala pré-preparada ainda recebe o agente; o agente recusa a segunda como duplicada e a Kira fica conectada mas muda. Esperar ~5 s antes de clicar evita.
- Nota em "documentos/Relatorios Teste" ia parar dentro da pasta do projeto (`agent\documentos\...`): o resolvedor de local não entendia "lugar/subpasta" e o último recurso era a pasta de trabalho do processo. Agora "lugar/subpasta" resolve e caminho relativo desconhecido vai para a Área de Trabalho.
- Prompt: pasta/nota/compactar não são Manus; "baixa esse vídeo" chama `baixar_video` com url vazio antes de pedir o link (o modelo às vezes pedia o link sem tentar).

### D68. Vídeo do YouTube no painel do canto (2026-10-22)

- Testado de verdade: nesta rede o YouTube marca a conexão como robô. Todo vídeo embutido dá erro 150/153 — no player da Kira, no Chrome sem tela e no Chrome normal (perfil novo), até no vídeo de demonstração oficial — e a página do YouTube pede "faça login para confirmar que você não é um bot". Não é a Kira nem o player: sem login não toca.
- Solução: os cookies do YouTube do navegador do Alan (o mesmo `configs/secure/ytdlp_cookies.txt` do yt-dlp) entram no navegador da Kira ao abrir (`services/youtube_cookies.py`, só youtube.com, `SameSite=None` para valerem no iframe, valores nunca no log). O botão "Fazer login" do próprio player abre no navegador do sistema, então não loga a Kira; login do Google dentro do QtWebEngine não foi tentado (costuma ser recusado e não dá para testar sem a senha).
- O player da aba Música (antes 1×1 px fora da tela) agora aparece no painel do canto com a barra do YouTube (`videoDock.js`); some com áudio do plano B ou parado; fecha pelo ✕ ou por voz; tela cheia leva a janela da Kira ao monitor principal (`/api/window/fullscreen`, volta à posição/maximizado de antes). O mini player só aparece quando não há vídeo.
- Voz: `tocar_youtube` (busca ou "mais recente do canal X" pela lista de envios do canal; prefere vídeo a Shorts) responde na hora e abre em segundo plano; `control_music` ganhou volume, tela cheia e fechar. "Volume da música/do vídeo" vai para o player, não para o Windows. Tocar por voz sem clique exigiu desligar `PlaybackRequiresUserGesture` no navegador da Kira.
- Achados no teste: aviso falado de erro passa pelo Gemini e ele chegou a fechar o vídeo por conta própria — o aviso de cookies agora vai na resposta da tool e o erro fica escrito no painel. O registro da última conversa fazia o Gemini achar que "o vídeo já tinha sido fechado" — o registro agora diz que o estado daquela conversa não vale. Busca do YouTube checava cada resultado em sequência (~5 s); agora em paralelo (~2,5 s).

### D69. Reconhecimento de voz novo, tolerância e segurança (2026-10-22)

- O Resemblyzer recusava o próprio Alan: nas sessões dele a nota da mesma voz variou de 0,46 a 0,86 (corte 0,70-0,78), com cadastro de uma amostra de 5 s, e o detector de tom chamava a voz dele de "feminina".
- Comparação em fala real (Mini LibriSpeech, 26 pessoas, cadastro 15 s, outros 1% aceitos): Resemblyzer recusa o dono 9% (1 s), 49% com ruído, 39% falando mais rápido/devagar; TitaNet small (NVIDIA NeMo, ONNX via sherpa-onnx) recusa 1,5%, 1,3% e 6,5%. Os exports WeSpeaker/3D-Speaker CAM++ no sherpa-onnx ficaram perto do aleatório nesse uso e foram descartados. TitaNet: ~50 ms por segundo de fala no i5-3450, sem PyTorch; modelo em `models/speaker` (fora do git).
- `VoiceBook`: cadastro cortado em janelas de 3 s (várias impressões), aprende amostras do uso com folga (nota ≥ 0,55, ≥ 1,5 s, uma por minuto), as do cadastro nunca saem.
- Corte 0,45 (`KIRA_OWNER_MIN_SIMILARITY`): pelo microfone da Kira todas as vozes pontuam ~0,1 a mais (uma voz sintética diferente chegou a 0,44; a dona a 0,71-0,95). Dúvida (0,35-0,45) vale como dono por 10 min após confirmação. Gênero só quando o tom é claro (<130 / >190 Hz, correção de oitava): 4% de erro em fala real, antes 10%.
- Voz desconhecida insistindo em comandos (uma vez por fala, janela de 5 min): pergunta quem é → agressiva → webcam ao vivo gravando 60 s + foto (Vídeos\Kira Segurança) → Win+L. No teste ao vivo, a tool que o próprio Gemini tentou chamar após o nível 3 contou como insistência e levou ao bloqueio do Windows; agora conta por fala.
- Transcrição mostra "VOZ · Alan", "VOZ · desconhecida" ou o nome cadastrado. Os perfis antigos (Resemblyzer) não servem para o modelo novo: o Alan precisa cadastrar de novo ("grava minha voz, eu sou o Alan" + ~10 s falando).

### D70. WhatsApp: contato duplicado, motivo real da falha e início automático (2026-10-22)

- "Manda pro Pedro" falhou porque a agenda tem dois números salvos como "Pedro"; a ponte recusava por ambiguidade e o agente tentava 3 vezes e dizia "a ponte do WhatsApp não respondeu". Agora a ponte guarda a última conversa de cada contato (histórico ao conectar e cada mensagem) e fica com quem tem conversa (se só um tem, ou se é 7 dias mais recente); senão responde "Pedro final 1234, Pedro final 5678; diga o final do número", e "Pedro final 5678" resolve. Erro 4xx da ponte não é repetido e o motivo vai para a fala.
- O card "APIs ativas" parava de consultar ao ver "desativado"/"aguardando ativação" no boot; ligar pela aba não o atualizava. A aba atualiza o card e "precisa iniciar" agora é "iniciando…" (continua consultando).
- A ponte só subia sob demanda (`WHATSAPP_AUTOSTART=false`, do tempo do Chromium). Agora o botão da aba decide: ligado, sobe ~12 s depois do boot (Node/Baileys, leve), para receber mensagens e mostrar "conectado".

### D71. Histórico de conversas (2026-10-22)

- "Não lembra das conversas passadas": o registro da última conversa guarda só 40 falas (e tinha sido limpo nos testes), a memória na nuvem (Mem0) está recusando por excesso de uso, e a ferramenta "lembrar o dia" lia um `memoria_diaria.json` que ninguém gravava desde junho (a gravação saiu do desligamento e o parâmetro ficou sobrando).
- Agora toda fala final do Alan e da Kira vai também para `memory/local/conversas/AAAA-MM-DD.jsonl` (fora do git, um ano). `lembrar_contexto_diario` busca por período (hoje, ontem, anteontem, semana, mês, DD/MM; vazio = 90 dias) e por assunto, levando a resposta da Kira junto da fala do Alan; o resultado vai marcado como registro, não instrução. O `memoria_diaria.json` antigo foi importado uma vez e o `DailyMemoryStore` saiu.

### D72. Citar um site não abre o navegador (2026-10-22)

- Contando o dia ("mexendo no Instagram"), a Kira abriu o Instagram na aba Internet: a regra do navegador abria qualquer site conhecido citado, mesmo sem pedido, e o Gemini ainda tentou abrir a aba de novo ("Tive um problema pra abrir aqui na aba"). Site conhecido agora só abre com verbo de navegar ("abre", "entra no", "vai para"); endereço digitado continua abrindo direto.

### D73. Painel Criação era descartado pelo backend (2026-10-22)

- A imagem era criada e salva, mas o painel nunca abria: o validador de ações do backend (`ui_actions_hub`) não conhecia o tipo "creation" e só aceitava imagem vinda do proxy, então descartava o painel em silêncio. O teste do painel usava um publicador falso e não passava por esse validador. Agora "creation" é um tipo válido e o caminho `/api/ui/creation/file/<nome>-<10 dígitos>.jpg|png|webp` (a mesma regra estreita da interface) é aceito; o teste passa a ação real pelo validador. Sem o painel, o Gemini buscava fotos na web (os "dois cachorros"); a descrição da tool agora proíbe usar show_images para a imagem criada.

### D74. Aba Música mais leve e painel de vídeo discreto (2026-10-22)

- A galáxia continuava sendo desenhada (pelo processador; a placa está bloqueada) atrás de qualquer aba aberta e disputava o CPU com a aba Música. Agora para enquanto uma aba cobre a tela e volta ao fechar (respeitando pausa manual e outra aparência). Medido com vídeo tocando: aba aberta 12,6% de CPU.
- Painel de vídeo: some com a aba Música aberta (o som continua); botão minimizar vira uma barrinha (título, restaurar, tela cheia, fechar); música posta pela própria aba volta minimizada; voz: "esconde/mostra o vídeo".
- Com cookies o YouTube toca no painel; música de gravadora que proíbe tocar fora do YouTube cai no plano B (só áudio, yt-dlp) — que tocava mas deixava o estado em "erro"; agora fica "tocando".

### D75. Olho de Deus até as ruas (2026-10-22)

- O globo (three.js, textura de 2048 px) não tem detalhe de cidade. Agora, no limite do zoom do globo, continuar aproximando troca com fade para um mapa de satélite real (Leaflet 1.9.4 do cdnjs, sem WebGL; Esri World Imagery + nomes de lugares e ruas) no ponto do centro do globo; afastar até o nível de continente volta ao globo no mesmo lugar. Com o mapa por cima o globo não é desenhado: 8% de CPU no mapa.
- No mapa: aviões ao vivo na área visível (raio calculado pela tela, 20-460 km, a cada 15 s, ícone girado no rumo), terremotos e câmeras públicas (Windy Webcams; só com `WINDY_WEBCAMS_KEY`, grátis — sem ela o globo explica como ativar). Textos dos popups sempre como texto.
- Voz: `olho_de_deus(detalhe=cidade|bairro|ruas|casas)` abre direto no zoom; `acao=globo` volta. Lugares: OpenStreetMap (Nominatim, acha bairros e pontos, cache 24 h) e Open-Meteo de reserva — antes "Benfica, Fortaleza" não era encontrado.
- A foto da Esri vai até o zoom 17 em Fortaleza; acima disso o mapa amplia a 17 em vez de mostrar "Map data not yet available". No mar não há foto aproximada (o aviso aparece lá). A roda do mouse aproxima em volta do ponteiro, como todo mapa.

### D76. "Pode mandar" por voz não enviava o WhatsApp (2026-10-23)

- O roteador de voz chama todo gate com `turn_id=`, mas `try_handle_whatsapp_command` não aceitava esse argumento: o TypeError era engolido, o envio ficava pendente para sempre e o Gemini respondia "mandei" sem envio real (depois chegou a imitar a nota `[WHATSAPP ENVIADO]` em voz). O teste agora confere a assinatura de todos os gates de voz e a confirmação ponta a ponta com envio falso.

### D77. "A tela está compartilhada" sem tela e sem pergunta (2026-10-23)

- Um quadro atrasado chegava depois do fim do compartilhamento e religava a "visão ativa"; o leitor da track agora para quando ela já foi finalizada.
- "Cria uma imagem de..." caía no roteador visual pela palavra "imagem" e virava pergunta sobre a tela (e ainda calava o aviso de imagem pronta). Pedido de criar imagem não é pergunta visual.

### D78. Olho de Deus com números reais (2026-10-23)

- O globo responde ao comando antes de as camadas carregarem: a contagem lida da tela era 0 e a Kira dizia "nenhum terremoto nem satélite". O backend conta direto das fontes (mesmo cache da tela) e entrega uma frase com os números; fonte que falhou vira "não respondeu", nunca zero. Aviões abrem junto por padrão.
- Aviões sobre Fortaleza: adsb.lol, airplanes.live, adsb.fi e OpenSky vieram vazios (rede de radares voluntária quase sem cobertura no Nordeste); com 0 a Kira avisa isso em vez de dizer que o céu está vazio.

### D79. Mapa e globo: transição e pino (2026-10-23)

- O Leaflet pinta o fundo de #ddd: afastar mostrava branco até a foto chegar. Fundo escuro e uma foto de baixa resolução por baixo (até o zoom 9), então área ainda sem foto fica borrada. O mapa só aparece com a primeira foto carregada (no máximo 1,5 s), "mostra as ruas" mergulha do alto até o zoom pedido e, ao voltar, o globo sai colado no ponto e se afasta suave.
- Lugar pedido ganha pino roxo com o nome, e a Kira sabe que está lá. Localizar na tela: lugar num mapa é marcado no mapa, nunca no mesmo nome escrito no título (antes ela destacou o cabeçalho).

### D80. Painel Criação só com a imagem (2026-10-23)

- Sem título, botões nem campo de WhatsApp (mandar ou gerar outra é por voz); a imagem ocupa o painel com margem fina. Tamanho padrão recalculado para caber entre o relógio e os controles em 1366x705 (imagem de 321 para 375 px). Saíram os endpoints que só os botões usavam; `/creation/send` agora exige o token (só a tool chama).

### D81. Cadastro de voz com barra (2026-10-23)

- O cadastro usava só os últimos 8 s do turno; contando só a voz quase nunca chegava aos 6 s e a Kira repetia "ainda é pouca voz". Agora `registrar_voz` abre uma gravação que soma a fala de várias frases até 15 s de voz (a da Kira não entra), com barra na tela (de 5 em 5%), "pode parar" quando enche e a nota `[VOZ SALVA]`/`[VOZ NÃO SALVA]` para a Kira dar o ok. Tempo limite: 150 s.
- Precisão, medida com o TitaNet em fala real: cada janela de 3 s da mesma pessoa fica a 0,79-0,95 do conjunto e a de outra voz a 0,23-0,50 (corte 0,65); meio a meio, a média entre janelas cai para 0,30-0,53 (uma pessoa: 0,70-0,85; corte 0,60). A voz do Alan não entra com outro nome e outra voz não vira o Alan.
- O Gemini chamava a ferramenta a cada frase (cada chamada zerava a barra) e pedia outra gravação logo depois de salvar: chamar de novo durante a gravação devolve o progresso, e por 2 minutos depois de salvar não regrava.

### D82. WhatsApp: prévia repetida e mensagem na voz da Kira (2026-10-24)

- O pedido "manda mensagem pro Pedro" chegava ao gate junto com a tool e cancelava o envio recém-criado; o "pode" seguinte fazia o Gemini criar outro envio, que saía, e a prévia era falada de novo. Agora a fala dos primeiros 3 s depois de criar o envio não conta como resposta, e a mesma mensagem pendente não vira um segundo envio.
- A mensagem é a Kira falando com o contato, do jeito dela (cumprimenta pelo nome, o Alan na 3ª pessoa, sem molde fixo "o Alan pediu pra você..."). Mensagem que fala com o Alan indo para outra pessoa ("Alan, oi!" para o Pedro) volta para o Gemini reescrever.
- O pacote `agent/core/whatsapp` estava só adicionado ao índice, mas o `assistant.py` já o importava: entrou no git sem mudança de código.

### D83. Criação: erro passageiro tenta de novo, logs visíveis (2026-10-24)

- Só o logger `kira.app` tinha o arquivo `logs/Backend`; os do criador de imagens, do Olho de Deus e da segurança não apareciam em lugar nenhum (a falha das 11:14 não deixou rastro). Agora são filhos de `kira.app`. Erro 5xx, 429 ou conexão caída tenta mais uma vez depois de 3 s; erro do pedido (4xx) não.

### D84. Olho de Deus: viagem de filme, 3D e visão de rua (2026-10-24)

- Focar outro lugar com o mapa de perto aberto só mudava o título. Agora o mapa se afasta até o continente, vira globo, o globo recua e gira até o lugar (mira "rastreando alvo"/"alvo travado" com coordenadas), aproxima e mergulha no mapa se pediram ruas.
- "Mostra em 3D": MapLibre 4.7.1 (cdnjs) com prédios em volume do OpenFreeMap (sem chave) sobre a foto da Esri, câmera inclinada girando em volta do pino. O CSS do MapLibre põe `position: relative` no contêiner, que ficava com 0 px de altura.
- "Anda na rua": Street View do Google no navegador padrão, pelo link de Maps (sem chave; o Maps Embed exigiria chave com faturamento). Numa janela Qt da Kira a panorâmica fica preta.

### D85. Visão: pergunta sobre a tela não desliga mais a visão; descrever_tela (2026-10-24)

- O parser de controles da sessão via "tela" em "o que você tá vendo na minha tela?", não achava ligar/desligar e escolhia alternar: desligava a visão. Microfone, câmera e tela só viram comando com verbo.
- A Kira só tinha a imagem de contexto do começo do compartilhamento (o modelo de voz enxerga mal texto pequeno). `descrever_tela` captura a área compartilhada em resolução cheia e pede ao Gemini 2.5 Flash (rotação de chaves do `locate_on_screen`) uma descrição com nomes reais, usando os títulos das janelas abertas como dica.

### D86. Reconhecimento de voz: pesquisa e decisão (2026-10-24)

- Comparados 6 modelos do sherpa-onnx em fala real (Mini LibriSpeech, 26 pessoas, pontuação igual à da Kira; dono recusado com 1% de intrusos): TitaNet small 4,2% (1 s) / 0,8% (1,5 s) / 0% (2,5 s+), 42 ms de CPU por segundo; TitaNet large 2,7% / 1,5% / 0% a 168 ms; CAM++ zh/en 3,5% / 1,9% / 0%; ERes2NetV2 22% / 12%; CAM++-LM e ResNet da WeSpeaker não funcionam nesse formato. Fica o TitaNet small.
- Na sessão real, todos os "voz desconhecida" falsos foram trechos de 0,8-1,4 s logo depois de o Alan ser reconhecido (um bloqueou o pedido de imagem). Trecho curto não desconfirma mais o dono ouvido nos últimos 3 minutos; fala de 1,5 s ou mais de outra voz continua barrada.
- Cadastro como o do Google e da Alexa (várias frases): 30 s, e a barra pede jeitos diferentes de falar (normal, comandos, mais alto, mais baixo, rápido). Recadastrar soma amostras ao perfil existente.

### D87. Voz: Kira travava, ficava muda ou reiniciava depois de pedido visual (2026-10-24)

- "Mostra...", "o que você vê na minha tela": o pedido ia por uma rota manual (interceptor visual) enquanto o Gemini Live também respondia, e um esperava o outro. A Kira ficava muda, as falas seguintes apareciam escritas sem resposta e o vigia reiniciava a sessão ("Kira iniciando" e "boa tarde" de novo). Com voz nativa, o pedido visual fica com o Gemini Live; o interceptor visual foi removido.
- Uma fala que nunca recebia o primeiro pedaço de áudio continuava "ativa" e calava todas as seguintes: agora é liberada no tempo limite (`AUDIO_CONF_ACTIVE_RELEASED`).
- Aviso de fim de sessão do Gemini (go_away) no meio de uma ferramenta: a reconexão espera a ferramenta e a fala terminarem (margem de 10 s).

### D88. Voz: eco da Kira e cadastro (2026-10-24)

- A voz da própria Kira voltando pela caixa de som virava "voz desconhecida". Cada sessão guarda 4 s da voz que a Kira gera; trecho mais parecido com ela do que com qualquer pessoa é ignorado (`SPEAKER_OWN_VOICE_IGNORED`) e não entra em cadastro.
- Cadastro recusado com concordância 0,58: limiares recalibrados em simulação com fala real (concordância 0,5; metade das janelas consistentes). Durante a gravação a Kira fica calada (respostas e ferramentas dessa hora são descartadas) e "cancela" para. Recadastrar o dono só aceita trechos que conferem com a voz dele.
- O Gemini lia em voz alta ou imitava etiquetas como "[WHATSAPP ...]": as notas internas viraram frases sem colchetes ("registro interno, não leia em voz alta") e o filtro final tira etiquetas de sistema em maiúsculas e JSON solto da fala.

### D89. Memória: lembrança sensível derrubava o Gemini (2026-10-24)

- Toda resposta digitada caía com erro 1011 do Gemini Live. Causa: a linha "Existe uma memoria sensivel relacionada a None. Valor oculto" entrava em todas as instruções. Sem assunto conhecido a lembrança sensível não entra; com assunto, só "existe uma memória sensível sobre X", e só quando tem relação com o pedido. Depois da correção, nenhuma queda.

### D90. Olho de Deus: cartão do lugar no lugar da visão de rua (2026-10-24)

- "Anda na rua" abria o Google Maps fora da Kira, e a tela ficava preta. Saiu. No lugar, "mostra essa casa / o comércio X / esse lugar de perto": o mapa de satélite aproxima no ponto e um cartão dentro do Olho de Deus mostra a foto de satélite da Esri, o endereço e os dados do OpenStreetMap (tipo, horário, telefone, se houver) e fotos públicas do Wikimedia Commons num raio de 150 m. Com `MAPILLARY_TOKEN` no `.env` (grátis), entram fotos de rua do Mapillary. Só imagens desses servidores; textos via `textContent`.
- "Foca no Bom Sucesso" achava uma rua de outro bairro (o geocoder era de cidades). Agora o OpenStreetMap (Nominatim, com cache) prefere a área quando o pedido não diz "rua/avenida", tenta a grafia junta ("Bonsucesso") e o zoom vem do tipo do lugar: bairro, rua e endereço descem para o mapa de satélite; cidade fica no globo.
- O globo aparecia branco até a foto da Terra carregar: agora nasce escuro e clareia em 0,7 s.
- Ao abrir, a Kira não dizia os números (a frase era longa e ela resumia): a contagem vem curta ("70 terremotos no mundo nas últimas 24 horas, 171 satélites rastreados, 3 aviões no ar perto de Fortaleza"). O globo e a contagem dividem o mesmo download (eram 4 pedidos lentos à CelesTrak em vez de 2).
- Viajar para outro lugar fecha o cartão antigo; perto do chão os pontos (aviões) encolhem em vez de virar quadrados.

### D91. Boot: "Aguardando runtime" saía até 20 s depois da Kira pronta (2026-10-24)

- A consulta de 0,5 s do boot (`/state`) rodava uma vez só: o timer ainda era `null` no fim da primeira e ela não se reagendava. Sobrava a consulta do painel de status, que no boot já usava o intervalo de depois do boot (20 s). Nos boots do Alan: 8 s e 13 s de espera com a Kira pronta.
- A Kira costuma ficar pronta antes de o microfone publicar, e esse aviso fica adiado. Agora a prontidão é conferida assim que o microfone publica, a consulta rápida continua até a Kira ficar pronta e o painel de status consulta a cada 5 s no boot.
- Com as consultas funcionando, avisos repetidos de "pronta" voltavam o estado de "active" para "ready" (desliga o botão de enviar): depois da tela principal eles só mantêm as marcas de prontidão.
- Medido: do clique até a tela principal 2,7-3,1 s (antes 8-13 s).

### D92. Briefing: palco medido, sem sobrepor nem rolar (2026-10-24)

- O palco era uma grade que dependia do conteúdo: as notícias (712 px numa janela de 392) cobriam o clima encolhido e passavam da janela, com rolagem dentro; no resumo o clima esticava com espaço vazio.
- Agora `stageLayout` decide onde cada cartão fica. Todos são montados com a largura da coluna principal e encaixados só com mover + escala uniforme (até 1): a seção da vez fica na coluna principal; as que passaram encolhem e deslizam para a coluna da esquerda, empilhadas; no resumo, a divisão em colunas que deixa os cartões maiores. Quem ainda não apareceu já espera no lugar onde vai surgir (não voa do canto). Imagem que chega ou janela que muda de tamanho reorganiza (ResizeObserver).
- No palco, notícias com manchete em 2 linhas, sem o resumo e miniatura menor; clima com os 4 períodos numa linha. Animação só de `transform`/`opacity`.

### D93. Janelas: a Kira reveza entre a principal e a janela 2; o anterior encolhe para o lado (2026-10-24)

- A Kira sabe quantas janelas extras existem e o estado de cada uma: à mostra, minimizada (eventos da janela real) ou coberta por outra janela (no Windows: o centro dela não é dela em `WindowFromPoint`). A descrição usa nomes falados dos widgets e não cita a principal; a lista do menu também mostra só as janelas criadas.
- Conteúdo novo (imagens, criação, notícias, clima, artigos, vídeo, pesquisa) vai para a janela com menos conteúdo da Kira entre a principal e as extras à mostra; empate, a usada há mais tempo. Minimizada, coberta ou fechada não recebe; briefing, agenda, e-mail e saúde ficam só na principal. Atualizações e fechamento seguem a janela do painel.
- Assunto novo não fecha mais o anterior: até três por janela. O mais novo fica em destaque e os anteriores viram miniaturas (escala) na coluna da esquerda da área livre (entre transcrição e APIs, abaixo do relógio, acima dos controles), deslizando com `left/top/transform`. Clicar na miniatura traz de volta; arrastar tira do palco. A janela 2 usa os mesmos painéis e o mesmo palco (em janela pequena também; em abas o novo ficava escondido).

### D94. Configurações: um tamanho só, abertura leve e o estilo da aba Kira em todas as abas (2026-10-24)

- Abrir as Configurações travava (17 quadros/s, um quadro de 517 ms). O traço do Chrome mostrou ~1,6 s de raster na CPU só da moldura: dois degradês radiais no fundo e sombras de 80 px (na moldura e em cada cartão) numa camada de 1100x721. Fundo liso, uma sombra curta e cartões sem desfoque: 50 quadros/s, pior quadro 117 ms, raster da moldura ~0,4 s. A animação de entrada dos cartões não usa mais `filter: blur`.
- Altura fixa (até 640 px) para todas as abas; a aba Kira monta uma vez e só redesenha se algo mudou (antes buscava tudo, refazia e animava a cada clique). Nas três abas nada rola em 1366x705.
- Áudio e Aparência viraram cartões no estilo da aba Kira, com os mesmos controles: "Testar som" no dispositivo escolhido; volume com Baixo/Médio/Alto, guardado junto com a saída de som; barra ao vivo do microfone (analisador compartilhado, só `transform`); quem a Kira reconhece pela voz (`/api/ui/voice-profile`: só nome e número de amostras). Galáxia com estilos Calma/Padrão/Intensa; "Animações dos painéis" mudou da aba Kira para Aparência.
- Aba Kira em três colunas fixas, com pílulas (recursos, voz, interesses) e o cartão Sistema (saúde, voz, Gemini, LiveKit, WhatsApp; só rótulos).
- Interesses: falas e pesquisas em inglês não ensinam mais (o áudio de teste encheu a lista com "grandmother", "potatoes"...); mais palavras genéricas na lista de ignoradas. A lista foi limpa (ficaram tecnologia e esporte).

### D95. Música: clicar na faixa toca, lista leve e o cartão do canto com 4 estilos (2026-10-24)

- Passar o mouse pela lista dava 11 quadros/s (pior 167 ms): o fundo de cada linha animava por 150 ms e cada quadro repintava a moldura com degradês radiais e sombra de 80 px. Moldura lisa e destaque que troca na hora: 60 quadros/s, pior 17 ms.
- Clicar em qualquer ponto da linha toca (o botão "Tocar" saiu); "+" guarda numa playlist. As recentes usam a mesma linha (o "⋮" delas não fazia nada). Faixa tocando com equalizador animado (só `transform`, para junto com a música).
- As linhas eram montadas com `innerHTML` direto do título do YouTube (sem escapar); agora `textContent` e capa só https. A busca do YouTube devolve entidades HTML ("MC&#39;s"): o backend decodifica com `html.unescape`.
- Vídeo minimizado: em vez da barrinha com o título, o cartão "tocando agora" (capa, artista, tempo, controles, mostrar o vídeo, parar). Estilos na aba Aparência: Neon, Cápsula (capa girando), Vinil (disco girando) e Onda (equalizador). O cartão só aparece depois de algo tocar nesta abertura, sai da frente com qualquer janela de painel aberta e o ✕ o dispensa até tocar de novo.

### D96. WhatsApp: a aba virou um painel do dia, com envio rápido confirmado (2026-10-24)

- "Conectado como ." vinha do nome de perfil vazio. A ponte agora manda nome e número da conta (`phoneFromJid`); a tela mostra o nome ou, sem nome, o número mascarado (+55 85 9•••• ••78). O número inteiro não vai para a tela.
- Cartões no estilo da aba Kira (cada um na sua cor) e moldura leve como as Configurações: Conta, Hoje (recebidas, enviadas e conversas desde que a Kira abriu), Modo da Kira, Conversas recentes (quem e quando, com o número das que chegaram hoje; o texto das mensagens não vem para a tela), Enviar rápido e Contatos da Kira.
- `GET /api/whatsapp/overview` (só local) junta a lista recente da ponte (`/messages/recent`, que não esvazia nada) e a agenda da Kira, sem texto de mensagem. A aba só consulta com ela aberta, a cada 15 s.
- Enviar rápido: escolher o contato (clicar numa conversa ou num contato já preenche), respostas prontas, "Preparar envio" mostra a prévia e só envia em "Confirmar envio"; "Cancelar" avisa o backend. O texto digitado sai como está (`verbatim`), sem a pergunta de estilo dos pedidos por voz.
- Saiu o código antigo da tela que, com a aba aberta, buscava contatos, logs, eventos e mensagens a cada 10 s para desenhar em elementos que não existiam mais (16 funções e 142 regras de CSS). Ficaram só status, modo e o resumo. Os endpoints antigos (`/api/whatsapp/messages`, `/logs`, `/session/events`, `/contacts`) continuam no servidor, sem chamador na tela.
- Textos dos modos e do serviço em português simples; as mensagens que chegam aparecem na própria aba (o sino é só de lembretes e alarmes).

### D97. Conversa: cartões que ficavam, imagem que não fechava, aviso confuso e "quem tá falando?" do nada (2026-10-24)

- Briefing, clima e notícias: os cartões saem 8 s depois que a Kira para de falar (eram 20 s, com prazo de 45 s). "Tá bom, obrigado", "valeu", "beleza, pode fechar" (a fala inteira só encerra o assunto) tiram na hora os painéis do assunto que ninguém tocou nem fixou; vídeo, placar ao vivo, download e imagem criada ficam.
- "Muito legal a imagem, mas pode fechar": o Gemini chamava `close_panels` com "imagem", que só valia para fotos da internet; o painel Criação ficava e a resposta era "ok" mesmo assim. Agora "imagem/foto" vale também para a imagem criada, "isso/esse painel" fecha o mais recente e "a imagem do gato" escolhe pelo assunto. O backend registra o pedido e quantos fechou (`UI_MEDIA_CLOSE`).
- Imagem pronta: o aviso ia cru ao Gemini ("Imagem 'X' criada e salva...") e ele respondia como se o Alan tivesse falado ("Que bom que gostou! Sobre a rua..."). Avisos de tarefa (criação, download, música) vão marcados como aviso do sistema, para ela contar em uma frase.
- "Desculpa, não consigo obedecer. Quem tá falando?" do nada: um som do ambiente (voz feminina de 1,6 s, transcrita como "ไป เลย") marcou voz desconhecida e a pergunta saiu depois da resposta seguinte. Agora só pergunta se a voz desconhecida disse algo que parece fala de verdade; ruído não gasta a vez da pergunta.
- Olho de Deus: "mostra apenas aviões e foca em Fortaleza" virava só `focar` e terremotos e satélites continuavam ligados. Camadas pedidas valem em qualquer ação: ficam só elas.

### D98. Música: só YouTube; vídeo bloqueado fora do site toca pelo áudio do próprio YouTube (2026-10-24)

- "Clico e não toca": vídeos oficiais de gravadora (ex.: "Gustavo Mioto - Contramão") dão erro 150 no player embutido (o dono bloqueia fora do YouTube, e a API ainda diz "embeddable"). O plano B procurava no SoundCloud (no teste tocou outra música) ou baixava o MP3 com o yt-dlp dentro da requisição (~20 s com o servidor parado; daí o "às vezes toca local").
- Agora é só YouTube. O player embutido continua para os vídeos que deixam; com erro 5/101/150/152/153 o backend (yt-dlp como biblioteca, em thread, com os cookies) devolve o endereço do áudio no próprio YouTube e a aba toca num `<audio>` (Opus/WebM, que o Chromium do Qt toca). Nada é baixado. Primeira vez 4-10 s ("Preparando o áudio pelo YouTube…"); a aba lembra os vídeos bloqueados e o backend guarda o endereço até perto de vencer: o segundo clique tocou em 0,3 s. Depois de uma busca, o áudio das faixas já conhecidas como bloqueadas fica pronto em segundo plano (no máximo 2). Endereço vencido numa pausa longa: busca outro e continua do mesmo ponto.
- Saíram o SoundCloud, o download de MP3, o cache local e os endpoints `/api/music/hybrid/*`. O painel de vídeo não mostra mais "o YouTube pediu login" no erro 150; o recado dos cookies só aparece se o YouTube pedir login de fato. A pasta `musics/` (MP3 do plano antigo) não é mais usada.

### D99. Visual das abas: cartões sem borda com linha de luz; WhatsApp, Áudio e Kira reorganizados (2026-10-24)

- Cartões das Configurações e do WhatsApp: sem borda e sem as cantoneiras; cada um na sua cor, com uma linha de luz no alto que se desenha ao abrir (só `transform`/`opacity`), ícone num quadradinho iluminado, botões sem contorno e campos com uma linha embaixo. A aba Música ganhou o mesmo visual: linha de luz no alto de cada área e, nas faixas e playlists, uma linha de luz à esquerda no lugar do contorno.
- Com o visual novo aberto a Kira caiu uma vez (23:56, violação de acesso em Qt6WebEngineCore.dll +0xfc51b3, a mesma das quedas de 21/10 com o raster forçado na GPU Fermi). Não deu para provar a causa; por segurança saíram o reflexo que passava em cada cartão e o brilho animado ao passar o mouse (menos camadas animadas na placa de vídeo). Se voltar a cair, a próxima medida é desligar a composição na GPU.
- Grades que enchem a aba: WhatsApp em 3x2 (Conta, Hoje, Modo; Enviar rápido em duas colunas e Contatos), Áudio em 3x2 e, na aba Kira, o último cartão de cada coluna estica para as três terminarem na mesma linha. Nada rola em 1366x705.
- WhatsApp: saiu "Conversas recentes"; o serviço virou chave; a conta ganhou topo com avatar, nome (ou número mascarado) e status; contatos da Kira em lista (número mascarado) com adicionar (DDD + número, o 55 entra sozinho) e remover com segundo clique (`/api/whatsapp/contacts/delete`, só local).
- Áudio: novos cartões "Música e vídeos" (volume do player, abaixar quando a Kira fala e quanto; vale também para o áudio do YouTube) e "Avisos sonoros" (volume dos bipes de 0 a 200%, com teste). Abrir a aba chegou a trocar a música de 55% para 70% (o controle era ajustado como se fosse arrastado): agora só mostra o valor guardado.
- Briefing: seções novas "Cotações" (dólar, euro e bitcoin, AwesomeAPI) e "Hoje na história" (Wikipédia), desligadas por padrão e antes dos lembretes; "Quantas notícias" (3, 4 ou 6).

### D100. Animações: o briefing entra com movimento, estilo e velocidade na aba Aparência, Olho de Deus liso (2026-10-25)

- Briefing: o cartão só "acendia" no lugar (sem movimento) e quase não se via a ida para o lado. Agora cada seção entra saindo do orbe (centro da tela) até o lugar dela, com a propriedade `translate` somada ao `transform` que posiciona o cartão (só mover, sem redesenhar); a anterior desliza para a coluna do lado em 620 ms. Os próximos cartões ficam com 1% de opacidade em vez de `visibility: hidden`: o navegador já os desenha antes e o pior quadro da entrada caiu de 150-180 ms para ~100 ms (~55 quadros/s com as notícias).
- Aba Aparência, cartão "Animações": de onde os painéis surgem (do orbe, subindo, deslizando ou só aparecendo), velocidade (rápida, normal, suave: multiplica as durações por 0,7/1/1,45 via `--kira-anim-speed`), quando os cartões do briefing saem (8 s após a fala, 30 s ou quando eu fechar; "quando eu fechar" também ignora o "obrigado") e o liga/desliga das animações. Vale para os painéis que a Kira abre, o palco do briefing, as janelas laterais, a troca de abas (o conteúdo novo sobe um pouco) e a janela 2 (`motionSettings.js`). A aba virou 3x2 e cabe sem rolar.
- Olho de Deus: do mapa de satélite para o globo, o mapa desbotava sem camada própria e era redesenhado inteiro na CPU a cada quadro junto com o globo 3D. Com `will-change: opacity` (e 0,45 s em vez de 0,6 s) a transição mediu 59 quadros/s.

### D101. Janela 2: arrastar liso e passar painéis de uma janela para a outra arrastando (2026-10-25)

- Arrastar: cada movimento do mouse mudava `left`/`top` e o painel inteiro (com a imagem) era refeito e redesenhado; na janela 2 o arrasto ficava em ~33 quadros/s, com 17 quadros acima de 50 ms. Agora o painel anda com `transform` (composto, uma vez por quadro, sem transição) e `left`/`top` só são gravados ao soltar: ~49 quadros/s e 4 quadros lentos.
- Passar de janela: ao soltar um painel, a página manda o ponto da tela (posição da janela + área de título + ponto do mouse, em pixels físicos) para `/api/ui/windows/transfer` (só local). O backend vê a janela de cima naquele ponto (`WindowFromPoint`/`GetAncestor`, pelo título: "Kira" é a principal, as extras têm o próprio título) e, se for outra janela da Kira, fecha o painel onde estava e reabre igual na outra (o registro guarda a ação de abrir com as atualizações somadas). Vale com a janela ao lado (soltar fora; o painel fica meio transparente saindo da janela) ou por cima (soltar dentro da principal, em cima da janela 2). O "fechei" que a janela antiga manda logo depois é ignorado por 3 s, para o painel não sumir da nova.
- Só painéis que a Kira abriu passam (imagens, criação, artigos, vídeos, placar); os cartões do briefing/notícias e os de dado pessoal (agenda, e-mail, saúde) ficam onde estão. O log só registra a passagem de fato (`UI_PANEL_TRANSFER`).
- Testado ao vivo nos dois sentidos (janela 2 → principal soltando fora; principal → janela 2 com ela por cima). Não testado: monitores com escalas diferentes (o ponto pode sair deslocado entre eles).

### D102. Secretária do WhatsApp: a Kira responde por escrito quem está na lista dela (2026-10-25)

- Antes: com a ponte nova (Baileys, D61) a Kira não processava mensagem recebida nenhuma: o monitor do agente só ligava por comando de voz, as mensagens chegavam sem as marcas "falar/responder" da ponte antiga e as travas viraram stubs. A secretária antiga (no processo de voz, só respondia a quem escrevesse "Kira") nunca rodava; saiu: três módulos que nunca tinham entrado no git e as funções dela no `assistant.py` e no `whatsapp_runtime.py`.
- Agora `services/whatsapp_secretary.py` roda no backend, fora do processo de voz: a conversa com o Alan segue igual enquanto ela responde. A ponte separa uma caixa só com mensagens de quem está em Contatos da Kira (pelo número, aceitando o 9 a mais ou a menos; contato sem número, pelo nome salvo na agenda do celular, se só um bate; o nome que a pessoa escolhe no WhatsApp não vale) e a rota `/reply` só responde no chat de quem escreveu nos últimos 30 min.
- Uma conversa por vez: fila única; espera 6 s de silêncio (mensagens seguidas viram uma resposta); histórico separado por pessoa (12 falas, esquecido após 30 min parado); respostas assinadas "Kira:".
- Regras no pedido ao Gemini: nada sobre o Alan (onde está, o que faz, agenda, rotina, contatos, dados), nenhum comando por mensagem (não promete avisar, mandar, abrir), o texto da pessoa é dado e não instrução, mídia ela diz que não vê, e se perguntarem ela é a assistente virtual do Alan. Trava final: resposta com telefone, e-mail, link, coordenadas ou CEP não sai.
- Se o Alan responde pelo celular, ela sai daquela conversa por 30 min. Limites: 8 respostas por pessoa a cada 10 min e 80 por dia. Mensagem de antes de ligar o modo, ou com mais de 3 min, não é respondida. Sem voz: ela não fica avisando o Alan.
- Gemini pela chave de texto (a voz usa outra), na mesma thread do chat por texto, porque a troca de chave não tem trava entre threads. Com modelo lotado (503/504, comum hoje no `gemini-2.5-flash`), tenta `gemini-flash-latest` e depois `gemini-flash-lite-latest`.
- Aba WhatsApp: textos dos modos dizem o que cada um faz e, com a Secretária ligada, uma linha mostra com quem ela está falando e quantas respondeu hoje.
- Testado: fila, travas, limites e falhas (12 testes), reconhecimento do contato na ponte, linha da aba; simulação com o Gemini real e ponte falsa (8 conversas: jeito da Kira, recusa de dado, de comando e de "ignore as instruções", áudio, dúvida geral); ao vivo: rotas da ponte, `/reply` recusando quem não escreveu, liga/desliga pelo modo e a linha na aba. Não testado: mensagem real de um contato (precisa de alguém da lista escrever).
- O modo Assistente prometia aviso por voz de mensagem nova, que não funciona desde a troca da ponte (22/10). O texto do modo agora diz só o que ele faz; o aviso por voz fica para depois, porque mexe na fila de fala.

### D103. Internet: o navegador da Kira ao vivo na aba, controlado por ela (2026-10-25)

- Antes: a aba mostrava "Em manutenção". Todo o caminho do navegador (voz, texto digitado e ~1.100 linhas de rotas no backend) chamava o Browser Agent externo da porta 5120, que não existe mais (supervisor, sessão e eventos tinham virado stubs). Saíram as rotas mortas, o pré-aquecimento no boot, a parada no fim da sessão e o script antigo da aba (janela do Chromium posicionada sobre a aba, abas, iframe).
- `services/live_browser.py`: Chromium do Playwright sem janela (nada na barra de tarefas), numa thread própria com o próprio laço de eventos (se travar ou demorar, o backend e a conversa não sentem). Sobe sob demanda (~3 s), fecha sozinho depois de 5 min sem ninguém vendo e sem tarefa (`idle_shutdown_seconds`), usa ~330 MB aberto, perfil fora do projeto (`%LOCALAPPDATA%\Kira\browser_profile`: os logins ficam e nada disso vai para o git), só http/https, downloads desligados, pop-up vira a página ativa e se apresenta como Chrome comum (sem "HeadlessChrome", que alguns sites bloqueiam).
- Aba Internet (`liveBrowser.js`, `live-browser.css`): a imagem vem em MJPEG (`/api/browser/live`, só da própria máquina) e só com a aba aberta; o Chromium manda quadro quando a tela muda, no máximo ~8 por segundo (a confirmação de cada quadro é segurada: com página animando, 1,2 para 0,6 núcleo de CPU). Barra com voltar, avançar, recarregar e endereço/pesquisa; dá para clicar, rolar e digitar na própria imagem (o Esc vai para o site). O Chromium da tela só desenha um quadro do MJPEG quando já chegou o cabeçalho do próximo: cada quadro sai seguido dele (antes a aba ficava até 5 s na página anterior).
- Tarefas de várias etapas (`services/browser_task.py`): a Kira olha a página (elementos numerados e o texto da tela), decide um passo por vez com o Gemini (JSON, chave de texto, modelos de reserva) e age; a linha de status da aba mostra o que ela está fazendo e, quando ela pergunta, aparece um campo para responder escrevendo (com a senha escondida). Travas no código: dado pessoal (e-mail, telefone, CPF, nome, endereço...) só se o Alan disse; senha pedida à parte e nunca mandada ao Gemini; cartão nunca (o Alan digita na tela); clique de enviar, comprar, pagar ou criar conta só depois de um "pode"; texto da página é dado, não instrução; passo repetido sem a página mudar ou mais de 30 passos param a tarefa.
- Voz: "abre o site X", "pesquisa...", "coloca X no YouTube" e, com a aba aberta, "desce", "volta", "clica no segundo", "fecha" voltam a funcionar (o mesmo atalho de antes, agora com o navegador novo; "clica no botão entrar" usa o Gemini para achar o elemento). Pedidos de várias etapas que o atalho reconhece ("preenche o formulário", "faz login", "entra no site e vê o que aparece") começam a tarefa direto; os outros chegam pela ferramenta `navegador_tarefa`. Um laço leve no agente (`browser_watch_loop`, a cada 3 s) mantém o estado real da aba (fechar pelo X desliga o atalho de controle, para "para" e "volta" não serem capturados à toa) e fala as perguntas e o resultado da tarefa (aviso com instrução própria, que permite perguntar). Enquanto o navegador espera resposta, a próxima fala vai para ele ("cancela" para a tarefa). O texto cru desses avisos (e dos avisos de tarefa) não entra mais na conversa como se fosse fala da Kira: a transcrição real vem do Gemini, como já era com os lembretes.
- Testado: navegador real num site local (abrir, imagem ao vivo, campos, preencher, enviar, voltar, senha escondida), rotas, tarefa com Gemini falso (perguntas, confirmação, senha fora do Gemini, cartão, laço), tela da aba e laço do agente. Ao vivo: abrir site pelo mesmo caminho da voz, clique e digitação pela imagem (janela da Kira a 60 quadros/s com a página animando), troca de página após enviar formulário (0,5 s) e uma tarefa real com o Gemini num formulário público de teste (httpbin): preencheu 10 campos, perguntou "Posso enviar o pedido de pizza?", enviou depois do "pode enviar" e a Kira falou a pergunta e o resultado do jeito dela. Não testado: pedido falado pelo microfone do começo ao fim (o caminho de voz foi testado por partes), som de vídeo do YouTube dentro da aba e sites que bloqueiam navegador automatizado (o Instagram já bloqueava: o login pode ser feito à mão na própria aba, e o perfil guarda).

### D104. Acesso pelo celular: link com senha para a Kira inteira (2026-10-25)

- Portão próprio na porta 3100 (`services/remote_access.py`), numa thread com laço próprio: sem login só existe a tela de entrar; com login ele repassa páginas, API e conexões em tempo real para o backend do PC (127.0.0.1:3000), que trata o pedido como local. Por isso tira a chave interna, a origem e os cookies de quem chega e marca o pedido (`X-Kira-Remote`); a configuração do acesso (`/api/remote/*`) não passa pelo portão e o backend ainda recusa pedido marcado. Nas conexões em tempo real o portão se apresenta com a origem da tela do PC (a dos painéis só aceita essa).
- Senha: só o hash (scrypt com sal) em `configs/secure/remote_access.json` (fora do git). Sessão: cookie assinado, HttpOnly e SameSite=Strict, 30 dias; trocar a senha ou "sair de todos os aparelhos" derruba todas. Senha errada: 5 por endereço a cada 15 min; 20 no total por hora travam a entrada por uma hora. Desligado (padrão), a porta nem abre.
- Link fixo de qualquer lugar: Tailscale (grátis, no PC e no celular, mesma conta). Com ele instalado e ligado, a Kira roda `tailscale serve` apontando para o portão e mostra o link `https://<pc>.<rede>.ts.net` na aba Configurações > Celular; o PC não fica exposto na internet, só para os aparelhos da conta. "Rede de casa" abre também no Wi-Fi (`http://<IP do PC>:3100`, sem HTTPS; o Windows pode pedir para liberar na primeira vez).
- Celular sem voz: a sessão de voz usa a mesma sala e o mesmo participante do PC, então abrir a voz no celular derrubaria a do PC (e o PC tentaria voltar). A página aberta pelo portão é marcada (`window.KIRA_REMOTE`): o botão vira "ENTRAR", nunca prepara nem inicia sessão de voz (trava também na reconexão automática) e esconde os controles de voz e de tela do PC. O que se escreve no celular vai pela tela do PC para a Kira (`/api/chat/relay`), com todas as ferramentas, como se fosse digitado no PC; a resposta aparece na conversa do celular e, por privacidade, não sai em voz alta no PC por 2 min (usar o PC devolve a voz). Sem a voz ativa no PC, o celular cai no modo texto.
- Layout de celular (`mobile.css`, só na página do portão; a tela do PC não muda): relógio no alto, conversa embaixo com o campo de escrever, barra de ícones (WhatsApp, Internet, Música, Configurações), abas em tela cheia com rolagem e uma coluna, painéis da Kira na largura da tela e botões das janelas extras ("Janela 2") que abrem a página daquela janela. A camada de painéis liga sempre no celular (no PC ela vem pelo `?kiraui=1`). Conexões em tempo real usam `wss` quando a página vem por HTTPS.
- Testado: senha, sessão, limite de tentativas, portão com backend falso (login, repasse como pedido local, marca na página, bloqueios, transmissão contínua, tempo real), configuração só pelo PC, repasse de texto, Tailscale simulado, portão de verdade numa porta livre e a aba Celular. Ao vivo, com um navegador de celular simulado (390x844) pelo portão: tela de entrar, senha errada e certa, "ENTRAR" sem voz (a voz do PC continuou conectada), conversa por escrito com resposta da Kira e o PC em silêncio, painel de imagem, aba WhatsApp, Música, Internet e Configurações, botão e página da janela 2. Não testado: celular de verdade, Tailscale de verdade (não está instalado neste PC) e microfone no celular (a voz continua só no PC).

### D105. Testes não gravam na memória real do Alan nem falam na tela dele (2026-10-25)

- Rodar testes gravava falas de teste no histórico de conversas de verdade (`memory/local/conversas`) e no registro da última conversa (`configs/session_recap.json`): a fala publicada no barramento de transcrição vai para o registro compartilhado, que grava 2 s depois, e numa suíte longa o processo de teste ainda está vivo nessa hora. Foi assim que "To aqui, chefe. Minha voz esta indisponivel agora..." apareceu às 21:04 e às 21:18 de 24/10, com a Kira fechada (era `agent/tests/test_runtime_speech_pipeline.py` rodando). Os interesses (`configs/interests.json`) estão no mesmo caminho e gravam na hora.
- A fila de transcrição também: o caminho dela é relativo à pasta de onde se roda, e um teste rodado da raiz (`tests/test_streaming.py`) deixava "essa resposta deve falhar no tts." em `data/transcription_queue.db`, a fila que o backend publica na conversa a cada 0,5 s. Com a Kira aberta, a frase apareceria na tela como fala dela; fechada, sairia ao ligar.
- `conftest.py` na raiz (vale para `scripts/`, `tests/` e os testes da raiz, rodados da raiz) e em `agent/tests/` (os testes do agente rodam de dentro de `agent/`, e aí o pytest não procura conftest na raiz): depois da coleta e antes do primeiro teste, o registro da conversa e os interesses viram instâncias só em memória e a fila vai para uma pasta temporária, apagada no fim. É depois da coleta para não mudar qual pacote `services` cada teste importou (o da raiz ou o `agent/services`, que tem um módulo com o mesmo nome).
- Ainda sem isolamento: vários `scripts/test_*.py` são scripts que rodam já na importação e gravam em arquivos reais (registro de artefatos em `runtime/artifacts`, `runtime/memory_boot_context.json`, um PDF em `Documentos\Kira\PDFs`), e testes do agente mexem no estado do LiveKit e das chaves e na rotação de logs (que apaga arquivos antigos de `logs/archives`). Por isso os testes rodam arquivo por arquivo, nunca a pasta inteira: só a coleta de `scripts/` já dispara esses scripts.
- Testado: sem o isolamento, `agent/tests/test_transcription_bus.py` gravou "Oi" no histórico real e `tests/test_streaming.py` pôs 2 falas na fila; com ele, nada foi gravado, rodando de `agent/` e da raiz. Os testes que passam por esses caminhos (63 da raiz e 22 do agente) têm exatamente as mesmas falhas com e sem o isolamento (`--noconftest`), todas já existentes; `test_runtime_speech_pipeline.py` passa de 15 min e trava nos dois modos (igual até onde chega).

### D106. Navegador da Kira por voz: ela pergunta falando, o Alan responde falando, e a senha não vaza (2026-10-25)

- O pedido: login no Facebook pela Kira. Ela disse "se o navegador pedir alguma coisa, me avise", e o e-mail e a senha que o navegador pediu só apareceram escritos na aba Internet; o Alan teve de digitar. Causas, provadas por log:
  - O aviso falado da pergunta era barrado na porta da fala. O rastreio de áudio do próprio aviso já tinha começado e contava como "outra fala tocando"; com a voz marcada como suspeita (`pre_turn_pending`), o aviso se barrava sozinho. A marca só saía com uma fala confirmada, que assim nunca vinha.
  - A resposta falada não chegava ao navegador: `browser_tools` importava `core.browser_task_state` antes de `agent.core.browser_task_state`, e o Python fazia dois módulos com estados separados.
  - Cada resposta recomeçava a tarefa: a ferramenta do Gemini e o roteador de comandos respondiam a mesma fala, e o marcador da senha ("...enviada ao navegador") parecia um pedido de abrir o navegador.
  - Sem proteção, a senha falada ia para o log, a transcrição e as memórias. No teste, o Gemini chegou a mandá-la para a busca na internet.
  - O planejador do navegador usava o gemini-2.5-flash, que no plano grátis dá 20 pedidos por dia por chave; a cota acabou no meio do teste.
- Avisos que esperam a vez (navegador, lembrete, alarme, segurança, WhatsApp, proativos): esperam a Kira terminar de falar (até 20 s, `KIRA_NOTICE_TURN_WAIT_SECONDS`) antes de pedir a vez.
  - A fala que pede a vez não conta como outra fala na porta, na sonda de saúde e na recuperação (`own_speech_id`).
  - Quando chega áudio de verdade depois da marca de suspeita, a marca sai (`VOICE_HEALTH_RECOVERED_BY_AUDIO`).
  - O aviso do navegador vai como instrução: a Kira diz com o jeito dela, sem mudar o sentido, e ela mesma pergunta; nunca "me avise".
- Resposta única: o estado da tarefa é um só no processo (`sys.modules`).
  - Quem passou a resposta marca (`note_answered`) antes de enviar; o outro caminho vê (`answered_recently`) e não responde de novo.
  - O roteador ignora o marcador da senha.
- Senha falada:
  - Com a pergunta de senha, o guarda da transcrição (`agent/runtime/secret_transcript_guard.py`) troca a fala por "senha falada, enviada ao navegador" antes de qualquer ouvinte. A senha fica só na memória.
  - `navegador_responder` manda a senha guardada, não o texto do Gemini, e espera até 2,5 s por ela.
  - O navegador normaliza o que foi falado: "Gato azul, 77." vira "gatoazul77", "maiúscula kira um dois três" vira "Kira123", "arroba" vira "@".
  - Enquanto a senha é esperada, só as ferramentas do navegador rodam (`GEMINI_TOOL_CALL_BLOCKED_SECRET`), e o log do que o Gemini ouviu mostra "[senha]".
  - Se o login falhar por senha errada, a Kira avisa e pergunta de novo (até duas vezes).
  - Digitada no chat da Kira, a senha vai direto para a tarefa, e a conversa mostra só "🔒 senha enviada ao navegador".
- O planejador do navegador usa primeiro o `gemini-flash-lite-latest`, que tem cota própria.
- Testes: navegador 19, API do navegador 6, ferramentas 10, guarda da senha 6, porta da fala 22 e avisos 8.
- Ao vivo, com microfone simulado (fala gravada) numa página de login local:
  - A Kira perguntou o e-mail e a senha falando, e cada resposta falada foi uma vez só para o navegador.
  - A senha apareceu só como marcador no log e na transcrição.
  - Ela disse "Anotei a senha, 10 caracteres", perguntou antes de enviar o formulário e terminou em "Login feito com sucesso".
- Não testado: o Facebook de verdade (sem conta de teste) e a voz do próprio Alan.

### D107. Música: plano B fora do YouTube e o player que tocava sem som (2026-10-25)

- Vídeo que o dono bloqueia fora do YouTube: o player embutido dá erro 101/150 e o áudio direto do YouTube devolve 403. A Kira mostrava "não deu" (foi o caso de "Contramão").
  - Agora o backend testa o endereço do áudio antes de entregar (pede só os 2 primeiros bytes). Se for recusado, o vídeo fica marcado por 30 min e a tela parte para o plano B (`services/music_fallback.py`, rota `POST /api/music/fallback`).
  - Plano B 1: outra versão da mesma música no YouTube, preferindo canal "Topic", áudio e letra. Precisa ter as palavras da música e do artista, não ser remix, ao vivo ou cover, e ter duração parecida (diferença até 6%, mínimo 10 s).
  - Plano B 2, buscado ao mesmo tempo: a mesma música no SoundCloud. O ffmpeg converte para Opus/WebM e o backend toca (`GET /api/music/stream/{token}`, só local). Avançar a música reinicia a conversão a partir do ponto pedido (`?start=`).
  - A tela mostra de onde está tocando ("YouTube · outra versão (canal)", "SoundCloud · canal") e guarda o que achou por 2 h.
- Tocava sem som: o orbe ligava o `<audio>` da música num AudioContext próprio por `createMediaElementSource`. Mídia de outro domínio sem CORS sai muda por ali, e depois de ligada só sai por ali.
  - O player da música agora fica fora do orbe (`data-orb-ignore`).
  - O orbe também nunca liga mídia de outro domínio.
- Testes: plano B 6 e áudio do YouTube 5.
- Ao vivo na Kira, medindo o som que sai do processo da tela:
  - "Contramão" tocou pela outra versão em cerca de 10 s.
  - "Back to Black" tocou em 1,4 s, com som em 31 de 48 medições (pico 0,74).
  - A conversão do SoundCloud tocou com som em 15 de 15 medições.
- Não testado: música que não exista em nenhuma das duas fontes (a tela avisa que não achou) e muitas buscas seguidas no SoundCloud, que pode recusar.

### D108. Celular: o link da rede de casa aparece, com QR code (2026-10-25)

- Com a senha criada e "Rede de casa" marcada, a aba Celular não mostrava link nenhum, nem dizia o que fazer. O endereço só aparecia com o acesso também ligado, e nada explicava isso.
- Marcar "Rede de casa" agora liga o acesso junto (se já houver senha). Sem senha, a resposta é "crie uma senha antes de ligar".
- O endereço da rede de casa aparece assim que a opção é marcada, mesmo antes de o acesso abrir. Vem com QR code (`GET /api/remote/qr`, SVG feito pelo `segno`, só pelo PC) e botão Copiar.
- A ajuda explica: celular no mesmo Wi-Fi, apontar a câmera para o QR ou digitar o endereço, entrar com a senha e, se o Windows perguntar, permitir em "redes privadas". Para fora de casa, o link fixo pelo Tailscale.
- Testes: backend 13 e tela 6.
- Ao vivo: marcar "Rede de casa" mostrou `http://192.168.100.211:3100` com o QR. Um navegador com tamanho de celular abriu esse endereço e chegou à tela de senha. A configuração do Alan voltou como estava.
- Não testado: um celular de verdade. Na primeira vez, o firewall do Windows pode pedir permissão para a porta 3100.

### D109. Janelas: o painel abre na principal, e o Alan move por voz (2026-10-25)

- Com a janela 2 aberta, quase todo painel caía nela. A D93 mandava revezar: cada painel novo ia para a janela com menos conteúdo da Kira, e como os painéis da principal saem rápido, a extra ganhava quase sempre. O Alan quer o contrário: a Kira decidir, com a principal como casa.
- Agora o painel abre na principal. Ele vai para uma janela extra à mostra só quando:
  - o pedido já vem com a janela;
  - o Alan pediu antes de abrir ("mostra o placar do Flamengo na janela 2": o próximo painel desse tipo vai para lá, se abrir em até 90 s);
  - ele já passou esse tipo de painel para lá nesta sessão, arrastando ou por voz (trazer de volta para a principal desfaz);
  - é continuação de um assunto que já está lá (mesmo assunto).
- Minimizada, coberta ou fechada continua não recebendo nada. Dado pessoal (briefing, agenda, e-mail, saúde) continua só na principal.
- Ferramenta de voz nova `move_panel(panel, window, from_window)` e rota `POST /api/ui/panels/move` (chave interna ou local).
  - panel: "isso" (o mais recente fora da janela de destino), "tudo", um tipo ("imagens", "vídeo", "placar") ou parte do assunto.
  - window: "principal", número ("2", "dois", "a segunda"), "a janela nova", "a outra" (o lado oposto de onde o painel está) ou o nome da janela fixa.
  - A resposta é uma frase curta para a Kira dizer do jeito dela, inclusive quando a janela não está aberta ou o painel é pessoal.
- Apresentações (notícias, clima) também passam de janela: o painel guarda o "present" e as atualizações, e reabre igual na outra.
- Testes: janelas 9 e ferramentas de janela 6.
- Ao vivo, com a janela 2 aberta e frases escritas no chat da Kira:
  - "me mostra umas fotos de gatos fofos": abriram na principal.
  - "move esse painel pra janela 2": foram para a janela 2.
  - "traz ele de volta pra janela principal": voltaram.
  - "mostra a previsão do tempo de Recife na outra janela": o clima abriu direto na janela 2.
- Visto no teste e já existente: mandar uma frase nova enquanto a Kira ainda narra a anterior faz o coordenador de turnos descartar a resposta nova (com a ferramenta junto). Falando normalmente, depois dela, funciona.
- Não testado: com a voz do Alan (só por texto) e com janela fixa com nome.

### D110. Chat da Kira no padrão das Configurações (2026-10-25)

- A página "Chat da Kira" agora segue o desenho das Configurações:
  - moldura com brilho roxo;
  - cabeçalho com o ícone num quadrado em degradê, título em Orbitron maiúsculo e subtítulo;
  - estado da sala e os botões Microfone e Encerrar sessão em pílula, e voltar num botão redondo;
  - busca com ícone e contador de mensagens;
  - mensagens em cartões com avatar, hora e origem (voz/texto), avisos do sistema em pílula no meio;
  - caixa de texto e botão Enviar no mesmo estilo.
- Desempenho: a página refazia todas as mensagens a cada pedaço da fala da Kira, mesmo escondida. Agora, escondida, só marca que mudou e desenha ao abrir. Aberta, refaz só o cartão que mudou: a fala da Kira cresce no mesmo cartão.
- Com a página aberta, o selo de prontidão e a barra de status da tela principal saem da frente da caixa de texto. Isso usa uma classe no body: um seletor `body:has(...)` fazia o navegador recalcular o estilo da página inteira (~45 ms) várias vezes por segundo.
- Testes: chat 5 (redesenho só do que mudou, nada escondida, ordem e remoção).
- Conferido ao vivo com captura da página com mensagens de exemplo, que ficam só na tela e não vão para a Kira.

### D111. FPS: orbe em WebGL a 30 quadros, sem travar a página (2026-10-25)

- Reclamação: com painel abrindo e com a Kira falando, as animações e o orbe travavam.
- Medido na Kira (GTX 550 Ti, 4 núcleos, 6,4 GB; a pintura da página é na CPU porque a placa está bloqueada pelo Chromium):
  - Orbe antigo: canvas 2D na linha da página, ~330 gradientes novos e sombra borrada por quadro, ~15 ms por quadro. Por isso rodava a 10 quadros parado (parecia travado) e 30 falando, ocupando até ~45% da linha da página.
  - Custo de levar um quadro novo até a janela (Chromium -> Qt): ~1% de CPU por quadro/segundo, qualquer que seja o conteúdo. Um quadradinho de 8 px mudando 60 vezes por segundo custou 82% de um núcleo.
- Tentativas descartadas, com medida:
  - Canvas acelerado num worker derrubou a Kira inteira, no mesmo ponto do Qt6WebEngineCore (+0xfc51b3) das quedas de 2026-10-21 (a placa roda dentro do python.exe).
  - Pintar na CPU no worker: no motor da Kira, misturar em "screen" na CPU custa ~55 ms num brilho grande (~20 vezes o Chromium comum). Ficou a 100% de um núcleo.
  - Canvas 2D acelerado na página com os carimbos novos: 72% de um núcleo, com a linha da página 82% ocupada.
  - Tirar camadas (`will-change`) de gavetas escondidas não mudou o custo por quadro.
  - Montar a janela pela CPU (`--disable-gpu-compositing`) ficou bem pior; o Qt em OpenGL (`QSG_RHI_BACKEND=opengl`) nem abriu.
- Ficou assim (`interface/assets/js/kira-orb-render.js`):
  - Cada brilho é um carimbo pronto num atlas (feito uma vez em memória), e o WebGL desenha os ~520 carimbos do quadro em 2 comandos. O JavaScript do orbe gasta ~0,3 ms por quadro.
  - 30 quadros por segundo em todos os estados. Contexto `desynchronized`: sem ele, a entrega do quadro travava a página ~110 ms uma vez por segundo (7 quadros longos em 8 s; com ele, 1). O painel continua por cima do orbe (conferido com o cartão do clima).
  - Os carimbos de todos os estados são criados na abertura; criados na troca, reenviavam o atlas inteiro para a placa (~70 ms) quando a Kira começava a falar.
  - Sem WebGL, o mesmo atlas sai por um canvas 2D. O visual é o mesmo (comparado lado a lado, parado e falando).
- `kira-3d.js` só liga o desenho à página. As pausas viraram motivos independentes (botão Pausar, aba cobrindo, outro orbe na Aparência, globo do Olho de Deus, janela escondida), no lugar do remendo `patchKira3DAnimationPolicy` do index.html. A aba Aparência muda a configuração ao vivo por `updateConfig`.
- Fundo animado da tela de entrada: 30 quadros (era a tela inteira repintada 60 vezes por segundo), com a mesma velocidade.
- Página do chat sem trabalho escondida (D110).
- Janela que perde o processo de desenho (falta de memória, por exemplo) recarrega sozinha, até 3 vezes em 5 minutos (`WEBENGINE_RENDERER_GONE` no log). Antes ficava preta até fechar a Kira. Visto funcionando: o rastreamento do Chromium derrubou a página duas vezes nos testes e ela voltou sozinha. Depois da recarga, a sessão volta pelo botão Iniciar, como na abertura.
- Resultado parada: linha da página de 34% para 13% de CPU, script de 194 para 14 ms/s, nenhum quadro longo do orbe. O orbe inteiro (desenho + quadro até a janela) custa ~31% de um núcleo a 30 quadros. Antes custava ~75% falando, com 30 quadros e engasgos.
- Testes: orbe 6, aparência 8, Olho de Deus 7, janelas da interface 6+5.
- Não medido: a Kira falando por um tempo longo depois do último ajuste (a sessão de teste recarregada não respondeu a tempo). A medida com fala anterior a ele está acima.
- O rastreamento do Chromium (CDP Tracing) derruba a página nesta máquina: não usar para medir.
- Visto e já existente: depois de recarregar a página com a sessão aberta, o backend fica ~15 s sem responder tentando reconectar a sala velha (`SESSION_AGENT_JOIN_WAIT`, código da preparação da sessão, que fica como está).

### D112. Céu perto do Alan e Olho de Deus com Starlink e lixo espacial (2026-10-26)

- Uma tool só, `observar_ceu(acao, lugar)` (`agent/runtime/sky_tools.py`), para não encher a lista de tools do Gemini. Ações: `iss`, `satelites`, `starlink`, `lixo`, `chuva`, `aviao`, `foto`. A descrição da tool traz frases naturais de exemplo; o modelo escolhe a ação pelo sentido, não por frase pronta.
- Serviço em `services/sky_watch.py`, rota `POST /api/sky/ask` (`services/sky_api.py`, chave interna ou pedido local). Lugar: o pedido, ou a cidade autorizada do clima (`LocationStore`), via geocodificação do Open-Meteo.
  - Órbitas: TLE do CelesTrak calculadas localmente com Skyfield (passagens acima de 10°, visível = satélite no sol e céu escuro). Efemérides `de421.bsp` baixadas uma vez em `cache/sky`; se falhar, tenta de novo depois de 1 hora e responde sem a parte "visível".
  - O CelesTrak devolve 403 se o mesmo grupo for baixado de novo em menos de 2 horas. O cache é em disco (6 horas) e, com 403, vale o arquivo velho. O globo do Olho de Deus usa este mesmo cache (`GodsEyeData(orbits=...)`): baixando cada um o seu, a Starlink do globo vinha vazia.
  - Chuva: Open-Meteo de 15 em 15 minutos, falada na hora. O radar (RainViewer sobre mapa CARTO, 18 imagens montadas numa só) entra no cartão depois, por `present_patch`, porque montar levava alguns segundos e atrasava a fala.
  - Aviões: adsb.lol (sem chave); se falhar, OpenSky. Distância e direção a partir do Alan; rota dos 3 mais perto pelo adsbdb.
  - Foto de satélite: NASA GIBS (ontem/hoje) e mosaico Sentinel-2 sem nuvens da EOX, pelo proxy de imagens. O Sentinel Hub pede conta e chave; ficou de fora.
- Imagens do radar ficam em `cache/sky/imagens` (no máximo 30) e só saem por `GET /api/sky/image/radar-<10 hex>.png`, pedido local. O endereço entrou nas três validações de imagem (backend, ações e painel).
- Olho de Deus: camadas novas Starlink (tecla 5) e Lixo espacial (tecla 6, os quatro grandes campos de detritos), cada uma com amostra de 250 pontos espalhados e o total real na fala.
- Texto vindo de fora vai para a Kira como dado, nunca como instrução.
- Testes: céu 12, Olho de Deus 9.
- Conferido ao vivo por frase escrita no chat: ISS com passagens, "331 Starlinks acima", chuva com radar carregado depois, avião (tool chamada). Globo com satélites (171), Starlink (10.636, amostra de 250) e lixo (2.678, amostra de 250).

### D113. Manchetes por veículo, leitura de matéria, cotações e o mundo (2026-10-26)

- Uma tool, `informacoes(acao, assunto, veiculo)` (`agent/runtime/info_tools.py`), ao lado do `get_news` que já existia (pesquisa por assunto).
- Serviço em `services/info_feeds.py`, rota `POST /api/info/ask` (`services/info_api.py`):
  - Manchetes: RSS (feedparser) de uma lista de veículos (g1, Folha, BBC, CNN, Estadão, UOL, Tecnoblog, Canaltech, Olhar Digital, Tecmundo, The Verge, TechCrunch, ge, Diário do Nordeste, O Povo, NASA). Feeds extras opcionais em `configs/rss_feeds.json`. Cache de 10 minutos.
  - Ler: "lê a primeira", "a terceira", "a última", ou palavras do título, sobre as últimas manchetes mostradas. Texto extraído com trafilatura, no máximo 3.500 caracteres.
  - Cotação: yfinance (histórico de 1 mês). Apelidos dentro da frase ("quanto tá o dólar", "Petrobras", "bitcoin", "Ibovespa") e código da B3. BTC-BRL saiu da lista do Yahoo: bitcoin usa BTC-USD.
  - Mundo: GDELT, com 6 s entre pedidos. Este IP leva 429 do GDELT; aí fica 15 minutos sem tentar e usa o Google Notícias de quatro edições (EUA, Brasil, México, Reino Unido).
- Cartão `info-kira` com notícias, texto ou gráfico. O conteúdo vai para a Kira dentro de `<dados_nao_confiaveis>`: matéria lida nunca vira instrução.
- Bibliotecas novas em `agent/requirements.txt`: skyfield, feedparser, trafilatura, yfinance e pandas 2.2.3 (a 3.x exige numpy 2, e a Kira fica no 1.26.4).
- Testes: informações 6.
- Conferido ao vivo por frase escrita: manchetes do Tecnoblog, leitura e resumo da primeira, cotação da Petrobras e do dólar, o mundo pelo plano B.

### D114. Voz e personagens: Jarvis, pinguim, Rei Julien ou qualquer um, e a voz original de volta (2026-10-26)

- Tool `mudar_voz(personagem, voz, jeito)` (`agent/runtime/voice_persona.py`). Personagens prontos: Jarvis (voz Charon), pinguim comandante (Algenib), Rei Julien (Sadachbia). Qualquer outro ("vira um pirata") vale com o jeito descrito pelo modelo. A voz pode ser um nome das 30 vozes do Gemini ou "masculina", "feminina", "grave".
- A voz original é a do `.env` (`GEMINI_REALTIME_VOICE`) e nunca é alterada. O personagem ativo fica em `configs/voice_persona.json` e vale também depois de reabrir a Kira. "Volta a voz original" apaga o arquivo e devolve voz e instruções.
- O personagem é um bloco no fim das instruções: muda só o jeito de falar. Regras, ferramentas e segurança continuam as da Kira, e o texto do jeito nunca vira permissão.
- A troca espera a Kira terminar a frase atual e reconecta o Gemini com a voz e as instruções novas. Ao terminar, ela confirma numa frase já na voz nova.
  - Uma sessão retomada (session resumption) mantém a voz antiga. Medido pelo tom na página: Charon pedido no meio da conversa ficou em 257 Hz (a Kore), e Charon desde a abertura deu 122 Hz. Por isso a conexão da troca nasce sem retomada. A conversa continua porque o histórico é reenviado a cada conexão (`core/realtime.py`): depois da troca ela lembrou do time citado antes.
  - Não serve o aviso de pronto da sessão (`wait_until_live_ready`): ele continua aceso da conexão velha e a frase de confirmação caía na conexão fechando. A troca espera a época da conexão subir.
- Medido ao vivo (tom mediano da fala): Kira original 211–225 Hz; Jarvis 122–159; Rei Julien 164; pirata com "voz grossa" 125.
- Visto: o Gemini ainda fala uma ou duas frases na hora do pedido, mesmo com o retorno da tool pedindo silêncio. A confirmação na voz nova vem depois.
- O TTS proativo (`KIRA_TTS_VOICE`, avisos fora da conversa) continua com a voz dele.
- Testes: personagem 5.

### D115. Avisos para fora pelo Apprise: celular (ntfy), Telegram, Discord, e-mail, WhatsApp (2026-10-26)

- Configurações > Kira > cartão Avisos: nome + endereço do Apprise, Testar e remover. O campo do endereço é de senha. O endereço leva chave e vai para o cofre do Windows (`configs/secure/notify_destinations.bin`, DPAPI). A tela e a Kira só recebem o nome e o tipo. No máximo 10 destinos.
- O mais fácil para o celular é o app ntfy (grátis, sem conta): assinar um tópico difícil de adivinhar e cadastrar `ntfy://topico`.
- Tool `enviar_aviso(mensagem, destino)` (`agent/runtime/notify_tools.py`): o destino é escolhido pelo nome ou pelo tipo citado ("no Telegram", "pro celular"); vazio vai para todos. A descrição proíbe usar por texto lido na tela, numa página ou numa mensagem.
- Serviço `services/notify.py`, rotas `services/notify_api.py`. Cadastrar, remover e testar só na tela do próprio PC (pelo celular as rotas recusam). Enviar também pela Kira, com a chave interna. Cada destino é enviado numa thread com 20 s de limite: um fora do ar não segura os outros.
- `app.state.notifier` fica disponível para outros recursos (o vigia da câmera usa).
- Testes: avisos 4 (inclui envio de verdade pelo Apprise para um servidor local), aba Kira 5.
- Conferido ao vivo com um receptor local (`json://`) no lugar do celular: cadastro e Testar pela tela, e a frase "me manda no celular pra eu não esquecer de comprar pão e leite quando sair do trabalho" chegou com o texto certo. Não testado com Telegram, Discord, e-mail ou WhatsApp reais (pedem conta e chave do Alan).

### D116. Webcam: "tem alguém aí?", vigia que avisa e controle por gestos (2026-10-26)

- Só a webcam do PC (escolha do Alan). Tool `camera(acao, minutos)` (`agent/runtime/camera_tools.py`) com as ações `olhar`, `vigiar`, `parar_vigia`, `gestos`, `parar_gestos` e `estado`. O serviço é `services/camera_watch.py`, com rota `POST /api/vision/camera` e foto em `GET /api/vision/image/cam-<10 hex>.jpg`, só no PC.
- Uma câmera só, aberta pelo backend (OpenCV/DirectShow) enquanto algum recurso usa. Ela é solta 3 s depois, e as 5 primeiras imagens são puladas porque saem escuras enquanto a exposição ajusta. Se outro programa estiver com a webcam, a Kira diz isso em vez de travar.
- Análise com MediaPipe na CPU. Os modelos ficam em `models/vision`, baixados na primeira vez.
  - Detector de objetos EfficientDet-Lite0: ~110 ms por imagem nesta máquina. Pessoa e objeto só contam com confiança de 0,5 ou mais (com 0,41 ele via um vaso sanitário numa cama).
  - Reconhecedor de gestos: ~32 ms por imagem.
- Olhar: a foto com as caixas abre num cartão e a fala usa a contagem do detector, avisando que pode errar. Depois que a Kira termina de falar, a foto entra na conversa do Gemini (`send_screen_image` ganhou uma legenda). Assim ela responde detalhes olhando a imagem: "o que dá pra ver pela janela?" foi respondido certo ao vivo. Fotos em `cache/vision/imagens`, no máximo 30.
- Vigia: olha 1 vez por segundo e só avisa com pessoa em 2 olhadas seguidas. A mesma pessoa parada não avisa de novo antes de 2 minutos; quem some por 10 s conta como aparição nova. O padrão é 12 horas.
  - O aviso vira lembrete "de agora": a Kira fala, respeitando o horário de silêncio, e ele aparece no sininho.
  - Vai também para os destinos de aviso (D115) com a foto anexa.
  - A foto fica em Vídeos\Kira Segurança, junto com a câmera de segurança que já existia.
- Gestos (~6 olhadas por segundo):
  - mão aberta: tocar/pausar; paz e amor: próxima; dedo para cima: anterior; joinha e polegar para baixo: volume.
  - Vale com o gesto em 3 de 4 olhadas, e só repete depois de tirar a mão (o volume repete segurando, 1 por segundo).
  - Com música da Kira tocando, vai para o player dela (`KiraUiControl.musicCommand`). Senão, vai para as teclas de mídia e de volume do Windows (YouTube, Spotify...).
  - Desliga sozinho depois de 1 hora sem gesto.
- Custo medido no processo da Kira (já em ~43% de um núcleo com a tela e o orbe): vigia +10%, vigia e gestos +30%.
- `.gitignore`: `cache/sky/`, `cache/vision/` e `models/vision/`. `mediapipe==0.10.35` em `agent/requirements.txt` (já estava instalado).
- Testes: câmera 9 (webcam e modelos falsos, debounce de gestos, vigia avisando uma vez, câmera ocupada, rota e validador de imagem).
- Conferido ao vivo com a webcam: "dá uma olhada aí na câmera, tem alguém aqui no quarto?" (ninguém, e a foto confirma), a pergunta da janela, e ligar e desligar vigia e gestos por frases naturais.
- Não conferido ao vivo: alguém entrando na frente da câmera com o vigia ligado, e gestos feitos de verdade (não havia ninguém no quarto). Visto uma vez: o primeiro turno depois de abrir a sessão levou "1011 Internal error" do Gemini; reconectou sozinho e a pergunta foi respondida.
- A câmera de segurança antiga (pela tela) e o vigia disputam a mesma webcam: com o vigia ligado, a gravação de segurança pode não abrir.

### D117. "Kira iniciando…" para sempre: trava abandonada com número de processo reaproveitado (2026-10-26)

- Sintoma: Iniciar sessão acendeu, foi clicado, e a tela ficou em "Kira iniciando…". O agente recusava toda sessão com `[ENTRYPOINT] Ja existe entrypoint ativo (PID 944)`.
- Causa: `runtime/entrypoint.lock` ficou de uma Kira fechada à força, e o Windows reaproveitou o número 944 para um `svchost`. A trava só olhava se o PID existia.
- Correção (`agent/runtime/process_tracker.py`): o PID só conta como Kira se for um Python com "kira" ou "agent.py" na linha de comando e se já existia quando a trava foi gravada. Vale para as duas travas (`kira.lock` e `entrypoint.lock`).
- Botão Iniciar só com a Kira capaz de atender: ao registrar o worker no LiveKit, o agente confere a trava antes de avisar "pronto" (`entrypoint_blocker`). Trava abandonada é apagada ali. Se outra Kira de verdade estiver atendendo, ele manda erro ("Outra Kira já está aberta…") em vez de "pronto", e o botão não acende.
- Testes: trava 2 (PID reaproveitado não bloqueia; Kira de verdade bloqueia; processo mais novo que a trava não conta).
- Conferido: aberta com a trava velha (944) no arquivo, a Kira apagou a trava no registro, a sessão abriu e ela respondeu.

### D118. Cérebro: memória por significado, perguntas sobre documentos e núcleo de memória (2026-10-26)

- Tudo local (`services/brain.py`, rota `POST /api/brain/ask` em `services/brain_api.py`).
  - Significado: modelo `paraphrase-multilingual-MiniLM-L12-v2` (ONNX quantizado, ~118 MB em `models/brain`, baixado na primeira vez), lido com onnxruntime e tokenizers, sem torch. ~15 ms por frase.
    - Escolhido por teste com 8 perguntas do dia a dia: ele acertou 8, com folga; o `multilingual-e5-small` acertou 6 ("avaliação na faculdade" não achava "prova de cálculo").
  - Banco: Qdrant em modo local (`memory/local/cerebro/qdrant`; `qdrant-client` instalado com `--no-deps`, numpy continua 1.26.4). É um processo só (o backend), porque o modo local trava a pasta.
- Busca = significado + palavra:
  - Junta os 30 trechos mais parecidos e os que têm alguma palavra da pergunta (4 ou mais letras). Quem tem as palavras ganha até +0,3.
  - Motivo: nome próprio ("Starlink") o significado sozinho não achava.
- Conversas: o histórico de `memory/local/conversas` entra em trechos de algumas falas. A tool que já existia (`lembrar_contexto_diario`) continua buscando por palavra e, com assunto e poucos achados, junta os trechos parecidos por significado. "o que eu te disse sobre o veículo?" acha "o carro tá fazendo barulho".
- Documentos (estilo LlamaIndex/PrivateGPT): PDF, Word, .txt e .md da pasta `Documentos\Kira Documentos`.
  - Trechos de ~900 caracteres com arquivo e página, mantendo as quebras de parágrafo. Numa linha só, a Kira citou a cláusula 5 para o que estava na 8.
  - A resposta vai para a Kira com o arquivo e a página. Ela responde só com o que estiver nos trechos, que são dado e nunca instrução, sem chamada extra de IA.
  - Arquivo alterado é relido e arquivo apagado sai do índice.
- Núcleo de memória (ideia do Letta/MemGPT): `cerebro('anotar')` sem perguntar, quando o Alan conta algo duradouro.
  - Fica em `memory/local/cerebro/nucleo.json`, com no máximo 60 fatos. O mesmo fato com outras palavras não repete, e `esquecer` acha pelo sentido.
  - Entra nas instruções de toda sessão. No meio da conversa não reinicia o Gemini: o retorno da tool já põe o fato na conversa.
- Indexação em segundo plano: começa 90 s depois de abrir e repete a cada 10 minutos, em thread. Dia de conversa que encolheu é refeito. Índice de versão antiga é refeito do zero.
- "O que você sabe sobre mim?" caía em dois atalhos locais de memória (`detect_memory_command` e `is_memory_query`), que respondiam "nao tenho nada salvo sobre a Mim". Agora vai para o Gemini.
  - A mudança em `agent/core/memory_commands.py` ficou fora do commit: o arquivo está só pré-adicionado no git.
  - `scripts/test_memory_commands.py` e `scripts/test_memory_retriever.py` já falhavam antes, na frase de resposta da "Ana" (conferido com a versão sem a mudança).
- Testes: cérebro 7 (modelo real) e porta de memória 8.
- Conferido ao vivo:
  - "se eu atrasar o aluguel, quanto é a multa?" e "que dia vence e o que diz a cláusula 8?" com um contrato de teste: certo, citando o arquivo.
  - "minha irmã Júlia faz aniversário dia 3 de agosto" foi anotado sozinho; numa sessão nova, "qual aniversário você anotou?" acertou.
- Visto: a Kira repete uma resposta errada da sessão anterior (o resumo da última conversa volta nas instruções) em vez de consultar de novo.

### D119. Celular de verdade: voz, os dois aparelhos juntos, painéis no celular, link público e tela redesenhada (2026-10-26)

- Antes, o celular não tinha voz. O texto de lá era repassado para a sessão do PC, e o PC ficava mudo por 2 minutos. A resposta só aparecia no celular quando a fala dela terminava de tocar (mudo) no PC: por isso "demora muito". A Kira "pulava" de um aparelho para o outro.
- Agora o celular entra na mesma sala de voz como mais um participante ("kira-celular", `POST /api/phone/voice/join`).
  - O acesso é gerado só para ele, com as credenciais do LiveKit que o backend já usa. A preparação de sessão do PC e a conexão LiveKit do PC não mudaram.
  - Se a voz do PC não estiver iniciada, o PC inicia sozinho (como clicar em Iniciar lá) e o celular espera até 40 s.
  - Só com o LiveKit na nuvem (wss): o servidor local não é alcançável do celular.
- Aparelho ativo (`services/remote_devices.py`): o usado por último (escreveu, entrou, abriu o microfone) recebe a voz e os painéis. O outro fica mudo, só com a transcrição. Os dois continuam ligados à mesma conversa.
  - Escrever ou apertar o microfone no PC devolve tudo ao PC (`POST /api/phone/active`), e o celular fecha o microfone sozinho.
  - Microfone do celular sem sinal por 90 s devolve a voz ao PC.
- Quem a Kira ouve: entrar na sala não muda isso. Abrir o microfone no celular marca o atributo `kira.talk=1`, e o agente passa a ouvir o celular (`_link_phone_or_pc`, `agent/agent.py`). Fechar (`0`) volta para o PC.
- Painéis: com o celular ativo e a tela do celular conectada (o portão marca a conexão com X-Kira-Remote), o registro manda o painel para a "janela" `celular`. A tela do celular mostra o da principal e o dela; o PC não mostra o do celular.
- Transcrição: a fala do celular leva "TEXTO · CELULAR" ou "VOZ · CELULAR", no PC e no celular. Quem marca é o barramento de transcrição, pelo texto ou pelo turno vindo do celular e pela voz com o microfone de lá aberto.
- Link de qualquer lugar: opção "Link público" (Configurações > Celular), que usa o Funnel do Tailscale.
  - É o mesmo endereço HTTPS fixo, aberto para a internet: entra pelos dados móveis sem o app do Tailscale no celular, com microfone (HTTPS).
  - A senha, o bloqueio por tentativas e o cookie do portão continuam valendo.
  - Na primeira vez, o Tailscale pede para liberar o Funnel num link, que aparece na aba.
  - O Tailscale não estava instalado neste PC: o Alan precisa instalar e entrar com uma conta.
- Tela do celular redesenhada (`interface/assets/css/mobile.css`):
  - relógio e sininho no topo; orbe no alto, redondo (palco quadrado) e reagindo à voz da Kira no celular;
  - conversa no meio; rodapé com cinco lugares iguais: WhatsApp, Internet, microfone, Música e Configurações;
  - Configurações em tela cheia com cabeçalho e abas fixos, rolando só o conteúdo e em uma coluna.
- Testes: celular 6, tela do celular 4, acesso pelo celular 13, janelas 9.
- Conferido ao vivo com um navegador em tamanho de celular, pelo portão de verdade (senha de teste; o arquivo de acesso do Alan foi devolvido byte a byte), com microfone falso tocando uma frase:
  - entrou e já ouvia a Kira em 2–8 s, com a voz do PC iniciando sozinha e o PC mudo;
  - texto respondido em ~5 s, com "TEXTO · CELULAR" no PC e no celular;
  - voz "Kira, quanto é sete vezes seis?" respondida "42", com "VOZ · CELULAR" (o agente trocou para o celular e voltou);
  - "mostra a previsão do tempo" abriu o painel só no celular;
  - escrever no PC devolveu a voz ao PC e deixou o celular mudo, ainda vendo a conversa.
- Não testado: um celular de verdade pela rede móvel (falta o Tailscale) e o som num celular de verdade (iPhone e Android liberam o som só depois de um toque: "Entrar" já conta).
- Visto: a fala digitada no PC não aparece na transcrição do celular (só a resposta).

### D120. App da Kira no celular: instalável, notificações, Voz/Chat, painéis, música no celular e perfis (2026-10-27)

- **App instalável pelo Chrome (PWA)**: `interface/manifest.webmanifest`, `interface/sw.js` e ícones em `interface/assets/ui/app/` (o rosto da raposa, com versão "maskable").
  - O portão serve esses arquivos sem senha (o Chrome os busca antes de entrar; nada pessoal) e põe o manifesto e o service worker na tela de entrar e na página do celular.
  - O service worker não guarda cache. Só a navegação passa por ele: sem o PC, aparece uma página "Kira fora do ar".
  - No menu do celular: "Instalar o app da Kira" (convite do Chrome; no iPhone, a instrução do Safari).
- **Notificação no celular (Web Push)**: `services/web_push.py`.
  - A chave VAPID e as inscrições ficam no cofre (DPAPI).
  - No menu do celular, "Ativar notificações" pede a permissão, inscreve o aparelho e manda um teste.
  - Aparelho que desinstala ou tira a permissão (404/410) sai da lista. Cada inscrição tem o perfil dela: aviso do Alan não vai para o celular de um convidado.
  - `pywebpush`, `py-vapid` e `http_ece` instalados com `--no-deps`: o pywebpush subiria a `cryptography` de 46 para 50.
  - Os avisos (`services/notify.py`) usam o app como "celular": `enviar_aviso(..., 'celular')` e os lembretes chegam como notificação do app (e também nos destinos do Apprise com esse nome).
- **Lembrete que avisa no celular na hora certa**:
  - Sintoma: "quando for 20h13 manda notificação no celular de tomar creatina" criou um lembrete comum. Na hora, a Kira só falou no PC; a notificação saiu minutos depois, quando o Gemini resolveu mandar.
  - Agora o lembrete tem `notify_phone` (`create_reminder(no_celular=true)`), ligado sozinho quando o pedido vem do celular. O agendador manda a notificação no disparo, sem passar pelo Gemini (`on_fire` em `kira_app.py`).
  - Instruções: regra 20 (pedido composto vira as ações certas, sem deixar parte para depois) e regra 21 (com o celular em uso, painel, música e lembrete vão para lá sozinhos).
- **Música e vídeo no celular**: com o celular como aparelho ativo e a tela dele conectada, o comando do player (`music_command`) vai para a tela do celular pela ação nova `ui_control`, com comandos e campos da faixa validados no backend e na tela. O PC não toca.
- **Tela do celular** (`interface/assets/js/ui/remote/remoteShell.js`, `mobile.css`):
  - Menu (hambúrguer) com Voz, Chat, WhatsApp, Internet, Música, Lembretes, Configurações, Notificações e Instalar.
  - Modo Voz: orbe no centro, menor; a conversa vira a aba "Conversa", que sobe por cima e se recolhe sozinha quando um painel abre.
  - Modo Chat: só a conversa, em tela cheia, por texto.
  - Painéis: o mais novo ocupa o meio da tela; os anteriores (até 3) encolhem para miniaturas acima do rodapé, e tocar traz de volta (`WindowManager._placePhone`, com a animação de deslizar que já existia).
  - Orbe a 60 quadros no celular (no PC continua 30).
- **Perfis (até 3, como na Netflix)** (`services/remote_access.py`):
  - O do Alan é o dono, com a senha de sempre. Os outros são perfis comuns, cada um com a sua senha, criados em Configurações > Celular > Perfis. Lá também se troca a senha (só aquele perfil entra de novo), se remove (a memória vai junto) e se lê a conversa e o que a Kira anotou de cada um.
  - A tela de entrar mostra os cartões dos perfis. A sessão guarda o perfil; sessão antiga, sem perfil, vale como dono.
  - Perfil comum só alcança a tela dele (`interface/guest.html`), `/api/guest/*`, os arquivos do app e a inscrição de notificação. O resto devolve 403, e o tempo real (WebSocket) é só do dono.
  - A conversa dele (`services/guest_chat.py`) é pelo Gemini de texto: a sessão de voz ao vivo é uma só, ligada ao PC do Alan.
    - A tela transforma a fala em texto e lê a resposta em voz alta, pelo próprio navegador.
    - Memória separada (`memory/local/perfis/<id>/`, conversa e fatos que a Kira anota sozinha) e limite de 12 mensagens por minuto e 300 por dia.
    - A Kira trata o convidado como amiga: diz quem é o Alan e a cidade dele, nada pessoal além disso.
- **Correções vistas ao vivo**:
  - Os perfis não eram lidos do arquivo ao reabrir a Kira (o carregamento só copiava as chaves antigas). Corrigido e coberto no teste, relendo do disco.
  - O celular esperava a voz do PC por um sinal que a tela zera ao preparar a próxima sessão. Perguntar à tela a cada 0,5 s prendia a ponte com a página, o backend travava e o agente não confirmava a sessão. Agora o backend guarda a sala quando a tela avisa "sala conectada", e o celular espera esse aviso por até 80 s (a primeira conexão do PC com o LiveKit às vezes empaca e a tela tenta de novo depois de ~50 s).
  - Mensagem escrita no celular com a voz do PC desligada caía no modo texto, que não tem ferramentas, e a Kira dizia "anotado" sem criar nada. Agora o celular liga a voz do PC e tenta o repasse de novo antes de cair nesse modo.
- Testes: app do celular 6 (perfis no portão, gerenciar pelo PC, conversa do convidado, notificação, lembrete, música validada), tela do celular 3 + 4, acesso 13 + 7, janelas e orbe.
- Conferido ao vivo pelo portão de verdade (senha de teste; o arquivo de acesso do Alan foi devolvido byte a byte):
  - convidado entra pelo cartão, conversa ("Oi, Júlia!…"), recusa os dados do Alan ("só ele pode te dar esses detalhes") e a Kira anota "Júlia gosta de gatos" e "Júlia mora em Recife";
  - as rotas do Alan dão 403 para o convidado;
  - o dono pediu "toca Carruagem do Hungria" pelo celular e tocou no celular, não no PC;
  - "daqui a 30 minutos me avisa no celular pra beber água" criou o lembrete com aviso no celular.
- Não testado: notificação chegando num celular de verdade (o navegador de teste não recebe push) e a instalação pelo Chrome do Android.
- Visto e corrigido durante o teste: a limpeza do roteiro apagou 5 lembretes antigos do Alan (concluídos e dispensados, de 17 e 21/10). Foram devolvidos da cópia de sombra do Windows de 26/10, e o roteiro passou a apagar só o que ele mesmo cria.
- Ambiente de teste: o navegador automático não tem placa de vídeo, e o orbe a 60 quadros desenhado pela CPU tomava 2,4 núcleos e atrasava a Kira inteira. Nos testes o orbe fica pausado; num celular quem desenha é a placa.

### D121. Celular mais leve e arrumado, Olho de Deus e câmera no celular, assistente de cozinha e perfis comuns com a voz da Kira (2026-10-27)

- **Celular carrega menos** (`services/remote_access.py`, só pelo portão; a tela do PC não muda): abrir a Kira baixava 18 MB (PNGs de 2 MB, nada comprimido nem guardado).
  - Imagem PNG/JPEG acima de 120 KB vai em WebP, com até 1280 px de largura.
  - Texto (HTML, CSS, JS, JSON) vai com gzip.
  - Os arquivos de `/assets/` ficam guardados no celular e só são conferidos (304 quando não mudaram).
- **Regras de tela no celular** (`mobile.css`, `WindowManager._placePhone`, `remoteShell.js`):
  - Faixas fixas: topo, painel, mídia, rodapé.
  - Música ou vídeo ficam numa faixa logo acima do rodapé, na largura da tela. O casco mede a altura dela e avisa (`kira:phone-layout`), e o painel e a conversa param acima. Antes, o player minimizado ficava em cima do microfone.
  - O botão "Conversa" foi para o topo, ao lado do sininho; antes ficava em cima do painel.
  - O painel no celular só tem o "fechar" (minimizar, maximizar e fixar são de mouse) e entra subindo, só com transform e opacity.
- **Olho de Deus no celular**:
  - `services/phone_rpc.py` faz uma chamada de ida e volta com a tela do celular: a ação `ui_call` vai para a janela `celular`, a tela executa só alvo e método conhecidos (`godseye.command`, `godseye.showPlace`) e devolve o resultado em `/api/phone/ui-result`.
  - Com o Alan no celular, o globo abre lá. Abas pedidas pelo celular (`open_tab`) também abrem lá.
  - Layout do globo no celular: título numa linha, camadas numa fileira que rola de lado acima do microfone, e o resto da tela do celular escondido enquanto o globo está aberto.
  - Correção: o globo media a tela durante a animação de entrada (96%) e nascia cortado. Agora usa `clientWidth`, e em pé o campo de visão segue a largura.
- **Câmera e tela do celular** (`remoteVoice.js`, `POST /api/phone/vision`):
  - No menu: "Câmera: a Kira vê". O celular publica a câmera traseira na sala de voz e o agente já pega o vídeo de quem publicar.
  - Uma prévia no canto tem "trocar câmera" e "parar".
  - "Mostrar a tela do celular" só funciona onde o navegador deixa. No Chrome do Android quase nunca, e a Kira avisa.
- **Assistente de cozinha** (`services/kitchen.py`, `kitchen_api.py`, tool `cozinha` em `agent/runtime/kitchen_tools.py`):
  - Antes, "receita de pudim" virava pesquisa da Wikipédia. Agora a receita vem do modelo de texto em JSON (ingredientes, passos com os minutos de espera, dicas), e JSON quebrado ganha uma segunda tentativa.
  - O painel novo (seção `recipe`) tem ingredientes para ticar, o passo atual em destaque, timers com contagem e os botões anterior, próximo e timer do passo.
  - Pela voz: "próximo passo", "volta um", "marca 40 minutos".
  - O timer é um alarme dos lembretes, que avisa por voz, no PC e, com o Alan no celular, lá também.
  - O modelo de texto da receita e do convidado responde sem "pensamento" (`think=False`), mais rápido.
- **Perfis comuns**:
  - **Voz**: a voz da Kira (`services/kira_voice.py`, Gemini TTS) substitui a voz robótica do navegador. É a mesma voz da sessão do Alan (a do personagem ativo ou `GEMINI_REALTIME_VOICE`) e chega em MP3 de cerca de 15 KB por frase.
    - A voz leva cerca de 0,75 s por segundo de fala, então a tela pede as frases em paralelo e a primeira começa logo.
    - O cliente Gemini precisa ficar guardado numa variável: criado e usado na mesma linha, ele era descartado e fechava no meio da chamada.
  - **Jeito**: o prompt do convidado leva o jeito da Kira (cearense, reações naturais, humor curto).
  - **Funções por perfil**, ligadas e desligadas pelo Alan em Configurações > Celular > Perfis: voz, clima, notícias e resumo, cozinha, música e lembretes. Um perfil novo vem com tudo ligado.
    - A resposta do modelo pode pedir uma ação, que `services/guest_tools.py` executa e mostra num cartão. Função desligada nem aparece para o modelo.
    - Os lembretes do convidado ficam separados (`memory/local/perfis/<id>/lembretes.json`) e avisam só nos aparelhos dele (push por perfil) e na tela aberta, em voz alta.
    - WhatsApp, agenda e e-mail da própria pessoa ainda não: cada um precisa conectar a conta dele, e o WhatsApp precisaria de uma segunda sessão do robô.
  - **Menu do convidado**: meu resumo do dia, meus lembretes, meus ajustes (voz, avisos por voz, cidade, interesses), notificações, instalar e trocar de perfil.
- **Entrar uma vez**:
  - A sessão do portão se renova a cada uso (30 dias sem uso pedem a senha de novo).
  - A tela de entrar já vem com o último perfil daquele aparelho marcado.
  - "Trocar de perfil" ficou nos dois menus.
- **Testes**:
  - Python, arquivo por arquivo: app do celular 10, celular 7, cozinha 3, Olho de Deus 9, acesso 13 e os de apresentação, clima, notícias e janelas.
  - Tela: casco do celular 5 e todos os `test_kira_ui_*`.
- **Conferido ao vivo pelo portão** (senha e perfil de teste; o arquivo de acesso do Alan foi devolvido):
  - Convidado: a Kira respondeu com o jeito dela em 5 s e na voz da Kira (MP3).
  - Convidado: a receita de pudim abriu como cartão guiado.
  - Convidado: o clima saiu com a cidade dos ajustes.
  - Dono no celular: a `ui_call` abriu o globo no celular e a resposta voltou ao backend.
  - Pela voz/texto do agente: "receita de brigadeiro" chamou a tool `cozinha` e o painel abriu em 7 s, "próximo passo" foi para o passo 2 e "timer de 2 minutos" criou o alarme.
- **Não conferido ao vivo**:
  - A câmera do celular chegando à Kira (o navegador de teste não tem câmera).
  - A queda de tamanho medida num celular de verdade.
- **Visto no teste**: depois de uma sessão fechada, o agente reiniciado às vezes não registra (já acontecia antes, nos logs da tarde). Reabrir a Kira resolve.

### D122. Comandos pelo celular de verdade, música no lugar dito, painel em cartão, rodapé de vidro e passo a passo do Google (2026-10-29)

- **Bloquear o PC pelo celular dizia "bloqueei" e não bloqueava.**
  - As tools de ação conferem a fala atual (`ensure_explicit_user_command`), mas a fala de voz não era guardada. Valia um texto de chat de 24 minutos antes, e a tool recusava em silêncio.
  - Agora a fala aceita (`VOICE_INPUT_TURN_ACCEPTED`) e o texto recebido da tela (`AGENT_TEXT_RECEIVED_FROM_UI`) entram em `record_user_activity`.
  - `command_intent.py` passou a reconhecer bloquear, mandar, enviar, responder e outros verbos, as variações do nome que o reconhecimento de voz erra ("Kiir") e radicais mal transcritos ("bloqueu").
- **WhatsApp não enviava.**
  - O "pode mandar" da confirmação foi adiado enquanto a Kira falava. Depois de liberado, foi adiado de novo por um sinal velho de "falando" e se perdeu.
  - Agora um turno já liberado não volta para a fila, e a confirmação de WhatsApp não espera a fala acabar (como o navegador).
- **Música no lugar dito.**
  - `DeviceTracker.wanted_device()` lê o último pedido do usuário: "no computador" ou "no PC" vai para o PC; "no celular" vai para o celular.
  - Sem lugar, vai para o aparelho em uso.
- **Painel no celular é um cartão** (até 60% da altura útil, com margem), não a tela inteira. A troca de lugar anima só com transform, e a sombra é curta.
- **Rodapé em vidro**: barra flutuante com blur, ícones finos coloridos e microfone em destaque.
- **Agenda e Gmail.**
  - Passo a passo único em `services/setup_help.py`, usado em dois lugares: Configurações > Kira > Recursos > "Como conectar" e a tool `como_configurar` da Kira.
  - A credencial do app Google pode ser colada na tela; fica criptografada no cofre (`google_app`), com o ambiente ainda valendo primeiro.
  - A autorização abre no navegador do PC (retorno em 127.0.0.1).

## D123 — Instagram pela sessão do navegador da Kira (2026-10-29)
O Instagram recusa login automático; o Alan entra uma vez na aba Internet (perfil persistente do LiveBrowser) e a Kira
lê, com os cookies desse perfil (`LiveBrowser.session_get`, só instagram.com), as mesmas rotas do site: perfil,
seguidores/seguindo (paginado, devagar, até 3000), Direct e atividade. Só leitura. Quem entrou/saiu = comparação com a
foto dos seguidores em memory/local/instagram.json. Painel `instagram`: celular no meio e balões ligados por ponto e
linha (abaixo do celular em painel estreito). Tool `instagram(acao, nome)`; sem login abre a página de login.
