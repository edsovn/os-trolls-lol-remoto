"""Opção "Iniciar com o Windows": entrada em HKCU\\...\\Run (só deste usuário, sem pedir administrador)."""
import os
import sys
import winreg

from .config import NOME

CHAVE = r"Software\Microsoft\Windows\CurrentVersion\Run"


def comando():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --oculto'
    # rodando pelo código-fonte (desenvolvimento)
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return f'"{pythonw}" "{os.path.join(raiz, "executar.pyw")}" --oculto'


def ativo():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE) as k:
            valor, _ = winreg.QueryValueEx(k, NOME)
            return bool(valor)
    except OSError:
        return False


def definir(ligar):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE, 0, winreg.KEY_SET_VALUE) as k:
        if ligar:
            winreg.SetValueEx(k, NOME, 0, winreg.REG_SZ, comando())
        else:
            try:
                winreg.DeleteValue(k, NOME)
            except OSError:
                pass
