"""
🕷️ Assistente Aranha · analisadores de outras linguagens

JavaScript, TypeScript, Java, C#, C e C++ são lidos com o tree-sitter (a mesma tecnologia
que editores como o VS Code e o Neovim usam pra entender código). HTML e CSS ganham
analisadores próprios, porque lá não existe "função" ou "classe" do jeito tradicional.

Cada linguagem é descrita por um `Spec`: quais tipos de nó da árvore são classe, função,
import, chamada, desvio (if/for/…) e assim por diante. O `CodeWalker` percorre a árvore
usando essa descrição e preenche a teia + os avisos no analisador.
"""

import importlib
import os
import re
from collections import Counter, defaultdict, namedtuple

import aranha_rules as rules
from aranha_core import (LANGUAGES, MISSING_ENGINE, SECRET_RE, AnalysisError, BaseAnalyzer,
                         looks_secret)

try:
    import tree_sitter as _ts
except ImportError:          # sem tree-sitter o Python continua funcionando normalmente
    _ts = None


# ====================================================================
#  Carregamento das gramáticas (só quando precisa)
# ====================================================================
GRAMMARS = {   # chave -> (pacote, função que devolve a gramática)
    "javascript": ("tree_sitter_javascript", "language"), "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx": ("tree_sitter_typescript", "language_tsx"), "java": ("tree_sitter_java", "language"),
    "csharp": ("tree_sitter_c_sharp", "language"), "c": ("tree_sitter_c", "language"),
    "cpp": ("tree_sitter_cpp", "language"), "html": ("tree_sitter_html", "language"),
    "css": ("tree_sitter_css", "language"), "go": ("tree_sitter_go", "language"),
    "php": ("tree_sitter_php", "language_php"), "kotlin": ("tree_sitter_kotlin", "language"),
    "rust": ("tree_sitter_rust", "language"), "ruby": ("tree_sitter_ruby", "language"),
}


def _grammar(key):
    """Importa a gramática só quando precisa (o .spec do PyInstaller inclui todas no executável)."""
    package, func = GRAMMARS[key]
    return getattr(importlib.import_module(package), func)()


_LANG_CACHE = {}


def parse(key, src):
    """Devolve a árvore de sintaxe de `src` (bytes) na linguagem `key`."""
    name = LANGUAGES.get(key, (key,))[0]
    if _ts is None:
        raise AnalysisError(MISSING_ENGINE.format(lang=name))
    if key not in _LANG_CACHE:
        try:
            _LANG_CACHE[key] = _ts.Language(_grammar(key))
        except ImportError as exc:
            raise AnalysisError(MISSING_ENGINE.format(lang=name)) from exc
    return _ts.Parser(_LANG_CACHE[key]).parse(src)


def engines_available():
    """Quais linguagens extras dá pra analisar nessa instalação."""
    ok = []
    for key in GRAMMARS:
        try:
            if _ts is not None:
                _grammar(key)
                ok.append(key)
        except ImportError:
            pass
    return ok


# ====================================================================
#  Descrição de cada linguagem
# ====================================================================
class Spec:
    classes = functions = anon_functions = imports = calls = news = frozenset()
    branches = loops = blocks = catches = strings = declarators = debug_calls = frozenset()
    body_types = scopes = frozenset()      # corpo sem campo "body" (Kotlin) / escopo tipo `impl` do Rust
    jumps = {}
    self_names = frozenset({"this"})

    def __init__(self, key, **kw):
        self.key = key
        for k, v in kw.items():
            setattr(self, k, frozenset(v) if isinstance(v, (set, list, tuple)) else v)


_JS_COMMON = dict(
    classes={"class_declaration", "class", "abstract_class_declaration", "interface_declaration",
             "enum_declaration"},
    functions={"function_declaration", "generator_function_declaration", "method_definition"},
    anon_functions={"arrow_function", "function_expression", "function", "generator_function"},
    imports={"import_statement"},
    calls={"call_expression"},
    news={"new_expression"},
    branches={"if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement",
              "switch_case", "catch_clause", "ternary_expression"},
    loops={"for_statement", "for_in_statement", "while_statement", "do_statement"},
    blocks={"statement_block", "program"},
    catches={"catch_clause"},
    jumps={"return_statement": "return", "throw_statement": "throw",
           "break_statement": "break", "continue_statement": "continue"},
    strings={"string", "template_string"},
    declarators={"variable_declarator", "assignment_expression", "pair", "public_field_definition",
                 "field_definition"},
    debug_calls={"console.log", "console.debug", "console.info", "console.trace", "console.dir"},
)

