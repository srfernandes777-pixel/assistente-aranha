"""
🕷️ Assistente Aranha · analisador de Python

Lê a árvore de sintaxe (AST) do arquivo sem executar nada e monta a teia:
classes, funções, imports e chamadas, com os avisos de qualidade, segurança e performance.
"""

import ast
import io
import os
import tokenize

from aranha_core import SECRET_RE, SYNTAX_ERROR, AnalysisError, BaseAnalyzer, looks_secret

# Nomes nativos que viram armadilha quando alguém usa como variável/função
SHADOWABLE = {"list", "dict", "str", "int", "float", "set", "tuple", "bytes", "input", "type",
              "max", "min", "sum", "len", "map", "filter", "open", "range", "object", "all",
              "any", "next", "iter", "format", "hash", "print", "dir", "vars", "sorted", "zip",
              "round", "abs", "id"}


class SpiderAnalyzer(BaseAnalyzer, ast.NodeVisitor):
    """Motor de análise estrutural do arquivo Python (não depende de interface)."""

    language = "python"
    DANGEROUS = {"eval", "exec", "compile", "__import__"}
    # subprocess.* só é perigoso com shell=True, que é checado à parte em _check_call
    RISKY_CALLS = {"os.system", "os.popen", "pickle.load", "pickle.loads",
                   "marshal.loads", "yaml.load"}
    WEAK_HASHES = {"hashlib.md5", "hashlib.sha1"}
    HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "request"}
    BRANCHES = tuple(t for t in (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler,
                                 ast.IfExp, getattr(ast, "match_case", None)) if t)
    NESTED_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
    DEF_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    JUMPS = {ast.Return: "return", ast.Raise: "raise", ast.Continue: "continue", ast.Break: "break"}

    def __init__(self, filepath, intensity=5, config=None):
        super().__init__(filepath, intensity, config)
        try:
            self.tree = ast.parse(self.code, filename=filepath)
        except SyntaxError as exc:
            line = exc.lineno or 0
            text = (exc.text or "").rstrip("\n")
            msg = SYNTAX_ERROR.format(line=line, msg=exc.msg)
            if text.strip():
                col = max((exc.offset or 1) - 1 - (len(text) - len(text.lstrip())), 0)
                msg += f"\n\n    {text.strip()}\n    {' ' * col}^"
            raise AnalysisError(msg) from exc

        self.scope = []
        self._calls = []            # (quem chama, nome chamado, linha), resolvido no fim
        self._external = {}         # nome de chamada externa -> id do nó (um só pro arquivo todo)
        self._imports = {}          # módulo -> id do nó
        self._imported = []         # (nome local, linha, nome mostrado)
        self.import_map = []        # (nome usado no código, módulo, símbolo) — pro modo projeto
        self._used_names, self._used_attrs = set(), set()
        self._loop_depth = 0
        self._list_vars = set()
        self.current_node = self.root_id   # o que está no topo do arquivo pendura no nó "Módulo"


    @staticmethod
    def _dotted(node):
        """Nome pontilhado de uma chamada: foo, os.path.join, self.x.run, …"""
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            base = SpiderAnalyzer._dotted(node.value)
            return f"{base or '…'}.{node.attr}"
        return None

    @staticmethod
    def _const_int(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return node.value
        if (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)
                and isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, int)):
            return -node.operand.value
        return None

    def _check_secret(self, name, value, line):
        if (name and SECRET_RE.search(name) and isinstance(value, ast.Constant)
                and isinstance(value.value, str) and looks_secret(value.value)):
            self.issue("Segurança", "média", line, "secret", name=name)

    def _shadow(self, name, line):
        if name in SHADOWABLE and self.intensity >= 3:
            self.issue("Qualidade", "baixa", line, "shadow_builtin", name=name)

    def generic_visit(self, node):
        """Além de descer na árvore, olha os blocos de código: código inalcançável e redefinições."""
        for field in ("body", "orelse", "finalbody"):
            stmts = getattr(node, field, None)
            if isinstance(stmts, list) and stmts and isinstance(stmts[0], ast.stmt):
                self._check_block(stmts, field == "body" and isinstance(node, (ast.Module,) + self.DEF_TYPES))
        super().generic_visit(node)

    def _check_block(self, stmts, check_redefined):
        for prev, nxt in zip(stmts, stmts[1:]):
            kind = self.JUMPS.get(type(prev))
            if kind:
                self.issue("Qualidade", "média", nxt.lineno, "unreachable", name=kind)
                break
        if not check_redefined:
            return
        seen = {}
        for s in stmts:     # só o nível direto do bloco: `if/else` com def nos dois lados é legítimo
            if isinstance(s, self.DEF_TYPES):
                if s.name in seen and not s.decorator_list:
                    self.issue("Qualidade", "média", s.lineno, "redefined", name=s.name, n=seen[s.name])
                seen[s.name] = s.lineno

    def _complexity(self, fn):
        """Complexidade ciclomática da função, sem contar funções internas duas vezes."""
        total, stack = 1, list(ast.iter_child_nodes(fn))
        while stack:
            n = stack.pop()
            if isinstance(n, self.NESTED_SCOPES):
                continue
            if isinstance(n, self.BRANCHES):
                total += 1
            elif isinstance(n, ast.BoolOp):
                total += len(n.values) - 1
            elif isinstance(n, ast.comprehension):
                total += 1 + len(n.ifs)
            stack.extend(ast.iter_child_nodes(n))
        return total

    # ---------------------------------------------------------- visitantes
    def visit_ClassDef(self, node):
        qual = ".".join(self.scope + [node.name])
        cid = self.add_node(qual, "class", node.lineno, end=node.end_lineno)
        self.link(self.current_node, cid, "contains")
        if not ast.get_docstring(node):
            self.issue("Arquitetura", "baixa", node.lineno, "class_no_doc", name=qual)
        methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        if len(methods) > self.max_methods:
            self.issue("Arquitetura", "média", node.lineno, "class_big", name=qual, n=len(methods))
        self._enter(cid, node.name, node)

    def visit_FunctionDef(self, node):
        name = ".".join(self.scope + [node.name])
        complexity = self._complexity(node)
        fid = self.add_node(name, "function", node.lineno, end=node.end_lineno,
                            complexity=complexity, decorated=bool(node.decorator_list))
        self.link(self.current_node, fid, "contains")

        if complexity >= self.max_complexity:
            sev = "alta" if complexity >= self.max_complexity * 1.5 else "média"
            self.issue("Qualidade", sev, node.lineno, "complex", name=name, n=complexity)

        length = node.end_lineno - node.lineno
        if length > self.max_lines:
            self.issue("Qualidade", "média", node.lineno, "long_func", name=name, n=length)
        if not self.current_node.startswith("class_"):
            self._shadow(node.name, node.lineno)     # método chamado `format` numa classe é normal

        a = node.args
        n_args = len(a.posonlyargs) + len(a.args) + len(a.kwonlyargs)
        first = (a.posonlyargs + a.args)[:1]
        if first and first[0].arg in ("self", "cls"):
            n_args -= 1
        if n_args > self.max_args:
            self.issue("Arquitetura", "baixa", node.lineno, "many_args", name=name, n=n_args)

        for d in a.defaults + a.kw_defaults:
            if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                self.issue("Qualidade", "média", node.lineno, "mutable_default", name=name)

        if self.intensity >= 6 and not ast.get_docstring(node) and not node.name.startswith("_"):
            self.issue("Qualidade", "baixa", node.lineno, "no_doc", name=name)
        self._enter(fid, node.name, node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def _enter(self, node_id, name, node):
        saved = (self.current_node, self._loop_depth, self._list_vars)
        self.current_node, self._loop_depth, self._list_vars = node_id, 0, set()
        self.scope.append(name)
        self.generic_visit(node)
        self.scope.pop()
        self.current_node, self._loop_depth, self._list_vars = saved

    def _import(self, module, line):
        if module not in self._imports:
            self._imports[module] = self.add_node(module, "import", line)
        self.link(self.current_node, self._imports[module], "imports")

    def visit_Import(self, node):
        for alias in node.names:
            self._import(alias.name, node.lineno)
            bound = alias.asname or alias.name.split(".")[0]
            shown = f"{alias.name} as {alias.asname}" if alias.asname else alias.name
            self._imported.append((bound, node.lineno, shown))
            self.import_map.append((alias.asname or alias.name, alias.name, None))

    def visit_ImportFrom(self, node):
        module = "." * node.level + (node.module or "")
        self._import(module or "import relativo", node.lineno)
        for alias in node.names:
            if alias.name == "*":
                self.issue("Qualidade", "média", node.lineno, "star_import", name=module)
            elif node.module != "__future__":
                self._imported.append((alias.asname or alias.name, node.lineno, f"{module}.{alias.name}"))
                self.import_map.append((alias.asname or alias.name, module, alias.name))

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self._used_names.add(node.id)
        elif isinstance(node.ctx, ast.Store) and not self.current_node.startswith("class_"):
            self._shadow(node.id, node.lineno)

    def visit_arg(self, node):
        if self.intensity >= 5:
            self._shadow(node.arg, node.lineno)
        self.generic_visit(node)

    def visit_Attribute(self, node):
        self._used_attrs.add(node.attr)
        self.generic_visit(node)

    def visit_Call(self, node):
        name = self._dotted(node.func)
        if name:
            self._calls.append((self.current_node, name, node.lineno))
            self._check_call(name, node)
        self.generic_visit(node)

    @staticmethod
    def _is_const(node, value):
        return isinstance(node, ast.Constant) and node.value is value

    @staticmethod
    def _needs_encoding(name, node, kws):
        """True se é open()/read_text()/write_text() em modo texto e sem encoding."""
        if name.endswith(".read_text"):
            return not node.args
        if name.endswith(".write_text"):
            return len(node.args) <= 1
        if name not in ("open", "io.open") or len(node.args) > 3:   # 4º argumento = encoding
            return False
        mode = node.args[1] if len(node.args) > 1 else kws.get("mode", ast.Constant("r"))
        # modo calculado não dá pra saber; modo binário não usa encoding
        return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" not in mode.value

    def _check_open(self, name, node, kws):
        if "encoding" in kws or any(k.arg is None for k in node.keywords):
            return
        if self._needs_encoding(name, node, kws):
            self.issue("Qualidade", "baixa", node.lineno, "open_encoding", name=name.rsplit(".", 1)[-1] + "()")

    def _check_risky(self, name, node, kws):
        """eval/exec, pickle, os.system, hash fraco… (yaml.load com SafeLoader passa)."""
        line = node.lineno
        if name in self.DANGEROUS:
            self.issue("Segurança", "alta", line, "dangerous", name=name)
        elif name in self.RISKY_CALLS:
            loader = kws.get("Loader") or (node.args[1] if len(node.args) > 1 else None)
            if not (name == "yaml.load" and "Safe" in (self._dotted(loader) or "")):
                self.issue("Segurança", "alta", line, "risky_call", name=name)
        if name in self.WEAK_HASHES:
            self.issue("Segurança", "baixa", line, "weak_hash", name=name)

    def _check_flags(self, name, node, kws):
        """shell=True, verify=False e requests sem timeout."""
        line = node.lineno
        if self._is_const(kws.get("shell"), True):
            self.issue("Segurança", "alta", line, "shell_true", name=name)
        if self._is_const(kws.get("verify"), False):
            self.issue("Segurança", "média", line, "verify_false", name=name)
        head, _, tail = name.partition(".")
        if (head == "requests" and tail in self.HTTP_METHODS and "timeout" not in kws
                and all(k.arg is not None for k in node.keywords)):
            self.issue("Segurança", "média", line, "no_timeout", name=name)

    def _check_call(self, name, node):
        kws = {k.arg: k.value for k in node.keywords if k.arg}
        self._check_risky(name, node, kws)
        self._check_flags(name, node, kws)
        self._check_open(name, node, kws)
        for arg, value in kws.items():
            self._check_secret(arg, value, node.lineno)
        if name == "re.compile" and self._loop_depth:
            self.issue("Performance", "baixa", node.lineno, "re_compile")

    def visit_ExceptHandler(self, node):
        if node.type is None:
            self.issue("Qualidade", "média", node.lineno, "bare_except")
        if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            self.issue("Qualidade", "média", node.lineno, "swallow")
        self.generic_visit(node)

    def visit_Global(self, node):
        self.issue("Arquitetura", "baixa", node.lineno, "global", name=", ".join(node.names))

    def visit_Assert(self, node):
        if self.intensity >= 7:
            self.issue("Segurança", "baixa", node.lineno, "assert_o")
        self.generic_visit(node)

    def visit_Assign(self, node):
        value = node.value
        for target in node.targets:
            tname = (target.id if isinstance(target, ast.Name)
                     else target.attr if isinstance(target, ast.Attribute) else None)
            if not tname:
                continue
            self._check_secret(tname, value, node.lineno)
            if isinstance(target, ast.Name):
                is_list = isinstance(value, (ast.List, ast.ListComp)) or (
                    isinstance(value, ast.Call) and self._dotted(value.func) == "list")
                (self._list_vars.add if is_list else self._list_vars.discard)(tname)
            if tname == "__all__" and isinstance(value, (ast.List, ast.Tuple)):
                self._used_names.update(e.value for e in value.elts
                                        if isinstance(e, ast.Constant) and isinstance(e.value, str))
        self.generic_visit(node)

    def visit_AnnAssign(self, node):     # token: str = "..."
        t = node.target
        tname = t.id if isinstance(t, ast.Name) else t.attr if isinstance(t, ast.Attribute) else None
        self._check_secret(tname, node.value, node.lineno)
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        v = node.value
        if (self._loop_depth and isinstance(node.op, ast.Add) and isinstance(node.target, ast.Name)
                and (isinstance(v, ast.JoinedStr)
                     or (isinstance(v, ast.Constant) and isinstance(v.value, str)))):
            self.issue("Performance", "baixa", node.lineno, "str_concat")
        self.generic_visit(node)

    def visit_Compare(self, node):
        for op, right in zip(node.ops, node.comparators):
            if (isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(right, ast.Constant)
                    and right.value is None):
                self.issue("Qualidade", "baixa", node.lineno, "eq_none")
            if (isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(right, ast.Constant)
                    and (right.value is True or right.value is False)):
                self.issue("Qualidade", "baixa", node.lineno, "eq_bool", name=repr(right.value))
            if (self._loop_depth and isinstance(op, (ast.In, ast.NotIn))
                    and isinstance(right, ast.Name) and right.id in self._list_vars):
                self.issue("Performance", "média", node.lineno, "in_list", name=right.id)
        self.generic_visit(node)

    def visit_Subscript(self, node):
        v = node.value
        if (isinstance(v, ast.Call) and self._dotted(v.func) == "sorted"
                and not any(k.arg == "reverse" for k in v.keywords)
                and self._const_int(node.slice) in (0, -1)):
            first = self._const_int(node.slice) == 0
            self.issue("Performance", "baixa", node.lineno, "sorted_first",
                       idx=self._const_int(node.slice), what="menor" if first else "maior",
                       fn="min" if first else "max")
        self.generic_visit(node)

    def _visit_loop(self, node):
        self._loop_depth += 1
        if self._loop_depth >= (2 if self.intensity >= 4 else 3):
            sev = "média" if self._loop_depth >= 3 else "baixa"
            self.issue("Performance", sev, node.lineno, "nested_loop", n=self._loop_depth)
        self.generic_visit(node)
        self._loop_depth -= 1

    visit_For = visit_AsyncFor = visit_While = _visit_loop

    # ---------------------------------------------------------- pós-processamento
    @staticmethod
    def _find_internal(caller_name, call, qual):
        """Tenta achar, dentro do próprio arquivo, a função/classe que a chamada aponta."""
        parts = caller_name.split(".") if caller_name else []
        prefixes = [".".join(parts[:k]) for k in range(len(parts) - 1, 0, -1)]
        head, _, tail = call.partition(".")
        if tail and head in ("self", "cls"):
            return next((qual[f"{p}.{tail}"] for p in prefixes if f"{p}.{tail}" in qual), None)
        if not tail:
            for p in prefixes:
                if f"{p}.{call}" in qual:
                    return qual[f"{p}.{call}"]
        return qual.get(call)

    def _resolve_calls(self):
        """Chamadas pra dentro do arquivo viram conexões; o resto vira um nó de chamada externa."""
        qual = {n["name"]: n["id"] for n in self.nodes if n["type"] in ("function", "class")}
        names = {n["id"]: n["name"] for n in self.nodes if n["type"] in ("function", "class")}
        for caller, name, line in self._calls:
            target = self._find_internal(names.get(caller, ""), name, qual)
            if target is None:
                if name not in self._external:
                    self._external[name] = self.add_node(name, "call", line)
                target = self._external[name]
            self.link(caller, target, "calls")

    def _check_unused(self):
        reexport = os.path.basename(self.filepath) == "__init__.py"     # __init__ costuma reexportar nomes
        for bound, line, shown in ([] if reexport else self._imported):
            if bound not in self._used_names:
                self.issue("Qualidade", "baixa", line, "unused_import", name=shown)
        if self.intensity < 4:
            return
        used = self._used_names | self._used_attrs
        for n in self.nodes:
            if n["type"] != "function":
                continue
            simple = n["name"].rsplit(".", 1)[-1]
            if (simple in used or simple.startswith("__") or simple == "main"
                    or simple.startswith(("test", "visit_")) or n.get("decorated")):
                continue
            self.issue("Arquitetura", "baixa", n["line"], "dead_code", name=n["name"])

    def _scan_comments(self):
        try:
            for tok in tokenize.generate_tokens(io.StringIO(self.code).readline):
                if tok.type == tokenize.COMMENT:
                    self.comment(tok.string, tok.start[0])
        except (tokenize.TokenError, IndentationError):
            pass

    def _analyze(self):
        self._scan_comments()
        self.visit(self.tree)
        self._resolve_calls()
        self._check_unused()
