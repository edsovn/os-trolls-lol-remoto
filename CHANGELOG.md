# Novidades

## v1.2.9

- Seleção: o último campeão banido e o último escolhido ficam guardados no topo da lista ("Último ban" / "Última escolha"), a um toque, sem marcar sozinhos (ARAM e Todos Aleatórios não contam).
- Seleção: os favoritos de rota marcados no próprio cliente do LoL (a estrela) aparecem no topo da lista, de acordo com a rota filtrada.
- Seleção: campeões banidos ou já escolhidos não aparecem mais na lista de escolha (antes dava para marcar e o cliente recusava sem avisar).
- Quem usa a opção do cliente "Fechar o cliente durante a partida": o programa não se fecha mais no meio do jogo e o celular continua mostrando a partida e o placar ao vivo.
- O aviso de versão nova não abre a janela por cima do jogo: espera a seleção ou a partida acabar.
- Desinstalar agora fecha o programa aberto antes e apaga a pasta de verdade (antes ela podia ficar para trás).
- O QR code acompanha o IP do PC (antes, aberto com o Windows antes de a rede conectar, mostrava um endereço que o celular não alcança).
- Campeão novo depois de atualização do LoL aparece sem precisar reabrir o programa.
- Sala personalizada mostra as vagas certas (10, não 14) e uma posição só, como no cliente.
- A tela do celular não volta para um estado antigo quando o PC demora a responder.

- O programa não grava mais nenhum registro de erros no PC (o erros.log foi removido e o que existia é apagado ao abrir).

## v1.2.7

- Removido o registro de falhas da seleção e da tela do celular que entrou na 1.2.6.

## v1.2.6

- Seleção: no começo dos bans, se o cliente ainda não liberou a lista de quem pode ser banido, o programa busca de novo por alguns segundos (antes a lista podia mostrar campeões que o cliente recusa).
- Quando o cliente recusa escolher ou banir, o motivo fica anotado no erros.log, e erros da tela do celular também.

## v1.2.5

- Convidar não aparece mais para quem está em partida, na seleção, na fila ou assistindo (na sala e na aba Amigos).

## v1.2.4

- Seleção: quem está escolhendo ou banindo agora fica destacado nos dois times ("Escolhendo…" / "Banindo…").
- Seleção: as trocas só aparecem quando dá para fazer: ordem e posição até alguém dos dois travar o campeão; troca de campeão só depois de os dois travarem.

## v1.2.3

- Seleção: as trocas ficaram uma linha por aliado, com os botões Campeão, Posição e Ordem (antes era uma linha para cada tipo de troca). Pedidos recebidos e enviados continuam em destaque no topo.

## v1.2.2

- Seleção: filtro por lane (Todas, Topo, Selva, Meio, Atirador, Suporte), com as lanes que o próprio cliente usa. Na escolha começa na sua posição; no ban, em Todas. A busca procura em todas as lanes.

## v1.2.1

- Janela do PC: a tela não encolhe mais quando uma lista cresce e aparece a barra de rolagem (ex.: abrir os amigos offline).

## v1.2.0

- **Placar ao vivo**: durante a partida, a aba Fila mostra o placar, o tempo, seu ouro e todos os jogadores com campeão, nível, K/D/A, CS, itens e o tempo para renascer.
- **Honrar pelo celular**: no fim da partida aparecem os aliados para honrar, com os votos que você ainda tem.
- **Jogar de novo**: no fim da partida, um botão volta para a mesma sala.
- **Resultado da partida**: vitória ou derrota, duração, seu K/D/A, CS, itens, ouro e dano, e a lista completa dos 10 jogadores. Fica na aba Fila até você fechar no ✕ (o cliente apaga as estatísticas segundos depois, o programa guarda).

## v1.1.3

- Sala: botão **Trocar modo** para o líder mudar o modo da sala (ex.: Escolha alternada → ARAM) sem desfazer o grupo.

## v1.1.2

- Sala: quem está em Preencher não aparece mais como "Preencher / UNSELECTED" na lista de jogadores.

## v1.1.1

- Seleção: **favoritos**. Segure o dedo num campeão para favoritar: os favoritos aparecem primeiro na lista, com uma estrela. Escolha e ban têm favoritos separados, e eles ficam guardados no PC (valem em qualquer celular).
- Seleção: os campeões e as skins ficaram menores, cabendo mais na tela.
- Seleção: corrigida a lista de banir, que podia vir vazia ("Nenhum campeão") porque era carregada antes de os bans começarem.

## v1.1.0

- Nova aba **Amigos**:
  - Lista de amigos separada pelos seus grupos (como no cliente), com o que cada um está fazendo: no cliente, em grupo, na fila, na seleção ou em partida, com o modo, o campeão e o tempo de jogo.
  - **Entrar** no grupo de um amigo quando o grupo dele estiver aberto.
  - **Convidar** para a sua sala direto da lista.
  - **Mensagens**: abra a conversa com qualquer amigo, leia e responda. As não lidas aparecem na lista e na aba.
  - **Pedidos de amizade**: aceitar ou recusar.
  - Amigos offline ficam recolhidos no fim da lista; a busca acha também os offline.