SPECS = {
    "javascript": Spec("javascript", **_JS_COMMON),
    "typescript": Spec("typescript", **_JS_COMMON),
    "tsx": Spec("tsx", **_JS_COMMON),
    "java": Spec(
        "java",
        classes={"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"},
        functions={"method_declaration", "constructor_declaration"},
        imports={"import_declaration"},
        calls={"method_invocation"},
        news={"object_creation_expression"},
        branches={"if_statement", "for_statement", "enhanced_for_statement", "while_statement",
                  "do_statement", "catch_clause", "switch_label", "ternary_expression"},
        loops={"for_statement", "enhanced_for_statement", "while_statement", "do_statement"},
        blocks={"block", "constructor_body"},
        catches={"catch_clause"},
        jumps={"return_statement": "return", "throw_statement": "throw",
               "break_statement": "break", "continue_statement": "continue"},
        strings={"string_literal"},
        declarators={"variable_declarator", "assignment_expression"},
        debug_calls={"System.out.println", "System.out.print", "System.out.printf",
                     "System.err.println", "….printStackTrace", "e.printStackTrace"},
    ),
    "csharp": Spec(
        "csharp",
        classes={"class_declaration", "interface_declaration", "struct_declaration",
                 "record_declaration", "enum_declaration"},
        functions={"method_declaration", "constructor_declaration", "local_function_statement"},
        imports={"using_directive"},
        calls={"invocation_expression"},
        news={"object_creation_expression"},
        branches={"if_statement", "for_statement", "foreach_statement", "while_statement", "do_statement",
                  "catch_clause", "switch_section", "conditional_expression", "switch_expression_arm"},
        loops={"for_statement", "foreach_statement", "while_statement", "do_statement"},
        blocks={"block"},
        catches={"catch_clause"},
        jumps={"return_statement": "return", "throw_statement": "throw",
               "break_statement": "break", "continue_statement": "continue"},
        strings={"string_literal", "verbatim_string_literal", "raw_string_literal"},
        declarators={"variable_declarator", "assignment_expression"},
        debug_calls={"Console.WriteLine", "Console.Write"},
        self_names={"this", "base"},
    ),
}
_C_COMMON = dict(
    classes={"struct_specifier", "class_specifier", "union_specifier"},
    functions={"function_definition"},
    imports={"preproc_include"},
    calls={"call_expression"},
    news={"new_expression"},
    branches={"if_statement", "for_statement", "for_range_loop", "while_statement", "do_statement",
              "case_statement", "catch_clause", "conditional_expression"},
    loops={"for_statement", "for_range_loop", "while_statement", "do_statement"},
    blocks={"compound_statement"},
    catches={"catch_clause"},
    jumps={"return_statement": "return", "break_statement": "break",
           "continue_statement": "continue", "goto_statement": "goto"},
    strings={"string_literal", "raw_string_literal"},
    declarators={"init_declarator", "assignment_expression"},
)
SPECS["c"] = Spec("c", **_C_COMMON)
SPECS["cpp"] = Spec("cpp", **_C_COMMON)
SPECS["go"] = Spec(
    "go",
    classes={"type_spec"},
    functions={"function_declaration", "method_declaration"},
    imports={"import_spec"},
    calls={"call_expression"},
    branches={"if_statement", "for_statement", "expression_case", "type_case", "communication_case"},
    loops={"for_statement"},
    blocks={"statement_list"},
    jumps={"return_statement": "return", "break_statement": "break", "continue_statement": "continue",
           "goto_statement": "goto"},
    strings={"interpreted_string_literal", "raw_string_literal"},
    declarators={"var_spec", "const_spec", "short_var_declaration", "assignment_statement"},
    debug_calls={"fmt.Println", "fmt.Printf", "fmt.Print", "println", "print"},
    self_names=set(),
)
SPECS["php"] = Spec(
    "php",
    classes={"class_declaration", "interface_declaration", "trait_declaration", "enum_declaration"},
    functions={"function_definition", "method_declaration"},
    anon_functions={"anonymous_function", "arrow_function"},
    imports={"namespace_use_declaration", "require_expression", "require_once_expression",
             "include_expression", "include_once_expression"},
    calls={"function_call_expression", "member_call_expression", "scoped_call_expression"},
    news={"object_creation_expression"},
    branches={"if_statement", "else_if_clause", "for_statement", "foreach_statement", "while_statement",
              "do_statement", "case_statement", "catch_clause", "conditional_expression", "match_conditional_expression"},
    loops={"for_statement", "foreach_statement", "while_statement", "do_statement"},
    blocks={"compound_statement"},
    catches={"catch_clause"},
    jumps={"return_statement": "return", "break_statement": "break", "continue_statement": "continue"},
    strings={"string", "encapsed_string"},
    declarators={"assignment_expression", "property_element", "const_element"},
    debug_calls={"var_dump", "print_r", "var_export", "dd", "dump"},
    self_names={"$this", "self", "static"},
)
SPECS["kotlin"] = Spec(
    "kotlin",
    classes={"class_declaration", "object_declaration"},
    functions={"function_declaration"},
    imports={"import"},
    calls={"call_expression"},
    branches={"if_expression", "when_entry", "for_statement", "while_statement", "do_while_statement",
              "catch_block"},
    loops={"for_statement", "while_statement", "do_while_statement"},
    blocks={"block", "statements"},
    catches={"catch_block"},
    jumps={"return_expression": "return", "jump_expression": "return/throw"},
    strings={"string_literal"},
    declarators={"property_declaration", "assignment"},
    debug_calls={"println", "print"},
    body_types={"function_body"},
)
SPECS["rust"] = Spec(
    "rust",
    classes={"struct_item", "enum_item", "trait_item", "union_item"},
    functions={"function_item"},
    anon_functions={"closure_expression"},
    imports={"use_declaration", "mod_item"},
    calls={"call_expression"},
    scopes={"impl_item"},
    branches={"if_expression", "match_arm", "for_expression", "while_expression", "loop_expression",
              "if_let_expression", "while_let_expression"},
    loops={"for_expression", "while_expression", "loop_expression", "while_let_expression"},
    blocks={"block"},
    jumps={"return_expression": "return", "break_expression": "break", "continue_expression": "continue"},
    strings={"string_literal", "raw_string_literal"},
    declarators={"let_declaration", "const_item", "static_item"},
    self_names={"self", "Self"},
)
SPECS["ruby"] = Spec(
    "ruby",
    classes={"class", "module"},
    functions={"method", "singleton_method"},
    calls={"call"},
    branches={"if", "unless", "elsif", "while", "until", "for", "when", "rescue", "conditional",
              "if_modifier", "unless_modifier", "while_modifier", "until_modifier"},
    loops={"while", "until", "for", "while_modifier", "until_modifier"},
    blocks={"body_statement"},
    catches={"rescue"},
    jumps={"return": "return", "break": "break", "next": "next"},
    strings={"string"},
    declarators={"assignment"},
    debug_calls={"puts", "p", "pp", "print"},
    self_names={"self"},
)

BOOL_OPS = {"&&", "||", "??", "and", "or"}
DYN_CHILDREN = {"template_substitution", "interpolation", "variable_name", "interpolated_expression",
                "interpolated_identifier", "string_interpolation"}
PARAM_TYPES = {"parameters", "formal_parameters", "parameter_list", "function_value_parameters", "method_parameters"}
SQL_RE = re.compile(r"\b(select|insert|update|delete)\b[\s\S]*\b(from|into|set|where)\b", re.I)

Ctx = namedtuple("Ctx", "container qual cls loop")


def _strip_quotes(s):
    return re.sub(r"""^[@$]*(['"`]{1,3})|(['"`]{1,3})$""", "", s.strip())


