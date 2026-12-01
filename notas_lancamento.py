"""Monta o texto do lançamento no GitHub: a seção da versão no CHANGELOG.md + os códigos SHA-256.

Usado pelo GitHub Actions (.github/workflows/lancamento.yml):  python notas_lancamento.py instalador notas.md
"""
import hashlib
import os
import re
import sys

import aranha_info as info


def secao_changelog(versao, caminho="CHANGELOG.md"):
    try:
        with open(caminho, encoding="utf-8") as fh:
            texto = fh.read()
    except OSError:
        return ""
    achou = re.search(rf"^## \[{re.escape(versao)}\][^\n]*\n(.*?)(?=^## \[|\Z)", texto, re.M | re.S)
    return achou.group(1).strip() if achou else ""


def sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def montar(pasta="instalador"):
    partes = [secao_changelog(info.VERSAO) or f"{info.NOME} {info.VERSAO}", "",
              "### Baixar",
              f"- **[{info.ARQ_SETUP}]({info.url_repo(f'releases/download/v{info.VERSAO}/{info.ARQ_SETUP}')})**"
              " · instalador para Windows 10 e 11 (64 bits), recomendado",
              f"- [{info.ARQ_PORTATIL}]({info.url_repo(f'releases/download/v{info.VERSAO}/{info.ARQ_PORTATIL}')})"
              " · versão portátil, sem instalar", "",
              "O Windows pode mostrar \"O Windows protegeu o computador\" na primeira vez: clique em "
              "**Mais informações → Executar assim mesmo**. Veja mais na [página do app]"
              f"({info.SITE}).", "",
              "### SHA-256 (para conferir o download)", "```"]
    for nome in (info.ARQ_SETUP, info.ARQ_PORTATIL):
        caminho = os.path.join(pasta, nome)
        if os.path.exists(caminho):
            partes.append(f"{sha256(caminho)}  {nome}")
    partes.append("```")
    return "\n".join(partes) + "\n"


if __name__ == "__main__":
    info.saida_utf8()
    pasta = sys.argv[1] if len(sys.argv) > 1 else "instalador"
    destino = sys.argv[2] if len(sys.argv) > 2 else "notas.md"
    with open(destino, "w", encoding="utf-8") as fh:
        fh.write(montar(pasta))
    print(f"Notas do lançamento em {destino}")
