"""
🕷️ Assistente Aranha · regras de cada linguagem

Cada regra de chamada é uma linha numa tabela:
    (teste, categoria, gravidade, aviso, campos)
  • teste(w, nó, nome, último)  → True se a regra vale (w é o CodeWalker; "último" é o pedaço depois do ponto)
  • campos                      → dict pro texto do aviso, ou uma função que monta esse dict
A primeira regra que bater ganha (igual a um if/elif).

Regras que olham outros tipos de nó (atribuição, comparação, `defer`...) são funções pequenas,
registradas em NODE_RULES pelo tipo do nó.

Pra criar uma regra nova: escreva o texto em ISSUES (aranha_core.py) e acrescente uma linha aqui.
"""

import os
import re

WEAK_ALGOS = {"md5", "sha1", "sha-1"}
UNSAFE_C = {"strcpy": "strncpy/strlcpy ou std::string", "strcat": "strncat/strlcat ou std::string",
            "sprintf": "snprintf", "vsprintf": "vsnprintf"}
SHELLS = {"sh", "bash", "zsh", "cmd", "cmd.exe", "powershell"}


# ---------------------------------------------------------------- ajudantes
def NAME(w, n, name, last):
    return {"name": name}


def LAST(w, n, name, last):
    return {"name": last}


def weak_algo(w, n, index=0):
    algo = (w.string_value(w.first_arg(n, index)) or "").lower()
    return algo if algo in WEAK_ALGOS else ""


def interpolated(w, n):
    arg = w.first_arg(n)
    return arg is not None and any(c.type == "interpolation" for c in arg.children)


def shell_arg(w, n, index=0):
    return (w.string_value(w.first_arg(n, index)) or "") in SHELLS


def no_dot(name):
    return "." not in name


