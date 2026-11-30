"""Testes da versão 7: Go, PHP, Kotlin, Rust, Ruby, integração com Git e layout de molas.

Rodar:  python -m pytest -q
"""
import shutil
import subprocess
import textwrap

import pytest

from aranha_engine import create_analyzer
from aranha_project import ProjectAnalyzer

pytest.importorskip("tree_sitter")


def scan(tmp_path, name, code, rigor=7):
    f = tmp_path / name
    f.write_text(textwrap.dedent(code).lstrip("\n"), encoding="utf-8")
    a = create_analyzer(str(f), rigor, {})
    nodes, issues, conns = a.scan()
    by = {n["id"]: n for n in nodes}
    calls = {(by[c["from"]]["name"], by[c["to"]]["name"]) for c in conns
             if c["type"] == "calls" and by[c["to"]]["type"] in ("function", "class")}
    return a, nodes, {i["rule"] for i in issues}, calls


def names(nodes, kind):
    return {n["name"] for n in nodes if n["type"] == kind}


# ---------------------------------------------------------------- linguagens novas
def test_go(tmp_path):
    _, nodes, rules, calls = scan(tmp_path, "loja.go", """
        package main
        import ("fmt"; "os/exec"; "crypto/md5")
        type Loja struct{ nome string }
        func (l *Loja) Vender(xs []string) {
            for _, x := range xs { defer fechar(x) }
            fmt.Println("ok"); exec.Command("sh", "-c", l.nome); md5.Sum(nil)
        }
        func fechar(x string) {}
    """)
    assert "Loja" in names(nodes, "class") and "Loja.Vender" in names(nodes, "function")
    assert ("Loja.Vender", "fechar") in calls
    assert {"defer_loop", "risky_call", "weak_hash", "print_debug"} <= rules


def test_php(tmp_path):
    _, nodes, rules, calls = scan(tmp_path, "loja.php", """
        <?php
        class Loja {
            public function vender($id) {
                mysqli_query($db, "SELECT * FROM p WHERE id = " . $id);
                if ($id == 1) { echo $_GET['x']; }
                $this->registrar(); eval($id); assert($id > 0);
            }
            private function registrar() {}
            private function nunca() {}
        }
    """)
    assert ("Loja.vender", "Loja.registrar") in calls
    assert {"sql_concat", "xss_html", "loose_eq", "dangerous", "dead_code"} <= rules


def test_php_assert_nao_e_perigoso(tmp_path):
    _, _, rules, _ = scan(tmp_path, "a.php", "<?php\nassert($x > 0);\n")
    assert "dangerous" not in rules


def test_kotlin(tmp_path):
    _, nodes, rules, calls = scan(tmp_path, "Loja.kt", """
        import java.util.UUID
        class Loja(val nome: String?) {
            fun vender(): Int { println(nome!!.length); registrar(); return 1 }
            private fun registrar() { try { Runtime.getRuntime().exec(nome) } catch (e: Exception) { } }
        }
    """)
    assert ("Loja.vender", "Loja.registrar") in calls
    assert {"kt_bang", "risky_call", "empty_catch", "broad_catch", "unused_import"} <= rules


def test_rust(tmp_path):
    _, nodes, rules, calls = scan(tmp_path, "loja.rs", """
        struct Loja { nome: String }
        impl Loja {
            pub fn vender(&self) -> i32 { self.ok(); let v = calc().unwrap(); unsafe { perigo(); } v }
            fn ok(&self) -> bool { true }
        }
        fn calc() -> Option<i32> { None }
        fn perigo() { todo!() }
        fn esquecida() {}
    """)
    assert "Loja.vender" in names(nodes, "function")             # método do impl pendurado na struct
    assert {("Loja.vender", "Loja.ok"), ("Loja.vender", "calc")} <= calls
    assert {"rs_unwrap", "rs_unsafe", "rs_todo", "dead_code"} <= rules


