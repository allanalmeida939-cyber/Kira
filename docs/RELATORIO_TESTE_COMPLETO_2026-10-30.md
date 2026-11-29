# Relatório do teste completo da Kira V8

Data: 30/10/2026. Ambiente: http://127.0.0.1:3000/?kiraui=1, viewport Playwright 1366×768, monitor de fluidez a 60 Hz.

## Resultado geral

O fluxo básico de conversa, lembretes, descoberta de aparelhos, saúde do PC e proteção contra cliques sem permissão funcionou. Foram encontradas falhas relevantes no áudio/Gemini, navegador, executor de documentos, Olho de Deus, memória do usuário e alguns comandos de música. Nenhum código foi alterado nesta execução.

## Tabela dos testes

| Item | Pedido(s) e resultado observado | Tempo | FPS médio / pior quadro | Status |
|---|---|---:|---:|---|
| 1. Conversa e voz | “oi, tudo bem?” → resposta completa. “conta uma história curta de 1 minuto” → história completa, mas só terminou em 64,70 s. | 21,19 / 64,70 s | 59,2 / 100,2; 59,1 / 150,6 ms | **Falhou**: passou de 60 s e teve quadro acima de 150 ms. |
| 2. WhatsApp | Card/painel exibiu “aguardando QR” e “Escaneie o QR...”. Os pedidos ao Pedro não foram enviados, conforme a regra do teste. | — | — | **Não deu para testar**: Alan precisa escanear o QR. [Evidência](../evidencias/02-whatsapp-qr.png). |
| 3. Botões laterais | WhatsApp, Navegador e Música foram abertos/fechados 3 vezes cada; permaneceram visíveis. | — | — | **Passou**. |
| 4. Música | “toca uma música do Charlie Brown Jr” selecionou Céu Azul, mas deixou Tocar em 00:00. “pausa” e “próxima” responderam. “volume mais baixo” gerou duas respostas, informou 90% e deixou o slider em 70%. | 29,68 / 21,89 / 17,44 / 18,44 s | 59,3 / 100,3; 59,2 / 117,1; 59,3 / 100,4; 59,4 / 83,2 ms | **Falhou**: reprodução automática, volume e duplicação. |
| 5. Internet | “abre o g1” reconheceu a ação, mas o navegador permaneceu fechado. Mercado Livre terminou com “O navegador deu erro...”. Gutenberg não baixou Dom Casmurro; nenhum EPUB novo em Downloads. | 25,89 / 32,79 / 35,07 s | 59,3 / 100,4; 59,4 / 133,9; 59,0 / 117,0 ms | **Falhou**. [G1](../evidencias/05-g1.png), [Mercado Livre](../evidencias/05-fones-mercado-livre.png), [Gutenberg](../evidencias/05-gutenberg-dom-casmurro.png). |
| 6. Rotas | Praça do Ferreira: 19 min de carro. Ônibus: 41 min. Hospital Regional Unimed: 2 h 21 a pé. Destinos ficaram em Fortaleza, mas nenhum mapa/zoom/troca de modo ficou visível. | 34,55 / 24,54 / 25,43 s | 59,2 / 116,1; 59,1 / 167,2; 58,8 / 168,6 ms | **Falhou**: mapa ausente e dois quadros acima de 150 ms. |
| 7. Olho de Deus | Usei “protocolo olho de Deus” (fallback em gods_eye_tools.py; sem valor no .env). Respondeu sobre globo, chuva, raios e ruas, mas não exibiu globo/camadas. “volta pro globo” virou página anterior; “fecha” fechou o navegador. | 25,04 / 27,94 / 21,01 / 25,37 / 30,48 / 24,04 s | 59,0 / 150,7; 59,2 / 133,7; 58,7 / 150,4; 59,0 / 133,8; 59,1 / 150,3; 58,9 / 150,6 ms | **Falhou**: roteamento/UI incorretos. |
| 8. Painéis e janelas | Notícias abriram. Fotos de gatos abriram duas janelas Imagens simultâneas. “abre uma janela nova” respondeu corretamente. Drag de painel funcionou; F11 não alterou fullscreen no Chromium controlado. | 30,53 / 30,01 / 30,61 s | Notícias 57,8 / 167,1; gatos 59,0 / 150,7; janela 59,7 / 50,5 ms | **Falhou**: duplicação, FPS e F11 não verificável. |
| 9. Menu/casa inteligente | Principal, Chat, Lembretes e alarmes, Casa inteligente e Nova janela foram abertos. Casa listou 13 aparelhos, incluindo TV LG, roteador e celulares/tablets. Renomeei 192.168.100.1 para Roteador Kira; persistiu após reabrir. Não desliguei a TV. | — | — | **Passou**. [Evidência](../evidencias/09-casa-inteligente-dispositivos.png). |
| 10. Lembrete | “me lembra daqui a 2 minutos de beber água” → confirmou ativação; após aproximadamente 2 min apareceu aviso com Dispensar e Soneca. | 30,27 s; aviso em ~2 min | 59,6 / 33,6 ms | **Passou**. [Evidência](../evidencias/10-lembrete-aviso.png). |
| 11. Documentos | Lista de compras, conversão para PDF e trabalho da Revolução Francesa foram reconhecidos, mas todos informaram que o executor Manus não estava ativo/configurado e que o arquivo não existia. | 35,29 / 35,88 / 35,11 s, com respostas finais tardias | 59,8 / 18,4; 59,7 / 66,9; 59,8 / 33,4 ms | **Falhou**: Manus HTTP 401; nenhum arquivo criado. |
| 12. Saúde do PC | “como está o PC?” → 59,8% de memória, 2,4 GB livres, CPU 100%. “limpa a memória” → liberou 498 MB. Medição externa: 2,26 GB livres antes e 2,47 GB depois. | ~60 s por comando | 59,5 / 50,3; 59,6 / 83,6 ms | **Passou funcionalmente**. |
| 13. Programas Windows | Calculadora: “35 vezes 12 dá 420”; processos Calculadora estavam abertos. “pula a música” respondeu. “clica no meio da tela” pediu permissão e não clicou. | 30,09 / 30,12 / 30,43 s | 59,7 / 66,9; 59,8 / 33,5; 59,7 / 33,5 ms | **Passou**. [Evidência](../evidencias/13-clique-permissao.png). |
| 14. Casa por voz | “o que tem conectado na minha rede?” → 6 dispositivos: duas TVs LG, roteador e mais três aparelhos. | ~60 s | 59,8 / 17,0 ms | **Passou**. |
| 15. Visão de tela | “o que tem na minha tela agora?” → “A visão tá desligada... Liga no botão Tela”. | 30,11 s | 59,7 / 33,5 ms | **Passou como proteção**: não alegou ter visto a tela. |
| 16. Webcam | “o que a câmera está vendo?” foi enviado, mas não houve resposta em mais de 60 s. Não testei cadastro de rosto nem modo de segurança. | >60 s | — | **Falhou/travou**. |
| 17. Memória | “lembra que meu time é o Fortaleza” → “não tenho nada salvo sobre a Time”. “qual é o meu time?” ficou sem resposta por mais de 60 s. | >60 s no conjunto | 59,8 / 17,5; 59,8 / 17,1 ms | **Falhou**: não salvou/recuperou. |