# ---------------------------------------------------------------- chamadas: (teste, categoria, gravidade, aviso, campos)
CALL_RULES = {
    "js": [
        (lambda w, n, name, last: name == "eval", "Segurança", "alta", "dangerous", {"name": "eval"}),
        (lambda w, n, name, last: last in ("setTimeout", "setInterval")
         and w.string_value(w.first_arg(n)) is not None, "Segurança", "média", "string_timer", LAST),
        (lambda w, n, name, last: name in ("document.write", "document.writeln"),
         "Segurança", "média", "xss_html", NAME),
        (lambda w, n, name, last: last == "execSync" or name in ("child_process.exec", "cp.exec", "childProcess.exec"),
         "Segurança", "alta", "risky_call", NAME),
        (lambda w, n, name, last: last == "createHash" and weak_algo(w, n), "Segurança", "baixa", "weak_hash",
         lambda w, n, name, last: {"name": f"{name}('{weak_algo(w, n)}')"}),
    ],
    "java": [
        (lambda w, n, name, last: last == "printStackTrace" and w.an.intensity >= 6,
         "Qualidade", "baixa", "print_debug", {"name": "printStackTrace()"}),
        (lambda w, n, name, last: last == "exec" and "Runtime" in w.text(n),
         "Segurança", "alta", "risky_call", {"name": "Runtime.exec"}),
        (lambda w, n, name, last: last == "readObject", "Segurança", "alta", "deserialize", NAME),
        (lambda w, n, name, last: name.endswith("MessageDigest.getInstance") and weak_algo(w, n),
         "Segurança", "baixa", "weak_hash",
         lambda w, n, name, last: {"name": f"MessageDigest.getInstance('{weak_algo(w, n)}')"}),
    ],
    "csharp": [
        (lambda w, n, name, last: last in ("Wait", "GetResult") and not w.first_arg(n),
         "Performance", "média", "cs_blocking", lambda w, n, name, last: {"name": name + "()"}),
        (lambda w, n, name, last: name.endswith("Process.Start"), "Segurança", "média", "risky_call",
         {"name": "Process.Start"}),
        (lambda w, n, name, last: name in ("MD5.Create", "SHA1.Create"), "Segurança", "baixa", "weak_hash", NAME),
    ],
    "c": [
        (lambda w, n, name, last: last == "gets", "Segurança", "alta", "unsafe_c",
         {"name": "gets", "fix": "fgets(buf, sizeof buf, stdin)"}),
        (lambda w, n, name, last: last in UNSAFE_C, "Segurança", "média", "unsafe_c",
         lambda w, n, name, last: {"name": last, "fix": UNSAFE_C[last]}),
        (lambda w, n, name, last: last in ("scanf", "fscanf", "sscanf")
         and "%s" in (w.string_value(w.first_arg(n, 0 if last == "scanf" else 1)) or ""),
         "Segurança", "média", "unsafe_c", lambda w, n, name, last: {"name": last, "fix": 'largura no formato, ex.: "%99s"'}),
        (lambda w, n, name, last: last in ("system", "popen", "_popen"), "Segurança", "alta", "risky_call", LAST),
        (lambda w, n, name, last: last in ("printf", "fprintf") and _format_from_variable(w, n, last),
         "Segurança", "média", "format_string", LAST),
        (lambda w, n, name, last: last in ("MD5", "SHA1"), "Segurança", "baixa", "weak_hash", LAST),
    ],
    "go": [
        (lambda w, n, name, last: name in ("exec.Command", "exec.CommandContext")
         and shell_arg(w, n, 1 if name.endswith("Context") else 0), "Segurança", "alta", "risky_call",
         lambda w, n, name, last: {"name": f"{name}(shell, ...)"}),
        (lambda w, n, name, last: name in ("md5.New", "md5.Sum", "sha1.New", "sha1.Sum"),
         "Segurança", "baixa", "weak_hash", NAME),
    ],
    "php": [
        (lambda w, n, name, last: last.lower() == "eval" and no_dot(name), "Segurança", "alta", "dangerous",
         {"name": "eval"}),
        (lambda w, n, name, last: last.lower() in ("exec", "system", "shell_exec", "passthru", "popen", "proc_open")
         and no_dot(name), "Segurança", "alta", "risky_call", lambda w, n, name, last: {"name": last.lower()}),
        (lambda w, n, name, last: last.lower() == "unserialize", "Segurança", "alta", "deserialize",
         {"name": "unserialize"}),
        (lambda w, n, name, last: last.lower() in ("md5", "sha1") and no_dot(name), "Segurança", "baixa",
         "weak_hash", lambda w, n, name, last: {"name": last.lower()}),
    ],
    "kotlin": [
        (lambda w, n, name, last: last == "exec" and "Runtime" in w.text(n), "Segurança", "alta", "risky_call",
         {"name": "Runtime.exec"}),
        (lambda w, n, name, last: name.endswith("MessageDigest.getInstance") and weak_algo(w, n),
         "Segurança", "baixa", "weak_hash",
         lambda w, n, name, last: {"name": f"MessageDigest.getInstance('{weak_algo(w, n)}')"}),
    ],
    "rust": [
        (lambda w, n, name, last: last == "unwrap" and w.an.intensity >= 5, "Qualidade", "baixa", "rs_unwrap", {}),
        (lambda w, n, name, last: name.endswith("Command.new") and shell_arg(w, n), "Segurança", "alta",
         "risky_call", {"name": "Command::new(shell)"}),
    ],
    "ruby": [
        (lambda w, n, name, last: last in ("eval", "instance_eval", "class_eval") and w.first_arg(n) is not None,
         "Segurança", "alta", "dangerous", LAST),
        (lambda w, n, name, last: last in ("system", "exec", "spawn") and no_dot(name) and interpolated(w, n),
         "Segurança", "alta", "risky_call", LAST),
        (lambda w, n, name, last: last in ("system", "exec", "spawn") and no_dot(name),
         "Segurança", "média", "risky_call", LAST),
        (lambda w, n, name, last: name in ("Marshal.load", "YAML.load", "Psych.load"),
         "Segurança", "alta", "deserialize", NAME),
        (lambda w, n, name, last: re.match(r"Digest\.(MD5|SHA1)\.", name), "Segurança", "baixa", "weak_hash",
         lambda w, n, name, last: {"name": name.rsplit(".", 1)[0]}),
        (lambda w, n, name, last: last in ("where", "find_by_sql", "execute", "exec_query", "select_all", "order",
                                           "having") and interpolated(w, n), "Segurança", "alta", "sql_concat", NAME),
    ],
}