## v1.0.9

- O aviso de atualização não falha mais quando o GitHub limita as consultas da sua internet: o programa usa outro caminho e, se mesmo assim não conseguir, tenta de novo em 30 minutos (antes esperava 6 horas).

## v1.0.8

- Trocar de conta não fecha mais o programa: com "fechar junto com o LoL" ligado, ele espera enquanto a tela de login do Riot Client estiver aberta.
- Corrigida a mensagem de erro ao fechar o programa ("Failed to remove temporary directory"), que aparecia quando o Riot Client tinha sido aberto por ele.
- Seleção: na fase de declarar campeões não aparece mais "Sua vez de BANIR"; tocar no campeão já o declara para o time, e o ban fica para quando os bans começarem.
- Seleção: a busca de campeão é limpa a cada vez, também quando a escolha foi feita pelo PC ou o tempo acabou.
- Seleção: o chat e o texto não enviado não passam de uma partida para a outra, nem quando a seleção recomeça logo após alguém sair.

## v1.0.7

- As opções da tela "Conectar celular" não voltam mais sozinhas ao padrão: se o arquivo de configuração estiver preso por outro programa (antivírus, backup) ou estragado (PC desligou no meio da gravação), o programa espera, usa uma cópia de segurança e nunca grava o padrão por cima.
- "Iniciar com o Windows" mostra o que vale de fato: se foi desligado nas configurações do Windows, aparece desmarcado; marcar de novo pelo programa religa.
- "Iniciar com o Windows" se corrige sozinho se o programa mudou de lugar.

## v1.0.6

- O chat da seleção começa vazio a cada partida (antes podia mostrar as mensagens da seleção anterior até chegar a primeira mensagem nova).

## v1.0.5

- O contador de tempo da seleção agora desce a cada segundo (antes ficava travado e só pulava quando algo mudava na seleção).

## v1.0.4

- ARAM: o Banco do ARAM fica acima dos times.
- O bloco dos times se chama "Times" na parte final da seleção (antes aparecia "Finalizando").
- ARAM: Desordem: os cards não mudam mais de lugar depois da escolha, e o card escolhido fica destacado.

## v1.0.3

- Seleção: a lista de campeões para escolher/banir fica no topo, acima dos times.
- O tempo restante aparece na barra do topo ("Sua vez de ESCOLHER 23s"), também na escolha dos cards.
- ARAM: Desordem: os cards de campeão ficaram um pouco menores.

## v1.0.2

- ARAM: o Banco do ARAM fica acima das Trocas na seleção.

## v1.0.1

- Os nomes dos jogadores voltam a aparecer na sala, nos convites e no chat da seleção (o cliente do LoL parou de
  mandá-los e todos apareciam como "Jogador").
- O aviso de atualização agora aparece dentro da janela do programa, com as novidades e a barra de progresso.
- ARAM: Desordem: os cards de campeão ficam no topo da seleção, já que são a primeira escolha.
- O celular vibra e apita quando a partida é encontrada (com o aceitar automático desligado).
- Durante a seleção e a partida, "Criar sala" avisa que não dá para criar agora, em vez de listar as filas.
- Erros do cliente aparecem em português.
- Layout: a bolinha de online dos amigos não pula mais de linha; nomes longos não estouram a tela na seleção, nos
  convites e nas trocas; links compridos quebram no chat; ícone no lugar do círculo vazio de quem foi convidado;
  botões mais compactos em celulares estreitos.
- Abrir um .exe antigo baixado (ex.: o que ficou em Downloads) não volta mais a instalação para a versão antiga.

## v1.0.0

Primeira versão pública.

- Controle do cliente do LoL pelo celular, na rede de casa: fila, posições, aceitar partida (manual ou automático),
  escolha e banimento de campeões, cards do ARAM: Desordem, runas, feitiços, skins e cromas, trocas com aliados,
  banco e rolar de novo no ARAM, chat da seleção, salas (convidar, expulsar, liderança) e convites recebidos.
- Conexão pelo QR code mostrado no programa, sem digitar endereço.
- "Criar sala" mostra as filas que o cliente oferece na hora (e avisa para abrir o LoL quando ele está fechado).
- Janela com duas páginas: **Conectar celular** (QR code e opções) e **Controle**, para usar pelo próprio PC.
- Aviso no celular quando a partida começa de verdade, depois do carregamento.
- O que muda no PC aparece no celular, e vice-versa, em até um segundo.
- Instala sozinho na primeira abertura, com atalhos e desinstalação pelo Windows.
- Atualização automática: confere as versões novas e se atualiza com um clique.
- Opções: iniciar com o Windows, abrir o LoL junto, fechar junto com o LoL e fechar o Riot Client quando o LoL abrir.
- Uma cópia só: abrir de novo traz a janela para a frente. Fechar no X deixa o programa ao lado do relógio (com aviso
  na primeira vez).
- A janela lembra a página, a posição (inclusive em outro monitor) e se ajusta à altura do conteúdo.
