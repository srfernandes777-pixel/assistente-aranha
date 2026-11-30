"""
🕷️ Assistente Aranha · consertos automáticos

Só conserta o que dá pra consertar com segurança, mexendo numa linha (ou pouquinho mais).
Depois de cada conserto o arquivo é lido de novo: se a correção quebrar a sintaxe, ela é recusada.

    novo = fix_text(texto, aviso, "python")        # um aviso só (ou None se não souber consertar)
    novo, feitos = fix_many(texto, avisos, "javascript")
    novo = ignore_line(texto, linha, "css")        # escreve o comentário "aranha: ignore"
"""

import ast
import difflib
import io
import os
import re
import tokenize

from aranha_core import AnalysisError

FIX_LABELS = {
    "eq_none": "Trocar por `is None` / `is not None`",
    "bare_except": "Trocar por `except Exception:`",
    "open_encoding": "Acrescentar `encoding=\"utf-8\"`",
    "sorted_first": "Trocar por `min()` / `max()`",
    "unused_import": "Apagar o import que sobrou",
    "js_var": "Trocar `var` por `let`",
    "loose_eq": "Trocar por `===` / `!==`",
    "debugger": "Apagar o `debugger`",
    "print_debug": "Apagar a linha de depuração",
    "html_blank": "Acrescentar `rel=\"noopener noreferrer\"`",
    "html_alt": "Acrescentar `alt=\"\"` (depois descreva a imagem)",
    "html_lang": "Acrescentar `lang=\"pt-BR\"`",
    "html_doctype": "Colocar `<!DOCTYPE html>` no começo",
    "html_viewport": "Acrescentar a `<meta name=\"viewport\">`",
    "html_title": "Acrescentar um `<title>`",
    "html_http": "Trocar `http://` por `https://`",
    "css_empty": "Apagar a regra vazia",
}
COMMENT = {"python": ("# ", ""), "ruby": ("# ", ""), "css": ("/* ", " */"), "html": ("<!-- ", " -->")}
CLIKE = ("javascript", "typescript", "tsx", "java", "csharp", "c", "cpp")


def can_fix(issue, language):
    rule = issue.get("rule")
    if rule == "unused_import":
        return language in ("python", "javascript", "typescript", "tsx", "java")
    if rule in ("eq_none", "bare_except", "open_encoding", "sorted_first"):
        return language == "python"
    if rule in ("js_var", "loose_eq", "debugger"):
        return language in ("javascript", "typescript", "tsx") or (rule == "debugger" and language == "html")
    return rule in FIX_LABELS


# ====================================================================
#  Ferramentas de linha
# ====================================================================
def _split(text):
    return text.splitlines(keepends=True)


def _eol(line):
    return line[len(line.rstrip("\r\n")):] or "\n"


def _replace_line(lines, n, new):
    lines[n - 1] = new.rstrip("\r\n") + _eol(lines[n - 1])


def _quoted(msg):
    m = re.search(r"`([^`]+)`", msg)
    return m.group(1) if m else ""


def _delete_statement_line(lines, n):
    """Apaga a linha n inteira (se ela só tiver aquela instrução)."""
    del lines[n - 1]


# ====================================================================
#  Consertos de Python (usam a AST pra achar a posição certa)
# ====================================================================
def _py_open_encoding(lines, n):
    line = lines[n - 1]
    try:
        tree = ast.parse(line.strip())
    except SyntaxError:
        return False
    indent = len(line) - len(line.lstrip())
    calls = [c for c in ast.walk(tree) if isinstance(c, ast.Call)
             and getattr(c.func, "id", getattr(c.func, "attr", "")) in ("open", "read_text", "write_text")
             and not any(k.arg == "encoding" for k in c.keywords)]
    if not calls:
        return False
    body = line.strip().encode("utf-8")
    for c in sorted(calls, key=lambda c: c.end_col_offset, reverse=True):
        end = c.end_col_offset - 1                      # posição do ")" (em bytes)
        sep = ", " if (c.args or c.keywords) else ""
        body = body[:end] + f'{sep}encoding="utf-8"'.encode() + body[end:]
    _replace_line(lines, n, line[:indent] + body.decode("utf-8"))
    return True


def _py_unused_import(lines, n, shown):
    text = "".join(lines)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False
    node = next((s for s in ast.walk(tree) if isinstance(s, (ast.Import, ast.ImportFrom)) and s.lineno == n), None)
    if node is None:
        return False
    if isinstance(node, ast.Import):
        keep = [a for a in node.names if (f"{a.name} as {a.asname}" if a.asname else a.name) != shown]
    else:
        module = "." * node.level + (node.module or "")
        keep = [a for a in node.names if f"{module}.{a.name}" != shown]
    if len(keep) == len(node.names):
        return False
    first, last = node.lineno, node.end_lineno
    indent = lines[first - 1][:len(lines[first - 1]) - len(lines[first - 1].lstrip())]
    eol = _eol(lines[last - 1])
    if keep:
        node.names = keep
        new = [indent + ast.unparse(node) + eol]
    else:
        new = []
    lines[first - 1:last] = new
    return True


