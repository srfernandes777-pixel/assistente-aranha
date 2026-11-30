"""
🕷️ Assistente Aranha · base comum dos analisadores

Aqui ficam as coisas que todas as linguagens compartilham: cores e nomes dos tipos de nó,
o texto de cada aviso (com a dica de como resolver), a leitura do arquivo, a nota A–F
e a classe BaseAnalyzer, que cada linguagem estende.
"""

import fnmatch
import io
import json
import os
import re
import tokenize

# ------------------------------------------------------------------ Tipos de nó e gravidade
TYPE_ORDER = ["module", "class", "function", "import", "call"]
TYPE_RANK = {t: i for i, t in enumerate(TYPE_ORDER)}
TYPE_COLORS = {"module": "#1abc9c", "class": "#e74c3c", "function": "#3498db",
               "import": "#e67e22", "call": "#9b59b6"}
# (plural, singular) — cada linguagem pode trocar (no HTML, "classe" vira "seção")
DEFAULT_LABELS = {"module": ("Módulo", "Módulo"), "class": ("Classes", "Classe"),
                  "function": ("Funções", "Função"), "import": ("Imports", "Import"),
                  "call": ("Chamadas externas", "Chamada externa")}
CONTAINER_TYPES = ("module", "class", "function")

SEVERITY_ICON = {"alta": "🔴", "média": "🟠", "baixa": "🟡"}
SEVERITY_COLOR = {"alta": "#ff5252", "média": "#ff9f43", "baixa": "#f1c40f"}
SEVERITY_RANK = {"alta": 0, "média": 1, "baixa": 2}
GRADE_COLOR = {"A": "#2ecc71", "B": "#7bd88f", "C": "#f1c40f", "D": "#ff9f43", "F": "#ff5252"}
GRADE_ORDER = "ABCDF"
FOCUS_VALUES = ["Todos", "Performance", "Segurança", "Arquitetura", "Qualidade"]

# ------------------------------------------------------------------ Linguagens e extensões
LANGUAGES = {   # chave -> (nome bonito, cor do selo)
    "python": ("Python", "#3776ab"), "javascript": ("JavaScript", "#e8c547"),
    "typescript": ("TypeScript", "#3178c6"), "tsx": ("TypeScript (TSX)", "#3178c6"),
    "java": ("Java", "#e76f00"), "csharp": ("C#", "#9b4f96"), "c": ("C", "#5c6bc0"),
    "cpp": ("C++", "#00599c"), "html": ("HTML", "#e44d26"), "css": ("CSS", "#2965f1"),
    "go": ("Go", "#00add8"), "php": ("PHP", "#777bb4"), "kotlin": ("Kotlin", "#7f52ff"),
    "rust": ("Rust", "#b7410e"), "ruby": ("Ruby", "#cc342d"),
}
EXTENSIONS = {
    ".py": "python", ".pyw": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript",
    ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx",
    ".java": "java", ".cs": "csharp",
    ".c": "c", ".h": "cpp", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".html": "html", ".htm": "html", ".css": "css",
    ".go": "go", ".php": "php", ".kt": "kotlin", ".kts": "kotlin", ".rs": "rust", ".rb": "ruby",
}
SKIP_DIRS = {".venv", "venv", "env", ".env", "build", "dist", "__pycache__", ".git", ".idea",
             ".vscode", "node_modules", "site-packages", ".tox", ".mypy_cache", ".pytest_cache",
             "bin", "obj", "target", ".gradle", "coverage", ".next", ".nuxt", "vendor"}


def language_of(path):
    """Chave da linguagem pelo nome do arquivo (ou None se não for suportado)."""
    return EXTENSIONS.get(os.path.splitext(path)[1].lower())


def is_minified(path):
    return bool(re.search(r"[.-]min\.(js|css)$", path, re.I))


