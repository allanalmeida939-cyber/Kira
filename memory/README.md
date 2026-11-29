# Arquitetura de memória da Kira

As três camadas ficam neste diretório:

1. `local/` — prioridade. SQLite estruturado para sessões, mensagens, fatos,
   pessoas e perfil do usuário. Funciona sem internet e sem Mem0.
2. `mem0_adapter.py` — ponte para o plano Mem0. O envio remoto continua
   assíncrono, filtrado e opcional; uma falha remota não apaga a memória local.
3. `user_vault/` — cofre separado para dados sensíveis do usuário. O banco
   criptografado existente em `data/secure/` continua sendo a fonte real para
   evitar duplicar segredos em texto aberto.

O arquivo SQLite local é criado sob demanda em `memory/local/`.
