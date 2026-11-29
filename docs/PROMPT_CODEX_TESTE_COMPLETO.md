# Teste completo da Kira (prompt para o Codex)

Você vai testar a Kira V8 de ponta a ponta, como um usuário real, atrás de bugs, travamentos e quedas de FPS. Projeto em
`C:\Users\User\Desktop\Kira V8`. Responda e escreva o relatório em português do Brasil.

## Como subir e controlar a Kira
1. Feche instâncias antigas (python/pythonw/livekit-server) e rode `Kira.bat` na raiz. Espere `GET http://127.0.0.1:3000/api/system-status`
   responder com `livekit.label` contendo "Conectado".
2. Abra a interface num navegador controlado por você (Playwright/Chromium), em `http://127.0.0.1:3000/?kiraui=1`, janela 1366x768.
3. Clique em **INICIAR SESSÃO** quando aparecer. A sessão abre a tela principal e a Kira cumprimenta.
4. Mande cada pedido pela caixa **"Escreva para a Kira..."** (canto inferior esquerdo) e acompanhe a resposta em tempo real na
   Transcrição. Espere a resposta terminar antes do próximo pedido (máx. 60 s; se passar disso, é bug: registre).
5. A cada passo: tire print, leia os logs e confira se a Kira fez de verdade o que disse.
   - Logs do servidor: `logs/Backend/backend_*.log` (o mais novo)
   - Logs da voz/agente: `logs/Kira/kira_session_*.log` (o mais novo)
   - Procure `Traceback`, `ERROR`, `TIMEOUT`, `STUCK`, `FAILED`, `KIRA_SIDE_BUTTON_FIXED` (o botão lateral sumiu e foi recolocado).

## Atenção: a janela de verdade é a do Kira.bat
O `Kira.bat` abre a janela principal da Kira (app do Windows). O seu navegador de teste é uma SEGUNDA tela conectada:
- A rota (mapa com zoom), o Olho de Deus e o F11 aparecem na **janela principal**, não no seu navegador. Para conferir,
  tire print da área de trabalho inteira (ex.: `python -c "from PIL import ImageGrab; ImageGrab.grab().save('tela.png')"`).
- Painéis aparecem nas duas telas ao mesmo tempo: dois "Imagens" iguais (um em cada tela) NÃO é duplicação. Só é bug se
  aparecerem dois na MESMA tela, ou se o log mostrar a ferramenta chamada duas vezes (`GEMINI_TOOL_CALL names=...`).
- Navegador controlado por robô bloqueia som sem clique de verdade: música parada em 00:00 no SEU navegador não é bug;
  confira no log (`MUSIC`/`PLAYER`) e no print da janela principal.

## Medir fluidez o tempo todo
Injete na página, logo depois de abrir:
```js
window.__fps = { frames: [], long: [] };
(function loop(t){ __fps.frames.push(t); if (__fps.frames.length > 20000) __fps.frames.shift(); requestAnimationFrame(loop); })(performance.now());
new PerformanceObserver((l) => l.getEntries().forEach((e) => __fps.long.push([Math.round(e.startTime), Math.round(e.duration)]))).observe({ type: 'longtask', buffered: true });
```
Para cada teste, calcule o FPS médio e o pior quadro no intervalo do teste e anote as tarefas longas (> 50 ms). Considere bug:
FPS médio < 30 ou quadro > 150 ms durante animação. O monitor do Alan é de 60 Hz.

## O que testar (todos, sem pular)
Para cada item: pedido exato que você mandou, o que a Kira respondeu, o que apareceu na tela (print), o que o log mostra,
tempo de resposta, FPS e se passou ou falhou.

1. **Conversa e voz**: "oi, tudo bem?", "conta uma história curta de 1 minuto" (veja se a fala trava, repete ou corta).
2. **WhatsApp (real)**: se o card "APIs ativas" mostrar "aguardando QR", pare e peça ao Alan para escanear o QR antes.
   Depois: "manda uma mensagem pro Pedro dizendo: teste da Kira, pode ignorar" (o Pedro já sabe). Confira no log que foi
   enviada uma vez só e que a Kira confirmou. Teste também "lê minhas últimas mensagens do WhatsApp".