# ====================================================================
#  Caminhante genérico (JS/TS/Java/C#/C/C++)
# ====================================================================
class CodeWalker:
    """Percorre a árvore do tree-sitter e preenche nós, conexões e avisos no analisador `an`."""

    def __init__(self, an, spec, src, line_offset=0, root=None):
        self.an, self.spec, self.src = an, spec, src
        self.offset = line_offset
        self.root = root or an.root_id
        self.k = spec.key
        self.is_js = self.k in ("javascript", "typescript", "tsx")
        self.is_c = self.k in ("c", "cpp")


    # ---------------------------------------------------------- utilidades
    def text(self, node):
        return self.src[node.start_byte:node.end_byte].decode("utf-8", "replace") if node else ""

    def line(self, node):
        return node.start_point[0] + 1 + self.offset

    def end_line(self, node):
        return node.end_point[0] + 1 + self.offset

    @staticmethod
    def norm(name):
        """Deixa o nome da chamada no mesmo formato em todas as linguagens: a.b.c"""
        s = re.sub(r"\s+", "", name)
        for _ in range(3):
            s = re.sub(r"<[^<>]*>", "", s)                       # genéricos: List<String>
        s = s.replace("?.", ".").replace("->", ".").replace("::", ".").replace("!", "")
        if "(" in s or "[" in s or len(s) > 60:                   # a().b[0].c → ….c
            words = re.findall(r"[A-Za-z_$][\w$]*", s)
            return f"….{words[-1]}" if words else None
        return s or None

    def _field(self, node, *names):
        for n in names:
            ch = node.child_by_field_name(n)
            if ch is not None:
                return ch
        return None

    def string_value(self, node):
        """Conteúdo de um literal de texto fixo (ou None se não for texto fixo)."""
        if node is None or node.type not in self.spec.strings:
            return None
        if any(ch.type in DYN_CHILDREN for ch in node.children):
            return None
        return _strip_quotes(self.text(node))

    def first_arg(self, call, index=0):
        args = self._field(call, "arguments") or next(
            (c for c in call.named_children if c.type in ("value_arguments", "argument_list", "arguments")), None)
        if args is None:
            return None
        named = [a for a in args.named_children if "comment" not in a.type]
        if len(named) <= index:
            return None
        arg = named[index]
        return arg.named_children[-1] if arg.type == "argument" and arg.named_children else arg

    def is_dynamic_sql(self, node):
        if node is None:
            return False
        t = node.type
        dynamic = ((t in ("template_string", "interpolated_string_expression") or t in self.spec.strings)
                   and any(ch.type in DYN_CHILDREN for ch in node.children))
        dynamic = dynamic or (t in ("binary_expression", "binary") and any(ch.type in ("+", ".") for ch in node.children)
                              and any(ch.type not in self.spec.strings and ch.is_named for ch in node.children))
        return dynamic and bool(SQL_RE.search(self.text(node)))

    # ---------------------------------------------------------- nomes
    ANON_TARGET = {"variable_declarator": "name", "pair": "key", "assignment_expression": "left",
                   "public_field_definition": "name", "field_definition": "property"}

    def name_of(self, node):
        t = node.type
        if self.k == "go" and t in ("type_spec", "method_declaration"):
            return self._go_name(node)
        if self.is_c and (t == "function_definition" or t in self.spec.classes):
            return self._c_name(node)
        if t in self.spec.anon_functions:
            return self._anon_name(node)
        n = node.child_by_field_name("name")
        return self.text(n) if n is not None else None

    def _go_name(self, node):
        """Go: só struct/interface viram classe; método ganha o nome do tipo do receptor (Loja.Vender)."""
        if node.type == "type_spec":
            typ = node.child_by_field_name("type")
            ok = typ is not None and typ.type in ("struct_type", "interface_type")
            return self.text(node.child_by_field_name("name")) if ok else None
        words = re.findall(r"[A-Za-z_]\w*", self.text(node.child_by_field_name("receiver")))
        return f"{words[-1]}.{self.text(node.child_by_field_name('name'))}" if words else None

    def _c_name(self, node):
        if node.type != "function_definition":           # struct/class: só quando é a definição (tem corpo)
            has_body = node.child_by_field_name("body") is not None
            return (self.text(node.child_by_field_name("name")) or None) if has_body else None
        d = node.child_by_field_name("declarator")
        while d is not None and d.type != "function_declarator":
            d = d.child_by_field_name("declarator")
        inner = d.child_by_field_name("declarator") if d is not None else None
        return self.norm(self.text(inner)) if inner is not None else None

    def _anon_name(self, node):
        """Função anônima ganha o nome de quem recebe ela: const soma = (a, b) => a + b."""
        p = node.parent
        target = self.ANON_TARGET.get(p.type) if p is not None else None
        if not target:
            return None
        n = self._field(p, target, "name", "property")
        name = _strip_quotes(self.text(n)) if n is not None else ""
        return name.rsplit(".", 1)[-1] or None

    def call_name(self, node):
        f = node.child_by_field_name("function")
        if f is not None:
            return self.norm(self.text(f))
        name = self._field(node, "name", "method")
        if name is not None:                                      # Java, PHP, Ruby: objeto.metodo
            obj = self._field(node, "object", "receiver", "scope")
            return self.norm(f"{self.text(obj)}.{self.text(name)}" if obj is not None else self.text(name))
        callee = next((c for c in node.named_children if c.type not in ("value_arguments", "annotated_lambda",
                                                                         "call_suffix")), None)
        return self.norm(self.text(callee)) if callee is not None else None   # Kotlin

    def body_of(self, node):
        b = node.child_by_field_name("body")
        return b if b is not None else next((c for c in node.children if c.type in self.spec.body_types), None)

    # ---------------------------------------------------------- medidas
    def complexity(self, fn):
        nested = self.spec.functions | self.spec.anon_functions | self.spec.classes
        total, stack = 1, list(fn.children)
        while stack:
            n = stack.pop()
            if n.type in nested or not n.is_named:
                continue
            if n.type in self.spec.branches:
                total += 1
            elif n.type == "binary_expression" and any(ch.type in BOOL_OPS for ch in n.children):
                total += 1
            stack.extend(n.children)
        return total

    def _params_node(self, fn):
        p = fn.child_by_field_name("parameters")
        d = fn.child_by_field_name("declarator") if self.is_c else None
        while p is None and d is not None:                    # C: os parâmetros ficam dentro do declarador
            p = d.child_by_field_name("parameters")
            d = d.child_by_field_name("declarator")
        return p if p is not None else next((c for c in fn.named_children if c.type in PARAM_TYPES), None)

    def param_count(self, fn):
        p = self._params_node(fn)
        if p is None:
            return 1 if fn.child_by_field_name("parameter") is not None else 0
        named = [c for c in p.named_children if "comment" not in c.type and c.type != "self_parameter"]
        if len(named) == 1 and self.text(named[0]).strip() == "void":
            return 0
        return len(named)

    def method_count(self, cls):
        body = cls.child_by_field_name("body")
        if body is None:
            return 0
        n = 0
        for c in body.named_children:
            if c.type in self.spec.functions:
                n += 1
            elif c.type == "field_declaration" and any(x.type == "function_declarator" for x in c.named_children):
                n += 1                                            # protótipo de método em C++
        return n

    # ---------------------------------------------------------- caminhada
    def walk(self, root_node, qual=""):
        stack = [(root_node, Ctx(self.root, qual, None, 0))]
        while stack:
            node, ctx = stack.pop()
            new_ctx = self.visit(node, ctx)
            if new_ctx is not None:
                stack.extend((ch, new_ctx) for ch in reversed(node.children))

    NAME_NODES = {"identifier", "type_identifier", "shorthand_property_identifier", "field_identifier",
                  "property_identifier", "simple_identifier"}

    def visit(self, node, ctx):
        if not node.is_named:          # palavra-chave solta (no Ruby o token `if` tem o mesmo nome do nó)
            return None
        t = node.type
        if "comment" in t:
            self._comment(node)
            return None
        if t == "ERROR":
            self.an.parse_errors += 1
        if t in self.NAME_NODES or (t == "name" and self.k == "php"):
            self.an.used_names[self.text(node)] += 1
            return None
        ctx = self._structure(node, ctx)
        return None if ctx is None else self._checks(node, ctx)

    def _comment(self, node):
        txt = self.text(node)
        self.an.comment(txt, self.line(node))
        if self.is_js and "@ts-ignore" in txt:
            self.an.issue("Qualidade", "baixa", self.line(node), "ts_ignore")

    def _structure(self, node, ctx):
        """Classe, função, escopo, import, chamada: o que vira nó ou fio na teia."""
        t, spec = node.type, self.spec
        if t in spec.scopes or (t == "mod_item" and node.child_by_field_name("body") is not None):
            return self._enter_scope(node, ctx)
        if t in spec.classes:
            return self._enter_class(node, ctx)
        if t in spec.functions or t in spec.anon_functions:
            return self._enter_function(node, ctx)
        if t in spec.imports:
            self._import(node, ctx)
            return None
        if t in spec.calls:
            self._call(node, ctx)
        elif t in spec.news:
            self._new(node, ctx)
        return ctx

    def _checks(self, node, ctx):
        """Avisos que não dependem de ser classe/função: loops, blocos, catch, segredos e regras da linguagem."""
        t, spec = node.type, self.spec
        if t in spec.loops:
            ctx = self._loop(node, ctx)
        if t in spec.blocks:
            self._unreachable(node)
        if t in spec.catches:
            self._catch(node)
        if t in spec.declarators:
            self._secret(node)
        if t not in spec.calls and t not in spec.news:
            rules.run_node(self, node, ctx)
        return ctx

    def _enter_scope(self, node, ctx):
        name = re.sub(r"<.*", "", self.text(self._field(node, "type", "name"))).strip()   # impl Loja → Loja
        qual = f"{ctx.qual}.{name}" if ctx.qual and node.type == "mod_item" else name
        return ctx._replace(container=self.an.class_ids.get(qual, ctx.container), qual=qual, cls=qual)

    def _loop(self, node, ctx):
        depth = ctx.loop + 1
        if depth >= (2 if self.an.intensity >= 4 else 3):
            self.an.issue("Performance", "média" if depth >= 3 else "baixa", self.line(node), "nested_loop", n=depth)
        return ctx._replace(loop=depth)

    def _new(self, node, ctx):
        typ = self._field(node, "constructor", "type") or next(
            (c for c in node.named_children if c.type in ("name", "qualified_name")), None)
        name = self.norm(self.text(typ)) if typ is not None else None
        if name:
            self.an.calls.append((ctx.container, "new:" + name, self.line(node)))
            rules.run_new(self, node, name)

    def _enter_class(self, node, ctx):
        name = self.name_of(node)
        if not name:
            return ctx
        an = self.an
        qual = f"{ctx.qual}.{name}" if ctx.qual else name
        cid = an.add_node(qual, "class", self.line(node), end=self.end_line(node))
        an.class_ids[qual] = cid
        an.link(ctx.container, cid, "contains")
        methods = self.method_count(node)
        if methods > an.max_methods:
            an.issue("Arquitetura", "média", self.line(node), "class_big", name=qual, n=methods)
        return Ctx(cid, qual, qual, 0)

    def _enter_function(self, node, ctx):
        name = self.name_of(node)
        if not name or self.body_of(node) is None:
            return ctx                                            # função anônima solta ou só assinatura
        an = self.an
        qual = name if (ctx.qual == "" or "." in name and self.is_c) else f"{ctx.qual}.{name}"
        cx = self.complexity(node)
        line = self.line(node)
        fid = an.add_node(qual, "function", line, end=self.end_line(node), complexity=cx)
        an.link(ctx.container, fid, "contains")
        if cx >= an.max_complexity:
            sev = "alta" if cx >= an.max_complexity * 1.5 else "média"
            an.issue("Qualidade", sev, line, "complex", name=qual, n=cx)
        length = node.end_point[0] - node.start_point[0]
        if length > an.max_lines:
            an.issue("Qualidade", "média", line, "long_func", name=qual, n=length)
        args = self.param_count(node)
        if args > an.max_args:
            an.issue("Arquitetura", "baixa", line, "many_args", name=qual, n=args)
        if self._private(node):
            an.dead_candidates.append((name.rsplit(".", 1)[-1], qual, line))
        return Ctx(fid, qual, ctx.cls, 0)

    def _modifiers(self, node):
        return " ".join(self.text(c) for c in node.children
                        if c.type in ("modifiers", "visibility_modifier", "modifier")).split()

    PRIVATE = {   # função que só esse arquivo enxerga (aí dá pra saber se ninguém chama)
        "javascript": lambda w, n: n.type == "function_declaration" and n.parent is not None
        and n.parent.type == "program",
        "java": lambda w, n: n.type == "method_declaration" and "private" in w._modifiers(n),
        "csharp": lambda w, n: n.type == "method_declaration" and "private" in w._modifiers(n),
        "kotlin": lambda w, n: "private" in w._modifiers(n),
        "php": lambda w, n: "private" in w._modifiers(n),
        "rust": lambda w, n: not any(c.type == "visibility_modifier" for c in n.children),
        "c": lambda w, n: n.parent is not None and n.parent.type == "translation_unit"
        and any(c.type == "storage_class_specifier" and w.text(c) == "static" for c in n.children),
    }

    def _private(self, node):
        key = {"typescript": "javascript", "tsx": "javascript", "cpp": "c"}.get(self.k, self.k)
        test = self.PRIVATE.get(key)
        return bool(test and test(self, node))

    def _import(self, node, ctx):
        key = "js" if self.is_js else self.k
        module = getattr(self, f"_module_{key}", self._module_c)(node)
        self.an.add_import(module, self.line(node), ctx.container)

    def _module_js(self, node):
        src = node.child_by_field_name("source")
        module = _strip_quotes(self.text(src)) if src is not None else self.text(node)
        clause = next((c for c in node.named_children if c.type == "import_clause"), None)
        for local, symbol in self._js_bindings(clause):
            shown = local if local == module else f"{local} (de {module})"
            self.an.imported.append((local, self.line(node), shown))
            self.an.import_map.append((local, module, symbol))
        return module

    def _module_java(self, node):
        raw = self.text(node).strip()
        module = re.sub(r"^import\s+(static\s+)?|;$", "", raw).strip()
        if not raw.startswith("import static") and not module.endswith("*"):
            self.an.imported.append((module.rsplit(".", 1)[-1], self.line(node), module))
        return module

    def _module_csharp(self, node):
        module = re.sub(r"^(global\s+)?using\s+(static\s+)?|;$", "", self.text(node).strip()).strip()
        return module.split("=")[-1].strip()

    def _module_go(self, node):
        return _strip_quotes(self.text(node.child_by_field_name("path")))

    def _module_php(self, node):
        raw = self.text(node).strip()
        if raw.startswith("use"):
            return re.sub(r"^use\s+(function\s+|const\s+)?|;$", "", raw).strip()
        m = re.search(r"""['"]([^'"]+)['"]""", raw)
        return m.group(1) if m else raw[:60]

    def _module_kotlin(self, node):
        module = re.sub(r"^import\s+", "", self.text(node).strip()).strip()
        alias = re.search(r"\bas\s+(\w+)$", module)
        if not module.endswith("*"):
            local = alias.group(1) if alias else module.rsplit(".", 1)[-1]
            self.an.imported.append((local, self.line(node), module))
        return re.sub(r"\s+as\s+\w+$", "", module)

    def _module_rust(self, node):
        module = self.text(self._field(node, "argument", "name")) or self.text(node)
        return "mod " + module if node.type == "mod_item" else module

    def _module_c(self, node):
        return _strip_quotes(self.text(node.child_by_field_name("path")) or self.text(node)).strip("<>")

    def _js_bindings(self, clause):
        if clause is None:
            return []
        out = []      # (nome local, símbolo importado)
        for c in clause.named_children:
            if c.type == "identifier":
                out.append((self.text(c), "default"))
            elif c.type == "namespace_import":
                out += [(self.text(x), "*") for x in c.named_children if x.type == "identifier"]
            elif c.type == "named_imports":
                for spec in c.named_children:
                    if spec.type == "import_specifier":
                        local = self._field(spec, "alias", "name")
                        out.append((self.text(local), self.text(spec.child_by_field_name("name"))))
        return out

    def _call(self, node, ctx):
        an = self.an
        name = self.call_name(node)
        if not name or self._call_is_import(node, name, ctx):
            return
        an.calls.append((ctx.container, name, self.line(node)))
        if self.is_dynamic_sql(self.first_arg(node)) or (self.k == "php" and self.is_dynamic_sql(self.first_arg(node, 1))):
            an.issue("Segurança", "alta", self.line(node), "sql_concat", name=name)
        if name in self.spec.debug_calls and an.intensity >= 6:
            an.issue("Qualidade", "baixa", self.line(node), "print_debug", name=name)
        rules.run_call(self, node, name)

    def _call_is_import(self, node, name, ctx):
        """require("x") / import("x") no JS e require/require_relative no Ruby são imports."""
        js = self.is_js and name in ("require", "import")
        rb = self.k == "ruby" and name in ("require", "require_relative", "load")
        arg = self.string_value(self.first_arg(node)) if (js or rb) else None
        if not arg:
            return False
        module = ("./" + arg) if name == "require_relative" else arg
        self.an.add_import(module, self.line(node), ctx.container)
        decl = node.parent if js and node.parent is not None and node.parent.type == "variable_declarator" else None
        if decl is not None and decl.child_by_field_name("name") is not None:
            self.an.import_map.append((self.text(decl.child_by_field_name("name")), arg, "*"))
        return True

    def _unreachable(self, block):
        named = [c for c in block.named_children if "comment" not in c.type]
        for a, b in zip(named, named[1:]):
            kind = self.spec.jumps.get(a.type)
            if not kind and a.type == "expression_statement" and a.named_children:
                kind = self.spec.jumps.get(a.named_children[0].type)
            if kind and b.type not in ("function_declaration", "class_declaration", "labeled_statement",
                                       "case_statement", "switch_case", "switch_default"):
                self.an.issue("Qualidade", "média", self.line(b), "unreachable", name=kind)
                break

    BROAD = {"Exception", "Throwable", "System.Exception", "...", "tudo"}
    CATCH_TYPES = {"catch_formal_parameter", "catch_declaration", "parameter_list", "catch_type", "user_type",
                   "type_list", "named_type"}

    def _catch(self, node):
        if self.k == "ruby":                      # rescue sem nenhuma linha dentro
            if not any(c.type == "then" for c in node.named_children):
                self.an.issue("Qualidade", "média", self.line(node), "empty_catch")
            return
        body = node.child_by_field_name("body") or (node.named_children[-1] if node.named_children else None)
        if body is not None and not [c for c in body.named_children if "comment" not in c.type]:
            self.an.issue("Qualidade", "média", self.line(node), "empty_catch")
        caught = None if self.is_js else self._caught_type(node)
        if caught in self.BROAD:
            self.an.issue("Qualidade", "baixa", self.line(node), "broad_catch", name=caught)

    def _caught_type(self, node):
        part = next((c for c in node.named_children if c.type in self.CATCH_TYPES), None)
        if part is None:
            return "tudo" if self.k == "csharp" else None      # `catch { }` do C# pega tudo
        return re.sub(r"\s+\$?\w+$", "", self.text(part).strip("() ")).strip() or None

    def _secret_parts(self, node):
        name_node = self._field(node, "name", "left", "key", "declarator", "property", "pattern") or next(
            (c for c in node.named_children if c.type in ("variable_declaration", "identifier")), None)
        value = self._field(node, "value", "right")
        if value is None and self.k in ("csharp", "kotlin"):
            rest = [c for c in node.named_children if c != name_node]
            value = rest[-1] if rest else None
        if value is not None and value.type == "expression_list" and len(value.named_children) == 1:
            value = value.named_children[0]
        return name_node, value

    def _secret(self, node):
        name_node, value = self._secret_parts(node)
        if name_node is None or value is None:
            return
        words = re.findall(r"[A-Za-z_$][\w$]*", self.text(name_node))
        name = words[-1] if words else ""
        val = self.string_value(value)
        if name and val is not None and SECRET_RE.search(name) and looks_secret(val):
            self.an.issue("Segurança", "média", self.line(node), "secret", name=name)


