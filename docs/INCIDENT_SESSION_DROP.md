# Diagnóstico da queda de sessão da Kira

**Data da análise:** 11/10/2026  
**Escopo:** última sessão de conversa disponível em `logs/Kira/kira_session_2026-10-11_20-27-45.log`, com correlação nos logs do backend.  
**Status:** somente leitura. Nenhuma alteração no código de voz foi feita.

## Conclusão executiva

A nova UI não é a causa provável: ela estava desativada durante a sessão analisada.

A queda observada foi uma falha do runtime de voz após uma sessão que ficou funcional por aproximadamente 27 minutos. O agente detectou silêncio do Gemini por mais de 10 segundos, entrou em recuperação e encerrou com `exit_code=17`. Antes disso, o Live Gemini emitiu três avisos de encerramento iminente, aproximadamente a cada nove minutos. Esses avisos são esperados pelo serviço e o código atual tenta reconectar; portanto, o aviso `GoAway` é um gatilho importante da sequência, mas não prova sozinho que o servidor tenha sido a causa final.

A hipótese principal é uma combinação de:

1. degradação ou bloqueio do executor do agente, já registrada antes da queda;
2. recuperação de silêncio que não conseguiu concluir antes do watchdog;
3. um erro de aplicação no callback `generation_created`, em `agent.py:8282`, onde um `dict` é usado como se fosse um `set` (`.add`).

O erro do callback é uma falha real e próxima do encerramento, mas os logs não permitem afirmar que ele, isoladamente, matou o processo: o emissor de eventos o registrou e a geração ainda produziu áudio/transcrição logo depois. A causa final comprovada é o caminho de recuperação que terminou em `AGENT_EXIT_17_CONTEXT reason=gemini_silence_gt_10s`.

## Linha do tempo e duração

Horários abaixo estão no fuso local dos logs (`America/Sao_Paulo`).

| Horário | Evento | Intervalo relevante |
|---|---|---:|
| 20:28:14 | Job do agente aceito | início do job |
| 20:28:35–20:28:36 | Sala LiveKit conectada e Gemini pronto | 21–22 s após o job |
| 20:37:36 | Primeiro aviso do Gemini: desconexão em 50 s | 9 min após a conexão |
| 20:46:38 | Segundo aviso em 50 s | 9 min 02 s após o anterior |
| 20:55:20 | `job executor is unresponsive` | 15 s antes do recovery fatal |
| 20:55:42 | Terceiro aviso em 50 s | 9 min 04 s após o anterior |
| 20:55:46 | `SESSION_RECOVERY_REQUESTED reason=gemini_silence_gt_10s` | 4 s depois |
| 20:55:50 | Falha do callback `generation_created` e timeout ao notificar a UI | durante a recuperação |
| 20:55:51 | `AGENT_EXIT_17_CONTEXT` e `SESSION_RECOVERY_EXECUTING` | queda do processo |
| 20:55:55 | Backend registra `AGENT_RUNTIME_FAILED` e `SESSION_RUNTIME_ABORTED` | 4 s depois |

Duração calculada:

- do job aceito até a saída do processo: **27 min 37 s**;
- da sala/Gemini prontos até a saída: **27 min 16 s**;
- do primeiro aviso de desconexão até a saída: **18 min 15 s**.

Os eventos posteriores, entre 20:59 e 21:31, são tentativas/sondagens do backend depois que o processo já havia morrido; não representam uma nova conversa funcional.

## Evidências sanitizadas

Trechos sem chaves, tokens ou e-mails:

```text
20:28:35 GEMINI_CONNECT_START modo=start
20:28:36 GEMINI_READY / VOICE_PIPELINE_READY
20:37:36 Gemini server indicates disconnection soon. Time left: 50s
20:37:36 Gemini Live: disconnect_warning time_left=50s
20:46:38 Gemini server indicates disconnection soon. Time left: 50s
20:46:38 Gemini Live: disconnect_warning time_left=50s
20:55:20 job executor is unresponsive
20:55:42 Gemini server indicates disconnection soon. Time left: 50s
20:55:46 SESSION_RECOVERY_REQUESTED reason=gemini_silence_gt_10s
20:55:50 UI_READY_NOTIFY_FAILED phase=session_recovering exc_type=ConnectTimeout
20:55:50 failed to emit event generation_created
20:55:51 AGENT_EXIT_17_CONTEXT reason=gemini_silence_gt_10s pending_gemini=true
20:55:55 AGENT_RUNTIME_FAILED error=Agent encerrou inesperadamente exit_code=17
20:55:55 SESSION_RUNTIME_ABORTED reason=agent_process_died_before_functional_ready
```

O callback registrou:

```text
agent.py:8282
AttributeError: 'dict' object has no attribute 'add'
```

