"""Testes do motor de análise do Assistente Aranha.

Rodar:  python -m pytest test_spider_analyzer.py -q
(não precisa de interface gráfica)
"""
import json
import textwrap

import pytest

import spider_analyzer as sa


def analyze(tmp_path, code, rigor=5, name="alvo.py", raw=None):
    f = tmp_path / name
    if raw is not None:
        f.write_bytes(raw)
    else:
        f.write_text(textwrap.dedent(code), encoding="utf-8")
    a = sa.SpiderAnalyzer(str(f), rigor)
    nodes, issues, conns = a.scan("Todos")
    return a, nodes, issues


def msgs(issues):
    return " | ".join(i["msg"] for i in issues)


# ---------------------------------------------------------------- leitura de arquivo
def test_arquivo_ansi_windows_1252(tmp_path):
    a, _, _ = analyze(tmp_path, None, raw='nome = "João"\nprint(nome)\n'.encode("cp1252"))
    assert "João" in a.code


def test_arquivo_com_bom(tmp_path):
    a, _, _ = analyze(tmp_path, None, raw=b"\xef\xbb\xbfimport os\nprint(os.name)\n")
    assert not a.code.startswith("﻿")


def test_erro_de_sintaxe_amigavel(tmp_path):
    with pytest.raises(sa.AnalysisError) as exc:
        analyze(tmp_path, "def f(:\n    pass\n")
    assert "linha 1" in str(exc.value)


# ---------------------------------------------------------------- complexidade
def test_match_case_conta_na_complexidade(tmp_path):
    _, nodes, _ = analyze(tmp_path, """
        def f(x):
            match x:
                case 1: return "a"
                case 2: return "b"
                case _: return "c"
    """)
    fn = next(n for n in nodes if n["name"] == "f")
    assert fn["complexity"] == 4


# ---------------------------------------------------------------- segredos
def test_segredo_de_verdade(tmp_path):
    _, _, issues = analyze(tmp_path, 'api_key = "sk-1234567890abcdef"\n')
    assert "segredo" in msgs(issues)


@pytest.mark.parametrize("code", ['senha_label = "Digite sua senha:"\n',
                                  'TOKEN_ENV = "API_TOKEN"\n',
                                  'password = "<preencher>"\n'])
def test_segredo_sem_alarme_falso(tmp_path, code):
    _, _, issues = analyze(tmp_path, code)
    assert "segredo" not in msgs(issues)


def test_segredo_em_argumento(tmp_path):
    _, _, issues = analyze(tmp_path, 'login(user="ana", password="hunter22")\n')
    assert "`password`" in msgs(issues)


# ---------------------------------------------------------------- novos avisos
def test_yaml_safeloader_nao_e_perigoso(tmp_path):
    _, _, issues = analyze(tmp_path, """
        import yaml
        a = yaml.load(d, Loader=yaml.SafeLoader)
        b = yaml.load(d)
    """)
    assert sum("yaml.load" in i["msg"] for i in issues) == 1


def test_open_sem_encoding(tmp_path):
    _, _, issues = analyze(tmp_path, """
        a = open("a.txt")
        b = open("b.bin", "rb")
        c = open("c.txt", encoding="utf-8")
        d = open("d.txt", "w")
    """)
    lines = sorted(i["line"] for i in issues if "encoding" in i["msg"])
    assert lines == [2, 5]


def test_codigo_inalcancavel(tmp_path):
    _, _, issues = analyze(tmp_path, """
        def f():
            return 1
            print("nunca")
    """)
    assert any(i["line"] == 4 and "nunca roda" in i["msg"] for i in issues)


def test_redefinicao_mas_nao_em_if_else(tmp_path):
    _, _, issues = analyze(tmp_path, """
        import sys
        def g(): pass
        def g(): pass
        if sys.platform == "win32":
            def h(): pass
        else:
            def h(): pass
        class A:
            @property
            def x(self): return 1
            @x.setter
            def x(self, v): pass
    """)
    redef = [i for i in issues if "definida de novo" in i["msg"]]
    assert [i["line"] for i in redef] == [4]


def test_builtin_escondido(tmp_path):
    _, _, issues = analyze(tmp_path, """
        list = [1, 2]
        class A:
            def format(self): pass
    """)
    m = msgs(issues)
    assert "`list` esconde" in m and "`format` esconde" not in m


def test_comparacao_com_true(tmp_path):
    _, _, issues = analyze(tmp_path, "x = 1\nif x == True:\n    pass\n")
    assert "`True`" in msgs(issues)


def test_aranha_ignore(tmp_path):
    a, _, issues = analyze(tmp_path, 'x = eval("1")  # aranha: ignore\ny = eval("2")\n')
    assert [i["line"] for i in issues if "eval" in i["msg"]] == [2]
    assert a.ignored_count == 1


def test_complexidade_e_qualidade(tmp_path):
    body = "\n".join(f"    if x == {k}: return {k}" for k in range(15))
    _, _, issues = analyze(tmp_path, f"def f(x):\n{body}\n")
    assert next(i for i in issues if "complexa" in i["msg"])["category"] == "Qualidade"


# ---------------------------------------------------------------- relatório e terminal
def test_html_escapa_codigo(tmp_path):
    a, nodes, issues = analyze(tmp_path, 'x = eval("<script>")\n')
    info = {"score": a.score, "grade": a.grade}
    out = sa.build_html_report("alvo.py", info, issues, a.lines, {})
    assert "<script>\")" not in out and "&lt;script&gt;" in out


def test_cli_pasta_json_e_nota_minima(tmp_path, capsys):
    (tmp_path / "bom.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "ruim.py").write_text('import os\nos.system(input())\n', encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "lib.py").write_text("eval(1)\n", encoding="utf-8")

    code = sa.run_cli([str(tmp_path), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert {d["arquivo"].rsplit("/", 1)[-1].rsplit("\\", 1)[-1] for d in data} == {"bom.py", "ruim.py"}
    assert code == 1                                      # tem aviso grave (os.system)

    assert sa.run_cli([str(tmp_path / "bom.py"), "--min-nota", "A"]) == 0
    assert sa.run_cli([str(tmp_path / "nao_existe.py")]) == 2