# ====================================================================
#  Partes que JS/Java/C#/C++/HTML compartilham
# ====================================================================
class _TreeAnalyzer(BaseAnalyzer):
    def __init__(self, filepath, intensity=5, config=None):
        super().__init__(filepath, intensity, config)
        self.src = self.code.encode("utf-8")
        self.parse_errors = 0
        self.calls = []            # (quem chama, nome, linha), resolvido no fim
        self.used_names = Counter()
        self.class_ids = {}        # nome completo da classe -> id (pro `impl` do Rust achar a struct)
        self.dead_candidates = []  # (nome, nome completo, linha) de funções privadas
        self.imported = []         # (nome local, linha, nome mostrado) — só JS/TS
        self.import_map = []       # (nome usado no código, módulo, símbolo) — pro modo projeto
        self._imports, self._external = {}, {}

    def add_import(self, module, line, container):
        module = (module or "?")[:80]
        if module not in self._imports:
            self._imports[module] = self.add_node(module, "import", line)
        self.link(container, self._imports[module], "imports")

    def _resolve_calls(self, self_names=frozenset({"this"})):
        """Chamada pra função/classe do próprio arquivo vira conexão; o resto, nó de chamada externa."""
        self._qual = {n["name"]: n["id"] for n in self.nodes if n["type"] in ("function", "class")}
        names = {v: k for k, v in self._qual.items()}
        self._simple = defaultdict(list)          # conta todos os nós: nome repetido não é "único"
        for n in self.nodes:
            if n["type"] in ("function", "class"):
                self._simple[n["name"].rsplit(".", 1)[-1]].append(n["id"])
        for caller, call, line in self.calls:
            parts = names.get(caller, "").split(".") if caller in names else []
            prefixes = [".".join(parts[:k]) for k in range(len(parts), 0, -1)]   # Classe.metodo → Classe
            target, shown = self._resolve_one(call, prefixes, self_names)
            if target is None:
                if shown not in self._external:
                    self._external[shown] = self.add_node(shown, "call", line)
                target = self._external[shown]
            self.link(caller, target, "calls")

    def _unique(self, name):
        ids = self._simple.get(name, [])
        return ids[0] if len(ids) == 1 else None

    def _in_scope(self, prefixes, name):
        return next((self._qual[f"{p}.{name}"] for p in prefixes if f"{p}.{name}" in self._qual), None)

    def _resolve_one(self, call, prefixes, self_names):
        """(id do alvo dentro do arquivo ou None, nome pra mostrar se for externo)"""
        if call.startswith("new:"):
            cls = call[4:]
            return self._qual.get(cls) or self._unique(cls.rsplit(".", 1)[-1]), "new " + cls
        head, _, tail = call.partition(".")
        if tail and head in self_names and "." not in tail:          # this.metodo() / self.metodo()
            return self._in_scope(prefixes, tail), call
        if not tail:                                                  # metodo() → da classe, do arquivo ou único
            return self._in_scope(prefixes, call) or self._qual.get(call) or self._unique(call), call
        return self._qual.get(call), call

    def _check_dead_code(self):
        if self.intensity < 4:
            return
        for simple, qual, line in self.dead_candidates:
            if simple != "main" and self.used_names[simple] <= 1:    # só aparece na própria definição
                self.issue("Arquitetura", "baixa", line, "dead_code", name=qual)

    def _check_unused_imports(self):
        jsx = os.path.splitext(self.filepath)[1].lower() in (".jsx", ".tsx")
        for local, line, shown in self.imported:
            if jsx and local == "React":
                continue                                  # o JSX usa o React mesmo sem aparecer no código
            if local and local not in self.used_names:
                self.issue("Qualidade", "baixa", line, "unused_import", name=shown)