# ------------------------------------------------------------------ Avisos: (mensagem, dica)
ISSUES = {
    "class_no_doc": ("A classe `{name}` tá sem docstring.",
                     "Uma linha explicando pra que ela serve já ajuda muito quem chegar depois (inclusive você)."),
    "class_big": ("A classe `{name}` tá grandona ({n} métodos).",
                  "Dá pra separar em classes menores, cada uma cuidando de uma coisa só."),
    "complex": ("`{name}` tá complexa demais ({n} caminhos possíveis).",
                "Quebra em funções menores ou usa retorno antecipado (early return) pra diminuir os if aninhados."),
    "long_func": ("`{name}` tá longa ({n} linhas).",
                  "Função que faz muita coisa é difícil de testar. Tenta separar em passos com nome claro."),
    "many_args": ("`{name}` recebe parâmetro demais ({n}).",
                  "Agrupa os parâmetros num objeto/dataclass ou divide a função em duas."),
    "mutable_default": ("Valor padrão mutável (lista/dict/set) em `{name}`.",
                        "Esse valor é criado uma vez só e compartilhado entre as chamadas. Usa `None` e cria dentro da função."),
    "no_doc": ("`{name}` é pública e tá sem docstring.",
               "Uma linha dizendo o que ela faz e o que devolve já resolve."),
    "star_import": ("Import curinga (`*`) de `{name}`.",
                    "Importa só o que precisa. Assim fica fácil saber de onde cada nome vem."),
    "unused_import": ("O import `{name}` não tá sendo usado.",
                      "Pode apagar. Menos import, código mais limpo e carregamento mais rápido."),
    "dead_code": ("`{name}` parece não ser usada em lugar nenhum desse arquivo.",
                  "Se ninguém usa mesmo, apaga. Se outro arquivo usa, pode ignorar esse aviso."),
    "bare_except": ("`except` sem tipo: pega tudo, até Ctrl+C.",
                    "Diz qual erro você espera (ex.: `except ValueError:`)."),
    "swallow": ("Esse `except` engole o erro com `pass`.",
                "Se der ruim você nem fica sabendo. No mínimo registra num log."),
    "global": ("Uso de `global`: {name}.",
               "Estado global deixa o código imprevisível. Passa por parâmetro ou guarda numa classe."),
    "assert_o": ("`assert` some quando roda com `python -O`.",
                 "Não usa assert pra validar entrada de usuário; levanta uma exceção de verdade."),
    "dangerous": ("Uso de `{name}`.",
                  "Executar código dinâmico é perigoso se qualquer pedaço vier de fora. Tem alternativa mais segura?"),
    "risky_call": ("Chamada sensível: `{name}`.",
                   "Confere se o dado que entra aí vem de fonte confiável."),
    "shell_true": ("`shell=True` em `{name}`.",
                   "Abre porta pra injeção de comando. Passa os argumentos como lista e tira o shell=True."),
    "verify_false": ("`verify=False` em `{name}` desliga a checagem de certificado.",
                     "Deixa a conexão aberta pra ataque. Mantém a verificação ligada."),
    "no_timeout": ("`{name}` sem `timeout`.",
                   "Sem timeout a requisição pode ficar pendurada pra sempre. Coloca `timeout=10`, por exemplo."),
    "secret": ("`{name}` parece ter um segredo escrito direto no código.",
               "Tira do código: usa variável de ambiente ou um cofre de segredos."),
    "weak_hash": ("`{name}` é um hash fraco.",
                  "Pra senha usa bcrypt/argon2; pra integridade, sha256."),
    "nested_loop": ("Loop dentro de loop (nível {n}).",
                    "Pode virar O(n²) ou pior. Vê se um dict/set resolve sem o loop de dentro."),
    "in_list": ("`in` numa lista (`{name}`) dentro de loop.",
                "Procurar em lista é lento. Transforma em `set` antes do loop."),
    "str_concat": ("String sendo montada com `+=` dentro de loop.",
                   "Junta os pedaços numa lista e usa `''.join(lista)` no final."),
    "re_compile": ("`re.compile` dentro de loop.",
                   "Compila uma vez fora do loop e reaproveita."),
    "sorted_first": ("`sorted(...)[{idx}]` só pra pegar o {what}.",
                     "`{fn}()` faz o mesmo sem ordenar tudo."),
    "eq_none": ("Comparação com `None` usando `==`.",
                "Usa `is None` / `is not None`."),
    "todo": ("Comentário pendente: {name}",
             "Resolve de vez ou transforma numa tarefa de verdade."),
    "eq_bool": ("Comparação com `{name}` usando `==`.",
                "Escreve só `if x:` (ou `if not x:`). Fica mais curto e funciona com qualquer valor."),
    "open_encoding": ("`{name}` sem `encoding`.",
                      "No Windows o padrão é cp1252 e acento vira bagunça. Coloca `encoding=\"utf-8\"`."),
    "unreachable": ("Código que nunca roda (vem depois de um `{name}`).",
                    "Tudo depois de return/raise/break/continue no mesmo bloco é ignorado. Apaga ou move pra antes."),
    "shadow_builtin": ("`{name}` esconde a função nativa do Python com o mesmo nome.",
                       "Depois disso `{name}(...)` para de funcionar nesse trecho. Troca por um nome tipo `{name}_`."),
    "redefined": ("`{name}` foi definida de novo (a primeira tá na linha {n}).",
                  "A versão de cima nunca vai ser usada. Apaga uma delas ou dá nomes diferentes."),
}

