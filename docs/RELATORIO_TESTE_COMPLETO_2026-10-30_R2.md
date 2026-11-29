# Relatório do teste completo da Kira V8 — segunda rodada

Data: 30/10/2026  
Escopo: somente teste, sem alteração de código, `.env` ou commit.  
Ambiente: `http://127.0.0.1:3000/?kiraui=1`, viewport inicial 1366×768, Chromium/Playwright.

## Resumo

A segunda rodada confirmou a correção do WhatsApp: a conta conectou, a mensagem para Pedro foi enviada uma única vez e a leitura de mensagens funcionou. Também passaram os botões laterais, menu, rede doméstica, webcam e memória.

O principal problema remanescente é a fila de respostas/voz: várias respostas apareceram fora de ordem ou depois de 60 segundos. Os logs registram `EVENT_LOOP_LAG_MS` entre 515 e 687 ms, `VOICE_ARB_TIMEOUT` e `WATCHDOG_FAILED_STUCK`. Houve ainda travamentos de fluidez acima de 150 ms em comandos de conversa, navegador e fotos.

## Resultado por item

| # | Teste | Resultado | Evidência/resposta observada |
|---|---|---|---|
| 1 | Conversa e voz | **Falhou** | “oi, tudo bem?” respondeu; porém teve quadro de 234,2 ms. A história respondeu depois de mais de 60 s; o texto veio curto, sem fala completa de um minuto. |
| 2 | WhatsApp | **Passou** | Conectado como número terminado em 87. A mensagem para Pedro foi confirmada no log com `attempt=1`, `ok=true` e `WHATSAPP_MESSAGE_SENT_OK`; leitura retornou as mensagens recentes. |
| 3 | Botões laterais | **Passou** | WhatsApp, Navegador e Música abriram/fecharam três vezes; os três botões continuaram visíveis. |
| 4 | Música | **Falhou parcial** | Pausa e próxima responderam. A busca de Charlie Brown Jr selecionou “Céu Azul”, mas não iniciou reprodução/confirmou resposta no prazo. “volume mais baixo” deixou 70%, porém gerou duas confirmações. |
| 5 | Internet | **Falhou** | G1 e Mercado Livre responderam tardiamente e o painel continuou fechado. Mercado Livre retornou R$ 40,17, R$ 58,00 e R$ 59,90. Gutenberg não produziu EPUB em Downloads após 60 s. |
| 6 | Rotas | **Falhou parcial** | Respostas tardias, mas destinos ficaram em Fortaleza: Praça do Ferreira em 19 min de carro, 41 min de ônibus e Hospital Regional Unimed em 2 h 21 min a pé. Não foi possível confirmar mapa/zoom na tela porque o painel permaneceu fechado. |
| 7 | Olho de Deus | **Falhou parcial** | A frase foi aceita e as respostas de globo, chuva, raios e ruas chegaram depois; não foi possível validar abertura/zoom visual no momento. O backend registrou `GODS_EYE_STREAM_DROPPED stream=raios`. |
| 8 | Painéis e janelas | **Falhou** | Notícias, fotos de gatos e nova janela responderam; F11, arraste e fechamento foram executados. Fotos de gatos tiveram quadro de 250,9 ms. |
| 9 | Menu e casa inteligente | **Passou** | Principal, Chat, Lembretes, Casa inteligente e Nova janela abriram. Casa inteligente listou seis aparelhos, incluindo TV LG, roteador e celulares. Renomeação persistiu; o nome original foi restaurado ao fim. |
| 10 | Lembrete/notificação | **Falhou parcial** | O backend criou e entregou “Lembrete: beber água” e confirmou o aviso, mas houve timeout de reprodução de áudio e o cartão visível estava ocupado com a conclusão do PDF. |
| 11 | Documentos | **Falhou parcial** | O trabalho da Revolução Francesa gerou DOCX e PDF de 10 páginas. A capa, o sumário e uma seção foram conferidos visualmente; a Kira informou 5 seções e 4 imagens. A lista de compras e a conversão explícita não foram confirmadas. Os dois arquivos criados foram apagados ao final. |
| 12 | Saúde do PC | **Falhou parcial** | O diagnóstico informou discos C/D quase cheios e memória em 69%. Memória livre medida: 2,51 GB antes e 2,71 GB depois. “limpa a memória” não produziu confirmação/ação verificável. |
| 13 | Programas Windows | **Passou parcial** | Calculadora abriu e a resposta informou 420, mas disse que não conseguiu operar no modo padrão. “pula a música” respondeu. “clica no meio da tela” pediu liberação de mouse/teclado e não clicou. |
| 14 | Casa inteligente por voz | **Passou** | Retornou roteador, duas TVs LG e três dispositivos semelhantes a celulares/tablets. Nenhum aparelho foi desligado. |
| 15 | Visão de tela | **Falhou** | Respondeu que a visão estava desligada e não descreveu a tela atual. |
| 16 | Webcam | **Passou com ressalva** | Respondeu que não havia pessoa e que via um objeto semelhante a vaso sanitário. Não foram testados cadastro de rosto nem modo de segurança. |
| 17 | Memória | **Passou** | Depois de “lembra que meu time é o Fortaleza”, respondeu corretamente “Seu time é o Fortaleza”. |

