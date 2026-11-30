"""
🕷️ Assistente Aranha · modo projeto (uma pasta inteira numa teia só)

Analisa cada arquivo com o analisador da linguagem dele e junta tudo:
  • cada arquivo vira um nó "Arquivo", com as classes e funções dele penduradas
  • `import`, `require`, `#include`, `<link>`, `<script src>` e `@import` que apontam pra outro
    arquivo do projeto viram fios entre os arquivos
  • chamadas pra funções/classes de outro arquivo (que foram importadas) viram fios também
  • bibliotecas de fora e chamadas externas iguais viram um nó só pro projeto todo
  • a nota do projeto é a média das notas, com arquivo maior pesando mais
"""

import os
import re
from collections import defaultdict

from aranha_core import (CONTAINER_TYPES, SEVERITY_RANK, AnalysisError, filter_issues, grade_for,
                         is_minified, language_of, load_config, path_ignored, SKIP_DIRS)
from aranha_engine import create_analyzer

MAX_FILES = 500
PROJECT_LABELS = {"module": ("Arquivos", "Arquivo"), "class": ("Classes", "Classe"),
                  "function": ("Funções", "Função"), "import": ("Bibliotecas", "Biblioteca"),
                  "call": ("Chamadas externas", "Chamada externa")}
JS_EXTS = ("", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", "/index.js", "/index.ts", "/index.jsx", "/index.tsx")


def list_project_files(folder, config):
    """Arquivos de código da pasta (pulando venv, node_modules, build, minificados e o que o .aranha.json mandar)."""
    found = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                         and not path_ignored(os.path.join(root, d), config))
        for f in sorted(files):
            path = os.path.join(root, f)
            if language_of(f) and not is_minified(f) and not path_ignored(path, config):
                found.append(path)
    return found


