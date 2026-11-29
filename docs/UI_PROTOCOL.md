# KIRA — Protocolo Kira → UI

Contrato vigente entre o agente, o backend local e a camada de painéis. O frontend abre um único transporte WebSocket em `/ws/ui-actions`; `MockTransport` permanece somente no caminho explícito de demonstração (`window.KiraUI.demo()`).

## Tipos

```js
/** @typedef {'idle'|'listening'|'thinking'|'searching'|'speaking'} KiraState */
/** @typedef {'transcript'|'apis'|'system'|'gallery'|'video'|'article'|'search-log'|'scoreboard'|'election'|'info'|'download'|'notifications'|'whatsapp'|'music'|'memory'|'logs'|'reminders'} PanelKind */
/** @typedef {'main'|'chat'} ViewId */
```

## Schema lógico

```text
status       { type, state, scope?: 'media', text?, steps?: [{label, done}] }
open_panel   { type, kind, id?, title?, props?, focus?, autoCloseMs?, view?: ViewId }
update_panel { type, id, props }
close_panel  { type, id, preserveUserTouched?: boolean }
media_cue    { type, panelId, index }
layout       { type, preset }
present       { type, presentationId, requestId, turnId?, title, status, sections: Section[], sources: Source[], activeSectionId? }
present_patch { type, presentationId, requestId, turnId?, status?, sections?: Partial<Section>[], sources?, activeSectionId? }
screen_locate_result { type, requestId, state, target?, monitor?, matches?: [{label, rect: {x, y, width, height}, confidence}] }
```

O parser valida manualmente cada campo e devolve uma cópia normalizada. Campos desconhecidos no nível da ação são descartados; uma ação inválida inteira retorna `null` e nunca lança exceção.

## Limites

- Payload serializado máximo: 256 KiB.
- `id`/`panelId`: `/^[a-z0-9_-]{1,64}$/i`.
- `title`: no máximo 120 caracteres.
- `autoCloseMs`: inteiro entre 0 e 600000.
- Estados, tipos e painéis: somente as allowlists acima.
- `steps`: no máximo 24 itens; `label` de cada item até 120 caracteres e `done` booleano.
- `props.items`: no máximo 24 itens em `gallery` e 6 em `video`.
- Campos de imagem (`imageUrl`, `image`, `thumbnail`, `poster`, `src`, `homeLogoUrl`, `awayLogoUrl`, `photoUrl`): somente o proxy local `/api/ui/img?u=<url https>` (o backend valida tipo, tamanho, SSRF e cacheia); URLs externas diretas são rejeitadas.
- Campos de link (`url`, `href`, `link`, `sourceUrl`): `https:` público (sem credenciais, localhost ou IP privado); só abrem no navegador por clique do usuário.
- Ações da Kira: no máximo 10 por segundo; o excesso é descartado.
- Painéis criados pela Kira: no máximo 5 simultâneos; o mais antigo elegível é fechado quando necessário.
- Painel fixado ou tocado pelo usuário nunca é escolhido para fechamento automático.

`status.scope` só é aceito pelo parser com o valor `media`. Esse estado fica separado em `mediaStatus` e nunca substitui o estado de voz. `preserveUserTouched: true` permite que uma nova pesquisa feche somente containers antigos que ainda não foram tocados ou fixados pelo usuário.

Containers de mídia não entram no layout persistido. O posicionador puro considera as áreas atuais do orb, dock, logo, relógio, transcrição, APIs, sidebar e hamburger; em viewport de até 800x550px, apresenta abas. A galeria destaca um resultado a cada 6 segundos enquanto visível; clique, teclado ou `media_cue` pausam o ciclo por 30 segundos.

## Exemplos

```json
{
  "type": "status",
  "state": "searching",
  "text": "Pesquisando fontes confiáveis",
  "steps": [
    { "label": "Consultar fontes", "done": false },
    { "label": "Organizar resultado", "done": false }
  ]
}
```

```json
{
  "type": "open_panel",
  "kind": "gallery",
  "id": "chernobyl-images",
  "title": "Imagens encontradas",
  "focus": true,
  "props": {
    "query": "Chernobyl",
    "items": [
      { "title": "Usina", "imageUrl": "/api/ui/img?u=https%3A%2F%2Fexample.org%2Fchernobyl.jpg", "source": "Wikimedia Commons" }
    ]
  }
}
```

```json
{
  "type": "update_panel",
  "id": "chernobyl-images",
  "props": { "status": "3 imagens carregadas" }
}
```