ISSUES.update({
    # -------- comuns a várias linguagens
    "empty_catch": ("Bloco `catch` vazio: o erro some sem deixar rastro.",
                    "No mínimo registra num log. Se for de propósito, escreve um comentário dizendo o porquê."),
    "broad_catch": ("`catch ({name})` pega qualquer erro.",
                    "Pega só o tipo de erro que você sabe tratar. O resto deixa subir."),
    "print_debug": ("`{name}` parece ter sobrado de depuração.",
                    "Troca por um logger de verdade ou apaga antes de publicar."),
    "sql_concat": ("SQL montado juntando texto com variável em `{name}`.",
                   "Abre porta pra SQL injection. Usa parâmetros (`?`, `@id`, `$1`) em vez de juntar texto."),
    "deserialize": ("`{name}` desserializa dados.",
                    "Desserializar dado que veio de fora pode executar código. Usa JSON ou confere a origem."),
    "goto": ("Uso de `goto`.",
             "Fica difícil de seguir. Um loop, uma função ou um return antecipado resolvem quase sempre."),
    # -------- JavaScript / TypeScript
    "xss_html": ("`{name}` recebe HTML montado no código.",
                 "Se tiver dado do usuário no meio, vira XSS. Usa `textContent` ou sanitiza antes."),
    "loose_eq": ("Comparação com `{name}` em vez de `{fix}`.",
                 "`==` converte os tipos escondido (\"0\" == 0 dá true). Usa `===` / `!==`."),
    "js_var": ("`var` declarando `{name}`.",
               "Usa `const` (ou `let` se o valor muda). `var` vaza do bloco e confunde."),
    "debugger": ("`debugger` esquecido no código.",
                 "Apaga antes de publicar: ele pausa a página de quem abrir o DevTools."),
    "ts_any": ("Tipo `any` em `{name}`.",
               "`any` desliga a checagem do TypeScript. Tenta um tipo de verdade ou `unknown`."),
    "ts_ignore": ("`@ts-ignore` cala um erro do TypeScript.",
                  "Corrige o tipo ou usa `@ts-expect-error` com um comentário explicando."),
    "string_timer": ("`{name}` com texto em vez de função.",
                     "Isso roda o texto como código (igual eval). Passa uma função: `{name}(() => ...)`."),
    # -------- Java / C#
    "java_str_eq": ("Texto comparado com `==`.",
                    "Em Java `==` compara se é o mesmo objeto, não o texto. Usa `.equals(...)`."),
    "cs_async_void": ("`{name}` é `async void`.",
                      "Se der erro ali o programa cai e ninguém consegue esperar a tarefa. Usa `async Task` "
                      "(só evento de tela, tipo clique de botão, pode ser async void)."),
    "cs_blocking": ("`{name}` trava esperando uma tarefa assíncrona.",
                    "`.Result` e `.Wait()` podem congelar o app (deadlock). Usa `await`."),
    # -------- C / C++
    "unsafe_c": ("`{name}` não confere o tamanho do buffer.",
                 "Pode estourar a memória (buffer overflow). Usa `{fix}`."),
    "format_string": ("`{name}` usa uma variável como formato.",
                      "Se o texto vier de fora, dá pra ler ou escrever memória. Usa `{name}(\"%s\", texto)`."),
    "using_ns": ("`using namespace std;` {where}.",
                 "Puxa tudo do std pro escopo e pode dar conflito de nome. Prefere `std::` ou usings específicos."),
    # -------- Go / Kotlin / Rust
    "defer_loop": ("`defer` dentro de loop.",
                   "Cada volta empilha um defer que só roda no fim da função (arquivo/conexão fica aberto). "
                   "Move o corpo do loop pra uma função ou fecha na mão."),
    "kt_bang": ("`!!` força um valor que pode ser nulo: `{name}`.",
                "Se vier null o app quebra. Usa `?.`, `?:` ou um `if (x != null)`."),
    "rs_unwrap": ("`.unwrap()` derruba o programa se der erro.",
                  "Usa `?` pra repassar o erro, `match`/`if let` pra tratar, ou `.expect(\"motivo\")` no mínimo."),
    "rs_unsafe": ("Bloco `unsafe`.",
                  "Aqui o Rust para de te proteger da memória. Comenta por que é seguro ou procura uma alternativa."),
    "rs_todo": ("`{name}` ainda não foi feito.",
                "Esse trecho derruba o programa quando roda. Termina a implementação antes de publicar."),
    # -------- HTML
    "html_alt": ("`<img>` sem texto alternativo (`alt`).",
                 "Quem usa leitor de tela não sabe o que a imagem mostra. Descreve em `alt=\"...\"` "
                 "(ou `alt=\"\"` se for só enfeite)."),
    "html_title": ("A página não tem `<title>`.",
                   "O título aparece na aba e no Google. Coloca um `<title>` dentro do `<head>`."),
    "html_lang": ("`<html>` sem o atributo `lang`.",
                  "Diz o idioma (ex.: `lang=\"pt-BR\"`) pra leitor de tela e tradutor acertarem."),
    "html_viewport": ("Falta `<meta name=\"viewport\">`.",
                      "Sem ele a página aparece minúscula no celular."),
    "html_doctype": ("Falta `<!DOCTYPE html>` no começo.",
                     "Sem ele o navegador entra no modo antigo de compatibilidade e o layout pode quebrar."),
    "html_blank": ("Link com `target=\"_blank\"` sem `rel=\"noopener\"`.",
                   "A página aberta ganha acesso à sua aba. Coloca `rel=\"noopener noreferrer\"`."),
    "html_http": ("`{name}` é carregado por `http://` (sem cadeado).",
                  "Troca por `https://`. Senão o navegador pode bloquear ou alguém pode trocar o arquivo no caminho."),
    "html_inline_js": ("JavaScript direto no atributo `{name}`.",
                       "Move pro arquivo .js com `addEventListener`: fica organizado e funciona com CSP."),
    "html_inline_style": ("Estilo escrito direto no atributo `style`.",
                          "Cria uma classe no CSS: fica reaproveitável e fácil de mudar."),
    "html_deprecated": ("`<{name}>` é uma tag antiga, que já saiu do HTML.",
                        "Faz o mesmo efeito com CSS."),
    "html_dup_id": ("O id `{name}` aparece mais de uma vez (o primeiro tá na linha {n}).",
                    "id tem que ser único na página. Pra repetir, usa classe."),
    "html_label": ("Campo `<{name}>` sem rótulo.",
                   "Liga um `<label for=\"id\">` ou coloca `aria-label`, pra todo mundo saber o que preencher."),
    "js_href": ("Link com `javascript:` no href.",
                "Usa um `<button>` com evento: `javascript:` em link atrapalha acessibilidade e segurança."),
    # -------- CSS
    "css_important": ("`!important` em `{name}`.",
                      "Vira briga de quem é mais forte. Ajusta o seletor em vez de forçar."),
    "css_id": ("Seletor com id: `{name}`.",
               "id tem peso alto demais e não dá pra reaproveitar. Prefere classe."),
    "css_deep": ("Seletor muito aninhado ({n} níveis): `{name}`.",
                 "Fica frágil (qualquer mudança no HTML quebra). Uma classe direta no elemento resolve."),
    "css_universal": ("Seletor universal `*` em `{name}`.",
                      "Vale pra todos os elementos da página e pode pesar. Restringe se der."),
    "css_dup": ("O seletor `{name}` aparece de novo (o primeiro tá na linha {n}).",
                "Junta as regras num lugar só, senão uma sobrescreve a outra sem você perceber."),
    "css_empty": ("Regra vazia: `{name}`.", "Pode apagar."),
    "css_import": ("`@import` de `{name}`.",
                   "Carrega um arquivo depois do outro e atrasa a página. Usa `<link>` no HTML ou junta os arquivos."),
    "css_zindex": ("`z-index: {n}` em `{name}`.",
                   "Número gigante vira corrida pra ver quem fica na frente. Organiza as camadas com poucos valores."),
})

