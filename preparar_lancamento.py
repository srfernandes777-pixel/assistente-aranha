"""Deixa tudo pronto antes de gerar o .exe (o gerar_exe.bat chama isto primeiro).

  • confere se o nome do autor e o site já foram preenchidos no aranha_info.py
  • atualiza a linha de copyright do LICENSE com o nome e o ano
  • coloca o seu repositório (REPO) nos links do README.md
  • gera o TERCEIROS.txt com as licenças das bibliotecas instaladas
  • escreve instalador_versao.iss (versão, autor e site para o instalador)

Uso:  python preparar_lancamento.py          (sai com código 1 se faltar preencher algo)
"""
import re
import sys

import aranha_info as info
import gerar_creditos

PLACEHOLDERS = {"AUTOR": ("Seu Nome",), "SITE": ("https://seusite.com.br", ""),
                "REPO": ("SEU-USUARIO/assistente-aranha", "")}


def pendencias():
    faltam = []
    for campo, ruins in PLACEHOLDERS.items():
        if getattr(info, campo).strip() in ruins:
            faltam.append(campo)
    if info.REPO and not re.fullmatch(r"[\w.-]+/[\w.-]+", info.REPO):
        faltam.append("REPO (formato usuario/repositorio)")
    if not re.fullmatch(r"\d+\.\d+\.\d+", info.VERSAO):
        faltam.append("VERSAO (use o formato 7.2.0)")
    return faltam


def atualizar_licenca(caminho="LICENSE"):
    with open(caminho, encoding="utf-8") as fh:
        texto = fh.read()
    novo = re.sub(r"^Copyright \(c\) .*$", f"Copyright (c) {info.ANO} {info.AUTOR}", texto, count=1, flags=re.M)
    if novo != texto:
        with open(caminho, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(novo)
    return novo


def atualizar_readme(caminho="README.md", modelo="SEU-USUARIO/assistente-aranha"):
    """Troca o repositório de exemplo dos links do README pelo de verdade (aranha_info.REPO)."""
    try:
        with open(caminho, encoding="utf-8") as fh:
            texto = fh.read()
    except OSError:
        return ""
    if modelo in texto and info.REPO and info.REPO != modelo:
        texto = texto.replace(modelo, info.REPO)
        with open(caminho, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(texto)
    return texto


def escrever_iss(caminho="instalador_versao.iss"):
    def q(v):
        return v.replace('"', "'")
    with open(caminho, "w", encoding="utf-8-sig") as fh:
        fh.write("; Gerado pelo preparar_lancamento.py a partir do aranha_info.py: não edite à mão\n")
        fh.write(f'#define AppVersion "{q(info.VERSAO)}"\n#define AppPublisher "{q(info.AUTOR)}"\n')
        fh.write(f'#define AppURL "{q(info.SITE)}"\n#define AppId "{{{q(info.ID_INSTALADOR)}"\n')
        fh.write(f'#define AppYear "{q(info.ANO)}"\n#define AppRepo "{q(info.url_repo())}"\n')
        fh.write(f'#define AppSetupName "{q(info.ARQ_SETUP.rsplit(".", 1)[0])}"\n')
    return caminho


def main(estrito=True):
    faltam = pendencias()
    if faltam:
        print("⚠️  Falta preencher no aranha_info.py: " + ", ".join(faltam))
        if estrito:
            print("   Preencha e rode de novo (ou use --rascunho para gerar mesmo assim, só para testar).")
            return 1
    atualizar_licenca()
    atualizar_readme()
    faltou = gerar_creditos.gerar()
    if faltou:
        print("⚠️  Bibliotecas não instaladas (essas linguagens ficariam de fora): " + ", ".join(faltou))
        if estrito:
            print("   Rode:  pip install -r requirements.txt")
            return 1
    escrever_iss()
    print(f"✅ {info.NOME} {info.VERSAO} pronto para empacotar (LICENSE, TERCEIROS.txt e instalador_versao.iss).")
    return 0


if __name__ == "__main__":
    info.saida_utf8()
    sys.exit(main(estrito="--rascunho" not in sys.argv))
