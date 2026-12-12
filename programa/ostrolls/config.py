"""Configuração do Os Trolls - LoL Remoto, guardada em %APPDATA%\\Os Trolls - LoL Remoto\\config.json."""
import json
import os
import secrets
import sys

NOME = "Os Trolls - LoL Remoto"
VERSAO = "1.0.4"

PASTA_DADOS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), NOME)
ARQ_CONFIG = os.path.join(PASTA_DADOS, "config.json")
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


def _carregar():
    cfg = dict(PADRAO)
    try:
        with open(ARQ_CONFIG, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    if not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(9)
    return cfg


def salvar_config(cfg=None):
    os.makedirs(PASTA_DADOS, exist_ok=True)
    temporario = ARQ_CONFIG + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(cfg or CONFIG, f, indent=2, ensure_ascii=False)
    os.replace(temporario, ARQ_CONFIG)


CONFIG = _carregar()
salvar_config(CONFIG)