def test_ruby(tmp_path):
    _, nodes, rules, calls = scan(tmp_path, "loja.rb", """
        require_relative "util"
        class Loja
          def vender(id)
            User.where("id = #{id}")
            system("ls #{id}")
            self.registrar
          end
          def registrar
            begin
              eval(x)
            rescue
            end
          end
        end
    """)
    assert ("Loja.vender", "Loja.registrar") in calls
    assert {"sql_concat", "risky_call", "dangerous", "empty_catch"} <= rules


def test_ruby_nao_conta_palavra_chave_em_dobro(tmp_path):
    a, _, rules, _ = scan(tmp_path, "a.rb", "def f(x)\n  if x\n    1\n  end\nend\n")
    assert next(n for n in a.nodes if n["name"] == "f")["complexity"] == 2


def test_projeto_liga_pacotes_go_e_rust(tmp_path):
    (tmp_path / "util").mkdir()
    (tmp_path / "main.go").write_text('package main\nimport "app/util"\nfunc main() { util.Salvar() }\n')
    (tmp_path / "util" / "util.go").write_text("package util\nfunc Salvar() {}\n")
    (tmp_path / "main.rs").write_text("mod calc;\nfn main() { calc::somar(); }\n")
    (tmp_path / "calc.rs").write_text("pub fn somar() {}\n")
    p = ProjectAnalyzer(str(tmp_path), 5, {})
    nodes, _, conns = p.scan()
    by = {n["id"]: n for n in nodes}
    calls = {(by[c["from"]].get("file"), by[c["to"]]["name"]) for c in conns if c["type"] == "calls"}
    assert ("main.go", "Salvar") in calls and ("main.rs", "somar") in calls


# ---------------------------------------------------------------- Git
@pytest.fixture
def repo(tmp_path):
    if not shutil.which("git"):
        pytest.skip("git não instalado")
    run = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)  # noqa: E731
    run("init", "-q")
    (tmp_path / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("x = 1\n", encoding="utf-8")
    run("add", "-A")
    run("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "inicio")
    (tmp_path / "a.py").write_text("def f(x):\n    if x == None:\n        return eval(x)\n", encoding="utf-8")
    (tmp_path / "novo.py").write_text("y = 2\n", encoding="utf-8")
    return tmp_path


def test_git_arquivos_alterados_e_comparacao(repo):
    from aranha_git import changed_files, compare_with_head, git_root
    assert git_root(str(repo))
    changed = {p.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] for p in changed_files(str(repo))}
    assert changed == {"a.py", "novo.py"}
    before, now = compare_with_head(str(repo / "a.py"), 5, {})
    assert before > now                                   # piorou desde o commit
    assert compare_with_head(str(repo / "novo.py"), 5, {}) is None   # arquivo novo: não tem "antes"


def test_projeto_so_alterados(repo):
    from aranha_git import changed_files
    p = ProjectAnalyzer(str(repo), 5, {}, only=changed_files(str(repo)))
    p.scan()
    assert {f["file"] for f in p.files} == {"a.py", "novo.py"}


def test_hook_bloqueia_nota_baixa(repo):
    from aranha_git import install_hook
    hook = install_hook(str(repo), "A")
    assert open(hook, encoding="utf-8").read().startswith("#!/bin/sh")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    r = subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "pior"],
                       cwd=repo, capture_output=True, encoding="utf-8", errors="replace")   # Windows: emojis em UTF-8
    assert r.returncode != 0 and "Assistente Aranha" in r.stdout + r.stderr


# ---------------------------------------------------------------- teia
def test_layout_de_molas_fica_dentro_da_caixa():
    pytest.importorskip("customtkinter")
    from spider_analyzer import spring_layout
    pos = spring_layout([(0.1 * k % 0.4 - 0.2, 0.07 * k % 0.4 - 0.2) for k in range(30)], [(0, 1), (1, 2), (2, 0)])
    assert len(pos) == 30 and all(abs(x) <= 0.431 and abs(y) <= 0.411 for x, y in pos)
    assert max(abs(x) for x, _ in pos) > 0.4               # esticado pra ocupar a teia
