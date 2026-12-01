"""Monta a página do Assistente Aranha no formato do site da GGPD.

Lê site/assistente-aranha.html, troca os {{CAMPOS}} e grava em instalador/pagina/ com a mesma estrutura do site:

    assistente-aranha.html
    img/aranha/   (capturas de tela)

Os botões baixam direto dos Releases do GitHub (sempre a última versão), e a página atualiza sozinha versão,
tamanho e SHA-256 consultando o GitHub. Por isso só é preciso enviar a página de novo quando o TEXTO mudar.
Se os arquivos estiverem em instalador/, os tamanhos e SHA-256 deles ficam escritos como valor de reserva.

Uso:
    python montar_pagina.py                              → monta em instalador/pagina/
    python montar_pagina.py --site C:\\caminho\\SITEGGPD   → monta e copia para dentro da pasta do site
"""
import hashlib
import os
import shutil
import sys

import aranha_info as info

MODELO = "site"
PAGINA = "assistente-aranha.html"


def sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def tamanho(caminho):
    mb = os.path.getsize(caminho) / (1024 * 1024)
    return f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB".replace(".", ",")


def montar(pasta_instalador="instalador", modelo=MODELO):
    campos = {"VERSAO": info.VERSAO, "AUTOR": info.AUTOR, "SITE": info.SITE, "ANO": info.ANO, "REPO": info.REPO,
              "URL_REPO": info.url_repo(), "ARQ_SETUP": info.ARQ_SETUP, "ARQ_ZIP": info.ARQ_PORTATIL,
              "URL_SETUP": info.url_repo(f"releases/latest/download/{info.ARQ_SETUP}"),
              "URL_ZIP": info.url_repo(f"releases/latest/download/{info.ARQ_PORTATIL}")}
    destino = os.path.join(pasta_instalador, "pagina")
    os.makedirs(destino, exist_ok=True)
    faltando = []
    for chave, arquivo in (("SETUP", info.ARQ_SETUP), ("ZIP", info.ARQ_PORTATIL)):
        caminho = os.path.join(pasta_instalador, arquivo)
        if os.path.exists(caminho):
            campos[f"SHA_{chave}"], campos[f"TAM_{chave}"] = sha256(caminho), tamanho(caminho)
        else:                                  # a página busca no GitHub; isto só aparece se a consulta falhar
            campos[f"SHA_{chave}"], campos[f"TAM_{chave}"] = "veja em “todas as versões”", "cerca de 35 MB"
            faltando.append(arquivo)
    with open(os.path.join(modelo, PAGINA), encoding="utf-8") as fh:
        html = fh.read()
    for chave, valor in campos.items():
        html = html.replace("{{" + chave + "}}", valor)
    with open(os.path.join(destino, PAGINA), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html)
    shutil.copytree(os.path.join(modelo, "img"), os.path.join(destino, "img"), dirs_exist_ok=True)
    return destino, faltando, html


def copiar_para_site(pagina, pasta_site):
    """Copia a página montada para dentro da pasta do site (sem apagar nada que já esteja lá)."""
    if not os.path.exists(os.path.join(pasta_site, "ferramentas.html")):
        raise SystemExit(f"Isso não parece a pasta do site (não achei ferramentas.html em {pasta_site}).")
    shutil.copytree(pagina, pasta_site, dirs_exist_ok=True)
    return pasta_site


if __name__ == "__main__":
    info.saida_utf8()
    args = sys.argv[1:]
    site = None
    if "--site" in args:
        i = args.index("--site")
        site = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    pasta, faltou, _ = montar(*args[:1])
    print(f"Página pronta em {pasta}" + (f"  (faltou: {', '.join(faltou)})" if faltou else ""))
    if site:
        print(f"Copiada para o site em {copiar_para_site(pasta, site)}")