# ====================================================================
#  Consertos de JavaScript / TypeScript / Java
# ====================================================================
JS_IMPORT_RE = re.compile(r"""^(\s*)import\s+(type\s+)?(.+?)\s+from\s+(['"][^'"]+['"])\s*;?\s*$""")


def _js_unused_import(lines, n, shown):
    local = shown.split(" (de ")[0].strip()
    line = lines[n - 1]
    m = JS_IMPORT_RE.match(line.rstrip("\r\n"))
    if not m:
        return False
    indent, typ, clause, source = m.groups()
    default, ns, named = None, None, []
    braces = re.search(r"\{([^}]*)\}", clause)
    if braces:
        named = [x.strip() for x in braces.group(1).split(",") if x.strip()]
    rest = re.sub(r"\{[^}]*\}", "", clause).strip().strip(",").strip()
    for part in (p.strip() for p in rest.split(",") if p.strip()):
        if part.startswith("*"):
            ns = part
        else:
            default = part
    if default == local:
        default = None
    elif ns and ns.split()[-1] == local:
        ns = None
    else:
        before = len(named)
        named = [x for x in named if x.split(" as ")[-1].strip() != local]
        if len(named) == before:
            return False
    parts = [p for p in (default, ns) if p] + (["{ " + ", ".join(named) + " }"] if named else [])
    if not parts:
        _delete_statement_line(lines, n)
    else:
        _replace_line(lines, n, f"{indent}import {typ or ''}{', '.join(parts)} from {source};")
    return True


def _js_line_regex(lines, n, pattern, repl, only_one=False):
    line = lines[n - 1]
    hits = len(re.findall(pattern, line))
    if not hits or (only_one and hits != 1):
        return False
    _replace_line(lines, n, re.sub(pattern, repl, line, count=1))
    return True


def _whole_statement(line, starts):
    s = line.strip()
    return s.startswith(starts) and s.endswith((";", ")")) and s.count(";") <= 1


# ====================================================================
#  Consertos de HTML / CSS
# ====================================================================
def _html_after_head(lines, snippet):
    for k, line in enumerate(lines):
        m = re.search(r"<head\b[^>]*>", line, re.I)
        if m:
            indent = re.match(r"\s*", line).group() + "  "
            lines[k] = line[:m.end()] + "\n" + indent + snippet + line[m.end():]
            return True
    return False


def _css_empty(lines, n):
    line = lines[n - 1]
    if re.search(r"\{\s*\}", line):
        _delete_statement_line(lines, n)
        return True
    if "{" in line and not line.strip().endswith("}"):
        for k in range(n, min(n + 5, len(lines))):
            if lines[k].strip() == "}":
                del lines[n - 1:k + 1]
                return True
            if lines[k].strip():
                return False
    return False


# ====================================================================
#  Despachante
# ====================================================================
def _apply(lines, issue, language, filename=""):
    rule, n, msg = issue.get("rule"), issue["line"], issue["msg"]
    if not (1 <= n <= len(lines)) and rule not in ("html_doctype",):
        return False
    line = lines[n - 1] if 1 <= n <= len(lines) else ""
    if rule == "eq_none":
        new = re.sub(r"\s*!=\s*None\b", " is not None", line)
        new = re.sub(r"\s*==\s*None\b", " is None", new)
        if new == line:
            return False
        _replace_line(lines, n, new)
        return True
    if rule == "bare_except":
        return _js_line_regex(lines, n, r"\bexcept\s*:", "except Exception:")
    if rule == "open_encoding":
        return _py_open_encoding(lines, n)
    if rule == "sorted_first":
        return (_js_line_regex(lines, n, r"\bsorted\(([^()]*)\)\[0\]", r"min(\1)")
                or _js_line_regex(lines, n, r"\bsorted\(([^()]*)\)\[-1\]", r"max(\1)"))
    if rule == "unused_import":
        shown = _quoted(msg)
        if language == "python":
            return _py_unused_import(lines, n, shown)
        if language == "java":
            if line.strip().startswith("import ") and line.strip().endswith(";") and line.count(";") == 1:
                _delete_statement_line(lines, n)
                return True
            return False
        return _js_unused_import(lines, n, shown)
    if rule == "js_var":
        return _js_line_regex(lines, n, r"\bvar\b", "let")
    if rule == "loose_eq":
        op = _quoted(msg)
        pattern = r"(?<![=!<>])==(?!=)" if op == "==" else r"!=(?!=)"
        return _js_line_regex(lines, n, pattern, "===" if op == "==" else "!==", only_one=True)
    if rule == "debugger":
        if line.strip() in ("debugger;", "debugger"):
            _delete_statement_line(lines, n)
            return True
        return _js_line_regex(lines, n, r"\bdebugger;\s*", "")
    if rule == "print_debug":
        if _whole_statement(line, ("console.", "System.out.", "System.err.", "Console.Write")) or \
                re.fullmatch(r"\s*\w+\.printStackTrace\(\);\s*", line.rstrip("\r\n")):
            _delete_statement_line(lines, n)
            return True
        return False
    if rule == "html_blank":
        if re.search(r"\brel\s*=", line, re.I):
            return False
        return _js_line_regex(lines, n, r"""(target\s*=\s*["']_blank["'])""", r'\1 rel="noopener noreferrer"')
    if rule == "html_alt":
        return _js_line_regex(lines, n, r"<img\b(?![^>]*\balt\s*=)", '<img alt=""')
    if rule == "html_lang":
        return _js_line_regex(lines, n, r"<html\b(?![^>]*\blang\s*=)", '<html lang="pt-BR"')
    if rule == "html_doctype":
        lines.insert(0, "<!DOCTYPE html>\n")
        return True
    if rule == "html_viewport":
        return _html_after_head(lines, '<meta name="viewport" content="width=device-width, initial-scale=1">')
    if rule == "html_title":
        title = os.path.splitext(os.path.basename(filename))[0].replace("_", " ").title() or "Página"
        return _html_after_head(lines, f"<title>{title}</title>")
    if rule == "html_http":
        url = _quoted(msg)
        if not url.startswith("http://") or url not in line:
            return False
        _replace_line(lines, n, line.replace(url, "https://" + url[len("http://"):], 1))
        return True
    if rule == "css_empty":
        return _css_empty(lines, n)
    return False