SYNTAX_ERROR = "Erro de sintaxe na linha {line}: {msg}"
MISSING_ENGINE = ("Pra analisar {lang} falta instalar o leitor dessa linguagem.\n\n"
                  "No terminal, com o ambiente ativado:\n    pip install -r requirements.txt")

SECRET_RE = re.compile(r"(passw(or)?d|pwd|senha|secret|token|api[_-]?key|private[_-]?key)", re.I)
TODO_RE = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
IGNORE_RE = re.compile(r"\baranha\s*:\s*ignor", re.I)     # "aranha: ignore" (ou "ignorar") num comentário
ENV_NAME_RE = re.compile(r"[A-Z][A-Z0-9_]*")


class AnalysisError(Exception):
    """Erro com mensagem já pronta pra mostrar pra pessoa."""


# ------------------------------------------------------------------ Configuração por projeto (.aranha.json)
CONFIG_NAME = ".aranha.json"
LIMIT_KEYS = {"complexidade": "max_complexity", "linhas_funcao": "max_lines", "parametros": "max_args",
              "metodos_classe": "max_methods"}
CONFIG_TEMPLATE = {
    "_ajuda": ("Configuração da aranha pra este projeto. Apague as linhas que não quiser usar. "
               "Os nomes das regras aparecem no canto de cada aviso (ex.: no_doc, todo, print_debug)."),
    "rigor": 5,
    "ignorar_regras": ["todo"],
    "ignorar_pastas": ["migrations", "tests/fixtures"],
    "ignorar_arquivos": ["*.min.js", "*_pb2.py"],
    "limites": {"complexidade": 10, "linhas_funcao": 55, "parametros": 6, "metodos_classe": 15},
    "gravidade": {"print_debug": "média"},
}