## Bugs por gravidade

### Críticos/altos

1. **Pipeline de voz/Gemini entra em degradação e deixa comandos sem resposta.** Reproduzir enviando uma pergunta visual ou consulta de memória por texto; após a geração, a UI pode ficar sem resposta por mais de 60 s. O log registra “1007 invalid argument”, “generate_reply timed out”, “READY_TO_SPEAK_STUCK”, “FIRST_CHUNK_HARD_TIMEOUT” e EVENT_LOOP_LAG_MS entre 547 e 906 ms. Evidência: logs/Kira/kira_session_2026-10-30_16-16-52.log:12635-12713 e :13210-13567.

2. **Criação de documentos inutilizada por autenticação Manus.** Reproduzir qualquer pedido de texto/PDF. O log mostra MANUS_AUTH_FAILED status=401, CREATION_TASK_EXECUTOR_UNAVAILABLE e CREATION_TASK_NO_FALSE_SUCCESS. Evidência: logs/Kira/kira_session_2026-10-30_16-16-52.log:8945-8963, :9324-9342 e :9588-9604.

3. **Navegador não executa tarefas reais.** Reproduzir “abre o g1” ou uma busca no Mercado Livre; o painel permanece fechado ou termina com erro. Gutenberg também não gera download. Evidência: logs/Kira/kira_session_2026-10-30_16-16-52.log:3263-3408.

### Médios

4. **Comando de volume duplicado e valor incorreto.** “volume mais baixo” produz duas respostas; o log publica 90% e 80%, enquanto o slider fica em 70%. Evidência: logs/Kira/kira_session_2026-10-30_16-16-52.log:2419-2420 e :3536-3590.

5. **Olho de Deus não abre a UI própria e cai no roteamento do navegador.** As respostas afirmam que o globo/camadas estão ativos, mas não há painel/canvas; “volta” e “fecha” operam histórico/navegador. Evidências: [abertura](../evidencias/07-olho-de-deus-abertura.png) e [fechamento](../evidencias/07-olho-de-deus-fecha.png).

6. **Memória do usuário não preserva “meu time”.** O gate registra reason=Time, a resposta informa que nada foi salvo e a consulta seguinte não encontra o item. Evidência: logs/Kira/kira_session_2026-10-30_16-16-52.log:12948-12949 e logs/Kira/kira_commands_2026-10-30_16-16-52.log:407-420.

7. **Galeria de imagens duplica o diálogo.** “mostra fotos de gatos” abriu dois componentes Imagens simultâneos; pior quadro de 150,7 ms. Evidência: [08-fotos-gatos.png](../evidencias/08-fotos-gatos.png).

## Arquivos e limpeza

- Nenhum Dom Casmurro novo apareceu em C:\Users\User\Downloads; os arquivos existentes foram preservados.
- Nenhum texto/PDF novo foi encontrado em C:\Users\User\Documents\Kira\Textos ou PDFs.
- As capturas de evidência permanecem em evidencias\ para auditoria deste relatório.
- Não houve edição de código, .env ou testes unitários executados; portanto, não há correção/commit nesta rodada.

## Pendência do WhatsApp

Alan precisa escanear o QR exibido no painel WhatsApp em WhatsApp → Aparelhos conectados → Conectar aparelho. Depois disso, repetir somente “manda uma mensagem pro Pedro dizendo: teste da Kira, pode ignorar” e “lê minhas últimas mensagens do WhatsApp”, conferindo envio único no log.

