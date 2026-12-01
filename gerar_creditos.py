"""Gera TERCEIROS.txt com a licença de cada biblioteca que vai dentro do .exe.

Rode antes de gerar o executável (o gerar_exe.bat já faz isso):  python gerar_creditos.py
As licenças são lidas das bibliotecas instaladas, então o arquivo sempre bate com as versões empacotadas.
"""
import os
import sys

import aranha_info as info
from importlib import metadata

PACOTES = [
    ("customtkinter", "Interface"),
    ("darkdetect", "Interface (detecção de tema, usado pelo CustomTkinter)"),
    ("pillow", "Ícone e exportação PNG"),
    ("tkinterdnd2", "Arrastar e soltar"),
    ("tree-sitter", "Leitor de código"),
    ("tree-sitter-javascript", "Gramática JavaScript"),
    ("tree-sitter-typescript", "Gramática TypeScript"),
    ("tree-sitter-java", "Gramática Java"),
    ("tree-sitter-c-sharp", "Gramática C#"),
    ("tree-sitter-c", "Gramática C"),
    ("tree-sitter-cpp", "Gramática C++"),
    ("tree-sitter-html", "Gramática HTML"),
    ("tree-sitter-css", "Gramática CSS"),
    ("tree-sitter-go", "Gramática Go"),
    ("tree-sitter-php", "Gramática PHP"),
    ("tree-sitter-kotlin", "Gramática Kotlin"),
    ("tree-sitter-rust", "Gramática Rust"),
    ("tree-sitter-ruby", "Gramática Ruby"),
]
LINHA = "=" * 79


def _licenca(dist):
    for f in dist.files or []:
        nome = os.path.basename(str(f)).upper()
        if nome.startswith(("LICENSE", "LICENCE", "COPYING")):
            try:
                with open(f.locate(), encoding="utf-8", errors="replace") as fh:
                    return fh.read().strip()
            except OSError:
                pass
    return None


def _tipo(dist):
    md = dist.metadata
    tipo = md.get("License-Expression") or ""
    if not tipo:
        cls = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
        tipo = cls[0] if cls else ((md.get("License") or "").strip().splitlines() or [""])[0][:60]
    return tipo or "veja o texto abaixo"


def gerar(destino="TERCEIROS.txt"):
    partes = ["Assistente Aranha usa as bibliotecas de código aberto abaixo. Obrigado a quem as mantém!",
              "Cada uma continua sob a sua própria licença, reproduzida aqui como ela pede.", ""]
    faltando = []
    for nome, uso in PACOTES:
        try:
            dist = metadata.distribution(nome)
        except metadata.PackageNotFoundError:
            faltando.append(nome)
            continue
        texto = _licenca(dist) or f"(licença {_tipo(dist)}; texto completo em {dist.metadata.get('Home-page') or 'pypi.org/project/' + nome})"
        partes += [LINHA, f"{dist.metadata['Name']} {dist.version}  ·  {uso}  ·  {_tipo(dist)}", LINHA, texto, ""]
    py = f"{sys.version_info.major}.{sys.version_info.minor}"
    partes += [LINHA, f"Python {py} e Tcl/Tk  ·  Linguagem e base da janela  ·  PSF License / licença estilo BSD", LINHA,
               "O executável inclui o interpretador Python (Python Software Foundation License)",
               "e as bibliotecas Tcl/Tk (licença estilo BSD).",
               "Textos completos: https://docs.python.org/3/license.html  e  https://www.tcl.tk/software/tcltk/license.html",
               ""]
    partes += [LINHA, "PyInstaller  ·  Empacotamento do .exe  ·  GPL 2.0 com exceção para executáveis", LINHA,
               "O carregador do PyInstaller pode ser distribuído junto de programas de qualquer licença",
               "(exceção de bootloader). https://pyinstaller.org/en/stable/license.html", ""]
    with open(destino, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(partes))
    return faltando


if __name__ == "__main__":
    info.saida_utf8()
    faltou = gerar(sys.argv[1] if len(sys.argv) > 1 else "TERCEIROS.txt")
    print("TERCEIROS.txt gerado." + (f"  (não instalados, ficaram de fora: {', '.join(faltou)})" if faltou else ""))
