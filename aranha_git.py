"""
🕷️ Assistente Aranha · integração com o Git

  • changed_files(pasta)        → arquivos mexidos desde o último commit (inclusive os novos)
  • compare_with_head(arquivo)  → (nota no último commit, nota agora)
  • install_hook(pasta)         → verificação antes de cada `git commit` (bloqueia se a nota cair)

Tudo funciona sem o Git instalado: as funções só devolvem None / lista vazia.
"""

import os
import subprocess
import sys
import tempfile

from aranha_core import language_of

HOOK_MARK = "# Assistente Aranha: verificação antes do commit"


def _git(args, cwd, binary=False):
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def git_root(path):
    """Raiz do repositório Git que contém `path` (ou None se não for repositório / não tiver Git)."""
    folder = path if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
    out = _git(["rev-parse", "--show-toplevel"], folder)
    return os.path.normpath(out.strip()) if out else None


def changed_files(path):
    """Arquivos de código alterados, adicionados ou novos (não versionados) dentro de `path`."""
    root = git_root(path)
    if not root:
        return []
    out = _git(["status", "--porcelain=v1", "-z", "--untracked-files=all"], root)
    if out is None:
        return []
    entries = out.split("\0")
    files, k = [], 0
    while k < len(entries):
        entry = entries[k]
        k += 1
        if len(entry) < 4:
            continue
        status, rel = entry[:2], entry[3:]
        if status.startswith("R") or status.startswith("C"):
            k += 1                                   # renomeado: o nome antigo vem na entrada seguinte
        if "D" in status:
            continue
        full = os.path.normpath(os.path.join(root, rel))
        inside = os.path.abspath(path) if os.path.isdir(path) else os.path.dirname(os.path.abspath(path))
        if language_of(full) and os.path.isfile(full) and (full == os.path.abspath(path) or
                                                            full.startswith(inside + os.sep)):
            files.append(full)
    return sorted(set(files))


def head_text(path):
    """Conteúdo do arquivo no último commit (ou None se ele é novo / não tem Git)."""
    root = git_root(path)
    if not root:
        return None
    rel = os.path.relpath(os.path.abspath(path), root).replace("\\", "/")
    raw = _git(["show", f"HEAD:{rel}"], root, binary=True)
    return raw.decode("utf-8", "replace") if raw is not None else None


def compare_with_head(path, intensity=5, config=None):
    """(nota no último commit, nota atual) — None se não der pra comparar."""
    from aranha_engine import create_analyzer
    old = head_text(path)
    if old is None:
        return None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            copy = os.path.join(tmp, os.path.basename(path))
            with open(copy, "w", encoding="utf-8") as f:
                f.write(old)
            before = create_analyzer(copy, intensity, config if config is not None else {})
            before.scan()
        now = create_analyzer(path, intensity, config)
        now.scan()
    except Exception:  # noqa: BLE001 - versão antiga com erro de sintaxe etc.: só não compara
        return None
    return before.score, now.score


def compare_many(paths, intensity=5, config=None, limit=40):
    """{caminho: (antes, agora)} pros arquivos alterados que já existiam no último commit."""
    out = {}
    for p in paths[:limit]:
        res = compare_with_head(p, intensity, config)
        if res:
            out[p] = res
    return out


def install_hook(path, min_grade="C"):
    """Cria .git/hooks/pre-commit que roda a aranha nos arquivos alterados e bloqueia nota abaixo do mínimo."""
    root = git_root(path)
    if not root:
        raise OSError("Essa pasta não é um repositório Git.")
    hooks = _git(["rev-parse", "--git-path", "hooks"], root)
    hooks = os.path.join(root, hooks.strip()) if hooks else os.path.join(root, ".git", "hooks")
    os.makedirs(hooks, exist_ok=True)
    hook = os.path.join(hooks, "pre-commit")
    if os.path.exists(hook):
        with open(hook, encoding="utf-8", errors="replace") as f:
            if HOOK_MARK not in f.read():
                os.replace(hook, hook + ".antes-da-aranha")
    if getattr(sys, "frozen", False):
        # no app instalado, o aranha.exe (modo terminal) mostra no commit quais arquivos ficaram abaixo da nota
        terminal = os.path.join(os.path.dirname(sys.executable), "aranha.exe")
        cmd = f'"{terminal}"' if os.path.exists(terminal) else f'"{sys.executable}"'
    else:
        cmd = f'"{sys.executable}" "{os.path.join(os.path.dirname(os.path.abspath(__file__)), "spider_analyzer.py")}"'
    cmd = cmd.replace("\\", "/")
    script = f"""#!/bin/sh
{HOOK_MARK}
# Pra pular uma vez: git commit --no-verify   ·   Pra mudar a nota mínima, troque o {min_grade} abaixo.
{cmd} --cli . --git --min-nota {min_grade}
status=$?
if [ $status -eq 1 ]; then
  echo ""
  echo "🕷️  Assistente Aranha: algum arquivo alterado ficou abaixo da nota {min_grade}."
  echo "    Abra a aranha pra ver os detalhes (ou use git commit --no-verify)."
  exit 1
fi
exit 0
"""
    with open(hook, "w", encoding="utf-8", newline="\n") as f:
        f.write(script)
    os.chmod(hook, 0o755)
    return hook