## FPS e tarefas longas

Medições são janelas de aproximadamente 30 s; `worst` é o maior intervalo entre frames. Critério do teste: FPS médio abaixo de 30 ou quadro acima de 150 ms é falha.

| Animação/ação | FPS médio | Pior quadro | Tarefas longas relevantes |
|---|---:|---:|---|
| Conversa “oi” | 57,5 | **234,2 ms** | 55–197 ms; vários picos entre 55 e 180 ms |
| História | 59,7 | 50,2 ms | 53 ms |
| WhatsApp envio/leitura | 59,8 | 17,2 ms | nenhuma |
| Música: pausa/próxima/volume | 59,8 | 33,5 / 33,5 / 17,0 ms | nenhuma |
| G1 | 57,7 | **1.020,2 ms** | resposta fora de ordem |
| Mercado Livre | 59,8 | 17,4 ms | nenhuma |
| Gutenberg | 59,8 | 17,8 ms | nenhuma |
| Rotas: carro/ônibus/a pé | 59,7 / 59,8 / 59,8 | 33,5 / 17,1 / 16,9 ms | nenhuma |
| Olho de Deus: frase/chuva/raios/ruas | 59,7 / 59,5 / 59,8 / 59,8 | 33,4 / **66,9** / 17,2 / 17,0 ms | chuva: 59 e 56 ms |
| Notícias | 59,5 | 50,1 ms | nenhuma acima de 150 ms |
| Fotos de gatos | 58,9 | **250,9 ms** | 59 e 249 ms |
| Nova janela | 59,4 | 83,6 ms | nenhuma acima de 150 ms |
| Lembrete | 59,8 | 33,6 ms | áudio teve timeout no backend |

## Bugs por gravidade

### Alta — fila de voz e respostas fora de ordem

Passos: iniciar sessão, enviar vários comandos funcionais em sequência e aguardar cada resposta. Internet, rotas, Olho de Deus, painéis, saúde e comandos Windows chegaram fora de ordem ou além de 60 s.  
Evidência: `logs/Kira/kira_session_2026-10-30_21-35-31.log:13958` registra `VOICE_ARB_TIMEOUT ... text=o que tem conectado na minha rede?`; `:14092` registra `WATCHDOG_FAILED_STUCK`; `:13662`, `:13760`, `:13418`, `:15421` e `:15430` registram `EVENT_LOOP_LAG_MS` de 515–609 ms. O backend também registrou picos de 640–656 ms.

### Alta — quedas graves de fluidez

Reproduzir “oi, tudo bem?”, “abre o g1” e “mostra fotos de gatos” com o monitor de FPS ativo. Foram observados, respectivamente, 234,2 ms, 1.020,2 ms e 250,9 ms. Isso supera o limite de 150 ms e pode ser percebido como travamento.

### Média — navegador e download

“abre o g1” e “procura fone bluetooth...” responderam apenas depois da fila atrasada; o painel Internet continuou indicando navegador fechado. “entra no gutenberg.org e baixa...” não deixou EPUB em Downloads.

### Média — áudio do lembrete

O aviso foi criado e entregue, mas `logs/Kira/kira_session_2026-10-30_21-35-31.log:16026-16032` registra `TOOL_ACK_AUDIO_WAIT_TIMEOUT`, `AUDIO_PLAYBACK_TIMEOUT` e limpeza forçada. O backend registra a entrega em `:16141`.

### Média — Olho de Deus

As ações foram reconhecidas, mas a validação visual do globo/zoom não foi possível e `logs/Backend/backend_output_2026-10-30_21-35-17.log:41736` registra `GODS_EYE_STREAM_DROPPED stream=raios reason=ConnectionClosedOK`.

### Baixa — música

O comando de busca selecionou a faixa, mas não iniciou playback; o volume foi ajustado para 70%, porém houve duas respostas para uma única solicitação.

## Arquivos/evidências

Screenshots principais desta rodada:

- `evidencias/r2-01-oi.png`
- `evidencias/r2-02-historia.png`
- `evidencias/r2-05-mercadolivre.png`
- `evidencias/r2-06-gutenberg.png`
- `evidencias/r2-08-f11-fullscreen.png`
- `evidencias/r2-11-revolucao-pdf.png`
- `evidencias/r2-11-revolucao-pdf-sumario.png`
- `evidencias/r2-11-revolucao-pdf-secao.png`

Arquivos criados durante o teste e removidos ao final:

- `Documents\Kira\Textos\A Revolução Francesa Um Marco na História Mundial.docx`
- `Documents\Kira\PDFs\A Revolução Francesa Um Marco na História Mundial.pdf`

Nenhuma correção foi feita nesta rodada.
