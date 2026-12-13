"""Configuração do Os Trolls - LoL Remoto, guardada em %APPDATA%\\Os Trolls - LoL Remoto\\config.json."""
import json
import os
import secrets
import sys
import threading
import time

NOME = "Os Trolls - LoL Remoto"
VERSAO = "1.0.7"

PASTA_DADOS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), NOME)
ARQ_CONFIG = os.path.join(PASTA_DADOS, "config.json")
ARQ_BACKUP = ARQ_CONFIG + ".bak"  # cópia do último config bom
ARQ_LOG = os.path.join(PASTA_DADOS, "erros.log")

# dentro do .exe (PyInstaller) os arquivos da página ficam na pasta temporária do executável
_BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
PASTA_WEB = os.path.join(_BASE, "web")
ICONE = os.path.join(PASTA_WEB, "icones", "icone.ico")

PADRAO = {
    "porta": 8765,
    "auto_aceitar": False,
    "exigir_codigo": True,  # o celular entra pelo QR code, que leva o código
    "fechar_riot_client": True,  # fecha a janela do Riot Client quando o LoL abre
    "abrir_lol": False,  # abrir o programa também abre o LoL (não vale ao iniciar com o Windows)
    "fechar_com_lol": True,  # o programa encerra quando o cliente do LoL fecha (depois de tê-lo visto aberto)
}


def _ler(caminho):
    """Dados do arquivo; None se ele não existe. Arquivo preso por outro programa (antivírus, backup)
    ganha algumas tentativas; arquivo corrompido (ex.: PC desligou no meio da gravação) dá ValueError."""
    for tentativa in range(10):
        try:
            with open(caminho, encoding="utf-8") as f:
                dados = json.load(f)
            if not isinstance(dados, dict):
                raise ValueError("config inválido")
            return dados
        except FileNotFoundError:
            return None
        except OSError:
            if tentativa == 9:
                raise
            time.sleep(0.3)


def _carregar():
    """Nunca troca as opções do usuário pelo padrão só porque a leitura falhou: tenta o config.json,
    depois a cópia .bak. Devolve (config, gravar), gravar = o config.json não veio inteiro do disco."""
    for caminho in (ARQ_CONFIG, ARQ_BACKUP):
        try:
            dados = _ler(caminho)
        except (OSError, ValueError):
            continue
        if dados is not None:
            cfg = dict(PADRAO, **dados)
            sem_token = not cfg.get("token")
            if sem_token:
                cfg["token"] = secrets.token_urlsafe(9)
            return cfg, caminho != ARQ_CONFIG or sem_token
    return dict(PADRAO, token=secrets.token_urlsafe(9)), True


_trava = threading.Lock()


def _gravar(caminho, texto):
    temporario = f"{caminho}.{os.getpid()}.tmp"  # um por processo: duas cópias abrindo ao mesmo tempo
    with open(temporario, "w", encoding="utf-8") as f:
        f.write(texto)
        f.flush()
        os.fsync(f.fileno())  # já no disco: queda de energia não deixa o arquivo vazio
    for tentativa in range(10):
        try:
            os.replace(temporario, caminho)
            return
        except PermissionError:  # o destino está aberto em outro programa por um instante
            if tentativa == 9:
                raise
            time.sleep(0.3)


def salvar_config(cfg=None):
    with _trava:
        os.makedirs(PASTA_DADOS, exist_ok=True)
        texto = json.dumps(dict(cfg or CONFIG), indent=2, ensure_ascii=False)
        _gravar(ARQ_CONFIG, texto)
        _gravar(ARQ_BACKUP, texto)


CONFIG, _gravar_agora = _carregar()
if _gravar_agora:
    salvar_config(CONFIG)
