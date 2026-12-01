"""Identidade do app: tudo que aparece no "Sobre", no .exe, no instalador e no relatório sai daqui.

Para lançar uma versão nova, mude só VERSAO .
"""
import os
import sys

NOME = "Assistente Aranha"
VERSAO = "1.0.0"                       # MAIOR.MENOR.CORREÇÃO
AUTOR = "Daniel Alves Fernandes"
SITE = "https://www.ggpd.com.br/assistente-aranha.html"
CONTATO = "contato@ggpd.com.br"
REPO = "srfernandes777-pixel/assistente-aranha"
ANO = "2026"
LICENCA = "MIT"
DESCRICAO = "Analisador visual de código: desenha a teia do seu projeto e aponta o que pode melhorar."
ID_INSTALADOR = "{8C4E2A61-5B7D-4F3A-9E21-AA7E5C0D7B42}"   # não mude depois de publicar (o Windows usa para atualizar)


def recurso(nome):
    """Caminho de um arquivo que vai junto do app (funciona no .py e dentro do .exe)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nome)


def pasta_dados():
    """Pasta do usuário onde o app pode escrever (logs). No Windows: %LOCALAPPDATA%\\Assistente Aranha."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    pasta = os.path.join(base, NOME)
    os.makedirs(pasta, exist_ok=True)
    return pasta


def versao_tupla():
    partes = [int(p) for p in VERSAO.split(".")[:3]]
    return tuple(partes + [0] * (4 - len(partes)))


def url_repo(caminho=""):
    """Endereço do repositório no GitHub (ou de algo dentro dele)."""
    return f"https://github.com/{REPO}" + (f"/{caminho.lstrip('/')}" if caminho else "")


# Nomes fixos dos arquivos publicados: assim o link ".../releases/latest/download/<nome>" sempre baixa a última versão
ARQ_SETUP = "AssistenteAranha-Setup.exe"
ARQ_PORTATIL = "AssistenteAranha-Portatil.zip"


def saida_utf8():
    """No Windows, a saída redirecionada (GitHub Actions, gancho do Git, arquivo) usa a codificação antiga
    (cp1252) e quebra em emojis e símbolos como ✅. Chame no começo de qualquer script que imprime."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
