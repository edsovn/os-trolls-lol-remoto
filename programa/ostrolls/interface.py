"""Janela do programa (navegador embutido do Windows, WebView2) e ícone na bandeja, ao lado do relógio.

A janela tem duas páginas (web/painel.html): "Conectar celular", com o QR code e as opções, e "Controle",
a mesma página do celular, para usar pelo próprio PC. Lembra a última página, a posição e o tamanho.
"""
import ctypes
import ctypes.wintypes as wt
import os
import secrets
import subprocess
import threading
import time
import webbrowser

import pystray
import qrcode
import qrcode.image.svg
import webview
from PIL import Image

from . import atualizacao, inicializacao
from .config import CONFIG, ICONE, NOME, PASTA_DADOS, VERSAO, salvar_config
from .lcu import jogo_aberto, lcu

LINKS = {"github": "https://github.com/edsovn/os-trolls-lol-remoto", "discord": "https://discord.gg/HTXQxzE79S"}
TAMANHO_PADRAO = (420, 760)


def _ponto_visivel(x, y):
    """O ponto está dentro de algum monitor ligado agora? (monitor desligado = volta para a tela principal)"""
    return bool(ctypes.windll.user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 0))  # 0 = MONITOR_DEFAULTTONULL


FASES_JOGANDO = ("ReadyCheck", "ChampSelect", "GameStart", "InProgress", "Reconnect")


def _jogando():
    return lcu.get("/lol-gameflow/v1/gameflow-phase") in FASES_JOGANDO or jogo_aberto()


def _qr_svg(texto):
    qr = qrcode.QRCode(border=1, error_correction=qrcode.constants.ERROR_CORRECT_M,
                       image_factory=qrcode.image.svg.SvgPathImage)
    qr.add_data(texto)
    qr.make(fit=True)
    return qr.make_image().to_string(encoding="unicode")


class Api:
    """Funções chamadas pelo painel (window.pywebview.api)."""

    def __init__(self, interface):
        self._i = interface

    def estado(self):
        i = self._i
        if i.ip_atual:
            # o IP pode mudar (programa aberto com o Windows antes de a rede conectar, roteador deu outro IP)
            i.endereco_base = f"http://{i.ip_atual()}:{i.porta}"
        link = i.endereco_completo()
        return {
            "versao": VERSAO,
            "lol_aberto": i.lol_aberto,
            "endereco": i.endereco_base,
            "link": link,
            "link_local": f"http://127.0.0.1:{i.porta}/?t={CONFIG['token']}",
            "qr_svg": i.qr_svg(link),
            "iniciar_windows": inicializacao.ativo(),
            "fechar_riot": CONFIG.get("fechar_riot_client", True),
            "abrir_lol": CONFIG.get("abrir_lol", False),
            "fechar_com_lol": CONFIG.get("fechar_com_lol", False),
            "aba": CONFIG.get("aba", "conectar"),
            "atualizacao": i.oferta,
        }

    def guardar_aba(self, nome):
        if nome in ("conectar", "controle") and CONFIG.get("aba") != nome:
            CONFIG["aba"] = nome
            salvar_config()

    def definir_inicio(self, ligar):
        inicializacao.definir(bool(ligar))
        self._i.icone.update_menu()
        return inicializacao.ativo()

    def definir_riot(self, ligar):
        CONFIG["fechar_riot_client"] = bool(ligar)
        salvar_config()

    def ajustar_altura(self, diferenca):
        """O painel pede para a janela crescer/encolher até caber a página inteira (sem barra de rolagem)."""
        j = self._i.janela
        nova = max(560, min(int(j.height + diferenca), ctypes.windll.user32.GetSystemMetrics(1) - 40))
        if nova != j.height:
            j.resize(j.width, nova)

    def definir_opcao(self, nome, ligar):
        if nome in ("abrir_lol", "fechar_com_lol"):
            CONFIG[nome] = bool(ligar)
            salvar_config()

    def trocar_codigo(self):
        # celulares já conectados perdem o acesso e precisam ler o QR code novo
        CONFIG["token"] = secrets.token_urlsafe(9)
        salvar_config()

    def copiar(self, texto):
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $env:OT_TEXTO"],
                       env=dict(os.environ, OT_TEXTO=str(texto)), creationflags=subprocess.CREATE_NO_WINDOW)

    def abrir_link(self, nome):
        if nome in LINKS:
            webbrowser.open(LINKS[nome])

    def atualizar_agora(self):
        threading.Thread(target=self._i.instalar_atualizacao, daemon=True).start()

    def atualizar_depois(self):
        # volta a oferecer na próxima verificação
        if not self._i.atualizando:
            self._i.oferta = None

    def ocultar(self):
        self._i.ocultar()

    def sair(self):
        threading.Thread(target=self._i.sair, daemon=True).start()