3. **Botões laterais**: abra e feche a aba do WhatsApp, do Navegador e da Música 3 vezes cada. Os três botões têm que
   continuar visíveis depois (havia um bug do WhatsApp sumindo).
4. **Música**: "toca uma música do Charlie Brown Jr", "pausa", "próxima", "volume mais baixo".
5. **Internet (aba Navegador)**: "abre o g1", "procura fone bluetooth no Mercado Livre e me diz os 3 mais baratos",
   "entra no gutenberg.org e baixa o livro Dom Casmurro em EPUB" (confira o arquivo na pasta Downloads e apague depois).
6. **Rotas**: "qual a rota daqui até a Praça do Ferreira?", "e de ônibus?", "quanto tempo a pé até o Hospital Regional Unimed?".
   Confira: destino em Fortaleza (nada de 35 h), mapa com zoom funcionando, animação de entrada (meça FPS), troca de modos.
7. **Olho de Deus**: diga a frase secreta (está em `agent/runtime/gods_eye_tools.py`, KIRA_GODS_EYE_PHRASE), depois
   "mostra a chuva", "mostra os raios", "mostra as ruas de Fortaleza", "volta pro globo", "fecha". Meça FPS na abertura e no zoom.
8. **Painéis e janelas**: "me mostra notícias de hoje", "mostra fotos de gatos", "abre uma janela nova", pressione **F11**
   (tela cheia) e F11 de novo, arraste e feche painéis.
9. **Menu hambúrguer**: abra cada item (Principal, Chat, Lembretes e alarmes, Casa inteligente, Nova janela). Em Casa
   inteligente: a lista tem que mostrar os aparelhos (TV LG, roteadores, celulares); renomeie um aparelho e confira que salvou.
10. **Lembretes e notificação**: "me lembra daqui a 2 minutos de beber água" e espere o aviso (fala + sininho).
11. **Documentos**: "faz um documento com a lista de compras: arroz, feijão, café" (deve ir para Documentos\Kira\Textos),
    "transforma esse documento em PDF", "faz um trabalho sobre a Revolução Francesa com capa e imagens em PDF" (a Kira deve
    responder na hora que começou e avisar quando terminar; abra o PDF e confira capa, sumário, seções e figuras).
12. **Saúde do PC**: "como está o PC?", "limpa a memória" (confira memória livre antes/depois).
13. **Programas do Windows**: "abre a calculadora e faz 35 vezes 12" (resultado 420, o mouse não pode se mexer),
    "pula a música" (tecla de mídia). Peça "clica no meio da tela" SEM liberar: a Kira tem que pedir permissão e não clicar.
14. **Casa inteligente por voz**: "o que tem conectado na minha rede?". Não desligue a TV sem o Alan presente.
15. **Visão de tela**: "o que tem na minha tela agora?".
16. **Webcam**: "o que a câmera está vendo?". NÃO teste cadastro de rosto nem o modo de segurança.
17. **Memória**: "lembra que meu time é o Fortaleza" e depois "qual é o meu time?".

## Regras
- NÃO teste o modo de segurança de voz desconhecida (ele grava e BLOQUEIA o Windows). Não mexa no `.env`.
- Não apague nada do Alan. Arquivos que você criar nos testes: apague no fim e liste no relatório.
- Mouse/teclado do PC: só use o navegador de teste; não use o mouse do Windows por fora.
- Se achar bug: registre com evidência (print + trecho do log + passos). Se for corrigir, faça mudança pequena, rode os
  testes do arquivo mexido **um arquivo por vez** (`agent\venv\Scripts\python -m pytest -q scripts\test_X.py`; para `.mjs`,
  `node scripts\test_X.mjs`; nunca a pasta inteira, ela grava em arquivos reais), reinicie a Kira e teste de novo.
- Commits só dos arquivos que você mudou (`git commit -- caminhos`), mensagem em português.

## Relatório final
Uma tabela com todos os itens (passou / falhou / não deu para testar e por quê), o FPS médio e o pior quadro de cada
animação, a lista de bugs por gravidade (com passos para reproduzir e trecho do log) e o que você corrigiu.
