"""Os Trolls - LoL Remoto: controle o cliente do League of Legends pelo celular, na rede de casa.

Opções:
  --oculto          começa só com o ícone ao lado do relógio (usado ao iniciar com o Windows)
  --abrir-lol       abre o LoL junto (mesmo que a opção esteja desligada)
  --fechar-com-lol  encerra sozinho quando o cliente do LoL fechar (mesmo que a opção esteja desligada)
  --desinstalar     remove o programa (usado por "Aplicativos instalados" do Windows)
"""
import argparse
import ctypes
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

from .config import CONFIG, NOME, PASTA_DADOS
from .lcu import abrir_lol, jogo_aberto, lcu
from . import atualizacao, inicializacao, instalacao, servidor

ERRO_JA_EXISTE = 183


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    # no Windows, SO_REUSEADDR deixa dois programas abrirem a mesma porta sem erro; aqui a porta é exclusiva
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        # erro ao atender um pedido só derruba aquele pedido; nada é gravado no PC do usuário
        pass


def apagar_log_antigo():
    """Versões até a 1.2.7 gravavam erros.log na pasta de dados: apaga o que ficou."""
    for nome in ("erros.log", "erros.log.antigo"):
        try:
            os.remove(os.path.join(PASTA_DADOS, nome))
        except OSError:
            pass