def find_config(start):
    """Procura o .aranha.json na pasta do arquivo e vai subindo até achar (ou chegar na raiz)."""
    d = start if os.path.isdir(start) else os.path.dirname(os.path.abspath(start))
    while True:
        p = os.path.join(d, CONFIG_NAME)
        if os.path.isfile(p):
            return p
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def load_config(start):
    """Lê a configuração do projeto (ou {} se não tiver). Erro de digitação no JSON vira mensagem clara."""
    p = find_config(start)
    if not p:
        return {}
    try:
        with open(p, encoding="utf-8-sig") as f:
            data = json.load(f)
    except ValueError as exc:
        raise AnalysisError(f"O arquivo de configuração tem um erro de digitação:\n{p}\n\n{exc}") from exc
    except OSError:
        return {}
    if not isinstance(data, dict):
        raise AnalysisError(f"O arquivo {p} precisa ser um objeto JSON (começar com {{).")
    data["_path"] = p
    data["_root"] = os.path.dirname(p)
    return data


def write_config_template(folder):
    path = os.path.join(folder, CONFIG_NAME)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(CONFIG_TEMPLATE, f, ensure_ascii=False, indent=2)
    return path


def disable_rule(start, rule):
    """Coloca a regra em `ignorar_regras` do .aranha.json do projeto (cria o arquivo se precisar)."""
    path = find_config(start) or os.path.join(start if os.path.isdir(start) else os.path.dirname(start),
                                                CONFIG_NAME)
    data = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    rules = data.setdefault("ignorar_regras", [])
    if rule not in rules:
        rules.append(rule)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def path_ignored(path, config):
    """True se o arquivo cai em `ignorar_pastas` / `ignorar_arquivos` da configuração."""
    if not config:
        return False
    root = config.get("_root") or ""
    rel = os.path.relpath(path, root).replace("\\", "/") if root else path.replace("\\", "/")
    for folder in config.get("ignorar_pastas") or []:
        folder = folder.strip("/")
        if rel == folder or rel.startswith(folder + "/") or f"/{folder}/" in f"/{rel}":
            return True
    name = os.path.basename(path)
    return any(fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(rel, pat) for pat in config.get("ignorar_arquivos") or [])


