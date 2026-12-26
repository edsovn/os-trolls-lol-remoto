"""Atualização automática pelas versões publicadas no GitHub (Releases).

Confere ao abrir e a cada 6 horas. Havendo versão nova, pergunta; se aceitar, baixa o .exe, confere o
SHA-256 publicado junto, troca o arquivo e reabre. O Windows deixa renomear um .exe em uso, então o
atual vira ".antigo" (apagado na próxima abertura) e o novo assume o nome.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

from .config import VERSAO

REPOSITORIO = "edsovn/os-trolls-lol-remoto"
ARQUIVO = "OsTrolls-LoLRemoto.exe"
INTERVALO = 6 * 3600


def _versao(texto):
    numeros = re.findall(r"\d+", texto or "")
    return tuple(int(n) for n in numeros[:3]) if numeros else (0,)


def _baixar(url, destino=None, ao_progredir=None):
    r = urllib.request.Request(url, headers={"User-Agent": f"OsTrolls-LoLRemoto/{VERSAO}",
                                             "Accept": "application/octet-stream"})
    with urllib.request.urlopen(r, timeout=30) as resp:
        if destino is None:
            return resp.read()
        total = int(resp.headers.get("Content-Length") or 0)
        feito = 0
        with open(destino, "wb") as f:
            while True:
                bloco = resp.read(256 * 1024)
                if not bloco:
                    break
                f.write(bloco)
                feito += len(bloco)
                if ao_progredir and total:
                    ao_progredir(feito / total)


def _pela_pagina():
    """Sem a API (ela limita a 60 consultas por hora por internet): a página /releases/latest redireciona
    para a da versão, e os arquivos e o CHANGELOG têm endereço fixo pela tag."""
    r = urllib.request.Request(f"https://github.com/{REPOSITORIO}/releases/latest",
                               headers={"User-Agent": f"OsTrolls-LoLRemoto/{VERSAO}"})
    with urllib.request.urlopen(r, timeout=10) as resp:
        m = re.search(r"/releases/tag/([^/?#]+)$", resp.geturl())
    if not m:
        raise ValueError("sem versão publicada")
    tag = m.group(1)
    if _versao(tag) <= _versao(VERSAO):
        return {"tag_name": tag}
    base = f"https://github.com/{REPOSITORIO}/releases/download/{tag}/"
    try:
        _baixar(base + ARQUIVO + ".sha256")
    except Exception:
        return {"tag_name": tag}  # versão publicada pela metade: sem arquivos ainda
    notas = ""
    try:
        texto = _baixar(f"https://raw.githubusercontent.com/{REPOSITORIO}/{tag}/CHANGELOG.md").decode("utf-8")
        s = re.search(rf"(?ms)^## {re.escape(tag)}\s*\n(.*?)(?=^## |\Z)", texto.replace("\r\n", "\n"))
        notas = s.group(1) if s else ""
    except Exception:
        pass
    return {"tag_name": tag, "body": notas, "assets": [
        {"name": ARQUIVO, "browser_download_url": base + ARQUIVO},
        {"name": ARQUIVO + ".sha256", "browser_download_url": base + ARQUIVO + ".sha256"}]}


# a última verificação não conseguiu falar com o GitHub: a próxima vem antes das 6 horas
falhou = False


def verificar():
    """Retorna dados da versão nova ou None (sem novidade, sem internet ou rodando pelo código-fonte)."""
    global falhou
    if not getattr(sys, "frozen", False):
        return None
    try:
        r = urllib.request.Request(f"https://api.github.com/repos/{REPOSITORIO}/releases/latest",
                                   headers={"User-Agent": f"OsTrolls-LoLRemoto/{VERSAO}",
                                            "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(r, timeout=10) as resp:
            dados = json.loads(resp.read())
    except Exception:
        try:
            dados = _pela_pagina()
        except Exception:
            falhou = True
            return None
    falhou = False
    if _versao(dados.get("tag_name")) <= _versao(VERSAO):
        return None
    arquivos = {a.get("name"): a.get("browser_download_url") for a in dados.get("assets") or []}
    if ARQUIVO not in arquivos or ARQUIVO + ".sha256" not in arquivos:
        return None  # versão publicada pela metade: espera a próxima verificação
    return {"versao": dados.get("tag_name", "").lstrip("v"), "notas": (dados.get("body") or "").strip(),
            "url": arquivos[ARQUIVO], "url_hash": arquivos[ARQUIVO + ".sha256"]}


def instalar(info, ao_progredir=None):
    """Baixa, confere e troca o .exe. Retorna o caminho do novo para ser aberto."""
    atual = os.path.abspath(sys.executable)
    novo = atual + ".novo"
    antigo = atual + ".antigo"
    esperado = _baixar(info["url_hash"]).decode("ascii", "ignore").split()[0].lower()
    _baixar(info["url"], novo, ao_progredir)
    h = hashlib.sha256()
    with open(novo, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    if h.hexdigest().lower() != esperado:
        os.remove(novo)
        raise ValueError("O arquivo baixado não confere com o publicado. Tente de novo mais tarde.")
    if os.path.exists(antigo):
        os.remove(antigo)
    os.replace(atual, antigo)
    try:
        os.replace(novo, atual)
    except OSError:
        os.replace(antigo, atual)  # desfaz para não deixar o programa sem .exe
        raise
    return atual


def ambiente_limpo():
    """Ambiente para abrir outro .exe do programa. Sem isso, o novo herda as variáveis do PyInstaller
    deste processo e tenta carregar o Python da pasta temporária desta versão (que some ao fechar):
    erro "Failed to load Python DLL"."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def reabrir(caminho):
    # quem abriu com --fechar-com-lol (ex.: atalho que abre o LoL junto) continua assim depois de atualizar
    manter = [a for a in sys.argv[1:] if a == "--fechar-com-lol"]
    subprocess.Popen([caminho, "--atualizado"] + manter, cwd=os.path.dirname(caminho), env=ambiente_limpo())


def limpar_antigo():
    """Apaga o .exe da versão anterior que ficou de uma atualização. Ela pode levar alguns segundos
    para terminar de fechar, então tenta de novo em segundo plano."""
    if not getattr(sys, "frozen", False):
        return
    antigo = os.path.abspath(sys.executable) + ".antigo"
    if not os.path.exists(antigo):
        return

    def tentar():
        for _ in range(30):
            try:
                os.remove(antigo)
                return
            except FileNotFoundError:
                return
            except OSError:
                time.sleep(2)
    threading.Thread(target=tentar, daemon=True).start()