```json
{ "type": "media_cue", "panelId": "chernobyl-video", "index": 0 }
```

## Segurança

O frontend não recebe chaves de Gemini, LiveKit, YouTube ou outros provedores. Conteúdo externo deve chegar normalizado pelo backend e ser inserido com `textContent`; URLs são validadas pelo parser e qualquer iframe futuro deverá usar `sandbox` e allowlist de origem.

## Painéis de dados da internet

- `scoreboard`: `props.items[]` com `home`, `away`, `homeLogoUrl`, `awayLogoUrl`, `homeScore`, `awayScore`, `state` (`live|paused|finished|scheduled`), `minute`, `league`, `venue`, `date`, `time`; `updatedAt`, `source`, `stale`. Ao vivo, o backend publica `update_panel` a cada 30 s; fechar o painel chama `POST /api/ui/score/stop`.
- `election`: `title`, `apurado` (% de urnas), `items[]` com `name`, `party`, `number`, `votes`, `pct`, `status`, `photoUrl`; `updatedAt`, `source` (TSE).
- `info`: `title`, `summary`, `facts[{label,value}]`, `sources[{title,url,source}]`, `imageUrl` opcional.
- `download`: `name`, `source` (host), `state` (`confirm|downloading|done|failed|cancelled`), `value`/`duration` (bytes), `text`. Botões chamam `POST /api/ui/download/{confirm,cancel,open-folder}` (somente origem local).

## Apresentações (pesquisa, clima, notícias, eleição, briefing)

`present` abre ou substitui o painel `presentation` de id `presentationId`; `present_patch` muda só o que veio. O painel ignora qualquer patch cujo `requestId` não seja o da apresentação atual, aplica as seções por `id` sem recriar componentes já montados e desmonta tudo ao fechar.

```text
Section { id, type, heading?, status?: 'pending'|'ready'|'unavailable', reason?, data? }
Source  { id, name, url (https), accessedAt?, publishedAt? }
status  preparing_query | researching | collecting_media | organizing | ready | partial | error | cancelled
type    text | image_gallery | timeline | video | chart | sources | weather | agenda | email | news | election | briefing | health
```

- Até 12 seções e 20 fontes; `data` aceita chaves `^[A-Za-z][A-Za-z0-9_]{0,40}$`, profundidade 6, listas de até 40 itens, texto de até 4000 caracteres.
- Chaves terminadas em `url`, `href`, `link`, `image`, `thumbnail`, `poster` ou `src` são URLs: links só `https:` públicos; imagens só pelo proxy `/api/ui/img?u=`.
- Tudo é renderizado com `textContent`; tipos fora da lista não são renderizados. Não existe percentual de progresso: o estado é o passo real.
- `turnId` é o `turn_id` do agente (`turn-<hex>`); `requestId` (`rq-<hex>`) é criado por `ResearchController` a cada pedido e um pedido novo cancela o anterior. Fontes abrem no navegador do sistema por `POST /api/ui/open-external`.

## Onde está isso? (visão de tela)

`screen_locate_result` acompanha a tool `locate_on_screen`. `state`: `looking` (captura começou: a UI mostra o selo "Olhando a tela"), `found`, `ambiguous` (até 3 candidatos destacados; a Kira pergunta qual), `not_found`, `error`, `cleared` (destaque removido). `requestId` identifica o pedido; um pedido novo cancela o anterior. `rect` vem em pixels físicos da área de trabalho virtual (monitor secundário pode ter `x`/`y` negativos); `label` é texto lido da tela, só exibido com `textContent`. Até 10 itens; o hub recusa estado desconhecido, rótulo acima de 80 caracteres ou coordenada fora de ±100000.

O destaque não é desenhado pela página: é uma janela nativa por monitor (processo `runtime.screen_overlay`), transparente, sempre no topo, sem foco (`WS_EX_NOACTIVATE`), atravessável pelo mouse (`WS_EX_TRANSPARENT`) e excluída de capturas (`WDA_EXCLUDEFROMCAPTURE`). Some em 8 s, com Esc ou com `remove_screen_highlight` ("pode tirar").

## Visualizador narrado

`viewer-kira` recebe `beats: [{id, imageUrl, caption, keywords, source?, license?}]` e `activeBeat`. A imagem do momento seguinte entra quando a Kira começa a falar dele: quando as palavras-chave do momento aparecem no texto sincronizado com o áudio (evento de janela `kira:spoken`, vindo de `TranscriptionReceived` do LiveKit). Nunca volta sozinho; a pausa do usuário segura a imagem.