def read_for_edit(path):
    """(texto, codificação) do arquivo, do jeito que ele está no disco (BOM e quebras de linha preservados)."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        enc, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        return raw.decode(enc), enc
    except (SyntaxError, UnicodeDecodeError, LookupError):
        pass
    try:
        return raw.decode("cp1252"), "cp1252"
    except UnicodeDecodeError as exc:
        raise AnalysisError("Não dá pra editar esse arquivo com segurança (codificação desconhecida).") from exc


def write_edit(path, text, encoding):
    with open(path, "wb") as f:
        f.write(text.encode(encoding))


def comment_marker(language):
    start, end = COMMENT.get(language, ("// ", ""))
    return f"{start}aranha: ignore{end}"


def ignore_line(text, line, language):
    """Acrescenta o comentário `aranha: ignore` no fim da linha."""
    lines = _split(text)
    if not (1 <= line <= len(lines)):
        return None
    raw = lines[line - 1]
    if "aranha: ignore" in raw:
        return None
    _replace_line(lines, line, raw.rstrip("\r\n").rstrip() + "  " + comment_marker(language))
    return "".join(lines)


def fix_text(text, issue, language, filename=""):
    """Texto consertado pra um aviso (ou None se não der com segurança)."""
    if not can_fix(issue, language):
        return None
    lines = _split(text)
    if not _apply(lines, issue, language, filename):
        return None
    new = "".join(lines)
    return new if new != text and is_valid(language, text, new) else None


def fix_many(text, issues, language, filename=""):
    """Conserta todos que der, de baixo pra cima (assim os números das linhas de cima não mudam)."""
    lines, applied = _split(text), []
    inserts = ("html_doctype", "html_viewport", "html_title")       # acrescentam linhas: ficam pro fim
    todo = sorted((i for i in issues if can_fix(i, language)),
                  key=lambda i: (i.get("rule") in inserts, -i["line"]))
    for iss in todo:
        trial = list(lines)
        if _apply(trial, iss, language, filename) and is_valid(language, "".join(lines), "".join(trial)):
            lines = trial
            applied.append(iss)
    new = "".join(lines)
    return (new, applied) if applied else (text, [])


# ====================================================================
#  Segurança: o conserto não pode quebrar o arquivo
# ====================================================================
def _ts_errors(language, text):
    from aranha_langs import parse
    tree = parse(language, text.encode("utf-8"))
    count, stack = 0, [tree.root_node]
    while stack:
        n = stack.pop()
        if n.type == "ERROR" or n.is_missing:
            count += 1
        stack.extend(n.children)
    return count


def is_valid(language, old, new):
    if language == "python":
        try:
            ast.parse(new)
            return True
        except SyntaxError:
            return False
    try:
        return _ts_errors(language, new) <= _ts_errors(language, old)
    except Exception:  # noqa: BLE001 - sem tree-sitter não dá pra conferir: na dúvida, não conserta
        return False


def make_diff(old, new, name="arquivo"):
    """Linhas de um diff curtinho (antes → depois) pra mostrar na prévia."""
    return list(difflib.unified_diff(old.splitlines(), new.splitlines(), f"{name} (antes)",
                                     f"{name} (depois)", n=2, lineterm=""))