class Interface:
    def __init__(self, endereco_base, ao_sair, iniciar_oculto=False, ip_atual=None):
        self.endereco_base = endereco_base  # http://ip:porta
        self.ip_atual = ip_atual  # função que dá o IP de agora na rede de casa
        self.porta = int(endereco_base.rsplit(":", 1)[1])
        self.ao_sair = ao_sair
        self.lol_aberto = False
        self.saindo = False
        self.atualizando = False
        self.oferta = None  # atualização oferecida no painel: {versao, atual, notas, progresso, erro}
        self._info_atualizacao = None
        self._qr_cache = (None, "")
        self._timer_salvar = None

        largura, altura = CONFIG.get("tamanho") or TAMANHO_PADRAO
        x, y = self._posicao_inicial(largura)
        self.janela = webview.create_window(
            NOME, f"http://127.0.0.1:{self.porta}/_painel", js_api=Api(self), width=largura, height=altura,
            x=x, y=y, min_size=(360, 560), hidden=iniciar_oculto, background_color="#0e1320")
        self.janela.events.closing += self._ao_fechar
        self.janela.events.moved += self._ao_mover
        self.janela.events.resized += self._ao_redimensionar
        self._bandeja()

    # --- posição e tamanho ---
    def _posicao_inicial(self, largura):
        salvo = CONFIG.get("janela")
        if isinstance(salvo, list) and len(salvo) == 2 and _ponto_visivel(salvo[0] + largura // 2, salvo[1] + 20):
            return salvo[0], salvo[1]
        return None, None  # o Windows centraliza

    def _ao_mover(self, x, y):
        if x > -10000 and y > -10000:  # janela minimizada informa -32000
            CONFIG["janela"] = [x, y]
            self._salvar_depois()

    def _ao_redimensionar(self, largura, altura):
        if largura >= 360 and altura >= 560:
            CONFIG["tamanho"] = [largura, altura]
            self._salvar_depois()

    def _salvar_depois(self):
        # mover a janela dispara dezenas de eventos: grava uma vez só, um instante depois
        if self._timer_salvar:
            self._timer_salvar.cancel()
        self._timer_salvar = threading.Timer(0.8, salvar_config)
        self._timer_salvar.daemon = True
        self._timer_salvar.start()

    # --- janela ---
    def endereco_completo(self):
        return f"{self.endereco_base}/?t={CONFIG['token']}"

    def qr_svg(self, link):
        if self._qr_cache[0] != link:
            self._qr_cache = (link, _qr_svg(link))
        return self._qr_cache[1]

    def _ao_fechar(self):
        if self.saindo:
            return True
        self.ocultar()  # o X esconde; para fechar de vez: Sair (aqui ou no ícone ao lado do relógio)
        if not CONFIG.get("avisou_bandeja"):
            # só na primeira vez: explica que continua aberto (notificação do Windows saindo do ícone)
            CONFIG["avisou_bandeja"] = True
            salvar_config()
            try:
                self.icone.notify("O programa continua aberto aqui, ao lado do relógio, e o celular segue conectado. "
                                  "Para abrir de novo, clique no ícone. Para fechar de vez, use Sair.",
                                  "LoL Remoto continua aberto")
            except Exception:
                pass
        return False

    def mostrar(self):
        """Pode ser chamado de qualquer thread."""
        self.janela.show()
        self.janela.restore()
        hwnd = ctypes.windll.user32.FindWindowW(None, NOME)
        if hwnd:
            ctypes.windll.user32.SetForegroundWindow(hwnd)

    def ocultar(self):
        self.janela.hide()

    def na_janela(self, funcao):
        """Para quem pede ações da janela de outra thread (o pywebview já repassa para a thread da janela)."""
        threading.Thread(target=funcao, daemon=True).start()

    def sair(self):
        if self.saindo:
            return
        self.saindo = True
        salvar_config()
        try:
            self.icone.stop()
        except Exception:
            pass
        self.ao_sair()
        self.janela.destroy()

    # --- tarefas de fundo ---
    def _acompanhar_lol(self):
        while not self.saindo:
            self.lol_aberto = lcu.aberto()
            time.sleep(3)

    def _verificar_atualizacoes(self):
        time.sleep(5)  # deixa o programa terminar de abrir
        while not self.saindo:
            info = atualizacao.verificar()
            if info and not self.atualizando:
                self._oferecer_atualizacao(info)
            time.sleep(30 * 60 if atualizacao.falhou else atualizacao.INTERVALO)

    def _oferecer_atualizacao(self, info):
        """Mostra o aviso dentro da janela do programa (o painel lê `oferta` em api.estado)."""
        self._info_atualizacao = info
        self.oferta = {"versao": info["versao"], "atual": VERSAO, "notas": info["notas"][:1500],
                       "progresso": None, "erro": ""}
        self._painel_atualizar()
        # trazer a janela para a frente no meio da seleção ou da partida tiraria o jogador do jogo:
        # o aviso espera ele sair (fica na janela, para quem abrir antes)
        while not self.saindo and self.oferta and _jogando():
            time.sleep(10)
        if not self.saindo and self.oferta and not self.atualizando:
            self.mostrar()

    def instalar_atualizacao(self):
        if self.atualizando or not self.oferta:
            return
        self.atualizando = True
        self.oferta = dict(self.oferta, progresso=0, erro="")
        self._painel_atualizar()

        def progresso(fracao):
            if int(fracao * 100) != self.oferta["progresso"]:
                self.oferta = dict(self.oferta, progresso=int(fracao * 100))
                self._painel_atualizar()

        try:
            novo = atualizacao.instalar(self._info_atualizacao, progresso)
        except Exception as e:
            self.atualizando = False
            self.oferta = dict(self.oferta, progresso=None, erro=str(e) or type(e).__name__)
            self._painel_atualizar()
            return
        self.sair()
        atualizacao.reabrir(novo)

    def _painel_atualizar(self):
        # pede ao painel para ler o estado já (sem esperar o ciclo de 3 s)
        try:
            self.janela.evaluate_js("typeof atualizar === 'function' && api && atualizar()")
        except Exception:
            pass

    # --- bandeja ---
    def _bandeja(self):
        try:
            imagem = Image.open(ICONE)
        except OSError:
            imagem = Image.new("RGB", (64, 64), "#3ec7b3")
        menu = pystray.Menu(
            pystray.MenuItem("Abrir", lambda: self.mostrar(), default=True),
            pystray.MenuItem("Iniciar com o Windows", self._menu_inicio, checked=lambda item: inicializacao.ativo()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", lambda: self.sair()),
        )
        self.icone = pystray.Icon("os-trolls-lol-remoto", imagem, NOME, menu)

    def _menu_inicio(self, icone, item):
        inicializacao.definir(not inicializacao.ativo())

    def rodar(self):
        self.icone.run_detached()
        threading.Thread(target=self._acompanhar_lol, daemon=True).start()
        threading.Thread(target=self._verificar_atualizacoes, daemon=True).start()
        # private_mode=False + pasta própria: o cookie do controle (página Controle) fica guardado
        webview.start(private_mode=False, storage_path=os.path.join(PASTA_DADOS, "webview"))