def ip_da_rede():
    """IP deste PC na rede de casa (o que o celular enxerga)."""
    for destino in ("192.168.0.1", "10.0.0.1", "8.8.8.8"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((destino, 80))  # UDP não envia nada; só escolhe a placa de rede
                ip = s.getsockname()[0]
            if not ip.startswith("127."):
                return ip
        except OSError:
            continue
    return "127.0.0.1"


def abrir_servidor():
    """Usa a porta da configuração; se estiver ocupada, tenta as seguintes."""
    porta = int(CONFIG.get("porta", 8765))
    for p in range(porta, porta + 20):
        try:
            return Servidor(("0.0.0.0", p), servidor.Handler), p
        except OSError:
            continue
    raise OSError("Nenhuma porta livre entre %d e %d." % (porta, porta + 19))


ARQ_PORTA = os.path.join(PASTA_DADOS, "porta-em-uso")


def pegar_vez(esperar=0):
    """Garante uma cópia só do programa. Retorna o identificador do mutex ou None se outra está aberta.
    `esperar`: segundos aguardando a cópia anterior fechar (depois de instalar ou atualizar)."""
    k32 = ctypes.windll.kernel32
    limite = time.time() + esperar
    while True:
        h = k32.CreateMutexW(None, False, "OsTrolls-LoLRemoto")
        if k32.GetLastError() != ERRO_JA_EXISTE:
            return h
        k32.CloseHandle(h)
        if time.time() >= limite:
            return None
        time.sleep(0.5)


def pedir_para_mostrar():
    """Outra cópia já está aberta: pede para ela mostrar a janela."""
    try:
        with open(ARQ_PORTA, encoding="utf-8") as f:
            portas = [int(f.read().strip())]
    except (OSError, ValueError):
        porta = int(CONFIG.get("porta", 8765))
        portas = range(porta, porta + 20)
    for p in portas:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{p}/_local/mostrar", timeout=1)
            return
        except Exception:
            continue


# só a interface do Riot Client; o RiotClientServices é necessário para o LoL e nunca é fechado
JANELAS_RIOT = ("Riot Client.exe", "RiotClientUx.exe", "RiotClientUxRender.exe")


def fechar_janela_riot():
    for nome in JANELAS_RIOT:
        subprocess.run(["taskkill", "/F", "/IM", nome], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)


def riot_client_na_tela():
    """A janela do Riot Client aberta com o LoL fechado = login ou troca de conta: o LoL vai voltar."""
    saida = subprocess.run(["tasklist", "/NH", "/FO", "CSV"], capture_output=True, text=True, errors="replace",
                           creationflags=subprocess.CREATE_NO_WINDOW).stdout.lower()
    return any(f'"{nome.lower()}"' in saida for nome in JANELAS_RIOT)


def vigiar_lol(interface, fechar_com_lol):
    """Acompanha o cliente do LoL: fecha a janela do Riot Client quando ele abre e, com --fechar-com-lol,
    encerra o programa 20 s depois que ele fecha (o cliente some por instantes ao se atualizar).
    Trocar de conta fecha o LoL e mostra o login do Riot Client: enquanto ele estiver na tela, espera."""
    visto = False
    aberto_antes = False
    sem_cliente = 0
    while True:
        aberto = lcu.aberto()
        if aberto and not aberto_antes and CONFIG.get("fechar_riot_client", True):
            time.sleep(8)  # tempo para o login passar do Riot Client para o LoL
            if lcu.aberto():
                fechar_janela_riot()
        aberto_antes = aberto
        if aberto or (visto and jogo_aberto()):
            # partida rodando com o cliente fechado (opção do cliente "Fechar o cliente durante a partida"):
            # ele volta no fim, então o programa espera
            visto, sem_cliente = True, 0
        elif visto and (fechar_com_lol or CONFIG.get("fechar_com_lol")):
            sem_cliente = 0 if riot_client_na_tela() else sem_cliente + 5
            if sem_cliente >= 20:
                interface.na_janela(interface.sair)
                return
        time.sleep(5)


def main():
    parser = argparse.ArgumentParser(prog=NOME)
    parser.add_argument("--oculto", action="store_true")
    parser.add_argument("--fechar-com-lol", action="store_true")
    parser.add_argument("--abrir-lol", action="store_true")
    parser.add_argument("--desinstalar", action="store_true")
    parser.add_argument("--atualizado", action="store_true")
    parser.add_argument("--instalado", action="store_true")
    args, _ = parser.parse_known_args()

    if args.desinstalar:
        instalacao.desinstalar()
        return

    # abre o LoL antes de tudo, também quando o programa já está aberto (clicar no atalho de novo).
    # Ao iniciar com o Windows (--oculto) a opção não vale: só o --abrir-lol explícito.
    if args.abrir_lol or (CONFIG.get("abrir_lol") and not args.oculto and not args.atualizado):
        if not abrir_lol():
            ctypes.windll.user32.MessageBoxW(None, "Não encontrei o Riot Client neste computador para abrir o LoL.",
                                             NOME, 0x30)

    # aberto de fora da pasta de instalação (ex.: Downloads): instala, abre a cópia instalada e sai
    vez = None
    if not instalacao.instalado_aqui():
        vez = pegar_vez()
        extras = [a for a in sys.argv[1:] if a != "--instalado"] + ["--instalado"]
        if vez is not None and instalacao.instalar_e_abrir(extras):
            return  # ao encerrar, o mutex desta cópia é liberado para a instalada

    if vez is None:
        vez = pegar_vez(esperar=15 if (args.atualizado or args.instalado) else 0)
    if vez is None:
        pedir_para_mostrar()
        return
    if args.atualizado:
        instalacao.atualizar_registro()
    atualizacao.limpar_antigo()
    apagar_log_antigo()
    inicializacao.corrigir()

    try:
        srv, porta = abrir_servidor()
    except OSError as e:
        ctypes.windll.user32.MessageBoxW(None, str(e), NOME, 0x10)
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with open(ARQ_PORTA, "w", encoding="utf-8") as f:
            f.write(str(porta))
    except OSError:
        pass
    threading.Thread(target=servidor.vigia_auto_aceitar, daemon=True).start()
    threading.Thread(target=servidor.vigia_fim_de_partida, daemon=True).start()

    from .interface import Interface
    interface = Interface(f"http://{ip_da_rede()}:{porta}", ao_sair=srv.shutdown, iniciar_oculto=args.oculto,
                          ip_atual=ip_da_rede)
    servidor.ao_pedir_janela = interface.mostrar
    servidor.ao_pedir_saida = lambda: interface.na_janela(interface.sair)
    threading.Thread(target=vigiar_lol, args=(interface, args.fechar_com_lol), daemon=True).start()
    interface.rodar()


if __name__ == "__main__":
    main()
