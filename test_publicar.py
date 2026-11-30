"""Testes do que deixa o app pronto para publicar: versão, licença, créditos, log e empacotamento."""
import os
import re
import subprocess
import sys

import aranha_info as info
import aranha_log
import gerar_creditos
import preparar_lancamento
import version_info

AQUI = os.path.dirname(os.path.abspath(__file__))


def test_versao_no_formato_certo():
    assert re.fullmatch(r"\d+\.\d+\.\d+", info.VERSAO)
    assert info.versao_tupla()[:3] == tuple(int(p) for p in info.VERSAO.split("."))
    assert len(info.versao_tupla()) == 4


def test_licenca_mit_com_resumo():
    texto = open(os.path.join(AQUI, "LICENSE"), encoding="utf-8").read()
    assert texto.startswith("MIT License")
    assert re.search(r"^Copyright \(c\) \d{4} .+$", texto, re.M)
    assert "WITHOUT WARRANTY" in texto


def test_atualiza_copyright_da_licenca(tmp_path, monkeypatch):
    lic = tmp_path / "LICENSE"
    lic.write_text("MIT License\n\nCopyright (c) 2020 Fulano\n\nresto", encoding="utf-8")
    monkeypatch.setattr(info, "AUTOR", "Maria Teste")
    novo = preparar_lancamento.atualizar_licenca(str(lic))
    assert f"Copyright (c) {info.ANO} Maria Teste" in novo and "resto" in novo


def test_pendencias_avisam_campos_de_exemplo(monkeypatch):
    monkeypatch.setattr(info, "AUTOR", "Seu Nome")
    monkeypatch.setattr(info, "SITE", "")
    monkeypatch.setattr(info, "REPO", "SEU-USUARIO/assistente-aranha")
    assert set(preparar_lancamento.pendencias()) == {"AUTOR", "SITE", "REPO"}
    monkeypatch.setattr(info, "AUTOR", "Maria")
    monkeypatch.setattr(info, "SITE", "https://maria.dev")
    monkeypatch.setattr(info, "REPO", "maria/aranha")
    assert preparar_lancamento.pendencias() == []


def test_iss_tem_versao_e_chave_escapada(tmp_path):
    destino = preparar_lancamento.escrever_iss(str(tmp_path / "v.iss"))
    texto = open(destino, encoding="utf-8-sig").read()
    assert f'#define AppVersion "{info.VERSAO}"' in texto
    assert '#define AppId "{{' in texto            # Inno Setup exige {{ para a chave começar com {


def test_creditos_listam_as_bibliotecas(tmp_path):
    destino = tmp_path / "T.txt"
    faltou = gerar_creditos.gerar(str(destino))
    texto = destino.read_text(encoding="utf-8")
    assert "customtkinter" in texto.lower()
    assert "Python" in texto and "PyInstaller" in texto
    instaladas = [n for n, _ in gerar_creditos.PACOTES if n not in faltou]
    assert texto.count("=" * 79) >= 2 * len(instaladas)


def test_version_info_do_exe(tmp_path):
    destino = version_info.gerar(str(tmp_path / "v.txt"), "aranha.exe", "modo terminal")
    texto = open(destino, encoding="utf-8").read()
    assert f"filevers={info.versao_tupla()}" in texto
    assert "'aranha.exe'" in texto and info.AUTOR in texto


def test_log_registra_erro(tmp_path, monkeypatch):
    monkeypatch.setattr(aranha_log, "_caminho", None)
    antigos = list(aranha_log.log.handlers)
    try:
        caminho = aranha_log.configurar(str(tmp_path))
        try:
            raise RuntimeError("falha de teste")
        except RuntimeError:
            detalhe = aranha_log.registrar_erro(*sys.exc_info(), onde="teste")
        for h in aranha_log.log.handlers:
            h.flush()
        texto = open(caminho, encoding="utf-8").read()
        assert "falha de teste" in texto and "falha de teste" in detalhe
        assert info.VERSAO in texto
        assert "falha de teste" in aranha_log.ultimas_linhas()
        assert info.VERSAO in aranha_log.resumo_sistema()
    finally:
        for h in aranha_log.log.handlers[len(antigos):]:
            h.close()
        aranha_log.log.handlers[:] = antigos
        sys.excepthook = sys.__excepthook__


def test_modo_terminal_mostra_versao():
    saida = subprocess.run([sys.executable, os.path.join(AQUI, "aranha_terminal.py"), "--versao"],
                           capture_output=True, encoding="utf-8", errors="replace", cwd=AQUI, timeout=60)
    assert saida.returncode == 0 and info.VERSAO in saida.stdout


def test_spec_sem_upx_e_com_licenca():
    spec = open(os.path.join(AQUI, "AssistenteAranha.spec"), encoding="utf-8").read()
    assert "upx=True" not in spec
    assert "'LICENSE'" in spec and "'TERCEIROS.txt'" in spec
    assert "aranha_terminal.py" in spec


def test_recurso_acha_arquivos_do_app():
    assert os.path.exists(info.recurso("LICENSE"))
    assert os.path.exists(info.recurso("icone.ico"))


def test_pagina_de_download_sem_campos_sobrando(tmp_path, monkeypatch):
    import montar_pagina
    monkeypatch.chdir(AQUI)
    (tmp_path / info.ARQ_SETUP).write_bytes(b"setup")
    pasta, faltou, html = montar_pagina.montar(str(tmp_path))
    assert "{{" not in html and faltou == [info.ARQ_PORTATIL]
    assert montar_pagina.sha256(str(tmp_path / info.ARQ_SETUP)) in html
    assert info.url_repo(f"releases/latest/download/{info.ARQ_SETUP}") in html
    assert info.AUTOR in html and info.VERSAO in html
    assert os.path.exists(os.path.join(pasta, "img", "aranha", "captura-teia.png"))
    assert os.path.exists(os.path.join(pasta, "assistente-aranha.html"))


def test_readme_recebe_o_repositorio(tmp_path, monkeypatch):
    readme = tmp_path / "README.md"
    readme.write_text("[x](https://github.com/SEU-USUARIO/assistente-aranha/releases)", encoding="utf-8")
    monkeypatch.setattr(info, "REPO", "daniel/aranha")
    assert "github.com/daniel/aranha/releases" in preparar_lancamento.atualizar_readme(str(readme))


def test_notas_do_lancamento(tmp_path):
    import notas_lancamento
    (tmp_path / info.ARQ_SETUP).write_bytes(b"x")
    notas = notas_lancamento.montar(str(tmp_path))
    assert notas_lancamento.sha256(str(tmp_path / info.ARQ_SETUP)) in notas
    assert f"v{info.VERSAO}/{info.ARQ_SETUP}" in notas
    assert notas_lancamento.secao_changelog(info.VERSAO), "falta a seção da versão atual no CHANGELOG.md"


def test_workflows_validos():
    import glob
    yaml = __import__("pytest").importorskip("yaml")
    arquivos = glob.glob(os.path.join(AQUI, ".github", "workflows", "*.yml"))
    assert len(arquivos) >= 2
    for arq in arquivos:
        dados = yaml.safe_load(open(arq, encoding="utf-8"))
        assert dados.get("jobs")
