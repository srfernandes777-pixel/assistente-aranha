"""Testes da versão 6: configuração por projeto, modo projeto e consertos automáticos.

Rodar:  python -m pytest -q
"""
import json
import textwrap

import pytest

from aranha_core import AnalysisError, disable_rule, load_config, write_config_template
from aranha_engine import create_analyzer
from aranha_fix import can_fix, fix_many, fix_text, ignore_line, read_for_edit, write_edit
from aranha_project import ProjectAnalyzer

pytest.importorskip("tree_sitter")


def write(base, rel, code):
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(code).lstrip("\n"), encoding="utf-8")
    return path


def rules(issues):
    return {i["rule"] for i in issues}


# ---------------------------------------------------------------- .aranha.json
def test_config_desliga_regra_muda_gravidade_e_limite(tmp_path):
    write(tmp_path, ".aranha.json", '{"ignorar_regras": ["todo"], "gravidade": {"eq_none": "alta"},'
                                    ' "limites": {"complexidade": 2}}')
    f = write(tmp_path, "src/a.py", """
        # TODO arrumar
        def f(x):
            if x == None:
                return 1
            return 2
    """)
    a = create_analyzer(str(f), 5)
    _, issues, _ = a.scan()
    assert "todo" not in rules(issues) and a.disabled_count == 1
    assert next(i for i in issues if i["rule"] == "eq_none")["severity"] == "alta"
    assert "complex" in rules(issues)                    # limite 2 vale mesmo com rigor 5


def test_config_com_erro_de_digitacao(tmp_path):
    write(tmp_path, ".aranha.json", '{"rigor": 5,}')
    with pytest.raises(AnalysisError):
        load_config(str(tmp_path))


def test_desligar_regra_cria_arquivo(tmp_path):
    path = disable_rule(str(tmp_path), "no_doc")
    assert json.loads(open(path, encoding="utf-8").read())["ignorar_regras"] == ["no_doc"]
    assert write_config_template(str(tmp_path)) == path          # não sobrescreve o que já existe


# ---------------------------------------------------------------- modo projeto
@pytest.fixture
def projeto(tmp_path):
    write(tmp_path, "loja/__init__.py", "")
    write(tmp_path, "loja/produto.py", """
        class Produto:
            pass

        def desconto(p):
            return p
    """)
    write(tmp_path, "loja/util.py", "def registrar(m):\n    return m\n")
    write(tmp_path, "loja/carrinho.py", """
        from loja.produto import Produto, desconto
        from . import util

        class Carrinho:
            def adicionar(self):
                util.registrar("x")
                return desconto(Produto())
    """)
    write(tmp_path, "main.py", "from loja.carrinho import Carrinho\nCarrinho().adicionar()\n")
    write(tmp_path, "web/app.js", 'import { formatar } from "./util.js";\nexport function go() { return formatar(1); }\n')
    write(tmp_path, "web/util.js", "export function formatar(v) { return v; }\n")
    write(tmp_path, "web/index.html", '<link rel="stylesheet" href="s.css"><script src="app.js"></script>\n')
    write(tmp_path, "web/s.css", "p { color: red; }\n")
    write(tmp_path, "node_modules/lib/x.js", "eval(1)\n")
    return tmp_path


def test_projeto_liga_arquivos_e_chamadas(projeto):
    p = ProjectAnalyzer(str(projeto), 5)
    nodes, issues, conns = p.scan()
    by = {n["id"]: n for n in nodes}
    files = {f["file"] for f in p.files}
    assert "node_modules/lib/x.js" not in files and len(files) == 9
    edges = {(by[c["from"]].get("file"), by[c["to"]].get("file"), c["type"]) for c in conns
             if by[c["to"]].get("file") and by[c["from"]].get("file") != by[c["to"]].get("file")}
    for a, b in (("main.py", "loja/carrinho.py"), ("loja/carrinho.py", "loja/produto.py"),
                 ("loja/carrinho.py", "loja/util.py"), ("web/app.js", "web/util.js"),
                 ("web/index.html", "web/s.css"), ("web/index.html", "web/app.js")):
        assert (a, b, "imports") in edges, (a, b)
    calls = {(by[c["from"]]["name"], by[c["to"]]["name"]) for c in conns if c["type"] == "calls"}
    assert {("Carrinho.adicionar", "registrar"), ("Carrinho.adicionar", "desconto"),
            ("Carrinho.adicionar", "Produto"), ("go", "formatar")} <= calls
    # adicionar é usada no main.py: no projeto não pode aparecer como código morto
    assert not [i for i in issues if i["rule"] == "dead_code" and "adicionar" in i["msg"]]
    assert all(i.get("file") and i.get("path") for i in issues)