# construtores (`new X`): (teste(w, nó, nome), categoria, gravidade, aviso, campos)
NEW_RULES = {
    "js": [(lambda w, n, name: name == "Function", "Segurança", "alta", "dangerous", {"name": "new Function"})],
    "java": [(lambda w, n, name: name == "ProcessBuilder", "Segurança", "média", "risky_call",
              {"name": "new ProcessBuilder"})],
    "csharp": [
        (lambda w, n, name: name in ("BinaryFormatter", "NetDataContractSerializer", "SoapFormatter"),
         "Segurança", "alta", "deserialize", lambda w, n, name: {"name": "new " + name}),
        (lambda w, n, name: name in ("MD5CryptoServiceProvider", "SHA1CryptoServiceProvider", "SHA1Managed"),
         "Segurança", "baixa", "weak_hash", lambda w, n, name: {"name": name}),
        (lambda w, n, name: name.endswith("Command") and w.is_dynamic_sql(w.first_arg(n)),
         "Segurança", "alta", "sql_concat", lambda w, n, name: {"name": "new " + name}),
    ],
}


def _format_from_variable(w, n, last):
    fmt = w.first_arg(n, 0 if last == "printf" else 1)
    return fmt is not None and fmt.type not in ("string_literal", "concatenated_string")


# ---------------------------------------------------------------- outros nós (uma função por tipo de nó)
def js_assignment(w, n, ctx):
    left = n.child_by_field_name("left")
    prop = left.child_by_field_name("property") if left is not None else None
    if prop is not None and w.text(prop) in ("innerHTML", "outerHTML") \
            and w.string_value(n.child_by_field_name("right")) is None:
        w.an.issue("Segurança", "média", w.line(n), "xss_html", name=w.text(prop))


def loose_equality(nulls):
    def rule(w, n, ctx):
        op = w.text(n.child_by_field_name("operator"))
        if op not in ("==", "!="):
            return
        sides = {w.text(n.child_by_field_name(s)).lower() for s in ("left", "right")}
        if not sides & nulls:                     # `x == null` é o jeito idiomático de testar nulo
            w.an.issue("Qualidade", "baixa", w.line(n), "loose_eq", name=op, fix=op + "=")
    return rule


def js_var(w, n, ctx):
    if w.an.intensity >= 3:
        decl = next((c for c in n.named_children if c.type == "variable_declarator"), None)
        w.an.issue("Qualidade", "baixa", w.line(n), "js_var", name=w.text(w._field(decl, "name")) if decl else "?")


def js_jsx_attribute(w, n, ctx):
    if w.text(n).startswith("dangerouslySetInnerHTML"):
        w.an.issue("Segurança", "média", w.line(n), "xss_html", name="dangerouslySetInnerHTML")


def ts_any(w, n, ctx):
    if w.text(n) == "any" and w.an.intensity >= 5:
        owner = n.parent.parent if n.parent is not None and n.parent.parent is not None else n
        w.an.issue("Qualidade", "baixa", w.line(n), "ts_any", name=w.text(owner).split("\n")[0][:40])


def java_string_equality(w, n, ctx):
    if any(ch.type in ("==", "!=") for ch in n.children) and any(ch.type == "string_literal" for ch in n.named_children):
        w.an.issue("Qualidade", "média", w.line(n), "java_str_eq")


def cs_async_void(w, n, ctx):
    mods = {w.text(c) for c in n.children if c.type == "modifier"}
    returns = w.text(n.child_by_field_name("returns") or n.child_by_field_name("type"))
    if "async" in mods and returns == "void" and "EventArgs" not in w.text(n.child_by_field_name("parameters")):
        w.an.issue("Qualidade", "média", w.line(n), "cs_async_void", name=w.text(n.child_by_field_name("name")))


def cs_result(w, n, ctx):
    if w.text(n.child_by_field_name("name")) == "Result" and w.an.intensity >= 4:
        w.an.issue("Performance", "média", w.line(n), "cs_blocking", name=w.text(n))