class ProjectAnalyzer:
    """Junta a análise de todos os arquivos de uma pasta. Fala a mesma "língua" de um analisador comum."""

    language = "project"
    labels = PROJECT_LABELS

    def __init__(self, folder, intensity=5, config=None, only=None):
        self.filepath = self.folder = os.path.abspath(folder)
        self.config = load_config(self.folder) if config is None else config
        self.intensity = int(self.config.get("rigor", intensity)) if str(self.config.get("rigor", "")).isdigit() \
            else intensity
        self.paths = list_project_files(self.folder, self.config)
        if only is not None:                       # modo Git: só os arquivos alterados
            wanted = {os.path.normcase(os.path.abspath(p)) for p in only}
            self.paths = [p for p in self.paths if os.path.normcase(os.path.abspath(p)) in wanted]
            if not self.paths:
                raise AnalysisError("Nenhum arquivo de código mudou desde o último commit. 🎉")
        self.truncated = max(0, len(self.paths) - MAX_FILES)
        self.paths = self.paths[:MAX_FILES]
        if not self.paths:
            raise AnalysisError("Não achei nenhum arquivo de código que eu saiba ler nessa pasta.")
        self.nodes, self.connections, self.all_issues, self.issues = [], [], [], []
        self.sources, self.files, self.errors = {}, [], []
        self.score, self.grade = 100, "A"
        self.ignored_count = self.parse_errors = self.disabled_count = 0
        self.lines = []
        self.max_complexity = max(4, 15 - self.intensity)
        self._link_set = set()

    @property
    def language_name(self):
        langs = {f["language"] for f in self.files}
        return f"Projeto · {len(self.files)} arquivo(s) · {len(langs)} linguagem(ns)"

    def rel(self, path):
        return os.path.relpath(path, self.folder).replace("\\", "/")

    def lines_for(self, rel):
        return self.sources.get(rel, [])

    def link(self, src, dst, kind):
        if src and dst and src != dst and (src, dst) not in self._link_set:
            self._link_set.add((src, dst))
            self.connections.append({"from": src, "to": dst, "type": kind})

    # ---------------------------------------------------------- análise
    def scan(self, focus="Todos", progress=None, cancelled=None):
        analyzed = []
        for k, path in enumerate(self.paths):
            if cancelled and cancelled():
                raise AnalysisError("Análise cancelada.")
            if progress:
                progress(k, len(self.paths), self.rel(path))
            try:
                a = create_analyzer(path, self.intensity, self.config)
                a.scan("Todos")
            except (AnalysisError, OSError, ValueError, RecursionError) as exc:
                self.errors.append((self.rel(path), str(exc).split("\n")[0]))
                continue
            analyzed.append((path, a))
        if not analyzed:
            raise AnalysisError("Nenhum arquivo da pasta pôde ser analisado.\n\n" +
                                "\n".join(f"{r}: {e}" for r, e in self.errors[:8]))
        self._cross_file_cleanup(analyzed)
        self._merge(analyzed)
        self._compute_score(analyzed)
        self.all_issues.sort(key=lambda i: (SEVERITY_RANK[i["severity"]], i["file"], i["line"]))
        self.issues = filter_issues(self.all_issues, focus)
        return self.nodes, self.issues, self.connections

    def _merge(self, analyzed):
        self.module_of = {}                     # caminho relativo -> id do nó do arquivo
        self.symbols = defaultdict(dict)        # caminho relativo -> {nome completo: id}
        shared = {}                             # nós de biblioteca/chamada externa compartilhados
        pending_imports, pending_calls = [], []
        self.index = {self.rel(p): a for p, a in analyzed}
        self._build_py_index()

        for fi, (path, a) in enumerate(analyzed):
            rel = self.rel(path)
            self.sources[rel] = a.lines
            idmap = {}
            for n in a.nodes:
                if n["type"] in ("import", "call"):
                    continue                    # decididos depois (podem virar fio pra outro arquivo)
                new = dict(n, id=f"{fi}:{n['id']}", file=rel)
                if n["type"] == "module":
                    new["name"] = rel
                    self.module_of[rel] = new["id"]
                else:
                    self.symbols[rel][n["name"]] = new["id"]
                idmap[n["id"]] = new["id"]
                self.nodes.append(new)
            ext = {n["id"]: n for n in a.nodes if n["type"] in ("import", "call")}
            for c in a.connections:
                src = idmap.get(c["from"])
                if c["to"] in ext:
                    target = ext[c["to"]]
                    (pending_imports if target["type"] == "import" else pending_calls).append(
                        (rel, a, src, target["name"], target["line"]))
                elif src and c["to"] in idmap:
                    self.link(src, idmap[c["to"]], c["type"])
            self._collect_issues(a, rel, path, idmap)
            self.files.append({"file": rel, "path": path, "language": a.language_name, "grade": a.grade,
                               "score": a.score, "lines": len(a.lines), "node": self.module_of[rel],
                               "counts": {s: sum(i["severity"] == s for i in a.all_issues) for s in SEVERITY_RANK}})
            self.ignored_count += a.ignored_count
            self.parse_errors += getattr(a, "parse_errors", 0)
            self.disabled_count += getattr(a, "disabled_count", 0)

        self._class_index()
        self.file_imports = defaultdict(list)
        for rel, a, src, name, line in pending_imports:
            self.file_imports[rel].append(name)
        for rel, a, src, name, line in pending_imports:
            subs = [self._py_submodule(m, sym, rel) for _, m, sym in getattr(a, "import_map", [])
                    if m == name] if a.language == "python" else []
            subs = [x for x in subs if x]
            if subs:                       # importou módulos de dentro do pacote: liga direto neles
                for sub in subs:
                    self.link(src, self.module_of[sub], "imports")
                continue
            target = self.resolve_module(name, rel, a.language)
            if target:
                self.link(src, self.module_of[target], "imports")
            else:
                self.link(src, self._shared(shared, "import", name, line), "imports")
        for rel, a, src, name, line in pending_calls:
            target = self.resolve_call(name, rel, a)
            if target:
                self.link(src, target, "calls")
            else:
                self.link(src, self._shared(shared, "call", name, line), "calls")

    @staticmethod
    def _names_used(a):
        names = set(getattr(a, "_used_names", ())) | set(getattr(a, "_used_attrs", ()))
        return names | set(getattr(a, "used_names", {}).keys())

    def _cross_file_cleanup(self, analyzed):
        """Função 'sem uso' que outro arquivo usa não é código morto: tira o aviso e refaz a nota."""
        used = [self._names_used(a) for _, a in analyzed]
        for k, (_, a) in enumerate(analyzed):
            others = set().union(*(u for j, u in enumerate(used) if j != k)) if len(used) > 1 else set()
            dead = [i for i in a.issues if i.get("rule") == "dead_code"]
            keep = []
            for i in dead:
                name = re.search(r"`([^`]+)`", i["msg"])
                simple = name.group(1).rsplit(".", 1)[-1] if name else ""
                if simple not in others:
                    keep.append(i)
            if len(keep) != len(dead):
                drop = {id(i) for i in dead} - {id(i) for i in keep}
                a.issues = [i for i in a.issues if id(i) not in drop]
                a.all_issues = [i for i in a.all_issues if id(i) not in drop]
                a._compute_score()

    def _shared(self, shared, kind, name, line):
        key = (kind, name)
        if key not in shared:
            shared[key] = f"x:{len(shared)}"
            self.nodes.append({"id": shared[key], "name": name, "type": kind, "line": line})
        return shared[key]

    def _collect_issues(self, a, rel, path, idmap):
        containers = sorted((n for n in a.nodes if n["type"] in CONTAINER_TYPES),
                            key=lambda n: n.get("end", n["line"]) - n["line"])
        for iss in a.all_issues:
            owner = next((n for n in containers if n["line"] <= iss["line"] <= n.get("end", n["line"])), None)
            self.all_issues.append(dict(iss, file=rel, path=path, node=idmap.get(owner["id"]) if owner else None))

    def _compute_score(self, analyzed):
        total = sum(max(len(a.lines), 1) for _, a in analyzed)
        self.score = round(sum(a.score * max(len(a.lines), 1) for _, a in analyzed) / total)
        self.grade = grade_for(self.score)

    # ---------------------------------------------------------- resolução de imports
    def _build_py_index(self):
        """Mapa nome.pontilhado -> arquivo .py (inclusive pelos finais do caminho, pra layout com src/)."""
        self.py_index, counts = {}, defaultdict(int)
        full = {}
        for rel in self.index:
            if not rel.endswith((".py", ".pyw")):
                continue
            parts = [os.path.basename(self.folder)] + rel.rsplit(".", 1)[0].split("/")   # a pasta aberta pode ser o pacote
            if parts[-1] == "__init__":
                parts = parts[:-1]
            if parts:
                full[rel] = parts
                for k in range(len(parts)):
                    counts[".".join(parts[k:])] += 1
        for rel, parts in full.items():
            for k in range(len(parts)):
                dotted = ".".join(parts[k:])
                if k == 0 or counts[dotted] == 1:
                    self.py_index.setdefault(dotted, rel)

    def resolve_module(self, name, rel, language):
        """Caminho relativo do arquivo do projeto que esse import aponta (ou None se for de fora)."""
        here = os.path.dirname(rel)
        if language == "python":
            return self._resolve_py(name, rel)
        name = re.sub(r"[?#].*$", "", name.strip())
        if re.match(r"^([a-z]+:)?//", name):
            return None
        candidates = []
        if language in ("javascript", "typescript", "tsx"):
            if name.startswith((".", "/")):
                base = os.path.normpath(os.path.join(here, name)).replace("\\", "/")
                candidates = [base + e for e in JS_EXTS]
        elif language in ("c", "cpp"):
            candidates = [os.path.normpath(os.path.join(here, name)).replace("\\", "/"), name]
            candidates += [r for r in self.index if os.path.basename(r) == os.path.basename(name)]
        elif language in ("java", "kotlin"):
            base = re.sub(r"\s+as\s+\w+$", "", name).replace(".", "/")
            candidates = [r for r in self.index if r.endswith((base + ".java", base + ".kt"))]
            if not candidates and "/" in base:                      # import de função: pacote/Arquivo.kt
                folder = base.rsplit("/", 1)[0]
                candidates = [r for r in self.index if r.endswith(".kt") and os.path.dirname(r).endswith(folder)]
        elif language == "go":
            candidates = sorted(r for r in self.index if r.endswith(".go") and r != rel
                                and (os.path.dirname(r) == name or os.path.dirname(r).endswith("/" + name)
                                     or (name.count("/") and os.path.dirname(r).endswith(name.split("/", 1)[1]))))
        elif language == "rust" and name.startswith("mod "):
            mod = name[4:]
            candidates = [os.path.normpath(os.path.join(here, mod + ".rs")).replace("\\", "/"),
                          os.path.normpath(os.path.join(here, mod, "mod.rs")).replace("\\", "/")]
        elif language in ("php", "ruby"):
            ext = ".rb" if language == "ruby" else ""
            target = name if name.endswith((".php", ".rb", ".inc")) else name + ext
            candidates = [os.path.normpath(os.path.join(here, target)).replace("\\", "/"),
                          os.path.normpath(os.path.join("lib", target)).replace("\\", "/"), target]
        elif language in ("html", "css"):
            if name.startswith("/"):
                candidates = [name.lstrip("/")]
            else:
                candidates = [os.path.normpath(os.path.join(here, name)).replace("\\", "/")]
        return next((c for c in candidates if c in self.index and c != rel), None)

    def _resolve_py(self, name, rel):
        level = len(name) - len(name.lstrip("."))
        rest = name.lstrip(".")
        if level:
            base = rel.split("/")[:-1]
            if level > 1:
                base = base[:-(level - 1)] if level - 1 <= len(base) else []
            parts = base + (rest.split(".") if rest else [])
            for cand in ("/".join(parts) + ".py", "/".join(parts + ["__init__.py"])):
                if cand in self.index:
                    return cand
            return None
        hit = self.py_index.get(rest)
        return hit if hit != rel else None

    def _py_submodule(self, module, symbol, rel):
        if not symbol:
            return None
        full = module + symbol if module.endswith(".") else f"{module}.{symbol}"
        return self._resolve_py(full, rel)

    # ---------------------------------------------------------- resolução de chamadas
    def _class_index(self):
        """Classes (e funções de C/C++) com nome único no projeto: dá pra achar pelo nome."""
        types = {n["id"]: n["type"] for n in self.nodes}
        by_name = defaultdict(list)
        for rel, syms in self.symbols.items():
            lang = self.index[rel].language
            for qual, nid in syms.items():
                if types.get(nid) == "class" or (lang in ("c", "cpp") and "." not in qual):
                    by_name[qual.rsplit(".", 1)[-1]].append((rel, nid))
        self.unique = {k: v[0] for k, v in by_name.items() if len(v) == 1}

    def _package_files(self, rel, language, alias):
        """Arquivos do pacote/módulo que o nome `alias` representa nesse arquivo."""
        out = []
        for name in self.file_imports.get(rel, []):
            short = name[4:] if name.startswith("mod ") else name.rstrip("/").rsplit("/", 1)[-1]
            if short != alias:
                continue
            first = self.resolve_module(name, rel, language)
            if first and language == "go":
                folder = os.path.dirname(first)
                out += [r for r in self.index if r.endswith(".go") and os.path.dirname(r) == folder]
            elif first:
                out.append(first)
        return out

    def _symbol(self, rel, symbol):
        syms = self.symbols.get(rel, {})
        return syms.get(symbol) or (self.module_of.get(rel) if symbol in (None, "*", "default") else None)

    def resolve_call(self, name, rel, a):
        is_new = name.startswith("new ")
        call = name[4:] if is_new else name
        for local, module, symbol in getattr(a, "import_map", []):
            sub = self._py_submodule(module, symbol, rel) if a.language == "python" else None
            if sub:                       # `from pacote import modulo` → modulo.func()
                target_file, symbol = sub, None
            else:
                target_file = self.resolve_module(module, rel, a.language)
            if not target_file:
                continue
            if call == local:
                if symbol in (None, "*", "default"):
                    syms = self.symbols.get(target_file, {})
                    return syms.get(local) or self.module_of.get(target_file)
                return self._symbol(target_file, symbol)
            if call.startswith(local + ".") and symbol in (None, "*", "default"):
                return self._symbol(target_file, call[len(local) + 1:]) or self.module_of.get(target_file)
        head = call.split(".")[0]
        if a.language in ("go", "rust") and "." in call:          # util.Salvar() / calc::somar()
            tail = call.split(".", 1)[1]
            for target in self._package_files(rel, a.language, head):
                found = self.symbols.get(target, {}).get(tail)
                if found:
                    return found
        hit = self.unique.get(call) or self.unique.get(head)
        if hit and hit[0] != rel and a.language != "python":
            if "." in call:
                return self.symbols[hit[0]].get(call) or hit[1]
            return hit[1]
        return None
