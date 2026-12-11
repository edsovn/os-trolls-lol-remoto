"""Abre o Os Trolls - LoL Remoto pelo código-fonte, sem janela de console (desenvolvimento)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ostrolls.__main__ import main  # noqa: E402

main()