class TreeSitterAnalyzer(_TreeAnalyzer):
    """JavaScript, TypeScript, Java, C#, C e C++."""

    LABELS = {
        "c": {"class": ("Structs", "Struct")},
        "java": {"import": ("Imports", "Import")},
        "csharp": {"import": ("Usings", "Using")},
        "cpp": {"import": ("Includes", "Include")},
        "go": {"class": ("Tipos", "Tipo"), "import": ("Pacotes", "Pacote")},
        "rust": {"class": ("Structs/traits", "Struct/trait"), "import": ("Uses/mods", "Use/mod")},
        "ruby": {"class": ("Classes/módulos", "Classe/módulo"), "import": ("Requires", "Require")},
    }

    def __init__(self, filepath, intensity=5, language="javascript", config=None):
        self.language = language
        super().__init__(filepath, intensity, config)
        self.spec = SPECS[language]
        base = dict(self.labels)
        base.update(self.LABELS.get(language, {}))
        if language == "c":
            base["import"] = ("Includes", "Include")
        self.labels = base

    def _analyze(self):
        tree = parse(self.language, self.src)
        CodeWalker(self, self.spec, self.src).walk(tree.root_node)
        self._resolve_calls(self.spec.self_names)
        if self.language in ("javascript", "typescript", "tsx", "java", "kotlin"):
            self._check_unused_imports()
        self._check_dead_code()


