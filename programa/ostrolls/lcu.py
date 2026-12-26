"""Conexão com a API local do cliente do LoL (LCU).

O cliente grava porta e senha no arquivo "lockfile" da pasta de instalação. A pasta é descoberta
pelos dados da Riot no ProgramData; se não der, pelos caminhos comuns.
"""
import base64
import glob
import json
import os
import re
import ssl
import urllib.error
import urllib.request

PASTAS_COMUNS = [r"C:\Riot Games\League of Legends", r"D:\Riot Games\League of Legends",
                 r"E:\Riot Games\League of Legends"]


def pastas_candidatas():
    """Onde o LoL pode estar instalado, da fonte mais confiável para a menos."""
    vistas = []
    programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    padrao = os.path.join(programdata, "Riot Games", "Metadata", "league_of_legends.*",
                          "league_of_legends.*.product_settings.yaml")
    for arquivo in glob.glob(padrao):
        try:
            with open(arquivo, encoding="utf-8") as f:
                m = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)"?', f.read())
        except OSError:
            continue
        if m:
            vistas.append(m.group(1).strip().replace("/", "\\"))
    try:
        with open(os.path.join(programdata, "Riot Games", "RiotClientInstalls.json"), encoding="utf-8") as f:
            dados = json.load(f)
        for chave in ("associated_client", "patchlines"):
            for caminho in (dados.get(chave) or {}):
                if "league" in caminho.lower():
                    vistas.append(caminho.rstrip("/\\").replace("/", "\\"))
    except (OSError, ValueError, AttributeError):
        pass
    vistas += PASTAS_COMUNS
    unicas = []
    for v in vistas:
        if v and v.lower() not in (u.lower() for u in unicas):
            unicas.append(v)
    return unicas


def riot_client():
    """Caminho do RiotClientServices.exe (quem abre o LoL)."""
    programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
    try:
        with open(os.path.join(programdata, "Riot Games", "RiotClientInstalls.json"), encoding="utf-8") as f:
            dados = json.load(f)
        for chave in ("rc_default", "rc_live"):
            caminho = (dados.get(chave) or "").replace("/", "\\")
            if caminho and os.path.exists(caminho):
                return caminho
    except (OSError, ValueError, AttributeError):
        pass
    for pasta in PASTAS_COMUNS:
        caminho = os.path.join(os.path.dirname(pasta), "Riot Client", "RiotClientServices.exe")
        if os.path.exists(caminho):
            return caminho
    return None


def abrir_lol():
    """Abre o LoL pelo Riot Client (se ainda não estiver aberto). Retorna False se não achou o Riot Client."""
    import subprocess
    saida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq LeagueClientUx.exe", "/NH"], capture_output=True,
                           text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW).stdout or ""
    if "leagueclientux" in saida.lower():
        return True
    caminho = riot_client()
    if not caminho:
        return False
    # o .exe empacotado aponta as DLLs para a pasta temporária dele, e o processo aberto herda isso:
    # o Riot Client carregava o VCRUNTIME de lá e, como fica aberto, travava a limpeza da pasta
    # (mensagem "Failed to remove temporary directory" ao fechar o programa)
    import ctypes
    import sys
    pasta_dlls = getattr(sys, "_MEIPASS", None)
    if pasta_dlls:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        subprocess.Popen([caminho, "--launch-product=league_of_legends", "--launch-patchline=live"],
                         cwd=os.path.dirname(caminho), creationflags=subprocess.DETACHED_PROCESS)
    finally:
        if pasta_dlls:
            ctypes.windll.kernel32.SetDllDirectoryW(pasta_dlls)
    return True


class LCU:
    def __init__(self):
        self.base = None
        self.auth = None
        self.pasta = None
        self.geracao = 0  # muda a cada cliente aberto (senha nova no lockfile)
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE  # certificado próprio da Riot, só 127.0.0.1

    def _ler_lockfile(self):
        for pasta in ([self.pasta] if self.pasta else []) + pastas_candidatas():
            try:
                with open(os.path.join(pasta, "lockfile"), encoding="utf-8") as f:
                    _, _, porta, senha, proto = f.read().strip().split(":")
            except (OSError, ValueError):
                continue
            self.pasta = pasta
            auth = "Basic " + base64.b64encode(f"riot:{senha}".encode()).decode()
            if auth != self.auth:
                self.geracao += 1  # cliente novo (reaberto, atualizado ou outra conta): os caches valem menos
            self.base = f"{proto}://127.0.0.1:{porta}"
            self.auth = auth
            return True
        self.base = None
        return False

    def req(self, metodo, caminho, corpo=None, bruto=False):
        """Retorna (status, dados). status 0 = cliente fechado."""
        for _ in range(2):
            if self.base is None and not self._ler_lockfile():
                return 0, None
            dados = json.dumps(corpo).encode() if corpo is not None else None
            r = urllib.request.Request(self.base + caminho, data=dados, method=metodo)
            r.add_header("Authorization", self.auth)
            r.add_header("Accept", "application/json")
            if dados is not None:
                r.add_header("Content-Type", "application/json")
            try:
                with urllib.request.urlopen(r, context=self.ctx, timeout=5) as resp:
                    conteudo = resp.read()
                    if bruto:
                        return resp.status, conteudo
                    try:
                        return resp.status, json.loads(conteudo) if conteudo else None
                    except ValueError:
                        return resp.status, None
            except urllib.error.HTTPError as e:
                try:
                    return e.code, json.loads(e.read() or b"null")
                except ValueError:
                    return e.code, None
            except (urllib.error.URLError, OSError):
                self.base = None  # cliente reiniciou ou fechou: relê o lockfile
        return 0, None

    def get(self, caminho):
        status, dados = self.req("GET", caminho)
        return dados if 200 <= status < 300 else None

    def aberto(self):
        return self.get("/lol-gameflow/v1/gameflow-phase") is not None


def jogo_aberto():
    """A partida (League of Legends.exe) está rodando? Com a opção do cliente "Fechar o cliente durante a
    partida", o LeagueClientUx some enquanto se joga e volta no fim."""
    import subprocess
    saida = subprocess.run(["tasklist", "/FI", "IMAGENAME eq League of Legends.exe", "/NH"], capture_output=True,
                           text=True, errors="replace", creationflags=subprocess.CREATE_NO_WINDOW).stdout or ""
    return "league of legends.exe" in saida.lower()


lcu = LCU()
