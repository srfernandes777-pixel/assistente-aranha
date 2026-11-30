"""Entrada do modo terminal empacotado (aranha.exe): mesma coisa que  python spider_analyzer.py --cli ..."""
import sys

import aranha_info as info
from aranha_cli import run_cli

def _saida_utf8():
    """No Windows, saída redirecionada (gancho do Git, arquivo, CI) usa a codificação antiga e quebra nos emojis."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


if __name__ == "__main__":
    _saida_utf8()
    args = [a for a in sys.argv[1:] if a != "--cli"]
    if args and args[0] in ("--versao", "--version"):
        print(f"{info.NOME} {info.VERSAO}")
        sys.exit(0)
    sys.exit(run_cli(args))