def test_projeto_respeita_ignorar_pastas(projeto):
    write(projeto, ".aranha.json", '{"ignorar_pastas": ["web"]}')
    p = ProjectAnalyzer(str(projeto), 5)
    p.scan()
    assert not [f for f in p.files if f["file"].startswith("web/")]


def test_projeto_cancelado(projeto):
    with pytest.raises(AnalysisError):
        ProjectAnalyzer(str(projeto), 5).scan(cancelled=lambda: True)


# ---------------------------------------------------------------- consertos
def fix_file(tmp_path, name, code, rigor=9):
    f = write(tmp_path, name, code)
    a = create_analyzer(str(f), rigor)
    a.scan()
    text, enc = read_for_edit(str(f))
    new, done = fix_many(text, a.all_issues, a.language, str(f))
    return new, rules(done)


def test_conserta_python(tmp_path):
    new, done = fix_file(tmp_path, "a.py", """
        import os, sys
        def f(x):
            if x == None:
                try:
                    return open("a.txt").read(), sorted(x)[0], sys.argv
                except:
                    pass
    """)
    assert {"unused_import", "eq_none", "open_encoding", "sorted_first", "bare_except"} <= done
    assert "import sys" in new and "import os" not in new and "x is None" in new
    assert 'open("a.txt", encoding="utf-8")' in new and "min(x)" in new and "except Exception:" in new


def test_conserta_js(tmp_path):
    new, done = fix_file(tmp_path, "a.js", """
        import fs from "fs";
        import { a, b } from "./m.js";
        function f(x) { if (x == "1") { debugger; } var y = b(x); console.log(y); return y; }
        export { f };
    """)
    assert {"unused_import", "loose_eq", "js_var", "debugger", "print_debug"} >= done >= {"unused_import", "loose_eq",
                                                                                          "js_var"}
    assert 'import fs' not in new and 'import { b } from "./m.js";' in new and '===' in new and "let y" in new


def test_conserta_html(tmp_path):
    new, done = fix_file(tmp_path, "p.html", """
        <html>
        <head></head>
        <body><img src="a.png"><a href="x" target="_blank">x</a><script src="http://cdn.x/a.js"></script></body>
        </html>
    """)
    for frag in ("<!DOCTYPE html>", 'lang="pt-BR"', 'name="viewport"', "<title>", 'alt=""', "noopener",
                 "https://cdn.x/a.js"):
        assert frag in new, frag


def test_conserto_que_quebraria_e_recusado(tmp_path):
    f = write(tmp_path, "a.py", 's = """\nx == None\n"""\n')
    issue = {"rule": "eq_none", "line": 2, "msg": "", "category": "Qualidade", "severity": "baixa"}
    # trocar dentro do texto não quebra a sintaxe, mas calar a linha 2 com # dentro da string mudaria o texto:
    assert ignore_line(f.read_text(encoding="utf-8"), 2, "python") is not None
    broken = {"rule": "bare_except", "line": 1, "msg": "", "category": "", "severity": "baixa"}
    assert fix_text("x = 1\n", broken, "python") is None and can_fix(issue, "python")


def test_edicao_preserva_codificacao(tmp_path):
    f = tmp_path / "a.py"
    f.write_bytes('# -*- coding: cp1252 -*-\nnome = "João"\r\n'.encode("cp1252"))
    text, enc = read_for_edit(str(f))
    write_edit(str(f), text.replace("João", "Joãozinho"), enc)
    assert f.read_bytes() == '# -*- coding: cp1252 -*-\nnome = "Joãozinho"\r\n'.encode("cp1252")


def test_calar_linha_em_cada_linguagem(tmp_path):
    assert ignore_line("eval(1)\n", 1, "javascript") == "eval(1)  // aranha: ignore\n"
    assert ignore_line("p { }\n", 1, "css") == "p { }  /* aranha: ignore */\n"
    assert ignore_line("<b>\n", 1, "html") == "<b>  <!-- aranha: ignore -->\n"