# ====================================================================
#  CSS
# ====================================================================
CSS_LABELS = {"module": ("Folha de estilo", "Folha de estilo"), "class": ("Blocos @", "Bloco @"),
              "function": ("Seletores", "Seletor"), "import": ("@import", "@import"),
              "call": ("Variáveis CSS", "Variável CSS")}
COMBINATORS = {"descendant_selector", "child_selector", "sibling_selector", "adjacent_sibling_selector"}
AT_BLOCKS = {"media_statement", "supports_statement", "keyframes_statement", "at_rule", "scope_statement",
             "layer_statement", "container_statement"}


class CssWalker:
    def __init__(self, an, src, line_offset=0, root=None):
        self.an, self.src, self.offset = an, src, line_offset
        self.root = root or an.root_id
        self.vars = {}

    def text(self, node):
        return self.src[node.start_byte:node.end_byte].decode("utf-8", "replace")

    def line(self, node):
        return node.start_point[0] + 1 + self.offset

    def _var(self, name, line):
        if name not in self.vars:
            self.vars[name] = self.an.add_node(name, "call", line)
        return self.vars[name]

    def walk(self, root_node):
        # (nó, quem contém, seletores já vistos nesse escopo, dentro de @keyframes?)
        stack = [(root_node, self.root, {}, False)]
        while stack:
            node, container, seen, in_kf = stack.pop()
            t = node.type
            if t == "comment":
                self.an.comment(self.text(node), self.line(node))
                continue
            if t == "ERROR":
                self.an.parse_errors += 1
            if t == "import_statement":
                m = re.search(r"""url\(\s*['"]?([^'")\s]+)|['"]([^'"]+)['"]""", self.text(node))
                url = (m.group(1) or m.group(2)) if m else self.text(node)[:50]
                self.an.add_import(url or self.text(node), self.line(node), container)
                self.an.issue("Performance", "média", self.line(node), "css_import", name=url[:50])
                continue
            if t in AT_BLOCKS:
                head = re.sub(r"\s+", " ", self.text(node).split("{")[0]).strip()[:50]
                cid = self.an.add_node(head, "class", self.line(node), end=node.end_point[0] + 1 + self.offset)
                self.an.link(container, cid, "contains")
                kf = t == "keyframes_statement"
                stack.extend((ch, cid, {}, kf) for ch in reversed(node.children))
                continue
            if t == "rule_set" and not in_kf:
                self._rule(node, container, seen)
                continue
            stack.extend((ch, container, seen, in_kf) for ch in reversed(node.children))

    def _rule(self, node, container, seen):
        an = self.an
        line = self.line(node)
        sel_node = next((c for c in node.named_children if c.type == "selectors"), None)
        block = next((c for c in node.named_children if c.type == "block"), None)
        sel = re.sub(r"\s+", " ", self.text(sel_node)).strip() if sel_node is not None else "?"
        short = sel if len(sel) <= 50 else sel[:49] + "…"
        rid = an.add_node(short, "function", line, end=node.end_point[0] + 1 + self.offset)
        an.link(container, rid, "contains")

        if sel in seen:
            an.issue("Qualidade", "média", line, "css_dup", name=short, n=seen[sel])
        else:
            seen[sel] = line
        if block is not None and not [c for c in block.named_children if c.type != "comment"]:
            an.issue("Qualidade", "baixa", line, "css_empty", name=short)
        self._selector_checks(sel_node, short, line)
        if block is not None:
            self._declarations(block, rid, short)

    def _selector_checks(self, sel_node, short, line):
        if sel_node is None:
            return
        an = self.an
        has_id = False
        limit = max(3, 6 - an.intensity // 3)
        for one in sel_node.named_children:
            stack, depth, universal_nested = [one], 1, False
            while stack:
                n = stack.pop()
                if n.type in COMBINATORS:
                    depth += 1
                    if any(c.type == "universal_selector" for c in n.named_children):
                        universal_nested = True
                if n.type == "id_selector":
                    has_id = True
                stack.extend(n.named_children)
            if depth > limit:
                an.issue("Performance", "baixa", line, "css_deep", name=self.text(one)[:50], n=depth)
            if universal_nested:
                an.issue("Performance", "baixa", line, "css_universal", name=self.text(one)[:50])
        if has_id and an.intensity >= 5:
            an.issue("Qualidade", "baixa", line, "css_id", name=short)

    def _declarations(self, block, rid, short):
        for decl in block.named_children:
            if decl.type == "rule_set":                         # CSS aninhado
                self._rule(decl, rid, {})
            elif decl.type == "declaration":
                self._declaration(decl, rid, short)

    def _declaration(self, decl, rid, short):
        an = self.an
        prop_node = next((c for c in decl.named_children if c.type == "property_name"), None)
        prop = self.text(prop_node) if prop_node is not None else ""
        dline = self.line(decl)
        if prop.startswith("--"):
            an.link(rid, self._var(prop, dline), "contains")
        if any(c.type == "important" for c in decl.named_children):
            an.issue("Qualidade", "baixa", dline, "css_important", name=f"{short} {{ {prop} }}"[:60])
        m = re.search(r"-?\d+", self.text(decl).split(":", 1)[-1]) if prop == "z-index" else None
        if m and abs(int(m.group())) >= 999:
            an.issue("Qualidade", "baixa", dline, "css_zindex", name=short, n=m.group())
        for var in self._vars_used(decl):                       # var(--cor) usado aqui
            an.link(rid, self._var(var, dline), "calls")

    def _vars_used(self, decl):
        found, stack = [], list(decl.named_children)
        while stack:
            n = stack.pop()
            if n.type == "call_expression" and self.text(n).startswith("var("):
                m = re.search(r"--[\w-]+", self.text(n))
                if m:
                    found.append(m.group())
            stack.extend(n.named_children)
        return found


class CssAnalyzer(_TreeAnalyzer):
    language = "css"
    labels = CSS_LABELS

    def _analyze(self):
        tree = parse("css", self.src)
        CssWalker(self, self.src).walk(tree.root_node)


# ====================================================================
#  HTML
# ====================================================================
HTML_LABELS = {"module": ("Página", "Página"), "class": ("Seções", "Seção"),
               "function": ("Scripts e funções", "Script/função"), "import": ("Recursos", "Recurso"),
               "call": ("Links e chamadas", "Link/chamada")}
SECTION_TAGS = {"header", "nav", "main", "section", "article", "aside", "footer", "form", "dialog", "table"}
DEPRECATED_TAGS = {"center", "font", "marquee", "blink", "big", "strike", "tt", "frame", "frameset",
                   "acronym", "applet", "basefont", "dir"}
RESOURCE_ATTRS = {"script": "src", "img": "src", "iframe": "src", "source": "src", "video": "src",
                  "audio": "src", "embed": "src", "link": "href", "object": "data"}
JS_TYPES = {"", "text/javascript", "module", "application/javascript", "text/babel", "text/jsx"}
LABELLESS_OK = {"hidden", "submit", "button", "reset", "image"}


class HtmlAnalyzer(_TreeAnalyzer):
    language = "html"
    labels = HTML_LABELS

    def text(self, node):
        return self.src[node.start_byte:node.end_byte].decode("utf-8", "replace")

    def tag_info(self, element):
        start = next((c for c in element.children if c.type in ("start_tag", "self_closing_tag")), None)
        if start is None:
            return None, {}, None
        tag = next((self.text(c).lower() for c in start.children if c.type == "tag_name"), "")
        attrs = {}
        for a in start.children:
            if a.type != "attribute":
                continue
            name = next((self.text(c).lower() for c in a.children if c.type == "attribute_name"), "")
            val_node = next((c for c in a.children if c.type in ("attribute_value", "quoted_attribute_value")), None)
            attrs[name] = _strip_quotes(self.text(val_node)) if val_node is not None else ""
        return tag, attrs, start

    def _analyze(self):
        tree = parse("html", self.src)
        self._ids, self._label_for, self._inputs = {}, set(), []
        self._seen = {"doctype": False, "title": False, "viewport": False, "html": None}
        self._links = {}
        stack = [(tree.root_node, self.root_id, False)]
        while stack:
            node, container, in_label = stack.pop()
            t = node.type
            if t == "comment":
                self.comment(self.text(node), node.start_point[0] + 1)
                continue
            if t == "doctype":
                self._seen["doctype"] = True
            if t == "ERROR":
                self.parse_errors += 1
            if t in ("element", "script_element", "style_element"):
                container, in_label = self._element(node, container, in_label)
                if t != "element":
                    continue
            stack.extend((ch, container, in_label) for ch in reversed(node.children))
        self._page_checks()
        self._resolve_calls()

    def _element(self, node, container, in_label):
        tag, attrs, _start = self.tag_info(node)
        if tag is None:
            return container, in_label
        line = node.start_point[0] + 1
        self._attr_checks(tag, attrs, line)
        in_label = self._element_checks(tag, attrs, line, in_label)
        return self._element_graph(node, tag, attrs, container, line), in_label

    def _element_checks(self, tag, attrs, line, in_label):
        """Coisas da página como um todo (title, lang, viewport) e da acessibilidade de cada tag."""
        if tag == "html":
            self._seen["html"] = (attrs, line)
        elif tag == "title":
            self._seen["title"] = True
        elif tag == "meta" and attrs.get("name", "").lower() == "viewport":
            self._seen["viewport"] = True
        elif tag == "label":
            if attrs.get("for"):
                self._label_for.add(attrs["for"])
            return True
        elif tag in ("input", "select", "textarea") and attrs.get("type", "").lower() not in LABELLESS_OK:
            ok = in_label or any(k in attrs for k in ("aria-label", "aria-labelledby", "title"))
            self._inputs.append((tag, attrs.get("id"), ok, line))
        elif tag == "img" and "alt" not in attrs:
            self.issue("Qualidade", "média", line, "html_alt")
        elif tag in DEPRECATED_TAGS:
            self.issue("Qualidade", "baixa", line, "html_deprecated", name=tag)
        return in_label

    def _element_graph(self, node, tag, attrs, container, line):
        """Seções viram nós; <script>, <style>, <link>, <iframe> e links externos viram fios."""
        if tag in SECTION_TAGS:
            first_class = attrs.get("class", "").split()[:1]
            label = tag + (f"#{attrs['id']}" if attrs.get("id") else f".{first_class[0]}" if first_class else "")
            cid = self.add_node(label, "class", line, end=node.end_point[0] + 1)
            self.link(container, cid, "contains")
            return cid
        if node.type == "script_element":
            self._script(node, attrs, container, line)
        elif node.type == "style_element":
            self._style(node, container)
        elif tag in ("link", "iframe") and attrs.get("href" if tag == "link" else "src"):
            self.add_import(attrs["href" if tag == "link" else "src"], line, container)
        elif tag == "a" and re.match(r"https?://", attrs.get("href", "")):
            href = attrs["href"][:60]
            if href not in self._links:
                self._links[href] = self.add_node(href, "call", line)
            self.link(container, self._links[href], "calls")
        return container

    def _style(self, node, container):
        raw = next((c for c in node.children if c.type == "raw_text"), None)
        if raw is not None:
            code = self.src[raw.start_byte:raw.end_byte]
            CssWalker(self, code, raw.start_point[0], container).walk(parse("css", code).root_node)

    def _script(self, node, attrs, container, line):
        if attrs.get("src"):
            self.add_import(attrs["src"], line, container)
            return
        if attrs.get("type", "").lower() not in JS_TYPES:
            return
        raw = next((c for c in node.children if c.type == "raw_text"), None)
        if raw is None:
            return
        fid = self.add_node(f"<script> linha {line}", "function", line, end=node.end_point[0] + 1, complexity=0)
        self.link(container, fid, "contains")
        code = self.src[raw.start_byte:raw.end_byte]
        CodeWalker(self, SPECS["javascript"], code, raw.start_point[0], fid).walk(
            parse("javascript", code).root_node, qual="")

    def _attr_checks(self, tag, attrs, line):
        for name in attrs:
            if name.startswith("on") and len(name) > 2:
                self.issue("Qualidade", "baixa", line, "html_inline_js", name=name)
                break
        if "style" in attrs and self.intensity >= 5:
            self.issue("Qualidade", "baixa", line, "html_inline_style")
        if attrs.get("target", "").lower() == "_blank" and not re.search(r"noopener|noreferrer", attrs.get("rel", "")):
            self.issue("Segurança", "média", line, "html_blank")
        res = RESOURCE_ATTRS.get(tag)
        url = attrs.get(res, "") if res else ""
        if url.startswith("http://") and not re.match(r"http://(localhost|127\.0\.0\.1)", url):
            self.issue("Segurança", "média", line, "html_http", name=url[:50])
        if attrs.get("href", "").lower().startswith("javascript:"):
            self.issue("Segurança", "baixa", line, "js_href")
        ident = attrs.get("id")
        if ident:
            if ident in self._ids:
                self.issue("Qualidade", "média", line, "html_dup_id", name=ident, n=self._ids[ident])
            else:
                self._ids[ident] = line

    def _page_checks(self):
        html = self._seen["html"]
        if html is None:
            return                                 # é um pedaço de HTML (template), não uma página inteira
        attrs, line = html
        if not self._seen["doctype"]:
            self.issue("Qualidade", "baixa", 1, "html_doctype")
        if not attrs.get("lang"):
            self.issue("Qualidade", "baixa", line, "html_lang")
        if not self._seen["title"]:
            self.issue("Qualidade", "média", line, "html_title")
        if not self._seen["viewport"]:
            self.issue("Qualidade", "baixa", line, "html_viewport")
        if self.intensity >= 4:
            for tag, ident, ok, iline in self._inputs:
                if not ok and ident not in self._label_for:
                    self.issue("Qualidade", "baixa", iline, "html_label", name=tag)
