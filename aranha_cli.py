"""
🕷️ Assistente Aranha · modo terminal (bom pra CI)

    python spider_analyzer.py --cli arquivo_ou_pasta [rigor 1-10] [--json] [--html saida.html]
                              [--min-nota B] [--foco Segurança] [--detalhes] [--linguagem js]
"""

import argparse
import json
import os
import sys

from aranha_core import (EXTENSIONS, FOCUS_VALUES, GRADE_ORDER, SEVERITY_ICON, SEVERITY_RANK, TYPE_ORDER,
                         AnalysisError, grade_for, language_of, load_config)
from aranha_engine import create_analyzer
from aranha_report import CLEAR_TXT, IGNORED_TXT, build_html_report


def find_source_files(folder, languages=None, config=None):
    """Todos os arquivos de código da pasta, pulando venv, build, node_modules e o que o .aranha.json mandar."""
    from aranha_project import list_project_files
    files = list_project_files(folder, load_config(folder) if config is None else config)
    return [f for f in files if not languages or language_of(f) in languages]


def analyze_file(path, rigor, focus="Todos", config=None):
    """Analisa um arquivo e devolve um resumo (dict) pronto pra imprimir ou virar JSON."""
    try:
        a = create_analyzer(path, rigor, config)
        _, issues, _ = a.scan(focus)
    except (AnalysisError, OSError, ValueError, RecursionError) as exc:
        return {"arquivo": path, "erro": str(exc)}
    return {"arquivo": path, "linguagem": a.language_name, "nota": a.grade, "pontos": a.score, "linhas": len(a.lines),
            "ignorados": a.ignored_count, "avisos": issues,
            "contagem": {s: sum(i["severity"] == s for i in issues) for s in SEVERITY_RANK}}


def _print_issues(issues):
    for i in issues:
        print(f"{SEVERITY_ICON[i['severity']]} L{i['line']:<4} [{i['category']}] {i['msg']}")
        print(f"      💡 {i['tip']}")




def _cli_parser():
    p = argparse.ArgumentParser(
        prog="spider_analyzer.py --cli",
        description="🕷️ Assistente Aranha no terminal: analisa um arquivo ou uma pasta inteira.")
    p.add_argument("caminho", help="arquivo .py ou pasta")
    p.add_argument("rigor", nargs="?", type=int, default=5, help="nível de rigor de 1 a 10 (padrão 5)")
    p.add_argument("--foco", choices=FOCUS_VALUES, default="Todos", help="mostra só uma categoria")
    p.add_argument("--json", action="store_true", help="saída em JSON (pra outros programas lerem)")
    p.add_argument("--html", metavar="ARQUIVO", help="salva um relatório HTML (só pra um arquivo)")
    p.add_argument("--min-nota", choices=list(GRADE_ORDER), type=str.upper,
                   help="sai com erro (código 1) se algum arquivo ficar abaixo dessa nota")
    p.add_argument("--detalhes", action="store_true", help="na pasta, lista os avisos de cada arquivo")
    p.add_argument("--sem-config", action="store_true", help="ignora o .aranha.json do projeto")
    p.add_argument("--git", action="store_true",
                   help="só os arquivos alterados desde o último commit (e compara a nota com o commit)")
    p.add_argument("--instalar-hook", action="store_true",
                   help="instala a verificação antes de cada git commit (usa --min-nota, padrão C)")
    p.add_argument("--consertar", action="store_true",
                   help="aplica os consertos automáticos seguros nos arquivos (grava no disco!)")
    p.add_argument("--linguagem", action="append", choices=sorted(set(EXTENSIONS.values())),
                   help="na pasta, analisa só essa linguagem (pode repetir)")
    return p


def _cli_files(path, languages=None, config=None):
    if os.path.isdir(path):
        files = find_source_files(path, languages, config)
        if not files:
            print("Não achei nenhum arquivo de código que eu saiba ler nessa pasta.", file=sys.stderr)
        return files
    if os.path.isfile(path):
        return [path]
    print(f"Eita, não achei: {path}", file=sys.stderr)
    return []


def _cli_single(r):
    if "erro" in r:
        print(f"Eita, não consegui analisar: {r['erro']}", file=sys.stderr)
        return
    print(f"=== {os.path.basename(r['arquivo'])} [{r['linguagem']}] · nota {r['nota']} ({r['pontos']}/100) ===")
    _print_issues(r["avisos"])
    if not r["avisos"]:
        print(CLEAR_TXT)
    if r["ignorados"]:
        print(IGNORED_TXT.format(n=r["ignorados"]))


