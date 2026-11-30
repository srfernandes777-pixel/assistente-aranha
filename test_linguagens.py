"""Testes das linguagens novas (JS/TS, Java, C#, C/C++, HTML e CSS).

Rodar:  python -m pytest -q
"""
import textwrap

import pytest

from aranha_core import AnalysisError
from aranha_engine import create_analyzer

pytest.importorskip("tree_sitter")


def scan(tmp_path, name, code, rigor=5):
    f = tmp_path / name
    f.write_text(textwrap.dedent(code), encoding="utf-8")
    a = create_analyzer(str(f), rigor)
    nodes, issues, conns = a.scan("Todos")
    return a, nodes, issues, conns


def names(nodes, kind):
    return [n["name"] for n in nodes if n["type"] == kind]


def msgs(issues):
    return " | ".join(i["msg"] for i in issues)


def internal_calls(nodes, conns):
    by = {n["id"]: n for n in nodes}
    return {(by[c["from"]]["name"], by[c["to"]]["name"]) for c in conns
            if c["type"] == "calls" and by[c["to"]]["type"] in ("function", "class")}


# ---------------------------------------------------------------- JavaScript / TypeScript
def test_js_teia_e_avisos(tmp_path):
    a, nodes, issues, conns = scan(tmp_path, "app.js", """
        import fs from "fs";
        const path = require("path");
        class Carrinho {
          adicionar(item) { this.total(); }
          total() { return 1; console.log("nunca"); }
        }
        function buscar(db, id) {
          db.query(`SELECT * FROM produtos WHERE id = ${id}`);
          if (id == "0") { eval(id); }
          return new Carrinho();
        }
    """)
    assert a.language == "javascript"
    assert {"Carrinho", "Carrinho.adicionar", "Carrinho.total", "buscar"} <= set(names(nodes, "function") +
                                                                                names(nodes, "class"))
    assert set(names(nodes, "import")) == {"fs", "path"}
    calls = internal_calls(nodes, conns)
    assert ("Carrinho.adicionar", "Carrinho.total") in calls and ("buscar", "Carrinho") in calls
    m = msgs(issues)
    for frag in ("SQL montado", "`eval`", "nunca roda", "`===`", "import `fs`"):
        assert frag in m, frag


def test_ts_any_e_react_no_jsx(tmp_path):
    _, _, issues, _ = scan(tmp_path, "tela.tsx", """
        import React from "react";
        export function Tela(props: any) { return <div dangerouslySetInnerHTML={{__html: props.h}} />; }
    """)
    m = msgs(issues)
    assert "`any`" in m and "dangerouslySetInnerHTML" in m and "React" not in m


# ---------------------------------------------------------------- Java
def test_java(tmp_path):
    _, nodes, issues, conns = scan(tmp_path, "Servico.java", """
        import java.util.List;
        public class Servico {
            private String password = "SuperSenha123";
            public void salvar(String nome, Statement st) {
                if (nome == "admin") { validar(nome); }
                st.executeQuery("SELECT * FROM u WHERE nome = '" + nome + "'");
                try { Runtime.getRuntime().exec(nome); } catch (Exception e) { }
            }
            private boolean validar(String s) { return s != null; }
        }
    """)
    assert ("Servico.salvar", "Servico.validar") in internal_calls(nodes, conns)
    m = msgs(issues)
    for frag in ("SQL montado", "Runtime.exec", "comparado com `==`", "`catch` vazio", "`password`"):
        assert frag in m, frag


# ---------------------------------------------------------------- C#
def test_csharp(tmp_path):
    _, nodes, issues, _ = scan(tmp_path, "Pedido.cs", """
        using System;
        namespace Loja {
            public class Pedido {
                public async void Processar(int id) {
                    var cmd = new SqlCommand("SELECT * FROM p WHERE id = " + id);
                    var r = Buscar().Result;
                }
                private void Clique(object s, EventArgs e) { }
            }
        }
    """)
    assert "Pedido.Processar" in names(nodes, "function")
    m = msgs(issues)
    assert "async void" in m and "SQL montado" in m and "trava esperando" in m


# ---------------------------------------------------------------- C / C++
def test_c(tmp_path):
    _, nodes, issues, conns = scan(tmp_path, "util.c", """
        #include <stdio.h>
        struct Ponto { int x; };
        static int copiar(char *d, const char *s) { char b[8]; gets(b); strcpy(d, s); printf(s); return 0; }
        int main(void) { return copiar(0, 0); }
    """)
    assert names(nodes, "class") == ["Ponto"] and ("main", "copiar") in internal_calls(nodes, conns)
    m = msgs(issues)
    assert "`gets`" in m and "`strcpy`" in m and "`printf` usa uma variável" in m


def test_cpp_metodo_fora_da_classe(tmp_path):
    _, nodes, issues, conns = scan(tmp_path, "motor.cpp", """
        using namespace std;
        class Motor { public: void ligar() { this->checar(); } void checar(); };
        void Motor::checar() { }
    """)
    assert ("Motor.ligar", "Motor.checar") in internal_calls(nodes, conns)
    assert "using namespace std" in msgs(issues)


# ---------------------------------------------------------------- HTML / CSS
def test_html(tmp_path):
    a, nodes, issues, conns = scan(tmp_path, "pagina.html", """
        <html>
        <head><script src="http://cdn.x.com/a.js"></script></head>
        <body>
          <nav id="m"><a href="https://site.com" target="_blank">x</a></nav>
          <img src="a.png"><div id="m"></div>
          <script>function abrir() { ajuda(); } function ajuda() {}</script>
        </body></html>
    """)
    assert a.labels["class"][0] == "Seções"
    assert "nav#m" in names(nodes, "class") and ("abrir", "ajuda") in internal_calls(nodes, conns)
    m = msgs(issues)
    for frag in ("`<title>`", "`alt`", "noopener", "`http://`", "id `m`", "`lang`", "DOCTYPE"):
        assert frag in m, frag


def test_css(tmp_path):
    a, nodes, issues, conns = scan(tmp_path, "estilo.css", """
        @import url("fontes.css");
        :root { --cor: #2ecc71; }
        #topo .menu > ul li a span { color: var(--cor) !important; }
        .botao { z-index: 99999; }
        .botao { padding: 4px; }
        .vazio { }
    """)
    assert names(nodes, "import") == ["fontes.css"] and names(nodes, "call") == ["--cor"]
    m = msgs(issues)
    for frag in ("@import", "aninhado", "!important", "z-index", "aparece de novo", "Regra vazia"):
        assert frag in m, frag


# ---------------------------------------------------------------- geral
def test_aranha_ignore_em_comentario_de_barra(tmp_path):
    a, _, issues, _ = scan(tmp_path, "x.js", 'eval("1"); // aranha: ignore\neval("2");\n')
    assert [i["line"] for i in issues if "eval" in i["msg"]] == [2] and a.ignored_count == 1


def test_extensao_desconhecida(tmp_path):
    f = tmp_path / "planilha.xlsx"
    f.write_bytes(b"x")
    with pytest.raises(AnalysisError):
        create_analyzer(str(f))


def test_codigo_quebrado_nao_derruba(tmp_path):
    a, nodes, _, _ = scan(tmp_path, "quebrado.ts", "function ok() { return 1 }\nclass {{{ \n")
    assert a.parse_errors > 0 and "ok" in names(nodes, "function")
