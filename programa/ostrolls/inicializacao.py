"""Opção "Iniciar com o Windows": entrada em HKCU\\...\\Run (só deste usuário, sem pedir administrador).

O Windows guarda à parte quem foi desligado em Configurações > Aplicativos > Inicialização ou no Gerenciador
de Tarefas (StartupApproved): a entrada continua no Run, mas não abre. A opção segue o que vale de fato."""
import os
import sys
import winreg

from .config import NOME

CHAVE = r"Software\Microsoft\Windows\CurrentVersion\Run"
APROVADOS = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def comando():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --oculto'
    # rodando pelo código-fonte (desenvolvimento)
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f'"{pythonw}" "{os.path.join(raiz, "executar.pyw")}" --oculto'


def _desligado_no_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APROVADOS) as k:
            valor, _ = winreg.QueryValueEx(k, NOME)
    except OSError:
        return False
    return bool(valor) and valor[0] & 1 == 1  # 02... = ligado, 03... = desligado pelo usuário


def ativo():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE) as k:
            valor, _ = winreg.QueryValueEx(k, NOME)
    except OSError:
        return False
    return bool(valor) and not _desligado_no_windows()


def definir(ligar):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE, 0, winreg.KEY_SET_VALUE) as k:
        if ligar:
            winreg.SetValueEx(k, NOME, 0, winreg.REG_SZ, comando())
        else:
            try:
                winreg.DeleteValue(k, NOME)
            except OSError:
                pass
    # religar pelo programa vale mais que o desligado antigo do Windows
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, APROVADOS, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, NOME)
    except OSError:
        pass


def corrigir():
    """Ligado, mas apontando para outro lugar (programa movido ou reinstalado): aponta para este."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE) as k:
            valor, _ = winreg.QueryValueEx(k, NOME)
        if valor and valor != comando():
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, NOME, 0, winreg.REG_SZ, comando())
    except OSError:
        pass
