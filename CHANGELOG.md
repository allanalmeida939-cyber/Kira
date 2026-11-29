# Changelog

## 2026-05-01

- Implementado o Sistema de Visao da Kira com `DXcam`, `OmniParser` e `PyAutoGUI`.
- Adicionado `ScreenCaptureService` com captura continua em background e cache do ultimo frame.
- Adicionado `VisualRouter` para separar intents `NONE`, `QUESTION` e `ACTION`.
- Adicionado `OmniParserService` com conversao BGR -> RGB -> PNG base64, timeout e fallback seguro.
- Adicionado `ActionController` com clique, digitacao, atalhos, scroll e validacao de coordenadas.
- Integrado o fluxo visual ao `SpeechCoordinator` sem bloquear o pipeline de voz.
- Criados os endpoints `POST /api/vision/toggle` e `GET /api/vision/state`.
- Atualizado o botao de monitor da UI para alternar o Modo Visao.
- Removido o uso ativo de screen share do LiveKit. A pilha principal agora opera em audio only.
- Adicionados testes automatizados para captura, roteamento visual, OmniParser, acoes, integracao visual e API de toggle.