Não encontrei, na sessão analisada, uma resposta explícita do Gemini com `RESOURCE_EXHAUSTED`, `quota exceeded` ou `429` do Gemini Live. Os números `429` que aparecem no log do backend são principalmente milissegundos nos timestamps/status HTTP e não comprovam quota. Há registros `VISION_CONTEXT_RATE_LIMITED_STRONG`, mas são do contexto visual e não do canal Gemini Live de áudio.

Também não encontrei evidência textual de `1007`, `1011`, `ConnectionClosed` ou `session expired` na sessão principal. O aviso de encerramento foi registrado em linguagem de alto nível pelo callback de `GoAway`.

## Respostas às perguntas do diagnóstico

### Compressão de contexto e retomada de sessão

- **Context window compression:** não está habilitada no caminho atual. `agent/core/realtime.py` apenas copia `self._opts.context_window_compression` se ela vier preenchida; `agent/core/assistant.py`, que constrói o modelo da Kira, não fornece essa opção.
- **Session resumption:** está configurada. `realtime.py` monta `SessionResumptionConfig(handle=...)`. A implementação base do plugin Google Live atualiza o handle quando recebe uma atualização de retomada marcada como resumível, e o mesmo handle é enviado na próxima conexão.
- **Limitação observada:** a aplicação não registra o recebimento/validade do handle de retomada nos logs próprios. Portanto, é possível confirmar a existência do mecanismo no código, mas não confirmar pela sessão analisada se o servidor entregou um handle válido ou se a retomada foi aceita.

### `GoAway` e reconexão

O código trata o aviso: `_handle_go_away()` publica `gemini_disconnect_warning` e, quando o tempo restante é menor ou igual ao limite configurado, sinaliza `_session_should_close`. O loop principal fecha a sessão atual, reconecta e reaproveita o handle mantido pelo plugin base.

Existe reconexão automática em nível de sessão, inclusive para uma queda depois que a sessão já começou. Para erros de conexão e alguns erros de sessão, `_main_task()` usa retries e estados `RECONNECTING`/`COOLDOWN`.

Isso não equivale a uma recuperação garantida do processo inteiro. No incidente, o watchdog escalou para `AGENT_EXIT_17_CONTEXT`; depois que o processo morreu, o backend ficou em recuperação/erro e não restabeleceu uma conversa funcional sem novo ciclo de sessão. Essa é a lacuna que explica a Kira parecer “morta”.

### Rotação de chave

A rotação não acontece somente no início. Em `realtime.py`, se o loop principal captura um erro classificado por `is_rate_limit_error()`, ele tenta alternar a chave de texto, atualiza o cliente e deixa o loop reconectar a sessão. O gerenciador de chaves também mantém cooldown por tipo.

Entretanto, não há evidência de que a rotação tenha sido acionada nesta sessão: não aparecem `RESOURCE_EXHAUSTED`, `quota exceeded` ou logs sanitizados de rotação correspondentes à queda. O estado inicial indicava chaves disponíveis, mas isso não prova a saúde posterior de cada quota.

### O `runtime_status` marca a Kira como morta?

O `services/runtime_status.py` não possui um campo específico `dead`. Ele representa falha por `fatal_error`, estados derivados e flags de prontidão. A integração legada do backend, por outro lado, registra `agent_process_alive=false`, `runtime_ready=false`, `functional_ready=false` e `voice_status=error` durante a recuperação.

Há uma diferença importante: o log também registra `session_active=True` junto com `voice_pipeline_ready=False`, `runtime_ready=False` e `recovery_active=True`. Assim, o backend conhece a falha, mas a UI pode continuar mostrando a sessão como aberta/ativa durante a janela de recuperação, sem uma transição visual imediata para “morta”.

## Comportamento de mensagens digitadas e voz

O endpoint `/api/chat/send` é deliberadamente um canal de texto. Ele registra `VOICE_PIPELINE_NOT_RESTARTED reason=text_send`, publica a resposta no barramento de transcrição e retorna `voice_mode=text_only`.

Logo, **hoje respostas a mensagens digitadas não são faladas**, mesmo quando o pipeline de voz está saudável. A voz atual é produzida pelo caminho de microfone/LiveKit/Gemini Live. Se o requisito do produto é que toda resposta, inclusive a originada no campo de texto, seja reproduzida em áudio, isso ainda precisa ser decidido e implementado; não foi alterado nesta etapa.

## Hipóteses descartadas ou enfraquecidas

- **Regressão da nova UI:** enfraquecida/descartada para esta sessão; a nova UI não estava ativa.
- **Microfone desconectado desde o início:** descartada; a sessão conectou, recebeu vários turnos e registrou entrada de fala antes da queda.
- **Falha inicial de autenticação:** enfraquecida; LiveKit e Gemini chegaram a `READY`.
- **Quota do Gemini como causa comprovada:** não confirmada; não há erro direto de quota/`RESOURCE_EXHAUSTED` na sessão principal.
- **`GoAway` como erro isolado:** não confirmado; os avisos são regulares e o processo continuou funcionando após os dois primeiros.

