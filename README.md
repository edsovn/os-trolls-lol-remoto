<div align="center">

<img src="programa/ostrolls/web/icones/icone-192.png" width="96" alt="">

# Os Trolls - LoL Remoto

**Controle o cliente do League of Legends pelo celular, sem limite e de graça.**

Entre na fila, aceite a partida, escolha e bana campeões, troque runas, feitiços e skin — tudo do sofá.

[**⬇ Baixar a versão mais recente**](https://github.com/edsovn/os-trolls-lol-remoto/releases/latest/download/OsTrolls-LoLRemoto.exe)
 · [Discord dos Trolls](https://discord.gg/HTXQxzE79S)

</div>

---

## Como funciona

O **Os Trolls - LoL Remoto** é um programa para Windows que fica ao lado do relógio. Ele conversa com o cliente do LoL
aberto no seu PC e cria uma página de controle para o celular, na sua rede de casa.

Para conectar, é só apontar a câmera do celular para o **QR code** que o programa mostra. Não precisa instalar nada
no celular, digitar endereço nem mexer no roteador.

## Instalação (uma vez só)

1. Baixe o **[OsTrolls-LoLRemoto.exe](https://github.com/edsovn/os-trolls-lol-remoto/releases/latest/download/OsTrolls-LoLRemoto.exe)**.
2. Dê dois cliques no arquivo baixado. Ele se instala sozinho, sem pedir administrador, e cria atalhos na área de
   trabalho e no Menu Iniciar.
3. Se o Windows mostrar **"O Windows protegeu o computador"**, clique em **Mais informações** → **Executar assim mesmo**.
   Isso aparece com programas novos que ainda não são conhecidos pelo Windows.
4. Na primeira vez, o Windows pergunta se o programa pode usar a rede. Marque **Redes privadas** e **Redes públicas**
   e clique em **Permitir acesso**. Sem isso, o celular não consegue se conectar.

## Usando

1. Abra o programa (ele também pode iniciar junto com o Windows — opção na janela dele).
2. Com o celular **no mesmo Wi-Fi** do PC, aponte a câmera para o QR code e abra o link.
3. Pronto. No celular, toque no menu do navegador e use **Adicionar à tela inicial** para ter um atalho.

O celular fica liberado para as próximas vezes. Para tirar o acesso de todos os celulares, clique em
**Trocar código** no programa e leia o QR code novo.

## O que dá para fazer pelo celular

| Antes da partida | Na seleção de campeões | Durante o jogo |
|---|---|---|
| Criar sala em qualquer fila disponível, inclusive personalizada | Escolher e banir campeões | Aviso (vibração e som) quando a partida começa de verdade, depois do carregamento |
| Escolher as posições principal e secundária | Cards de campeão do ARAM: Desordem | Tempo de jogo |
| Convidar amigos, expulsar e passar a liderança | Runas, feitiços, skin e cromas | |
| Aceitar ou recusar convites | Trocas de campeão, de ordem e de posição com aliados | |
| Buscar partida e sair da fila | Banco e rolar de novo no ARAM | |
| Aceitar a partida pelo celular ou **sozinho, automaticamente** | Chat da seleção | |

## Opções do programa

| Opção | Vem | O que faz |
|---|---|---|
| **Iniciar com o Windows** | desligada | O programa abre escondido ao lado do relógio quando o PC liga. |
| **Abrir o LoL junto com o programa** | desligada | Use o atalho do programa no lugar do atalho do LoL e abra os dois de uma vez. |
| **Fechar o programa quando o LoL fechar** | ligada | Ele só fica aberto enquanto você joga. |
| **Fechar o Riot Client quando o LoL abrir** | ligada | Fecha a janela do Riot Client, que fica aberta à toa depois do login. O serviço da Riot que o LoL precisa nunca é fechado. |

Tudo fica guardado: mude uma vez na janela do programa e vale para as próximas.

- **Trocar código** — gera um QR code novo e desconecta todos os celulares.
- A janela abre sempre no lugar (e no monitor) onde estava da última vez, na última página usada.
- Só existe uma cópia aberta: abrir o programa de novo apenas traz a janela para a frente. Fechar a janela (X) deixa
  ele ao lado do relógio; para encerrar, use **Sair**.

## Atualizações

O programa confere sozinho se saiu versão nova. Quando sair, ele pergunta se você quer atualizar; aceitando, baixa,
confere o arquivo e se reabre já atualizado. Não precisa baixar nada de novo por aqui.

## Desinstalar

**Configurações do Windows** → **Aplicativos** → **Aplicativos instalados** → **Os Trolls - LoL Remoto** →
**Desinstalar**. Remove o programa, os atalhos e as configurações.

## Segurança e privacidade

- Funciona **só na sua rede de casa**: o programa recusa qualquer acesso vindo da internet.
- Cada PC tem um código próprio, que vai dentro do QR code. Sem ele, ninguém da rede controla o seu cliente.
- Nada é enviado para servidores de ninguém. A única conexão com a internet é a verificação de atualizações aqui no
  GitHub.
- Não usa a sua senha da Riot: conversa apenas com o cliente do LoL já aberto e logado no seu PC.

## Problemas comuns

**O celular não abre a página.**
Confira se o celular está no mesmo Wi-Fi do PC (e não nos dados móveis) e se o Windows liberou o programa na rede.
Para liberar depois: **Segurança do Windows** → **Firewall e proteção de rede** → **Permitir um aplicativo pelo
firewall** → marque **Os Trolls - LoL Remoto** em Privada e Pública.

**A página abre, mas diz "sem acesso".**
O código mudou (alguém clicou em Trocar código). Leia o QR code de novo.

**O programa diz "Esperando o cliente do LoL abrir" com o LoL aberto.**
Feche e abra o cliente do LoL. Se continuar, abra uma issue com a pasta onde o LoL está instalado.

**Encontrou um erro?** [Abra uma issue](https://github.com/edsovn/os-trolls-lol-remoto/issues) ou chame no
[Discord dos Trolls](https://discord.gg/HTXQxzE79S) contando o que aconteceu. O registro de erros do programa fica em `%APPDATA%\Os Trolls - LoL Remoto\erros.log`.

## Para quem quer mexer no código

```
cd programa
python -m pip install -r requirements.txt
python -m ostrolls          # roda pelo código-fonte
compilar.bat                # gera dist\OsTrolls-LoLRemoto.exe
```

Cada versão é publicada criando uma tag `vX.Y.Z`: o GitHub Actions compila o `.exe`, gera o `.sha256` e publica em
[Releases](https://github.com/edsovn/os-trolls-lol-remoto/releases) com as notas do [CHANGELOG](CHANGELOG.md).

---

<sub>© Os Trolls. Todos os direitos reservados.
Os Trolls - LoL Remoto não é endossado pela Riot Games e não reflete as opiniões da Riot Games ou de qualquer pessoa
envolvida oficialmente na produção ou gestão de propriedades da Riot Games. Riot Games e todas as propriedades
associadas são marcas comerciais ou registradas da Riot Games, Inc.</sub>