def read_source(path):
    """Lê o arquivo respeitando BOM e `# -*- coding -*-`; se não for UTF-8, usa o padrão do Windows."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        enc, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)   # "utf-8-sig" já tira o BOM
        return raw.decode(enc)
    except (SyntaxError, UnicodeDecodeError, LookupError):
        return raw.decode("cp1252", errors="replace")


def looks_secret(value):
    """Texto com cara de segredo de verdade (e não um rótulo tipo 'Digite sua senha:')."""
    v = value.strip()
    return (len(v) >= 4 and not any(ch.isspace() for ch in v) and not v.endswith(":")
            and not ENV_NAME_RE.fullmatch(v)               # "API_TOKEN" é nome de variável de ambiente
            and not (v.startswith(("<", "{", "$")) or v.lower() in {"changeme", "xxxx", "none", "null"}))


def filter_issues(issues, focus):
    return [i for i in issues if focus == "Todos" or i["category"] == focus]


def grade_for(score):
    return next(g for limit, g in ((90, "A"), (80, "B"), (65, "C"), (50, "D"), (0, "F")) if score >= limit)


class BaseAnalyzer:
    """O que todo analisador tem: lista de nós, conexões, avisos, nota e o `# aranha: ignore`.

    Cada linguagem implementa `_analyze()`; quem usa só chama `scan(foco)`.
    """

    language = "python"
    labels = DEFAULT_LABELS

    def __init__(self, filepath, intensity=5, config=None):
        self.filepath = filepath
        self.config = load_config(filepath) if config is None else config
        try:
            intensity = int(self.config.get("rigor", intensity))
        except (TypeError, ValueError):
            pass
        self.intensity = max(1, min(10, intensity))
        intensity = self.intensity
        self.disabled_rules = set(self.config.get("ignorar_regras") or [])
        self.severity_override = {k: v for k, v in (self.config.get("gravidade") or {}).items()
                                  if v in SEVERITY_RANK}
        self.disabled_count = 0
        self.code = read_source(filepath)
        self.lines = self.code.splitlines()
        self.ignored_lines, self.ignored_count = set(), 0
        self.nodes, self.connections, self.issues = [], [], []
        self._link_set = set()
        self.score, self.grade, self.all_issues = 100, "A", []

        # O rigor ajusta os limites: quanto maior, mais exigente
        self.max_complexity = max(4, 15 - intensity)
        self.max_lines = max(20, 80 - intensity * 5)
        self.max_args = max(3, 9 - intensity // 2)
        self.max_methods = 20 - intensity
        for key, attr in LIMIT_KEYS.items():          # limites escritos no .aranha.json ganham do rigor
            value = (self.config.get("limites") or {}).get(key)
            if isinstance(value, int) and value > 0:
                setattr(self, attr, value)

        self.root_id = self.add_node(os.path.basename(filepath), "module", 1, end=max(len(self.lines), 1))

    @property
    def language_name(self):
        return LANGUAGES.get(self.language, (self.language,))[0]

    # ---------------------------------------------------------- utilidades
    def add_node(self, name, node_type, line, **extra):
        node_id = f"{node_type}_{len(self.nodes)}"
        self.nodes.append({"id": node_id, "name": name, "type": node_type, "line": line, **extra})
        return node_id

    def link(self, src, dst, kind):
        if src and dst and src != dst and (src, dst) not in self._link_set:
            self._link_set.add((src, dst))
            self.connections.append({"from": src, "to": dst, "type": kind})

    def issue(self, category, severity, line, key, **fmt):
        if key in self.disabled_rules:                 # regra desligada no .aranha.json
            self.disabled_count += 1
            return
        msg, tip = ISSUES[key]
        self.issues.append({"category": category, "severity": self.severity_override.get(key, severity),
                            "line": line, "rule": key, "msg": msg.format(**fmt), "tip": tip.format(**fmt)})

    def comment(self, text, line):
        """Todo comentário passa aqui: marca `aranha: ignore` e acha TODO/FIXME."""
        if IGNORE_RE.search(text):
            self.ignored_lines.add(line)
        elif TODO_RE.search(text):
            clean = re.sub(r"^\s*(#|//+|/\*+|<!--|\*)\s*", "", text.strip().splitlines()[0])
            clean = re.sub(r"\s*(\*/|-->)\s*$", "", clean)
            self.issue("Qualidade", "baixa", line, "todo", name=clean[:60])

    # ---------------------------------------------------------- fechamento
    def _analyze(self):
        raise NotImplementedError

    def scan(self, focus="Todos"):
        self._analyze()
        if self.ignored_lines:
            kept = [i for i in self.issues if i["line"] not in self.ignored_lines]
            self.ignored_count = len(self.issues) - len(kept)
            self.issues = kept
        self._compute_score()
        self.all_issues = sorted(self.issues, key=lambda i: (SEVERITY_RANK[i["severity"]], i["line"]))
        return self.nodes, filter_issues(self.all_issues, focus), self.connections

    def _compute_score(self):
        weights = {"alta": 8, "média": 4, "baixa": 1.5}
        penalty = sum(weights[i["severity"]] for i in self.issues)
        penalty /= max(1.0, (len(self.lines) / 100) ** 0.5)   # arquivo grande tem mais "direito" a avisos
        self.score = max(0, round(100 - penalty))
        self.grade = grade_for(self.score)
