"""Instalação sem administrador: o .exe baixado se copia para a pasta de programas do usuário,
cria os atalhos e se registra em "Aplicativos instalados" do Windows (com desinstalação).

Ficando sempre no mesmo lugar, com permissão de escrita, ele consegue se atualizar sozinho.
"""
import ctypes
import os
import shutil
import subprocess
import sys
import time
import winreg

from .config import NOME, PASTA_DADOS, VERSAO

PASTA_INSTALACAO = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", NOME)
EXE_INSTALADO = os.path.join(PASTA_INSTALACAO, "OsTrolls-LoLRemoto.exe")
CHAVE_DESINSTALAR = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\OsTrolls-LoLRemoto"
SEM_JANELA = subprocess.CREATE_NO_WINDOW


def _pasta_especial(nome):
    """Desktop / Menu Iniciar do usuário (respeita OneDrive e pastas movidas)."""
    saida = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Environment]::GetFolderPath('{nome}')"],
                           capture_output=True, text=True, creationflags=SEM_JANELA).stdout.strip()
    return saida or None


def atalhos():
    caminhos = []
    for pasta in (_pasta_especial("Desktop"), _pasta_especial("Programs")):
        if pasta:
            caminhos.append(os.path.join(pasta, NOME + ".lnk"))
    return caminhos


def _criar_atalho(caminho, alvo):
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:OT_LNK); "
              "$s.TargetPath = $env:OT_ALVO; $s.WorkingDirectory = $env:OT_PASTA; "
              "$s.IconLocation = $env:OT_ALVO + ',0'; $s.Description = 'Controle o cliente do LoL pelo celular'; $s.Save()")
    env = dict(os.environ, OT_LNK=caminho, OT_ALVO=alvo, OT_PASTA=os.path.dirname(alvo))
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, creationflags=SEM_JANELA)


def _registrar_desinstalacao():
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR) as k:
        valores = {
            "DisplayName": NOME,
            "DisplayVersion": VERSAO,
            "Publisher": "Os Trolls",
            "DisplayIcon": EXE_INSTALADO + ",0",
            "InstallLocation": PASTA_INSTALACAO,
            "UninstallString": f'"{EXE_INSTALADO}" --desinstalar',
            "URLInfoAbout": "https://github.com/edsovn/os-trolls-lol-remoto",
        }
        for nome, valor in valores.items():
            winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, valor)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def atualizar_registro():
    """Depois de uma atualização: a versão mostrada em "Aplicativos instalados" acompanha."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, VERSAO)
    except OSError:
        pass


def versao_instalada():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR) as k:
            return str(winreg.QueryValueEx(k, "DisplayVersion")[0])
    except OSError:
        return ""


def instalado_aqui():
    return os.path.normcase(os.path.abspath(sys.executable)) == os.path.normcase(EXE_INSTALADO)


def instalar_e_abrir(argumentos):
    """Chamado quando o .exe roda de fora da pasta de instalação (ex.: Downloads).
    Retorna True se instalou e abriu a cópia instalada (esta deve encerrar)."""
    if not getattr(sys, "frozen", False) or instalado_aqui():
        return False
    from .atualizacao import _versao, ambiente_limpo
    if os.path.exists(EXE_INSTALADO) and _versao(versao_instalada()) > _versao(VERSAO):
        # .exe antigo (ex.: o que ficou em Downloads) e a instalada já se atualizou: só abre a instalada
        subprocess.Popen([EXE_INSTALADO] + list(argumentos), cwd=PASTA_INSTALACAO, env=ambiente_limpo())
        return True
    os.makedirs(PASTA_INSTALACAO, exist_ok=True)
    for tentativa in range(10):  # a cópia instalada pode estar fechando
        try:
            shutil.copy2(sys.executable, EXE_INSTALADO)
            break
        except PermissionError:
            time.sleep(0.5)
    else:
        return False
    for atalho in atalhos():
        _criar_atalho(atalho, EXE_INSTALADO)
    _registrar_desinstalacao()
    subprocess.Popen([EXE_INSTALADO] + list(argumentos), cwd=PASTA_INSTALACAO, env=ambiente_limpo())
    return True


def desinstalar():
    from . import inicializacao
    resposta = ctypes.windll.user32.MessageBoxW(
        None, f"Remover o {NOME} deste computador?", NOME, 0x4 | 0x20)  # Sim/Não + pergunta
    if resposta != 6:
        return
    _fechar_copia_aberta()  # aberta, ela prende o .exe e grava o config de novo ao sair
    try:
        inicializacao.definir(False)
    except OSError:
        pass
    for atalho in atalhos():
        try:
            os.remove(atalho)
        except OSError:
            pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR)
    except OSError:
        pass
    shutil.rmtree(PASTA_DADOS, ignore_errors=True)
    # o .exe em uso não apaga a si mesmo: depois do aviso, outro processo espera este fechar (e o processo
    # pai do .exe empacotado, que também prende o arquivo) e apaga a pasta
    ctypes.windll.user32.MessageBoxW(None, f"{NOME} foi removido.", NOME, 0x40)
    espera = ",".join(str(p) for p in {os.getpid(), os.getppid()})
    script = (f"Wait-Process -Id {espera} -Timeout 30 -ErrorAction SilentlyContinue; Start-Sleep 1; "
              "Remove-Item -LiteralPath $env:OT_PASTA -Recurse -Force -ErrorAction SilentlyContinue")
    subprocess.Popen(["powershell", "-NoProfile", "-Command", script], env=dict(os.environ, OT_PASTA=PASTA_INSTALACAO),
                     creationflags=SEM_JANELA, cwd=os.environ.get("TEMP", "C:\\"))


def _fechar_copia_aberta():
    """Pede para a cópia aberta do programa sair e espera ela fechar (até 15 s)."""
    import urllib.request
    try:
        with open(os.path.join(PASTA_DADOS, "porta-em-uso"), encoding="utf-8") as f:
            porta = int(f.read().strip())
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{porta}/_local/sair",
                                                      headers={"X-OsTrolls": "sair"}), timeout=2)
    except (OSError, ValueError):
        return
    k32 = ctypes.windll.kernel32
    for _ in range(30):
        h = k32.OpenMutexW(0x00100000, False, "OsTrolls-LoLRemoto")  # SYNCHRONIZE
        if not h:
            return  # o mutex sumiu: a outra cópia fechou
        k32.CloseHandle(h)
        time.sleep(0.5)
