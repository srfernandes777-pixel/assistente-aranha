"""Entrada do modo terminal empacotado (aranha.exe): mesma coisa que  python spider_analyzer.py --cli ..."""
import sys

import aranha_info as info
from aranha_cli import run_cli

if __name__ == "__main__":
    info.saida_utf8()
    args = [a for a in sys.argv[1:] if a != "--cli"]
    if args and args[0] in ("--versao", "--version"):
        print(f"{info.NOME} {info.VERSAO}")
        sys.exit(0)
    sys.exit(run_cli(args))
