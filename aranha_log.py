"""Registro de erros: se algo der errado na máquina de alguém, fica um arquivo para mandar ao suporte.

O .exe abre sem janela de terminal, então sem isto um erro sumiria sem deixar rastro.
Log em  %LOCALAPPDATA%\\Assistente Aranha\\aranha.log  (no Linux/Mac: ~/.local/state/Assistente Aranha).
"""
import logging
import os
import platform
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler

import aranha_info as info

log = logging.getLogger("aranha")
_caminho = None


def caminho_log():
    return _caminho


def configurar(pasta=None):
    """Liga o log em arquivo (até 3 arquivos de 512 KB) e captura erros não tratados. Pode chamar mais de uma vez."""
    global _caminho
    if _caminho:
        return _caminho
    try:
        pasta = pasta or info.pasta_dados()
        _caminho = os.path.join(pasta, "aranha.log")
        handler = RotatingFileHandler(_caminho, maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
    except OSError:        # pasta sem permissão: o app segue funcionando, só sem log
        _caminho = None
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.info("— %s %s iniciado · %s", info.NOME, info.VERSAO, resumo_sistema(curto=True))

    def _hook(tipo, valor, tb):
        if issubclass(tipo, KeyboardInterrupt):
            return sys.__excepthook__(tipo, valor, tb)
        registrar_erro(tipo, valor, tb, onde="geral")
        if sys.__stderr__:
            sys.__excepthook__(tipo, valor, tb)
    sys.excepthook = _hook

    def _hook_thread(args):
        if args.exc_type is not SystemExit:
            registrar_erro(args.exc_type, args.exc_value, args.exc_traceback, onde=f"tarefa {args.thread.name}")
    threading.excepthook = _hook_thread
    return _caminho


def registrar_erro(tipo, valor, tb, onde=""):
    """Grava o erro completo no log e devolve o texto (para mostrar em 'copiar detalhes')."""
    texto = "".join(traceback.format_exception(tipo, valor, tb))
    log.error("Erro (%s):\n%s", onde or "?", texto.rstrip())
    return texto


def resumo_sistema(curto=False):
    """Versão do app, do sistema e do Python: o que o suporte precisa saber primeiro."""
    so = f"{platform.system()} {platform.release()} ({platform.machine()})"
    py = platform.python_version()
    if curto:
        return f"{so} · Python {py}"
    try:
        from aranha_langs import engines_available
        langs = "python, " + ", ".join(engines_available())
    except Exception:  # noqa: BLE001 - só informativo
        langs = "?"
    empacotado = "executável" if getattr(sys, "frozen", False) else "código-fonte"
    return (f"{info.NOME} {info.VERSAO} ({empacotado})\nSistema: {so}\nPython: {py}\n"
            f"Linguagens disponíveis: {langs}\nLog: {_caminho or 'desligado'}")


def ultimas_linhas(n=60):
    if not _caminho or not os.path.exists(_caminho):
        return ""
    with open(_caminho, encoding="utf-8", errors="replace") as fh:
        return "".join(fh.readlines()[-n:])