## O que ainda não dá para afirmar

- o motivo interno enviado pelo servidor junto de cada `GoAway`;
- se o handle de retomada foi recebido, atualizado e aceito pelo Gemini nessa sessão;
- se o executor ficou bloqueado por uma operação específica ou por acúmulo de tarefas;
- se o `dict` em `agent.py:8282` foi causa direta do silêncio ou um erro paralelo tolerado pelo emissor;
- a quota real restante de cada chave no momento da queda;
- se algum áudio final chegou a ser reproduzido localmente antes do processo encerrar.

## Correções propostas — somente diff textual, aguardando aprovação

Nenhum dos trechos abaixo foi aplicado.

### 1. Habilitar compressão de contexto explicitamente

```diff
--- a/agent/core/assistant.py
+++ b/agent/core/assistant.py
@@
     realtime_kwargs = dict(
         model=resolve_gemini_live_model(),
         ...
+        context_window_compression=genai_types.ContextWindowCompressionConfig(
+            sliding_window=genai_types.SlidingWindow(),
+        ),
     )
```

**Risco:** incompatibilidade entre versões do SDK/modelo ou perda de contexto antigo mais agressiva. Exige teste de conversas longas.

### 2. Instrumentar e validar a retomada

```diff
--- a/agent/core/realtime.py
+++ b/agent/core/realtime.py
@@
                     if response.session_resumption_update:
                         ...
+                        logger.info(
+                            "GEMINI_SESSION_RESUMPTION_UPDATE resumable=%s handle_received=%s",
+                            response.session_resumption_update.resumable,
+                            bool(response.session_resumption_update.new_handle),
+                        )
@@
                     async with self._client.aio.live.connect(...):
+                        logger.info(
+                            "GEMINI_SESSION_CONNECT_RESUME handle_present=%s",
+                            bool(self._session_resumption_handle),
+                        )
```

**Risco:** baixo para execução, mas o log deve continuar mascarado; registrar o conteúdo do handle seria inseguro e não deve ser feito.

### 3. Tornar a reconexão por `GoAway` observável e transacional

```diff
--- a/agent/core/realtime.py
+++ b/agent/core/realtime.py
@@
     async def _reconnect_gemini_session(self) -> None:
         await asyncio.sleep(0)
+        self._set_kira_realtime_state(
+            GeminiRealtimeState.RECONNECTING,
+            reason="server_go_away",
+        )
        # Guardar/encerrar uma geração ativa antes de fechar a sessão.
        # Reenviar somente conteúdo idempotente após a nova conexão.
        logger.info("GEMINI_PROACTIVE_RECONNECT_REQUESTED reason=server_go_away")
        ...
         self._session_should_close.set()
```

**Risco:** duplicar resposta ou áudio se uma geração estiver no meio da troca. Precisa de um identificador de geração e uma política explícita de replay.

### 4. Corrigir o erro de estrutura no callback de geração

```diff
--- a/agent/agent.py
+++ b/agent/agent.py
@@
-_auto_responses_for_turn(current_turn_id).add(response_id)
+_auto_responses_for_turn(current_turn_id).setdefault(response_id, {
+    "response_id": response_id,
+    "created_at": time.time(),
+})
```

**Risco:** o trecho exato depende do contrato atual de `_auto_responses_for_turn`; alterar sem alinhar todos os leitores pode criar deduplicação incorreta. Primeiro deve ser feita uma correção mínima e um teste de resposta automática/provisória.

### 5. Recuperar o processo do agente com estado explícito

```diff
--- a/kira_app.py
+++ b/kira_app.py
@@
     if agent_process_died:
+        runtime_status.set_fatal_error("Agente de voz caiu; iniciando recuperação")
+        # reiniciar com backoff, limite de tentativas e proteção contra duplicidade
+        # limpar room/gemini/voice antes de publicar FUNCTIONAL_READY novamente
```

**Risco:** dois workers ou duas rooms simultâneas se a limpeza não for atômica; também pode gerar respostas duplicadas. Deve haver backoff e uma trava de processo.

### 6. Separar o contrato do chat digitado

Há duas opções de produto:

- manter `/api/chat/send` estritamente texto e deixar `voice_mode=text_only` explícito na UI; ou
- criar um caminho aprovado para enfileirar a resposta textual no pipeline de TTS/LiveKit, com deduplicação e estado de áudio.

**Risco:** transformar texto em voz sem uma fila única pode conflitar com uma fala originada do microfone. Esta decisão deve vir antes de qualquer alteração no endpoint.

## Próximo passo

Este diagnóstico está concluído e aguardando aprovação para qualquer correção. A Fase 4 permanece pausada.