def _cli_folder(folder, results, details):
    ok = [r for r in results if "erro" not in r]
    total_lines = sum(r["linhas"] for r in ok) or 1     # média ponderada: arquivo grande pesa mais
    avg = round(sum(r["pontos"] * r["linhas"] for r in ok) / total_lines) if ok else 0
    print(f"=== {os.path.basename(os.path.abspath(folder))} · {len(results)} arquivo(s) · "
          f"nota geral {grade_for(avg)} ({avg}/100) ===")
    width = max(len(os.path.relpath(r["arquivo"], folder)) for r in results)
    for r in sorted(results, key=lambda r: r.get("pontos", -1)):     # piores primeiro
        rel = os.path.relpath(r["arquivo"], folder)
        if "erro" in r:
            print(f"❌  ---    {rel:<{width}}  {r['erro'].splitlines()[0]}")
            continue
        c = r["contagem"]
        was = r.get("nota_no_commit")
        delta = f"  (era {was}, {r['pontos'] - was:+d})" if was is not None else ""
        print(f"{r['nota']}  {r['pontos']:>3}/100  {rel:<{width}}  {r['linguagem']:<16} "
              f"🔴{c['alta']:>3} 🟠{c['média']:>3} 🟡{c['baixa']:>3}{delta}")
        if details and r["avisos"]:
            _print_issues(r["avisos"])
            print()


def _cli_html(path, rigor, focus, out):
    a = create_analyzer(path, rigor)
    nodes, issues, _ = a.scan(focus)
    info = {"score": a.score, "grade": a.grade, "ignored": a.ignored_count}
    counts = {t: sum(n["type"] == t for n in nodes) for t in TYPE_ORDER}
    with open(out, "w", encoding="utf-8") as f:
        f.write(build_html_report(path, info, issues, a.lines, counts, a.labels, a.language))


def _cli_exit_code(results, min_grade):
    ok = [r for r in results if "erro" not in r]
    if len(ok) < len(results):
        return 2
    if min_grade:
        limit = GRADE_ORDER.index(min_grade)
        return 1 if any(GRADE_ORDER.index(r["nota"]) > limit for r in ok) else 0
    return 1 if any(r["contagem"]["alta"] for r in ok) else 0


def _cli_fix(files, rigor, config, quiet=False):
    from aranha_fix import fix_many, read_for_edit, write_edit
    total = 0
    for path in files:
        try:
            a = create_analyzer(path, rigor, config)
            a.scan("Todos")
            text, enc = read_for_edit(path)
        except (AnalysisError, OSError, ValueError):
            continue
        new, done = fix_many(text, a.all_issues, a.language, path)
        if done:
            write_edit(path, new, enc)
            total += len(done)
            if not quiet:
                print(f"🔧 {path}: {len(done)} conserto(s) ({', '.join(sorted({i['rule'] for i in done}))})")
    if not quiet:
        print(f"🔧 {total} conserto(s) aplicado(s)\n" if total else "🔧 Nada pra consertar automaticamente\n")


def run_cli(argv):
    """Códigos de saída: 0 = tudo certo, 1 = achou problema (ou nota abaixo do mínimo), 2 = erro."""
    for stream in (sys.stdout, sys.stderr):    # no Windows, saída redirecionada pra arquivo quebrava nos emojis
        try:
            stream.reconfigure(errors="replace") if stream.isatty() else stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    try:
        args = _cli_parser().parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    rigor = max(1, min(10, args.rigor))
    config = {} if args.sem_config else None
    if args.instalar_hook:
        from aranha_git import install_hook
        try:
            hook = install_hook(args.caminho, args.min_nota or "C")
        except OSError as exc:
            print(f"Eita: {exc}", file=sys.stderr)
            return 2
        print(f"🪝 Verificação instalada em {hook}\n   Commits com arquivo abaixo da nota {args.min_nota or 'C'} "
              f"serão bloqueados (pule com git commit --no-verify).")
        return 0
    try:
        files = _cli_files(args.caminho, args.linguagem, config)
    except AnalysisError as exc:
        print(f"Eita: {exc}", file=sys.stderr)
        return 2
    compare = {}
    if args.git:
        from aranha_git import changed_files, compare_many, git_root
        if not git_root(args.caminho):
            print("Eita: essa pasta não é um repositório Git.", file=sys.stderr)
            return 2
        changed = {os.path.normcase(p) for p in changed_files(args.caminho)}
        files = [f for f in files if os.path.normcase(os.path.abspath(f)) in changed]
        if not files:
            print("🕷️ Nenhum arquivo de código mudou desde o último commit.")
            return 0
        compare = compare_many(files, rigor, config)
    if not files:
        return 2
    if args.consertar:
        _cli_fix(files, rigor, config, quiet=args.json)

    results = [analyze_file(f, rigor, args.foco, config) for f in files]
    for r in results:
        before = compare.get(r["arquivo"])
        if before:
            r["nota_no_commit"] = before[0]
    single = not os.path.isdir(args.caminho)
    if single and results and results[0].get("nota_no_commit") is not None and not args.json:
        print(f"🌿 No último commit a nota era {results[0]['nota_no_commit']}.")
    if args.json:
        print(json.dumps(results[0] if single else results, ensure_ascii=False, indent=2))
    elif single:
        _cli_single(results[0])
    else:
        _cli_folder(args.caminho, results, args.detalhes)

    if args.html and single and "erro" not in results[0]:
        _cli_html(files[0], rigor, args.foco, args.html)
        if not args.json:
            print(f"📄 Relatório HTML salvo em {args.html}")
    return _cli_exit_code(results, args.min_nota)