def goto(w, n, ctx):
    w.an.issue("Qualidade", "baixa", w.line(n), "goto")


def cpp_using_namespace(w, n, ctx):
    text = w.text(n)
    if "namespace" in text and "std" in text:
        header = os.path.splitext(w.an.filepath)[1].lower() in (".h", ".hpp", ".hh")
        w.an.issue("Qualidade", "média" if header else "baixa", w.line(n), "using_ns",
                   where="num arquivo de cabeçalho" if header else "no arquivo")


def go_defer(w, n, ctx):
    if ctx.loop:
        w.an.issue("Performance", "média", w.line(n), "defer_loop")


def go_insecure_tls(w, n, ctx):
    if re.match(r"InsecureSkipVerify\s*:\s*true", w.text(n)):
        w.an.issue("Segurança", "média", w.line(n), "verify_false", name="tls.Config")


def php_echo(w, n, ctx):
    if re.search(r"\$_(GET|POST|REQUEST|COOKIE)\b", w.text(n)):
        w.an.issue("Segurança", "média", w.line(n), "xss_html", name="echo $_GET/$_POST")


def shell_backticks(w, n, ctx):
    if w.k == "php" or any(c.type == "interpolation" for c in n.children):
        w.an.issue("Segurança", "alta", w.line(n), "risky_call", name="`comando`")


def kotlin_bang(w, n, ctx):
    if w.text(n).endswith("!!") and w.an.intensity >= 5:
        w.an.issue("Qualidade", "baixa", w.line(n), "kt_bang", name=w.text(n)[:30])


def rust_macro(w, n, ctx):
    macro = w.text(n.child_by_field_name("macro"))
    if macro in ("println", "print", "eprintln", "dbg") and w.an.intensity >= 6:
        w.an.issue("Qualidade", "baixa", w.line(n), "print_debug", name=macro + "!")
    elif macro in ("todo", "unimplemented"):
        w.an.issue("Qualidade", "média", w.line(n), "rs_todo", name=macro + "!()")


def rust_unsafe(w, n, ctx):
    w.an.issue("Segurança", "média", w.line(n), "rs_unsafe")


def js_debugger(w, n, ctx):
    w.an.issue("Qualidade", "média", w.line(n), "debugger")


NODE_RULES = {
    "js": {"assignment_expression": js_assignment, "binary_expression": loose_equality({"null", "undefined"}),
           "variable_declaration": js_var, "debugger_statement": js_debugger, "jsx_attribute": js_jsx_attribute,
           "predefined_type": ts_any},
    "java": {"binary_expression": java_string_equality},
    "csharp": {"method_declaration": cs_async_void, "member_access_expression": cs_result, "goto_statement": goto},
    "c": {"goto_statement": goto, "using_declaration": cpp_using_namespace},
    "go": {"defer_statement": go_defer, "keyed_element": go_insecure_tls},
    "php": {"echo_statement": php_echo, "shell_command_expression": shell_backticks,
            "binary_expression": loose_equality({"null"})},
    "kotlin": {"unary_expression": kotlin_bang, "postfix_expression": kotlin_bang},
    "rust": {"macro_invocation": rust_macro, "unsafe_block": rust_unsafe},
    "ruby": {"subshell": shell_backticks},
}

GROUP = {"javascript": "js", "typescript": "js", "tsx": "js", "cpp": "c"}


def _apply(w, rules, node, *args):
    for test, category, severity, key, fields in rules:
        if test(w, node, *args):
            fmt = fields(w, node, *args) if callable(fields) else fields
            w.an.issue(category, severity, w.line(node), key, **fmt)
            return


def run_call(w, node, name):
    _apply(w, CALL_RULES.get(GROUP.get(w.k, w.k), ()), node, name, name.rsplit(".", 1)[-1])


def run_new(w, node, name):
    _apply(w, NEW_RULES.get(GROUP.get(w.k, w.k), ()), node, name)


def run_node(w, node, ctx):
    rule = NODE_RULES.get(GROUP.get(w.k, w.k), {}).get(node.type)
    if rule:
        rule(w, node, ctx)
