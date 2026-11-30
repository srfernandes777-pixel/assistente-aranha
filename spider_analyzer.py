"""
🕷️ Assistente Aranha · Analisador de código (versão 1.0.0, primeiro lançamento público)

Abre a janela. Para o modo terminal:  python spider_analyzer.py --cli arquivo_ou_pasta

Histórico interno (numeração de desenvolvimento, antes do 1.0.0):

Da 7.2 (sem engasgo ao clicar):
  • Inspetor montado uma vez só e reaproveitado: clicar num nó caiu de ~180 ms para ~25 ms
  • Relatório desenhado em lotes: a primeira tela aparece em ~80 ms em vez de ~590 ms
  • Rolagem leve (canvas puro) no lugar do CTkScrollableFrame, fontes em cache e
    eventos dos cartões registrados por classe, não um por widget
  • Aranha parada desenha a 20 quadros por segundo (gasta menos CPU sem ninguém perceber)

Pronto para publicar (7.2):
  • Licença MIT, créditos das bibliotecas (TERCEIROS.txt) e tela ℹ️ Sobre
  • Versão, autor e site num lugar só (aranha_info.py), também nas propriedades do .exe
  • Registro de erros com aviso amigável ("A aranha tropeçou num fio") em vez de travar calado
  • Instalador (Inno Setup) com atalhos, "Analisar com a Aranha" no botão direito e o aranha.exe no PATH
  • gerar_exe.bat faz tudo: testes, programa, instalador, .zip portátil e SHA-256

Correção da 7.1:
  • Trocar tema/tamanho do texto não quebra mais (TclError: can't delete Tcl command) e agora
    refaz a interface na mesma janela, sem fechar e abrir de novo

Novidades da versão 7:
  • Mais 5 linguagens: Go, Rust, Kotlin, PHP e Ruby (teia + avisos próprios de cada uma)
  • Git: analisar só o que mudou, comparar a nota com o último commit e conferir antes de cada commit
  • Layout "Orgânico" (molas) e recolher/expandir nós com duplo clique (ou tudo de uma vez)
  • Tema claro e tamanho de texto ajustável (A-, A, A+)
  • Código reorganizado: regras de cada linguagem em tabelas (aranha_rules.py) e funções menores

Da versão 6:
  • Modo projeto: abre uma pasta inteira e mostra os arquivos ligados por imports e chamadas,
    com nota do projeto e a lista dos piores arquivos (botão 📁 Pasta ou Ctrl+Shift+O)
  • Consertar com um clique: correções seguras com prévia do antes/depois, "consertar tudo",
    Ctrl+Z pra desfazer e checagem de sintaxe antes de gravar
  • Menu do botão direito em cada aviso: consertar, calar a linha, desligar a regra no projeto
  • Configuração por projeto (.aranha.json): desligar regras, mudar gravidade e limites,
    ignorar pastas e arquivos
  • Import não usado em Java; função morta em JS, Java/C# (private) e C/C++ (static)
  • Cancelar análise, exportar a teia como imagem (SVG/PNG) e arrastar e soltar arquivos
  • Terminal: --consertar e --sem-config

Da versão 5:
  • Analisa também JavaScript, TypeScript (inclusive JSX/TSX), Java, C#, C, C++, HTML e CSS,
    com a teia completa e avisos próprios de cada linguagem
  • Interface repaginada: cabeçalho com o arquivo e a linguagem, painéis em cartões, inspetor e
    relatório com cartões clicáveis, anel da nota, gráfico do histórico, filtro por gravidade,
    código com cores, controles de zoom na teia, barra de status e avisos rápidos (toasts)
  • `aranha: ignore` funciona em qualquer tipo de comentário (#, //, /* */, <!-- -->)
  • Modo terminal analisa pastas com várias linguagens (e filtra com --linguagem)

O código foi dividido em partes:
  aranha_core.py    → avisos, nota e o que todas as linguagens compartilham
  aranha_python.py  → analisador de Python
  aranha_langs.py   → JS/TS, Java, C#, C/C++, HTML e CSS
  aranha_engine.py  → escolhe o analisador pela extensão do arquivo
  aranha_project.py → modo projeto (pasta inteira)
  aranha_fix.py     → consertos automáticos
  aranha_git.py     → integração com o Git
  aranha_rules.py   → regras de cada linguagem (tabelas fáceis de ampliar)
  aranha_report.py  → relatório em HTML
  aranha_cli.py     → modo terminal
  spider_analyzer.py (este) → a janela
"""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
from collections import defaultdict, deque

import aranha_info as info
import aranha_log
from aranha_cli import run_cli
from aranha_core import (CONTAINER_TYPES, DEFAULT_LABELS, EXTENSIONS, FOCUS_VALUES, GRADE_COLOR, LANGUAGES,
                         SEVERITY_COLOR, SEVERITY_ICON, SEVERITY_RANK, TYPE_COLORS, TYPE_ORDER, TYPE_RANK,
                         AnalysisError, filter_issues, read_source)
from aranha_core import disable_rule, find_config, language_of, write_config_template
from aranha_engine import create_analyzer
from aranha_git import changed_files, compare_many, compare_with_head, git_root, install_hook
from aranha_fix import FIX_LABELS, can_fix, fix_many, fix_text, ignore_line, make_diff, read_for_edit, write_edit
from aranha_project import ProjectAnalyzer
from aranha_python import SpiderAnalyzer
from aranha_report import build_html_report

__all__ = ["SpiderAnalyzer", "AnalysisError", "read_source", "filter_issues", "build_html_report",
           "create_analyzer", "run_cli", "ProjectAnalyzer"]

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox
    from tkinter import font as tkfont

    import customtkinter as ctk
except ImportError:  # sem interface gráfica: ainda dá pra usar o modo --cli
    tk = ctk = filedialog = messagebox = tkfont = None

if ctk:
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("green")

try:   # arrastar e soltar arquivos na janela (opcional: pip install tkinterdnd2)
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # noqa: BLE001 - sem a biblioteca (ou sem o tkdnd), o app funciona sem arrastar
    DND_FILES = TkinterDnD = None

# ------------------------------------------------------------------ Paleta (as cores de sempre da aranha)
DARK = {
    "bg": "#0e1015", "surface": "#141720", "card": "#1a1e29", "card_hi": "#212635", "card_hover": "#283044",
    "border": "#262c3b", "canvas": "#12141a", "web": "#232836", "web_soft": "#1a1e28",
    "text": "#e6e6e6", "muted": "#8a93a6", "faint": "#5b6478",
    "green": "#2ecc71", "green_dark": "#1f7a4d", "green_deep": "#145233", "highlight": "#f1c40f",
    "code_bg": "#0d0f14", "code_fg": "#c9d1e0", "pill": "#0b0d12", "hit": "#2a2412", "thread": "#cfd8dc",
    "switch": "#d9dee8", "hl_kw": "#c792ea", "hl_str": "#a5d6a7", "hl_num": "#f78c6c", "hl_com": "#5f6b80",
    "hl_fn": "#82aaff", "hl_tag": "#ff7b72", "add_fg": "#a5d6a7", "del_fg": "#ff8a80", "add_bg": "#12261a",
    "del_bg": "#2a1414", "hunk": "#82aaff", "mode": "Dark",
    "sel": "#1f7a4d", "sel_hover": "#145233", "on_sel": "#ffffff", "track": "#212635",
}
LIGHT = {     # mesmo verde da aranha, fundo claro
    "bg": "#eef1f5", "surface": "#ffffff", "card": "#ffffff", "card_hi": "#eef1f6", "card_hover": "#e2e8f0",
    "border": "#d5dbe5", "canvas": "#f9fafc", "web": "#d9dfe8", "web_soft": "#e9edf3",
    "text": "#1c2230", "muted": "#566176", "faint": "#94a0b2",
    "green": "#1fae5b", "green_dark": "#1f7a4d", "green_deep": "#145233", "highlight": "#d4a106",
    "code_bg": "#f5f7fa", "code_fg": "#24292f", "pill": "#ffffff", "hit": "#fff4c2", "thread": "#7d8796",
    "switch": "#ffffff", "hl_kw": "#8250df", "hl_str": "#0a7d32", "hl_num": "#b35900", "hl_com": "#8c959f",
    "hl_fn": "#0550ae", "hl_tag": "#cf222e", "add_fg": "#116329", "del_fg": "#a40e26", "add_bg": "#dafbe1",
    "del_bg": "#ffebe9", "hunk": "#0550ae", "mode": "Light",
    "sel": "#c3ecd3", "sel_hover": "#a9e2c0", "on_sel": "#0f3d24", "track": "#c3cad6",
}
C = dict(DARK)
FONT_SCALE = {"A-": 0.9, "A": 1.0, "A+": 1.15}


def apply_appearance(theme="Escuro", size="A"):
    """Troca a paleta e o tamanho do texto. Vale pra janela criada depois disso."""
    C.clear()
    C.update(LIGHT if theme == "Claro" else DARK)
    if ctk:
        ctk.set_appearance_mode(C["mode"])
        ctk.set_widget_scaling(FONT_SCALE.get(size, 1.0))
    return FONT_SCALE.get(size, 1.0)
SPIDER_BODY, SPIDER_EDGE = "#1c1c1c", "#2ecc71"
LINK_COLORS = {"contains": "#4aa3df", "calls": "#b07cd8", "imports": "#e9a15a"}
LINK_NAMES = {"contains": "contém", "calls": "chama", "imports": "importa"}
DEFAULT_TYPES = {"module": True, "class": True, "function": True, "import": True, "call": False}
LAYOUTS = ["Radial", "Árvore", "Grade", "Orgânico"]
PREFS_PATH = os.environ.get("SPIDER_PREFS") or os.path.join(os.path.expanduser("~"), ".spider_analyzer.json")
SUPPORTED = "Python · JavaScript · TypeScript · Java · C# · C/C++ · Go · Rust · Kotlin · PHP · Ruby · HTML · CSS"

UI = {
    "title": "🕷️ Assistente Aranha · Analisador de código",
    "launch": "🕷️  Soltar a aranha",
    "skip": "⏭️  Pular animação",
    "analyzing": "🔎  Farejando…",
    "no_file": "Nenhum arquivo escolhido",
    "need_file": "Escolhe um arquivo antes 🕷️",
    "no_search_hit": "Nenhum nó tem '{term}' no nome",
    "jump_hidden": "Esse ponto tá num nó escondido (filtro ou limite de nós)",
    "export_first": "Solta a aranha primeiro, aí tem relatório pra exportar",
    "export_ok": "Relatório salvo 🎉",
    "score": "Nota da teia: {grade}  ({score}/100)",
    "score_better": "📈 Subiu {d} pontos (era {old})",
    "score_worse": "📉 Caiu {d} pontos (era {old})",
    "score_same": "➖ Mesma nota da última vez",
    "history": "📊 Últimas notas: {seq}",
    "ignored": "🙈 {n} aviso(s) calado(s) com aranha: ignore",
    "parse_errors": "⚠️ {n} trecho(s) que a aranha não entendeu (código incompleto?)",
    "focus_note": "Mostrando só {focus}: {n} de {total}",
    "all_clear": "Teia limpa, nada de errado por aqui ✨",
    "focus_clear": "Nada de {focus} por aqui ✨",
    "watch": "Vigiar o arquivo",
    "copied": "Copiado 📋",
    "cancel": "✖  Cancelar",
    "cancelled": "Análise cancelada",
    "fixed": "Consertado ✔  (Ctrl+Z desfaz)",
    "cant_fix": "Esse não dá pra consertar sozinho com segurança",
    "undone": "Desfeito ↩️",
    "nothing_undo": "Nada pra desfazer",
    "silenced": "Aviso calado nessa linha 🙈  (Ctrl+Z desfaz)",
    "rule_off": "Regra '{rule}' desligada no .aranha.json do projeto",
    "drop_hint": "Solta o arquivo ou a pasta aqui 🕷️",
}
SHORTCUTS = [("← →", "anda pelos nós da mesma camada"), ("↑ ↓", "troca de camada"),
             ("Tab", "pula pros vizinhos conectados"), ("Home / Esc", "volta pro centro (ou pula a animação)"),
             ("Roda do mouse", "zoom"), ("Botão direito + arrastar", "move a teia"),
             ("+ / −", "zoom pelo teclado"), ("Ctrl+O", "abre arquivo"), ("F5", "analisa de novo"),
             ("Ctrl+E", "abre no editor"), ("Ctrl+S", "exporta o relatório"), ("Ctrl+F", "busca um nó"),
             ("Ctrl+Shift+O", "abre uma pasta inteira (modo projeto)"), ("Ctrl+Z", "desfaz o último conserto"),
             ("Botão direito num aviso", "consertar, calar a linha ou desligar a regra"),
             ("Duplo clique num nó", "recolhe ou abre o que tem dentro"),
             ("F1", "mostra esta lista")]

CODE_KEYWORDS = {
    "python": "and as assert async await break class continue def del elif else except False finally for from "
              "global if import in is lambda None nonlocal not or pass raise return True try while with yield "
              "match case self begin end rescue ensure unless elsif then do module require puts nil",
    "clike": "abstract async await auto bool boolean break byte case catch char class const continue debugger "
             "default delete do double else enum export extends false final finally float for foreach function "
             "goto if implements import in instanceof int interface internal let long namespace new null "
             "override package private protected public readonly return short static string struct super "
             "switch this throw true try typedef typeof undefined union unsigned using var virtual void "
             "volatile while yield of type any number include define fn let mut impl pub mod crate use match "
             "func go defer chan select range val fun when object companion data echo function",
}


def _plain(text):
    """Tira a marcação `assim` das mensagens (no cartão vira 'assim')."""
    return re.sub(r"`([^`]+)`", r"'\1'", text)


def _blend(hex_color, other="#ffffff", t=0.35):
    a = [int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(other[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def draw_spider(c, x, y, s=1.0, heading=-math.pi / 2, phase=0.0, idle=0.0, moving=False, tag="dyn"):
    """Desenha a aranha (8 patas com joelho, abdômen, cabeça e olhos) num tk.Canvas."""
    hx, hy = math.cos(heading), math.sin(heading)
    for side in (-1, 1):
        for k, base in enumerate((35, 70, 105, 145)):
            swing = math.sin(phase + k * math.pi / 2 + (side > 0) * math.pi) * (0.35 if moving else 0) + idle
            a = heading + side * math.radians(base) + swing * side
            knee = (x + math.cos(a) * 11 * s, y + math.sin(a) * 11 * s)
            bend = a + side * 0.6 * (1 if base < 90 else -1)
            foot = (knee[0] + math.cos(bend) * 10 * s, knee[1] + math.sin(bend) * 10 * s)
            c.create_line(x, y, *knee, *foot, fill="#0b0b0b", width=3 * s, capstyle="round",
                          joinstyle="round", tags=tag)
            c.create_line(x, y, *knee, *foot, fill="#3d3d3d", width=1.3 * s, capstyle="round", tags=tag)
    ax, ay = x - hx * 8 * s, y - hy * 8 * s
    c.create_oval(ax - 9 * s, ay - 9 * s, ax + 9 * s, ay + 9 * s, fill=SPIDER_BODY, outline=SPIDER_EDGE,
                  width=1.5, tags=tag)
    c.create_oval(ax - 3 * s, ay - 3 * s, ax + 3 * s, ay + 3 * s, fill="#c0392b", outline="", tags=tag)
    c.create_oval(x - 5.5 * s, y - 5.5 * s, x + 5.5 * s, y + 5.5 * s, fill=SPIDER_BODY, outline=SPIDER_EDGE, tags=tag)
    px, py = -hy, hx
    for side in (-1, 1):
        ex, ey = x + hx * 3.5 * s + px * side * 2 * s, y + hy * 3.5 * s + py * side * 2 * s
        c.create_oval(ex - 1.3 * s, ey - 1.3 * s, ex + 1.3 * s, ey + 1.3 * s, fill="#ff5252", outline="", tags=tag)


def _repel(pos, disp, k):
    n = len(pos)
    for a in range(n):
        ax, ay = pos[a]
        for b in range(a + 1, n):
            dx, dy = ax - pos[b][0], ay - pos[b][1]
            f = k * k / (dx * dx + dy * dy + 1e-6)
            disp[a][0] += dx * f
            disp[a][1] += dy * f
            disp[b][0] -= dx * f
            disp[b][1] -= dy * f


def _attract(pos, disp, edges, k):
    for a, b in edges:
        dx, dy = pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]
        f = (math.sqrt(dx * dx + dy * dy) + 1e-6) / k
        disp[a][0] -= dx * f
        disp[a][1] -= dy * f
        disp[b][0] += dx * f
        disp[b][1] += dy * f


def spring_layout(start, edges, gravity=1.5):
    """Layout de molas (Fruchterman-Reingold) numa caixa de -0.5 a 0.5; devolve as posições esticadas."""
    pos = [list(p) for p in start]
    n = len(pos)
    k, temp = 0.55 / math.sqrt(max(n, 1)), 0.08
    for _ in range(90 if n <= 60 else 55):
        disp = [[0.0, 0.0] for _ in range(n)]
        _repel(pos, disp, k)
        _attract(pos, disp, edges, k)
        for p, d in zip(pos, disp):
            d[0] -= p[0] * gravity                       # gravidade: não deixa ninguém fugir da tela
            d[1] -= p[1] * gravity
            size = math.hypot(*d) + 1e-9
            step = min(size, temp)
            p[0] = max(-0.46, min(0.46, p[0] + d[0] / size * step))
            p[1] = max(-0.44, min(0.44, p[1] + d[1] / size * step))
        temp *= 0.95
    mx = max((abs(p[0]) for p in pos), default=1) or 1    # estica pra ocupar a teia inteira
    my = max((abs(p[1]) for p in pos), default=1) or 1
    return [(p[0] / mx * 0.43, p[1] / my * 0.41) for p in pos]


class FastScroll(tk.Frame if tk else object):
    """Área rolável leve. O CTkScrollableFrame redesenha a barra inteira (cantos arredondados com
    dezenas de formas) toda vez que o conteúdo muda de tamanho — aqui a barra é uma linha só."""

    def __init__(self, master, bg, thumb):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0)
        self.thumb, self._span = thumb, (0.0, 1.0)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, yscrollincrement=20)
        self.bar = tk.Canvas(self, width=8, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.bar.pack(side="right", fill="y", padx=(2, 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self._set_bar)
        self.bar.bind("<Button-1>", self._drag)
        self.bar.bind("<B1-Motion>", self._drag)
        self.bar.bind("<Configure>", lambda e: self._set_bar(*self._span))

    def _set_bar(self, lo, hi):
        lo, hi = float(lo), float(hi)
        self._span = (lo, hi)
        self.bar.delete("all")
        if hi - lo >= 0.999:
            return
        h = self.bar.winfo_height()
        y1, y2 = lo * h, max(hi * h, lo * h + 24)
        self.bar.create_line(4, y1 + 4, 4, y2 - 4, fill=self.thumb, width=6, capstyle="round")

    def _drag(self, e):
        lo, hi = self._span
        self.canvas.yview_moveto(max(0.0, e.y / max(self.bar.winfo_height(), 1) - (hi - lo) / 2))

    def to_top(self):
        self.canvas.yview_moveto(0)

    def wheel(self, e):
        if self._span[1] - self._span[0] >= 0.999:
            return
        up = getattr(e, "num", 0) == 4 or getattr(e, "delta", 0) > 0
        self.canvas.yview_scroll(-3 if up else 3, "units")


def round_rect(c, x1, y1, x2, y2, r=8, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


# ====================================================================
#  Preferências
# ====================================================================
def load_prefs():
    try:
        with open(PREFS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_prefs(data):
    try:
        with open(PREFS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def _make_icon_file():
    """Desenha uma aranha e salva como .ico temporário (troca o ícone azul padrão do CustomTkinter)."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    try:
        S = 256
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = S // 2
        for side in (-1, 1):
            for ang in (-62, -28, 8, 42):
                a = math.radians(ang)
                kx, ky = c + side * 78 * math.cos(a), c + 78 * math.sin(a) - 22
                ex, ey = c + side * 118 * math.cos(a * 0.5), c + 118 * math.sin(a * 0.5) + 8
                d.line([(c, c), (kx, ky), (ex, ey)], fill=(46, 204, 113, 255), width=11, joint="curve")
        d.ellipse([c - 44, c - 36, c + 44, c + 62], fill=(30, 140, 80, 255))
        d.ellipse([c - 28, c - 62, c + 28, c - 12], fill=(46, 204, 113, 255))
        d.ellipse([c - 16, c - 44, c - 4, c - 32], fill=(231, 76, 60, 255))
        d.ellipse([c + 4, c - 44, c + 16, c - 32], fill=(231, 76, 60, 255))
        import tempfile
        path = os.path.join(tempfile.gettempdir(), "assistente_aranha.ico")
        img.save(path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])
        return path
    except Exception:  # noqa: BLE001 - ícone é enfeite: se falhar, segue com o padrão
        return None


# ====================================================================
#  Janela
# ====================================================================
_BASES = (ctk.CTk, TkinterDnD.DnDWrapper) if ctk and TkinterDnD else ((ctk.CTk,) if ctk else (object,))


class SpiderApp(*_BASES):
    FPS_BUSY, FPS_IDLE = 16, 50     # parada, a aranha só "respira": 20 quadros por segundo bastam
    MAX_CARDS = 60          # cartões de aviso desenhados de uma vez (o resto vem no "mostrar mais")

    def __init__(self):
        super().__init__()
        self.title(f'{UI["title"]}  ·  v{info.VERSAO}')
        self.geometry("1520x900")
        self.minsize(1240, 720)
        self.prefs = load_prefs()
        self.restart = False         # (compatibilidade: a janela não precisa mais ser reaberta)
        self._closing = False
        self._jobs = {}              # temporizadores do app: animação, modo vigia, espera da análise
        self._drop_ready = False
        self._cards = {}             # cartões de aviso na tela: caminho do widget -> dados
        self._render_token = 0
        self.undo_stack = []         # [(caminho, texto antigo, codificação), ...] por conserto
        self._set_icon()
        self._setup()
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._route_wheel, add="+")
        self._bind_card_classes()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._schedule("loop", self.FPS_BUSY, self._loop)
        self._schedule("watch", 1000, self._watch_loop)

    def _route_wheel(self, e):
        """Roda do mouse: rola a FastScroll que estiver embaixo do ponteiro (se tiver)."""
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        while w is not None and not isinstance(w, FastScroll):
            w = getattr(w, "master", None)
        if w is not None:
            w.wheel(e)

    def _setup(self):
        """Tudo que depende do tema e do tamanho do texto: estado da teia + todos os painéis."""
        self.scale = apply_appearance(self.prefs.get("theme", "Escuro"), self.prefs.get("text_size", "A"))
        self.configure(fg_color=C["bg"])
        self._make_fonts()
        self._init_state()
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self._build_sidebar()
        self._build_canvas()
        self._build_results()
        self._build_statusbar()
        self._bind_keys()
        self._apply_prefs()
        self._show_welcome()
        self._render_report()
        self._enable_drop()

    def _init_state(self):
        self.target_file = None
        self.analyzer = None
        self.labels = dict(DEFAULT_LABELS)
        self.all_nodes, self.nodes, self.connections, self.issues, self.links = [], [], [], [], []
        self.by_id, self.src_lines = {}, []
        self.issue_node = {}
        self.score_info = None
        self.hidden_count = 0
        self.world, self.layers, self.node_layer, self.neigh, self._idx = {}, [], {}, {}, {}
        self.selected = -1
        self.visited = set()
        self.hover = None
        self.sev_filter = set(SEVERITY_RANK)      # gravidades visíveis no relatório
        self._cards_shown = self.MAX_CARDS
        self.zoom, self.pan = 1.0, [0.0, 0.0]
        self._drag = None
        self.spider, self.spider_target = [0.0, 0.0], [0.0, 0.0]
        self.heading, self.leg_phase = -math.pi / 2, 0.0
        self.walk_queue = deque()
        self.scanning = self.analyzing = False
        self._analysis = None
        self.pause_frames = self.tick = 0
        self.dirty = True
        self._cfg_job = self._insp_job = self._toast_job = None
        self._tab_anchor, self._tab_last, self._tab_pos = -1, -2, -1
        self._jump_line = self._jump_path = None
        self._watch_mtime = None
        self._animate = True
        self._keep_name = None
        self._status_cache = None
        self._cancel = False
        self._progress = None        # (feitos, total, arquivo) no modo projeto
        self.is_project = False
        self.collapsed = set()       # nós recolhidos (os filhos somem e os fios passam pra eles)
        self._organic_cache = (None, {})

    # ---------------------------------------------------------- base visual
    def _set_icon(self):
        here = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        ico = os.path.join(here, "icone.ico")
        if not os.path.exists(ico):
            ico = _make_icon_file()
        if not ico:
            return

        def apply():   # o CustomTkinter troca o ícone ~200 ms depois de abrir (no Windows)
            try:
                self.iconbitmap(ico)
            except tk.TclError:
                pass
        apply()
        self.after(250, apply)

    def fs(self, size):
        """Tamanho de fonte pros widgets do Tk puro e pro desenho da teia (o CustomTkinter escala sozinho)."""
        return max(6, round(size * self.scale))

    def tkf(self, fam, size, style=""):
        """Fonte do Tk criada uma vez e reaproveitada. Passar ("Segoe UI", 9) como texto faz o Tk
        interpretar a fonte de novo a cada widget — com centenas de rótulos, isso pesa."""
        key = (fam, size, style)
        font = self._tk_fonts.get(key)
        if font is None:
            font = tkfont.Font(self, family=self.font_ui if fam == "ui" else self.font_mono, size=self.fs(size),
                               weight="bold" if "bold" in style else "normal", underline="underline" in style)
            self._tk_fonts[key] = font
        return font

    def _make_fonts(self):
        fams = set(tkfont.families(self))
        ui = next((f for f in ("Segoe UI Variable Text", "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue",
                               "Cantarell", "Ubuntu", "DejaVu Sans") if f in fams), "Helvetica")
        mono = next((f for f in ("Cascadia Code", "Cascadia Mono", "JetBrains Mono", "Consolas", "SF Mono",
                                 "Menlo", "DejaVu Sans Mono") if f in fams), "Courier")
        self.font_ui, self.font_mono = ui, mono
        self._tk_fonts = {}

        def F(size, weight="normal", fam=ui):
            return ctk.CTkFont(family=fam, size=size, weight=weight)
        self.f = {"title": F(18, "bold"), "h1": F(15, "bold"), "h2": F(13, "bold"), "body": F(12),
                  "body_b": F(12, "bold"), "small": F(11), "small_b": F(11, "bold"), "tiny": F(10),
                  "tiny_b": F(10, "bold"), "big": F(26, "bold"), "mono": F(11, fam=mono),
                  "btn": F(12, "bold"), "launch": F(13, "bold")}

    def _ghost_button(self, parent, text, command, width=0, **kw):
        opts = dict(text=text, command=command, height=34, corner_radius=10, fg_color=C["card_hi"],
                    hover_color=C["card_hover"], text_color=C["text"], font=self.f["btn"],
                    border_width=1, border_color=C["border"])
        if width:
            opts["width"] = width
        opts.update(kw)
        return ctk.CTkButton(parent, **opts)

    def _card(self, parent, title=None, icon=""):
        card = ctk.CTkFrame(parent, fg_color=C["card"], corner_radius=14, border_width=1, border_color=C["border"])
        card.pack(fill="x", pady=(0, 10), padx=(0, 4))
        if title:
            ctk.CTkLabel(card, text=f"{icon}  {title}" if icon else title, font=self.f["h2"],
                         anchor="w").pack(fill="x", padx=14, pady=(12, 2))
        return card

    def _label(self, parent, text, font="body", color=None, **kw):
        return ctk.CTkLabel(parent, text=text, font=self.f[font], text_color=color or C["text"], **kw)

    # ---------------------------------------------------------- cabeçalho
    def _build_header(self):
        bar = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=16, height=70,
                           border_width=1, border_color=C["border"])
        bar.grid(row=0, column=0, columnspan=3, sticky="ew", padx=12, pady=(12, 8))
        bar.grid_columnconfigure(2, weight=1)

        logo = tk.Canvas(bar, width=46, height=46, bg=C["surface"], highlightthickness=0)
        logo.grid(row=0, column=0, rowspan=2, padx=(14, 8), pady=10)
        logo.create_oval(3, 3, 43, 43, fill=C["card_hi"], outline=C["green_dark"], width=2)
        draw_spider(logo, 23, 25, s=0.85, tag="logo")

        titles = ctk.CTkFrame(bar, fg_color="transparent")
        titles.grid(row=0, column=1, rowspan=2, sticky="w")
        self._label(titles, "Assistente Aranha", "title").pack(anchor="w")
        self._label(titles, f"Analisador visual de código  ·  v{info.VERSAO}", "small", C["muted"]).pack(anchor="w")

        chip = ctk.CTkFrame(bar, fg_color=C["card_hi"], corner_radius=12)
        chip.grid(row=0, column=2, rowspan=2, padx=24, sticky="w")
        self.lbl_file = self._label(chip, "📄  " + UI["no_file"], "body_b", C["muted"])
        self.lbl_file.pack(side="left", padx=(14, 8), pady=8)
        self.lbl_lang = ctk.CTkLabel(chip, text="", font=self.f["tiny_b"], text_color="#ffffff",
                                     fg_color=C["card_hi"], corner_radius=6, height=22)
        self.lbl_lang.pack(side="left", padx=(0, 8))
        self.lbl_meta = self._label(chip, "", "small", C["muted"])
        self.lbl_meta.pack(side="left", padx=(0, 14))

        actions = ctk.CTkFrame(bar, fg_color="transparent")
        actions.grid(row=0, column=3, rowspan=2, padx=(0, 14))
        self._ghost_button(actions, "📄  Arquivo", self.load_file, 104).pack(side="left", padx=3)
        self._ghost_button(actions, "📁  Pasta", self.load_folder, 96).pack(side="left", padx=3)
        self._ghost_button(actions, "📝  Editor", lambda: self.open_in_editor(), 96).pack(side="left", padx=3)
        self._ghost_button(actions, "💾  Exportar", self.export_report, 112).pack(side="left", padx=3)
        self.btn_launch = ctk.CTkButton(actions, text=UI["launch"], command=self.run_spider, width=196, height=40,
                                        corner_radius=12, fg_color=C["green_dark"], hover_color=C["green_deep"],
                                        font=self.f["launch"], border_width=1, border_color=C["green"])
        self.btn_launch.pack(side="left", padx=(10, 0))

    # ---------------------------------------------------------- barra lateral
    def _slider(self, parent, title, lo, hi, default, steps=None, command=None, hint=None):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(10, 0))
        self._label(row, title).pack(side="left")
        badge = ctk.CTkLabel(row, text=str(default), font=self.f["small_b"], fg_color=C["card_hi"],
                             corner_radius=6, width=38, height=22)
        badge.pack(side="right")

        def changed(v):
            badge.configure(text=str(int(v)))
            if command:
                command(v)
        s = ctk.CTkSlider(parent, from_=lo, to=hi, number_of_steps=steps or (hi - lo), command=changed,
                          progress_color=C["green"], button_color=C["green"], button_hover_color=C["green_dark"],
                          fg_color=C["card_hi"], height=16)
        s.set(default)
        s.pack(fill="x", padx=10, pady=(6, 0))
        if hint:
            self._label(parent, hint, "tiny", C["faint"]).pack(anchor="w", padx=14)
        return s, badge

    def _switch(self, parent, text, var, command):
        ctk.CTkSwitch(parent, text=text, variable=var, command=command, font=self.f["body"],
                      progress_color=C["green"], button_color=C["switch"], button_hover_color=C["switch"],
                      fg_color=C["track"]).pack(anchor="w", padx=14, pady=4)

    def _build_sidebar(self):
        sb = ctk.CTkScrollableFrame(self, width=268, fg_color="transparent", scrollbar_button_color=C["card_hi"],
                                    scrollbar_button_hover_color=C["card_hover"])
        sb.grid(row=1, column=0, sticky="nsew", padx=(12, 4), pady=(0, 8))
        self.sidebar = sb

        card = self._card(sb, "Análise", "🔎")
        self.slider_intensity, self.badge_intensity = self._slider(card, "Nível de rigor", 1, 10, 5,
                                                                   hint="1 = tranquilo · 10 = bem exigente")
        self._label(card, "O que a aranha vai caçar?").pack(anchor="w", padx=14, pady=(12, 4))
        self.combo_focus = ctk.CTkOptionMenu(card, values=FOCUS_VALUES, command=self._on_focus_change,
                                             fg_color=C["card_hi"], button_color=C["green_dark"],
                                             button_hover_color=C["green_deep"], dropdown_fg_color=C["card_hi"],
                                             text_color=C["text"], dropdown_text_color=C["text"],
                                             font=self.f["body"], dropdown_font=self.f["body"], corner_radius=8)
        self.combo_focus.pack(fill="x", padx=14)
        self.slider_max, self.badge_max = self._slider(card, "Máximo de nós na teia", 10, 120, 40, steps=22,
                                                       command=self._on_max_change)
        self.var_watch = tk.BooleanVar(value=False)
        ctk.CTkFrame(card, height=6, fg_color="transparent").pack()
        self._switch(card, "👀 " + UI["watch"], self.var_watch, self._on_watch_toggle)
        self._label(card, "reanalisa sozinho toda vez que você salvar", "tiny", C["faint"], wraplength=236,
                    justify="left").pack(anchor="w", padx=14)
        self.var_git_only = tk.BooleanVar(value=False)
        self._switch(card, "🌿 Só o que mudou (Git)", self.var_git_only, self._on_git_toggle)
        self._label(card, "com uma pasta: só os arquivos alterados desde o último commit", "tiny", C["faint"],
                    wraplength=236, justify="left").pack(anchor="w", padx=14)
        ctk.CTkFrame(card, height=10, fg_color="transparent").pack()

        card = self._card(sb, "Configuração do projeto", "⚙️")
        self.lbl_config = self._label(card, "Sem arquivo escolhido", "small", C["muted"], anchor="w", justify="left",
                                      wraplength=236)
        self.lbl_config.pack(fill="x", padx=14, pady=(6, 6))
        self.btn_config = self._ghost_button(card, "⚙️  Criar .aranha.json", self.edit_config)
        self.btn_config.pack(fill="x", padx=14, pady=(0, 6))
        self.btn_hook = self._ghost_button(card, "🪝  Conferir antes de cada commit", self.install_git_hook)
        self.btn_hook.pack(fill="x", padx=14, pady=(0, 14))

        card = self._card(sb, "Visualização", "🕸️")
        self._label(card, "Jeito da teia").pack(anchor="w", padx=14, pady=(8, 4))
        self.combo_layout = ctk.CTkSegmentedButton(card, values=LAYOUTS, command=lambda _: self.rebuild(),
                                                   selected_color=C["sel"], selected_hover_color=C["sel_hover"], text_color=C["on_sel"],
                                                   unselected_color=C["card_hi"], unselected_hover_color=C["card_hover"],
                                                   fg_color=C["card_hi"], font=self.f["small_b"], corner_radius=8)
        self.combo_layout.set("Radial")
        self.combo_layout.pack(fill="x", padx=14)
        self._ghost_button(card, "➖  Recolher / expandir tudo", self.toggle_collapse_all, height=30).pack(
            fill="x", padx=14, pady=(8, 0))
        self._label(card, "duplo clique num nó recolhe ou abre o que tem dentro", "tiny", C["faint"],
                    wraplength=236, justify="left").pack(anchor="w", padx=14)
        self._label(card, "O que mostrar").pack(anchor="w", padx=14, pady=(12, 4))
        grid = ctk.CTkFrame(card, fg_color="transparent")
        grid.pack(fill="x", padx=14)
        self.type_vars, self.type_checks = {}, {}
        for i, t in enumerate(TYPE_ORDER):
            var = tk.BooleanVar(value=DEFAULT_TYPES[t])
            cb = ctk.CTkCheckBox(grid, text=DEFAULT_LABELS[t][0], variable=var, command=self.rebuild,
                                 fg_color=TYPE_COLORS[t], hover_color=TYPE_COLORS[t], border_color=TYPE_COLORS[t],
                                 checkbox_width=18, checkbox_height=18, corner_radius=5, font=self.f["small"])
            cb.grid(row=i // 2, column=i % 2, sticky="w", pady=3, padx=(0, 8))
            self.type_vars[t], self.type_checks[t] = var, cb
        ctk.CTkFrame(card, height=4, fg_color="transparent").pack()
        self.var_labels, self.var_links, self.var_thread = (tk.BooleanVar(value=True) for _ in range(3))
        self._switch(card, "Mostrar nomes", self.var_labels, self.invalidate)
        self._switch(card, "Mostrar conexões", self.var_links, self.invalidate)
        self._switch(card, "Fio de seda da aranha", self.var_thread, self.invalidate)
        self.slider_speed, self.badge_speed = self._slider(card, "Velocidade da aranha", 1, 10, 5)
        ctk.CTkFrame(card, height=10, fg_color="transparent").pack()

        card = self._card(sb, "Aparência", "🎨")
        self._label(card, "Tema").pack(anchor="w", padx=14, pady=(8, 4))
        seg = dict(selected_color=C["sel"], selected_hover_color=C["sel_hover"], text_color=C["on_sel"], unselected_color=C["card_hi"],
                   unselected_hover_color=C["card_hover"], fg_color=C["card_hi"], font=self.f["small_b"],
                   corner_radius=8)
        self.seg_theme = ctk.CTkSegmentedButton(card, values=["🌙 Escuro", "☀️ Claro"], command=self._on_theme, **seg)
        self.seg_theme.set("☀️ Claro" if self.prefs.get("theme") == "Claro" else "🌙 Escuro")
        self.seg_theme.pack(fill="x", padx=14)
        self._label(card, "Tamanho do texto").pack(anchor="w", padx=14, pady=(10, 4))
        self.seg_size = ctk.CTkSegmentedButton(card, values=list(FONT_SCALE), command=self._on_text_size, **seg)
        self.seg_size.set(self.prefs.get("text_size", "A") if self.prefs.get("text_size") in FONT_SCALE else "A")
        self.seg_size.pack(fill="x", padx=14, pady=(0, 14))

        card = self._card(sb, "Navegação", "🧭")
        self.entry_search = ctk.CTkEntry(card, placeholder_text="🔎  Buscar nó pelo nome (Enter)",
                                         fg_color=C["card_hi"], border_color=C["border"], font=self.f["body"],
                                         height=34, corner_radius=8)
        self.entry_search.pack(fill="x", padx=14, pady=(8, 8))
        self.entry_search.bind("<Return>", self.search_node)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=14)
        row.grid_columnconfigure((0, 1), weight=1)
        self._ghost_button(row, "🎯 Centro", self.go_to_center).grid(row=0, column=0, padx=(0, 4), sticky="ew")
        self._ghost_button(row, "🔍 Zoom padrão", self.reset_view).grid(row=0, column=1, padx=(4, 0), sticky="ew")
        self._ghost_button(card, "⌨️  Ver atalhos do teclado", self.show_shortcuts).pack(fill="x", padx=14,
                                                                                        pady=(8, 14))

    # ---------------------------------------------------------- teia
    def _build_canvas(self):
        frame = ctk.CTkFrame(self, fg_color=C["canvas"], corner_radius=16, border_width=1, border_color=C["border"])
        frame.grid(row=1, column=1, sticky="nsew", padx=4, pady=(0, 8))
        self.canvas_frame = frame
        self.canvas = tk.Canvas(frame, bg=C["canvas"], highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True, padx=6, pady=6)
        c = self.canvas
        c.bind("<Motion>", self.on_mouse_move)
        c.bind("<Leave>", lambda e: self._set_hover(None))
        c.bind("<Button-1>", self.on_click)
        c.bind("<Double-Button-1>", self.on_double_click)
        c.bind("<MouseWheel>", self.on_wheel)
        c.bind("<Button-4>", lambda e: self._zoom_at(e.x, e.y, 1.1))
        c.bind("<Button-5>", lambda e: self._zoom_at(e.x, e.y, 1 / 1.1))
        for btn in ("<ButtonPress-3>", "<ButtonPress-2>"):
            c.bind(btn, lambda e: setattr(self, "_drag", (e.x, e.y)))
        for btn in ("<B3-Motion>", "<B2-Motion>"):
            c.bind(btn, self.on_drag)
        for btn in ("<ButtonRelease-3>", "<ButtonRelease-2>"):
            c.bind(btn, lambda e: setattr(self, "_drag", None))
        c.bind("<Configure>", self._on_resize)

        zoom = ctk.CTkFrame(frame, fg_color=C["card"], corner_radius=12, border_width=1, border_color=C["border"],
                            bg_color=C["canvas"])
        zoom.place(relx=1.0, rely=1.0, anchor="se", x=-16, y=-16)
        for text, cmd in (("+", lambda: self._zoom_center(1.2)), ("−", lambda: self._zoom_center(1 / 1.2)),
                          ("⤢", self.reset_view), ("◎", self.go_to_center)):
            ctk.CTkButton(zoom, text=text, command=cmd, width=34, height=34, corner_radius=8,
                          fg_color="transparent", hover_color=C["card_hover"], text_color=C["text"],
                          font=ctk.CTkFont(family=self.font_ui, size=16, weight="bold")).pack(padx=4, pady=2)

        self.toast = ctk.CTkFrame(frame, fg_color=C["card_hi"], corner_radius=12, border_width=1,
                                  border_color=C["green_dark"], bg_color=C["canvas"])
        self.toast_lbl = ctk.CTkLabel(self.toast, text="", font=self.f["body_b"])
        self.toast_lbl.pack(padx=16, pady=8)

    def notify(self, text, kind="info"):
        """Aviso rápido que aparece no topo da teia e some sozinho."""
        color = {"ok": C["green"], "warn": SEVERITY_COLOR["média"], "error": SEVERITY_COLOR["alta"]}.get(
            kind, C["green_dark"])
        self.toast.configure(border_color=color)
        self.toast_lbl.configure(text=text)
        self.toast.place(relx=0.5, y=16, anchor="n")
        self.toast.lift()
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(2800, self.toast.place_forget)

    # ---------------------------------------------------------- painel de resultados
    def _build_results(self):
        panel = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=16, width=430,
                             border_width=1, border_color=C["border"])
        panel.grid(row=1, column=2, sticky="nsew", padx=(4, 12), pady=(0, 8))
        panel.grid_propagate(False)
        panel.grid_rowconfigure(1, weight=1)
        panel.grid_columnconfigure(0, weight=1)
        self.tab_switch = ctk.CTkSegmentedButton(panel, values=["🔍  Inspetor", "📋  Relatório"],
                                                 command=self._on_tab, selected_color=C["sel"], text_color=C["on_sel"],
                                                 selected_hover_color=C["sel_hover"], unselected_color=C["card"],
                                                 unselected_hover_color=C["card_hover"], fg_color=C["card"],
                                                 font=self.f["btn"], height=36, corner_radius=10)
        self.tab_switch.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 8))
        self.tab_switch.set("📋  Relatório")

        self.insp_scroll = FastScroll(panel, C["surface"], C["card_hover"])
        self.view_inspector = self.insp_scroll
        self._build_inspector_view(self.insp_scroll.inner)
        self.view_report = ctk.CTkFrame(panel, fg_color="transparent")
        self._build_report_view()
        self._tab_inspector = None
        self._on_tab("📋  Relatório")

    def _on_tab(self, value):
        inspector = "Inspetor" in value
        if inspector == self._tab_inspector:       # já tá nessa aba: não mexe no layout à toa
            return
        self._tab_inspector = inspector
        self.tab_switch.set(value)
        (self.view_report if inspector else self.view_inspector).grid_forget()
        (self.view_inspector if inspector else self.view_report).grid(row=1, column=0, sticky="nsew",
                                                                      padx=(8, 4), pady=(0, 10))

    def _set_tab(self, inspector):
        self._on_tab("🔍  Inspetor" if inspector else "📋  Relatório")

    def _build_report_view(self):
        v = self.view_report
        v.grid_rowconfigure(4, weight=1)
        v.grid_columnconfigure(0, weight=1)

        score = ctk.CTkFrame(v, fg_color=C["card"], corner_radius=14, border_width=1, border_color=C["border"])
        score.grid(row=0, column=0, sticky="ew", padx=4, pady=(0, 8))
        self.grade_canvas = tk.Canvas(score, width=86, height=86, bg=C["card"], highlightthickness=0)
        self.grade_canvas.pack(side="left", padx=12, pady=12)
        info = ctk.CTkFrame(score, fg_color="transparent")
        info.pack(side="left", fill="both", expand=True, pady=10)
        self.lbl_score_title = self._label(info, "Nota da teia", "small", C["muted"], anchor="w")
        self.lbl_score_title.pack(fill="x")
        self.lbl_score = self._label(info, "—", "big", anchor="w")
        self.lbl_score.pack(fill="x")
        self.lbl_delta = self._label(info, "", "small", C["muted"], anchor="w", justify="left", wraplength=230)
        self.lbl_delta.pack(fill="x")
        self.spark = tk.Canvas(info, width=180, height=26, bg=C["card"], highlightthickness=0)
        self.spark.pack(anchor="w", pady=(4, 0))

        chips = ctk.CTkFrame(v, fg_color="transparent")
        chips.grid(row=1, column=0, sticky="ew", padx=4)
        self.sev_buttons = {}
        for sev in SEVERITY_RANK:
            b = ctk.CTkButton(chips, text=f"{SEVERITY_ICON[sev]} 0", width=72, height=30, corner_radius=15,
                              font=self.f["small_b"], command=lambda s=sev: self._toggle_sev(s),
                              border_width=1, border_color=SEVERITY_COLOR[sev])
            b.pack(side="left", padx=(0, 6))
            self.sev_buttons[sev] = b
        self._ghost_button(chips, "Todas", self._all_sev, 64, height=30, corner_radius=15).pack(side="left")
        self._paint_sev_buttons()

        acts = ctk.CTkFrame(v, fg_color="transparent", height=1)    # vazio não pode ocupar espaço
        acts.grid(row=2, column=0, sticky="ew", padx=4, pady=(8, 0))
        self.btn_fix_all = ctk.CTkButton(acts, text="🔧  Consertar tudo", command=self.fix_all, height=30,
                                         corner_radius=15, fg_color=C["green_dark"], hover_color=C["green_deep"],
                                         font=self.f["small_b"])
        self.btn_undo = self._ghost_button(acts, "↩️  Desfazer", self.undo, 100, height=30, corner_radius=15)
        self.lbl_report_info = self._label(v, "", "small", C["muted"], anchor="w", justify="left", wraplength=380)
        self.lbl_report_info.grid(row=3, column=0, sticky="ew", padx=8, pady=(8, 4))
        self.report_scroll = FastScroll(v, C["surface"], C["card_hover"])
        self.report_scroll.grid(row=4, column=0, sticky="nsew")
        self.report_list = self.report_scroll.inner

    # ---------------------------------------------------------- barra de status
    def _build_statusbar(self):
        bar = ctk.CTkFrame(self, fg_color=C["surface"], corner_radius=10, height=30)
        bar.grid(row=2, column=0, columnspan=3, sticky="ew", padx=12, pady=(0, 10))
        self.status_dot = tk.Canvas(bar, width=10, height=10, bg=C["surface"], highlightthickness=0)
        self.status_dot.pack(side="left", padx=(14, 6))
        self.lbl_status = self._label(bar, "Pronto", "small", C["muted"])
        self.lbl_status.pack(side="left")
        self.lbl_view = self._label(bar, "", "small", C["faint"])
        self.lbl_view.pack(side="left", padx=24)
        btn = ctk.CTkButton(bar, text="⌨️  Atalhos (F1)", command=self.show_shortcuts, height=24, width=110,
                            fg_color="transparent", hover_color=C["card_hi"], text_color=C["muted"],
                            font=self.f["small"])
        btn.pack(side="right", padx=(0, 8), pady=3)
        ctk.CTkButton(bar, text="ℹ️  Sobre", command=self.show_about, height=24, width=80, fg_color="transparent",
                      hover_color=C["card_hi"], text_color=C["muted"], font=self.f["small"]).pack(side="right", pady=3)
        self._label(bar, f"Lê: {SUPPORTED}", "tiny", C["faint"]).pack(side="right", padx=8)

    def _update_status(self):
        if self.analyzing and self._progress:
            k, n, rel = self._progress
            state, color = f"Farejando {k + 1}/{n}: {rel[-50:]}", C["highlight"]
        elif self.analyzing:
            state, color = "Farejando o código…", C["highlight"]
        elif self.scanning:
            state, color = f"Tecendo a teia… {len(self.visited)}/{len(self.nodes)}", C["highlight"]
        elif self.var_watch.get() and self.target_file:
            state, color = "Vigiando o arquivo 👀", C["green"]
        else:
            state, color = ("Pronto" if self.analyzer else "Esperando um arquivo"), C["green_dark"]
        view = f"zoom {self.zoom:.1f}x  ·  {self.combo_layout.get()}"
        if self.nodes:
            view += f"  ·  {len(self.nodes)} de {len(self.nodes) + self.hidden_count} nós"
        if (state, color, view) != self._status_cache:
            self._status_cache = (state, color, view)
            self.lbl_status.configure(text=state)
            self.lbl_view.configure(text=view)
            self.status_dot.delete("all")
            self.status_dot.create_oval(1, 1, 9, 9, fill=color, outline="")

    def show_shortcuts(self):
        win = ctk.CTkToplevel(self)
        win.title("Atalhos do teclado")
        win.configure(fg_color=C["surface"])
        win.resizable(False, False)
        win.transient(self)
        self._label(win, "⌨️  Atalhos do teclado", "h1").pack(anchor="w", padx=20, pady=(18, 10))
        box = ctk.CTkFrame(win, fg_color=C["card"], corner_radius=12)
        box.pack(fill="both", padx=16, pady=(0, 12))
        for i, (key, what) in enumerate(SHORTCUTS):
            ctk.CTkLabel(box, text=key, font=self.f["small_b"], fg_color=C["card_hi"], corner_radius=6,
                         height=24).grid(row=i, column=0, sticky="w", padx=(12, 10), pady=4, ipadx=8)
            self._label(box, what, "small", C["muted"]).grid(row=i, column=1, sticky="w", padx=(0, 14))
        self._label(win, "Dica: escreve  aranha: ignore  num comentário pra calar o aviso daquela linha.",
                    "small", C["faint"]).pack(padx=20, pady=(0, 6))
        self._ghost_button(win, "Fechar", self._later(win.destroy), 100).pack(pady=(4, 16))
        win.bind("<Escape>", self._later(win.destroy))
        self._center(win)
        win.after(120, win.focus_force)

    # ---------------------------------------------------------- sobre, licença e erros
    def show_about(self):
        win = ctk.CTkToplevel(self)
        win.title(f"Sobre o {info.NOME}")
        win.configure(fg_color=C["surface"])
        win.resizable(False, False)
        win.transient(self)
        top = ctk.CTkFrame(win, fg_color="transparent")
        top.pack(fill="x", padx=22, pady=(20, 6))
        logo = tk.Canvas(top, width=72, height=72, bg=C["surface"], highlightthickness=0)
        logo.pack(side="left", padx=(0, 14))
        logo.create_oval(4, 4, 68, 68, fill=C["card_hi"], outline=C["green_dark"], width=2)
        draw_spider(logo, 36, 39, s=1.3, tag="logo")
        names = ctk.CTkFrame(top, fg_color="transparent")
        names.pack(side="left", fill="x")
        self._label(names, info.NOME, "title").pack(anchor="w")
        self._label(names, f"Versão {info.VERSAO}", "body_b", C["green"]).pack(anchor="w")
        self._label(names, f"© {info.ANO} {info.AUTOR}  ·  Licença {info.LICENCA}", "small", C["muted"]).pack(anchor="w")
        if info.CONTATO:
            self._label(names, f"Suporte: {info.CONTATO}", "small", C["muted"]).pack(anchor="w")
        self._label(win, info.DESCRICAO, "small", C["text"], wraplength=400, justify="left").pack(
            anchor="w", padx=22, pady=(6, 4))
        self._label(win, "🔒  Funciona offline: o seu código nunca sai do seu computador.", "small",
                    C["muted"]).pack(anchor="w", padx=22, pady=(0, 12))
        grid = ctk.CTkFrame(win, fg_color="transparent")
        grid.pack(padx=18, pady=(0, 6))
        buttons = [("🌐  Site", lambda: self._open_url(info.SITE)),
                   ("🐙  GitHub", lambda: self._open_url(info.url_repo())),
                   ("📜  Licença", lambda: self._show_text_file("Licença", "LICENSE")),
                   ("🧩  Créditos", lambda: self._show_text_file("Bibliotecas usadas", "TERCEIROS.txt")),
                   ("📋  Copiar info", self._copy_system_info),
                   ("🗂️  Pasta do log", self._open_log_folder)]
        for i, (txt, cmd) in enumerate(buttons):
            self._ghost_button(grid, txt, self._later(cmd), 128, height=32, font=self.f["small_b"]).grid(
                row=i // 3, column=i % 3, padx=4, pady=4)
        ctk.CTkButton(win, text="Fechar", command=self._later(win.destroy), width=110, height=34, corner_radius=10,
                      fg_color=C["green_dark"], hover_color=C["green_deep"], font=self.f["btn"]).pack(pady=(8, 18))
        win.bind("<Escape>", self._later(win.destroy))
        self._center(win)
        win.after(120, win.focus_force)
        return win

    def _show_text_file(self, title, name):
        path = info.recurso(name)
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = f"Não achei o arquivo {name} junto do programa."
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.configure(fg_color=C["surface"])
        win.transient(self)
        win.geometry("680x520")
        frame = tk.Frame(win, bg=C["code_bg"])
        frame.pack(fill="both", expand=True, padx=14, pady=(14, 8))
        bar = tk.Scrollbar(frame)
        bar.pack(side="right", fill="y")
        box = tk.Text(frame, wrap="word", bg=C["code_bg"], fg=C["code_fg"], font=self.tkf("mono", 10), bd=0,
                      padx=12, pady=10, highlightthickness=0, yscrollcommand=bar.set)
        box.pack(fill="both", expand=True)
        bar.configure(command=box.yview)
        box.insert("1.0", text)
        box.configure(state="disabled")
        self._ghost_button(win, "Fechar", self._later(win.destroy), 100).pack(pady=(0, 12))
        win.bind("<Escape>", self._later(win.destroy))
        win.after(120, win.focus_force)
        return win

    def _open_url(self, url):
        import webbrowser
        if url:
            webbrowser.open(url)

    def _open_folder(self, folder):
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # noqa: S606 - pasta do próprio app
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", folder])
        except OSError as exc:
            messagebox.showerror("Eita", f"Não consegui abrir a pasta: {exc}")

    def _open_log_folder(self):
        log = aranha_log.caminho_log()
        self._open_folder(os.path.dirname(log) if log else info.pasta_dados())

    def _copy_system_info(self, extra=""):
        self.clipboard_clear()
        self.clipboard_append(aranha_log.resumo_sistema() + (f"\n\n{extra}" if extra else ""))
        self.notify("Informações copiadas: é só colar no e-mail de suporte", "ok")

    def report_callback_exception(self, exc, val, tb):
        """Erro dentro de um clique/evento: grava no log e avisa com calma, sem derrubar o app."""
        detail = aranha_log.registrar_erro(exc, val, tb, onde="janela")
        if getattr(self, "_closing", False) or getattr(self, "_error_open", False):
            return
        self._error_open = True
        try:
            self._error_dialog(detail)
        except Exception:  # noqa: BLE001 - se até o aviso falhar, o erro já está no log
            self._error_open = False

    def _error_dialog(self, detail):
        win = ctk.CTkToplevel(self)
        win.title("Ops, algo deu errado")
        win.configure(fg_color=C["surface"])
        win.resizable(False, False)
        win.transient(self)

        def close():
            self._error_open = False
            win.destroy()
        self._label(win, "🕸️  A aranha tropeçou num fio", "h1").pack(anchor="w", padx=22, pady=(20, 6))
        self._label(win, "Algo deu errado, mas o app continua aberto e você pode seguir usando.\n"
                         "Se quiser ajudar a corrigir, copie os detalhes e envie para o suporte.",
                    "small", C["muted"], justify="left").pack(anchor="w", padx=22)
        last = detail.strip().splitlines()[-1] if detail.strip() else ""
        self._label(win, last[:120], "mono", C["del_fg"], wraplength=440, justify="left").pack(
            anchor="w", padx=22, pady=(10, 12))
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(pady=(0, 18))
        self._ghost_button(row, "📋  Copiar detalhes", self._later(lambda: self._copy_system_info(detail)),
                           150).pack(side="left", padx=4)
        self._ghost_button(row, "🗂️  Pasta do log", self._later(self._open_log_folder), 130).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Continuar", command=self._later(close), width=110, height=34, corner_radius=10,
                      fg_color=C["green_dark"], hover_color=C["green_deep"], font=self.f["btn"]).pack(side="left", padx=4)
        win.protocol("WM_DELETE_WINDOW", close)
        win.bind("<Escape>", self._later(close))
        self._center(win)
        return win

    def _center(self, win, w=None, h=None):
        win.update_idletasks()
        w, h = w or win.winfo_reqwidth(), h or win.winfo_reqheight()
        x = self.winfo_rootx() + (self.winfo_width() - w) // 2
        y = self.winfo_rooty() + (self.winfo_height() - h) // 3
        win.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}" if w and h else f"+{max(x, 0)}+{max(y, 0)}")

    # ---------------------------------------------------------- atalhos
    def _typing(self):
        try:
            return isinstance(self.focus_get(), (tk.Entry, tk.Text))
        except (KeyError, tk.TclError):
            return False

    def _key(self, action):
        def handler(event):
            if self._typing():
                return None
            action()
            return "break"
        return handler

    def _bind_keys(self):
        bindings = {
            "<Left>": lambda: self.move_in_layer(-1), "<Right>": lambda: self.move_in_layer(+1),
            "<Up>": lambda: self.move_layer(-1), "<Down>": lambda: self.move_layer(+1),
            "<Tab>": self.next_neighbor, "<Home>": self.go_to_center,
            "<plus>": lambda: self._zoom_center(1.15), "<equal>": lambda: self._zoom_center(1.15),
            "<KP_Add>": lambda: self._zoom_center(1.15), "<minus>": lambda: self._zoom_center(1 / 1.15),
            "<KP_Subtract>": lambda: self._zoom_center(1 / 1.15), "<F5>": self.run_spider,
        }
        for seq, action in bindings.items():
            self.bind(seq, self._key(action))
        self.bind("<Escape>", self._on_escape)
        self.bind("<Control-o>", lambda e: self.load_file())
        self.bind("<Control-O>", lambda e: self.load_folder())
        self.bind("<Control-z>", lambda e: None if self._typing() else self.undo())
        self.bind("<Control-e>", lambda e: self.open_in_editor())
        self.bind("<Control-s>", lambda e: self.export_report())
        self.bind("<Control-f>", lambda e: self.entry_search.focus_set())
        self.bind("<F1>", lambda e: self.show_shortcuts())

    def _on_escape(self, event=None):
        if self._typing():
            self.canvas.focus_set()
        elif self.scanning:
            self.skip_scan()
        else:
            self.go_to_center()
        return "break"

    # ---------------------------------------------------------- preferências
    def _apply_prefs(self):
        p = self.prefs

        def put(slider, badge, value, default):
            try:
                v = int(value)
            except (TypeError, ValueError):
                v = default
            slider.set(v)
            badge.configure(text=str(v))
        put(self.slider_intensity, self.badge_intensity, p.get("intensity", 5), 5)
        put(self.slider_max, self.badge_max, p.get("max_nodes", 40), 40)
        put(self.slider_speed, self.badge_speed, p.get("speed", 5), 5)
        if p.get("focus") in FOCUS_VALUES:
            self.combo_focus.set(p["focus"])
        layout = {"Hierárquico": "Árvore"}.get(p.get("layout"), p.get("layout"))
        if layout in LAYOUTS:
            self.combo_layout.set(layout)
        saved = p.get("types") if isinstance(p.get("types"), dict) else {}
        for t, var in self.type_vars.items():
            var.set(bool(saved.get(t, DEFAULT_TYPES[t])))
        for key, var in (("labels", self.var_labels), ("links", self.var_links), ("thread", self.var_thread)):
            var.set(bool(p.get(key, True)))
        self.var_watch.set(bool(p.get("watch", False)))
        self.var_git_only.set(bool(p.get("git_only", False)))
        last = p.get("last_file")
        if isinstance(last, str) and os.path.isfile(last):
            self._set_file(last)

    def _save_prefs(self):
        self.prefs.update({
            "intensity": int(self.slider_intensity.get()), "focus": self.combo_focus.get(),
            "max_nodes": int(self.slider_max.get()), "layout": self.combo_layout.get(),
            "speed": int(self.slider_speed.get()), "labels": self.var_labels.get(),
            "links": self.var_links.get(), "thread": self.var_thread.get(), "watch": self.var_watch.get(), "git_only": self.var_git_only.get(),
            "types": {t: v.get() for t, v in self.type_vars.items()}, "last_file": self.target_file,
        })
        save_prefs(self.prefs)

    def _on_close(self):
        self._save_prefs()
        self._shutdown()

    def _later(self, fn):
        """Roda `fn` logo depois do clique terminar. Destruir um botão de dentro do próprio clique
        quebra no Python 3.14 do Windows (TclError: can't delete Tcl command)."""
        return lambda *_: self.after_idle(fn)

    def _schedule(self, key, ms, fn):
        """Agenda um temporizador do app (e guarda o id pra cancelar ao fechar)."""
        if not self._closing:
            self._jobs[key] = self.after(ms, fn)

    def _shutdown(self):
        """Fecha a janela cancelando só os temporizadores do próprio app.

        Não dá pra cancelar os do CustomTkinter (ex.: a animação de clique do botão): eles são
        registrados no botão, e cancelar pela janela deixa o botão com um comando "fantasma" que
        quebra na hora de destruir (TclError: can't delete Tcl command).
        """
        self._closing = True
        jobs = list(self._jobs.values()) + [self._insp_job, self._cfg_job, self._toast_job]
        for job in jobs:
            if job:
                try:
                    self.after_cancel(job)
                except (tk.TclError, ValueError):
                    pass
        self.destroy()

    def _on_theme(self, value):
        self._restart_with(theme="Claro" if "Claro" in value else "Escuro")

    def _on_text_size(self, value):
        self._restart_with(text_size=value)

    def _restart_with(self, **changes):
        """Tema e tamanho mudam a interface toda: refaz os painéis na mesma janela (e reanalisa)."""
        if all(self.prefs.get(k) == v for k, v in changes.items()):
            return
        self._save_prefs()
        self.prefs.update(changes)
        resume = bool(self.analyzer and self.target_file)
        save_prefs(self.prefs)
        self.after(150, lambda: self._reload_ui(resume))   # deixa a animação de clique (100 ms) terminar

    def _reload_ui(self, resume):
        for job in (self._jobs.pop("poll", None), self._insp_job, self._cfg_job, self._toast_job):
            if job:
                try:
                    self.after_cancel(job)
                except (tk.TclError, ValueError):
                    pass
        for w in self.winfo_children():
            w.destroy()
        self._setup()
        if resume and self.target_file:
            self.after(200, lambda: self.run_spider(animate=False))

    def load_file(self):
        exts = " ".join(f"*{e}" for e in EXTENSIONS)
        by_lang = defaultdict(list)
        for e, k in EXTENSIONS.items():
            by_lang[LANGUAGES[k][0].split(" (")[0]].append(f"*{e}")
        types = [("Código que a aranha lê", exts)] + [(n, " ".join(v)) for n, v in by_lang.items()]
        path = filedialog.askopenfilename(filetypes=types + [("Todos os arquivos", "*.*")])
        if path:
            self._set_file(path)
            self.run_spider()

    def load_folder(self):
        path = filedialog.askdirectory(title="Escolhe a pasta do projeto")
        if path:
            self._set_file(path)
            self.run_spider()

    def _enable_drop(self):
        if not TkinterDnD or self._drop_ready:
            return
        self._drop_ready = True
        try:
            self.TkdndVersion = TkinterDnD._require(self)
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:  # noqa: BLE001 - tkdnd não carregou: segue sem arrastar e soltar
            pass

    def _on_drop(self, event):
        paths = self.tk.splitlist(event.data)
        if paths:
            self._set_file(paths[0])
            self.run_spider()

    def _set_file(self, path):
        self.target_file = path
        self._watch_mtime = None
        if os.path.isdir(path):
            self.lbl_file.configure(text=f"📁  {os.path.basename(os.path.normpath(path))}/", text_color=C["text"])
            self.lbl_lang.configure(text="  Projeto  ", fg_color=C["green_dark"])
            self.lbl_meta.configure(text=os.path.normpath(path)[-48:])
        else:
            lang = EXTENSIONS.get(os.path.splitext(path)[1].lower())
            name, color = LANGUAGES.get(lang, ("?", C["card_hi"]))
            self.lbl_file.configure(text=f"📄  {os.path.basename(path)}", text_color=C["text"])
            self.lbl_lang.configure(text=f"  {name}  ", fg_color=color)
            try:
                with open(path, "rb") as f:
                    n = sum(1 for _ in f)
            except OSError:
                n = 0
            self.lbl_meta.configure(text=f"{n} linhas  ·  {os.path.dirname(path)[-38:]}")
        self._refresh_config()

    def _on_max_change(self, _v):
        if self.all_nodes and not self.scanning:
            self.rebuild(keep_selection=True)

    # ---------------------------------------------------------- modo vigia
    def _on_watch_toggle(self):
        if self.var_watch.get() and self.target_file and not self.all_nodes:
            self.run_spider()

    def _mtime(self):
        try:
            if self.target_file and os.path.isdir(self.target_file):
                paths = self.analyzer.paths if isinstance(self.analyzer, ProjectAnalyzer) else []
                return max((os.path.getmtime(p) for p in paths if os.path.exists(p)), default=None)
            return os.path.getmtime(self.target_file)
        except (OSError, TypeError):
            return None

    def _watch_loop(self):
        try:
            if (self.var_watch.get() and self.target_file and self._watch_mtime is not None
                    and not (self.analyzing or self.scanning)):
                m = self._mtime()
                if m is not None and m != self._watch_mtime:
                    self.run_spider(animate=False)
        finally:
            self._schedule("watch", 1000, self._watch_loop)

    def _on_focus_change(self, _value=None):
        if not self.analyzer:
            return
        self.issues = filter_issues(self.analyzer.all_issues, self.combo_focus.get())
        self._index_issue_nodes()
        self._cards_shown = self.MAX_CARDS
        self._render_report()
        self._schedule_inspector()
        self.invalidate()

    # ---------------------------------------------------------- análise
    def _reset_launch_button(self):
        self.btn_launch.configure(state="normal", text=UI["launch"], command=self.run_spider)

    def run_spider(self, animate=True):
        if self.analyzing or self.scanning:
            return
        if not self.target_file:
            self.notify(UI["need_file"], "warn")
            return
        self.analyzing = True
        self._analysis = None
        self._animate = animate
        self._keep_name = (self.nodes[self.selected]["name"]
                           if not animate and 0 <= self.selected < len(self.nodes) else None)
        self._watch_mtime = self._mtime()
        self._cancel, self._progress = False, None
        self.btn_launch.configure(text=UI["cancel"], command=self.cancel_analysis)
        path, intensity, focus = self.target_file, int(self.slider_intensity.get()), self.combo_focus.get()

        def progress(k, n, rel):
            self._progress = (k, n, rel)

        git_only = self.var_git_only.get()

        def work():   # fora da thread da interface: arquivo grande não congela a janela
            try:
                in_git = git_root(path) is not None
                changed = changed_files(path) if in_git else []
                if os.path.isdir(path):
                    analyzer = ProjectAnalyzer(path, intensity, only=changed if git_only and in_git else None)
                    nodes, issues, conns = analyzer.scan(focus, progress, lambda: self._cancel)
                    done = {os.path.normcase(f["path"]) for f in analyzer.files}
                    analyzer.git_compare = compare_many([c for c in changed if os.path.normcase(c) in done],
                                                        analyzer.intensity, analyzer.config) if in_git else {}
                else:
                    analyzer = create_analyzer(path, intensity)
                    nodes, issues, conns = analyzer.scan(focus)
                    res = compare_with_head(path, analyzer.intensity, analyzer.config) if in_git else None
                    analyzer.git_compare = {path: res} if res else {}
                analyzer.in_git = in_git
                self._analysis = ("ok", analyzer, nodes, issues, conns)
            except Exception as exc:  # noqa: BLE001 - qualquer erro vira mensagem na tela
                self._analysis = ("erro", exc)

        threading.Thread(target=work, daemon=True).start()
        self._schedule("poll", 50, self._poll_analysis)

    def cancel_analysis(self):
        """A thread não dá pra matar, mas o resultado é jogado fora (e o modo projeto para no próximo arquivo)."""
        self._cancel = True
        self.analyzing = False
        self._reset_launch_button()
        self.notify(UI["cancelled"], "warn")

    def _poll_analysis(self):
        res = self._analysis
        if self._cancel:
            return
        if res is None:
            self._schedule("poll", 50, self._poll_analysis)
            return
        self.analyzing = False
        self._reset_launch_button()
        if res[0] == "erro":
            self._analysis_error(res[1])
            return
        _, analyzer, nodes, issues, conns = res
        self._load_result(analyzer, nodes, issues, conns)
        if self._animate:
            self._start_walk()
        else:
            self._quiet_refresh()
        self._save_prefs()

    def _analysis_error(self, exc):
        text = str(exc)
        if "mudou desde o último commit" in text:
            self.notify("🌿 " + text, "ok")
        elif self._animate:
            messagebox.showerror("Eita, não deu pra analisar", text)
        else:     # no modo vigia, arquivo salvo pela metade não abre janela de erro
            self.notify("⚠️ " + text.split("\n")[0][:70], "warn")

    def _load_result(self, analyzer, nodes, issues, conns):
        self.analyzer = analyzer
        self.is_project = isinstance(analyzer, ProjectAnalyzer)
        self.all_nodes, self.issues, self.connections = nodes, issues, conns
        self.by_id = {n["id"]: n for n in nodes}
        self.src_lines = analyzer.lines
        self._apply_labels(analyzer.labels)
        self._record_score(analyzer)
        self._index_issue_nodes()
        self._cards_shown = self.MAX_CARDS
        size = f"{len(analyzer.files)} arquivos" if self.is_project else f"{len(analyzer.lines)} linhas"
        self.lbl_meta.configure(text=f"{size}  ·  {len(nodes)} nós  ·  {len(analyzer.all_issues)} avisos")
        if self.is_project:
            self._watch_mtime = self._mtime()
            if analyzer.errors or analyzer.truncated:
                extra = f" (e {analyzer.truncated} ficaram de fora do limite)" if analyzer.truncated else ""
                self.notify(f"⚠️ {len(analyzer.errors)} arquivo(s) não deram pra ler{extra}", "warn")
        self._refresh_config()

    def _quiet_refresh(self):
        """Reanálise do modo vigia / depois de um conserto: mantém câmera e o nó que você tava olhando."""
        self.rebuild()
        self.visited.update(range(len(self.nodes)))
        self._render_report()
        hit = next((i for i, n in enumerate(self.nodes) if n["name"] == self._keep_name), -1)
        self.select(hit, switch_tab=False)
        self.spider = list(self.spider_target)
        self.notify(f"🔄 Reanalisado · nota {self.analyzer.grade} ({self.analyzer.score})", "ok")

    def _start_walk(self):
        """Análise nova: a aranha percorre as camadas na ordem, como quem tece a teia."""
        self.visited.clear()
        self.collapsed.clear()
        self.reset_view()
        self.rebuild()
        self._render_report()
        self._set_tab(inspector=False)
        self.walk_queue = deque(i for layer in self.layers for i in layer)
        self.scanning = True
        self.btn_launch.configure(text=UI["skip"], command=self.skip_scan)
        self.invalidate()

    def _apply_labels(self, labels):
        self.labels = dict(labels)
        for t, cb in self.type_checks.items():
            cb.configure(text=self.labels[t][0])

    def _record_score(self, analyzer):
        scores = self.prefs.setdefault("scores", {})
        prev = scores.pop(self.target_file, None)
        prev = prev if isinstance(prev, dict) else None
        history = list(prev.get("history", [prev["score"]]) if prev else [])
        if not history or history[-1] != analyzer.score:
            history.append(analyzer.score)
        scores[self.target_file] = {"score": analyzer.score, "issues": len(analyzer.all_issues),
                                    "history": history[-10:]}
        while len(scores) > 50:
            scores.pop(next(iter(scores)))
        self.score_info = {"score": analyzer.score, "grade": analyzer.grade, "total": len(analyzer.all_issues),
                           "prev": prev, "history": history[-10:], "ignored": analyzer.ignored_count,
                           "parse_errors": getattr(analyzer, "parse_errors", 0)}

    def skip_scan(self):
        if not self.scanning:
            return
        self.walk_queue.clear()
        self.visited.update(range(len(self.nodes)))
        self._finish_scan()

    def _finish_scan(self):
        self.scanning = False
        self._reset_launch_button()
        self.select(-1, switch_tab=False)
        self.invalidate()

    def _index_issue_nodes(self):
        containers = sorted((n for n in self.all_nodes if n["type"] in CONTAINER_TYPES),
                            key=lambda n: n["end"] - n["line"])
        self.issue_node = {}
        for iss in self.analyzer.all_issues:
            if "node" not in iss:
                owner = next((n for n in containers if n["line"] <= iss["line"] <= n["end"]), None)
                iss["node"] = owner["id"] if owner else None
        for iss in self.issues:
            owner = iss["node"]
            if owner:
                cur = self.issue_node.get(owner)
                if cur is None or SEVERITY_RANK[iss["severity"]] < SEVERITY_RANK[cur]:
                    self.issue_node[owner] = iss["severity"]

    def _container_index(self, line, file=None):
        best = None
        for i, n in enumerate(self.nodes):
            if n.get("file") != file:
                continue
            if n["type"] in CONTAINER_TYPES and n["line"] <= line <= n.get("end", n["line"]):
                if best is None or n["end"] - n["line"] < self.nodes[best]["end"] - self.nodes[best]["line"]:
                    best = i
        return best

    # ---------------------------------------------------------- relatório (cartões)
    def _toggle_sev(self, sev):
        if self.sev_filter == {sev}:
            self.sev_filter = set(SEVERITY_RANK)
        else:
            self.sev_filter = {sev}
        self._paint_sev_buttons()
        self._cards_shown = self.MAX_CARDS
        self._render_report()

    def _all_sev(self):
        self.sev_filter = set(SEVERITY_RANK)
        self._paint_sev_buttons()
        self._render_report()

    def _paint_sev_buttons(self):
        for sev, b in self.sev_buttons.items():
            on = sev in self.sev_filter
            b.configure(fg_color=_blend(SEVERITY_COLOR[sev], C["card"], 0.72) if on else C["card"],
                        hover_color=_blend(SEVERITY_COLOR[sev], C["card"], 0.6),
                        text_color=C["text"] if on else C["faint"])

    def _draw_grade(self, grade, score):
        c = self.grade_canvas
        c.delete("all")
        c.create_oval(8, 8, 78, 78, outline=C["web"], width=8)
        if grade:
            color = GRADE_COLOR[grade]
            c.create_arc(8, 8, 78, 78, start=90, extent=-359.9 * score / 100, style="arc", outline=color, width=8)
            c.create_text(43, 43, text=grade, fill=color, font=self.tkf("ui", 28, "bold"))
        else:
            c.create_text(43, 43, text="?", fill=C["faint"], font=self.tkf("ui", 26, "bold"))

    def _draw_spark(self, history):
        c = self.spark
        c.delete("all")
        if len(history) < 2:
            return
        w, h, pad = 180, 26, 4
        lo, hi = min(history), max(history)
        span = max(hi - lo, 1)
        pts = []
        for k, v in enumerate(history):
            pts += [pad + (w - 2 * pad) * k / (len(history) - 1), h - pad - (h - 2 * pad) * (v - lo) / span]
        c.create_line(*pts, fill=C["green"], width=2, smooth=True)
        c.create_oval(pts[-2] - 3, pts[-1] - 3, pts[-2] + 3, pts[-1] + 3, fill=C["green"], outline="")

    def _render_report(self):
        for w in self.report_list.winfo_children():
            w.destroy()
        self._prune_cards()
        self.report_scroll.to_top()
        info = self.score_info
        if not info:
            self._render_report_empty()
            return
        self._render_score_card(info)
        self._render_report_notes(info)
        self._refresh_actions()
        if self.is_project and getattr(self.analyzer, "git_compare", None):
            self._git_section()
        if self.is_project:
            self._files_section()
        self._render_issue_cards(info)

    def _render_report_empty(self):
        self._draw_grade(None, 0)
        self.lbl_score.configure(text="—", text_color=C["text"])
        self.lbl_delta.configure(text="Solta a aranha pra ver a nota")
        self.lbl_report_info.configure(text="")
        self._empty_state(self.report_list, "🕸️", "Nenhuma análise ainda",
                          f"Abre um arquivo ou uma pasta inteira e solta a aranha.\nEla lê: {SUPPORTED}.")

    def _score_delta_text(self, info):
        prev = info.get("prev")
        if not prev:
            return f"{self.analyzer.language_name} · primeira análise", C["muted"]
        d = info["score"] - prev["score"]
        key = "score_better" if d > 0 else "score_worse" if d < 0 else "score_same"
        color = C["green"] if d > 0 else SEVERITY_COLOR["alta"] if d < 0 else C["muted"]
        return UI[key].format(d=abs(d), old=prev["score"]), color

    def _render_score_card(self, info):
        self._draw_grade(info["grade"], info["score"])
        self.lbl_score.configure(text=f"{info['score']}/100", text_color=GRADE_COLOR[info["grade"]])
        text, color = self._score_delta_text(info)
        git = getattr(self.analyzer, "git_compare", {}) or {}
        if not self.is_project and git:
            old, new = next(iter(git.values()))
            text += f"\n🌿 No último commit: {old} → agora {new}"
        self.lbl_delta.configure(text=text, text_color=color)
        self._draw_spark(info.get("history", []))
        counts = {sev: sum(i["severity"] == sev for i in self.issues) for sev in SEVERITY_RANK}
        for sev, b in self.sev_buttons.items():
            b.configure(text=f"{SEVERITY_ICON[sev]} {counts[sev]}")

    def _render_report_notes(self, info):
        tcount = {t: sum(n["type"] == t for n in self.all_nodes) for t in TYPE_ORDER}
        notes = ["  ·  ".join(f"{self.labels[t][0]} {c}" for t, c in tcount.items() if c)]
        focus = self.combo_focus.get()
        optional = [
            (focus != "Todos", lambda: UI["focus_note"].format(focus=focus, n=len(self.issues), total=info["total"])),
            (info.get("ignored"), lambda: UI["ignored"].format(n=info["ignored"])),
            (info.get("parse_errors"), lambda: UI["parse_errors"].format(n=info["parse_errors"])),
            (self.hidden_count, lambda: f"Teia mostrando {len(self.nodes)} de {len(self.nodes) + self.hidden_count} "
                                        f"nós (aumenta o máximo na barra lateral)"),
        ]
        notes += [make() for cond, make in optional if cond]
        self.lbl_report_info.configure(text="\n".join(notes))

    def _render_issue_cards(self, info):
        shown = [i for i in self.issues if i["severity"] in self.sev_filter]
        if not shown:
            focus = self.combo_focus.get()
            filtered = info["total"] and (focus != "Todos" or self.sev_filter != set(SEVERITY_RANK))
            if filtered:
                what = focus if focus != "Todos" else "aviso com esse filtro"
                self._empty_state(self.report_list, "✨", UI["focus_clear"].format(focus=what),
                                  "Troca o filtro pra ver o resto.")
            else:
                self._empty_state(self.report_list, "✨", UI["all_clear"], "Nenhum ponto de atenção nesse arquivo.")
            return
        self._render_token += 1
        self._card_batch(self._render_token, shown, 0)

    def _card_batch(self, token, shown, start, size=8):
        """Desenha os cartões em levas: os primeiros aparecem na hora e a janela não trava."""
        if token != self._render_token or not self.report_list.winfo_exists():
            return                                   # o relatório foi redesenhado no meio: para
        stop = min(start + size, self._cards_shown, len(shown))
        for iss in shown[start:stop]:
            self._issue_card(self.report_list, iss, lambda i=iss: self._jump_to_issue(i))
        if stop < min(self._cards_shown, len(shown)):
            self.after(1, lambda: self._card_batch(token, shown, stop, size))
        elif len(shown) > self._cards_shown:
            self._ghost_button(self.report_list, f"Mostrar mais ({len(shown) - self._cards_shown})",
                               self._more_cards).pack(fill="x", pady=8)

    def _fixable(self, issues=None):
        out = []
        for i in (self.issues if issues is None else issues):
            lang = language_of(i.get("path") or self.target_file or "")
            if lang and can_fix(i, lang):
                out.append(i)
        return out

    def _refresh_actions(self):
        n = len(self._fixable([i for i in self.issues if i["severity"] in self.sev_filter]))
        if n:
            self.btn_fix_all.configure(text=f"🔧  Consertar tudo que der ({n})")
            self.btn_fix_all.pack(side="left", padx=(0, 6))
        else:
            self.btn_fix_all.pack_forget()
        if self.undo_stack:
            self.btn_undo.pack(side="left")
        else:
            self.btn_undo.pack_forget()

    def _files_section(self):
        """No modo projeto: os arquivos, do pior pro melhor, com a nota de cada um."""
        files = sorted(self.analyzer.files, key=lambda f: (f["score"], f["file"]))
        box = tk.Frame(self.report_list, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        box.pack(fill="x", pady=(0, 8), padx=(2, 8))
        tk.Label(box, text=f"📁  Arquivos ({len(files)}) · do pior pro melhor", bg=C["card"], fg=C["text"],
                 font=self.tkf("ui", 10, "bold"), anchor="w").pack(fill="x", padx=10, pady=(8, 4))
        limit = len(files) if getattr(self, "_all_files", False) else 6
        for f in files[:limit]:
            row = tk.Frame(box, bg=C["card"], cursor="hand2")
            row.pack(fill="x", padx=8, pady=1)
            tk.Label(row, text=f" {f['grade']} ", bg=GRADE_COLOR[f["grade"]], fg="#111111",
                     font=self.tkf("ui", 9, "bold"), width=3).pack(side="left", padx=(2, 8), pady=2)
            tk.Label(row, text=f["file"][-38:], bg=C["card"], fg=C["text"], font=self.tkf("mono", 9),
                     anchor="w").pack(side="left", fill="x", expand=True)
            c = f["counts"]
            tk.Label(row, text=f"{c['alta']}·{c['média']}·{c['baixa']}", bg=C["card"], fg=C["faint"],
                     font=self.tkf("ui", 8)).pack(side="right", padx=6)
            self._row_click(row, lambda node=f["node"]: self._select_id(node))
        if len(files) > 6:
            more = tk.Label(box, text="mostrar menos" if limit > 6 else f"mostrar todos os {len(files)} arquivos",
                            bg=C["card"], fg=C["green"], font=self.tkf("ui", 9, "underline"), cursor="hand2")
            more.pack(anchor="w", padx=10, pady=(2, 8))
            more.bind("<Button-1>", lambda e: self._toggle_files())
        else:
            tk.Frame(box, bg=C["card"], height=6).pack()

    def _git_section(self):
        """Arquivos que mudaram desde o último commit, com a nota de antes e a de agora."""
        rows = sorted(self.analyzer.git_compare.items(), key=lambda kv: kv[1][1] - kv[1][0])
        box = tk.Frame(self.report_list, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        box.pack(fill="x", pady=(0, 8), padx=(2, 8))
        tk.Label(box, text=f"🌿  Mudou desde o último commit ({len(rows)})", bg=C["card"], fg=C["text"],
                 font=self.tkf("ui", 10, "bold"), anchor="w").pack(fill="x", padx=10, pady=(8, 4))
        node_of = {os.path.normcase(f["path"]): f["node"] for f in self.analyzer.files}
        for path, (old, new) in rows[:12]:
            d = new - old
            color = C["green"] if d > 0 else SEVERITY_COLOR["alta"] if d < 0 else C["muted"]
            row = tk.Frame(box, bg=C["card"], cursor="hand2")
            row.pack(fill="x", padx=8, pady=1)
            tk.Label(row, text=os.path.relpath(path, self.analyzer.folder)[-34:], bg=C["card"], fg=C["text"],
                     font=self.tkf("mono", 9), anchor="w").pack(side="left", fill="x", expand=True, padx=(4, 0))
            tk.Label(row, text=f"{old} → {new}  ({d:+d})", bg=C["card"], fg=color,
                     font=self.tkf("ui", 9, "bold")).pack(side="right", padx=6)
            node = node_of.get(os.path.normcase(path))
            if node:
                self._row_click(row, lambda n=node: self._select_id(n))
        tk.Frame(box, bg=C["card"], height=6).pack()

    def _on_git_toggle(self):
        if self.var_git_only.get() and self.target_file and not git_root(self.target_file):
            self.notify("Essa pasta não está num repositório Git", "warn")
            self.var_git_only.set(False)
            return
        if self.target_file and os.path.isdir(self.target_file) and self.analyzer:
            self.run_spider(animate=False)

    def install_git_hook(self):
        if not self.target_file or not git_root(self.target_file):
            self.notify("Abre um arquivo ou pasta que esteja num repositório Git", "warn")
            return
        if not messagebox.askyesno("Conferir antes do commit", "Instalar a aranha como verificação do Git?\n\n"
                                   "Antes de cada commit ela analisa os arquivos alterados e bloqueia se algum "
                                   "ficar abaixo da nota C.\n(Dá pra pular uma vez com git commit --no-verify.)"):
            return
        try:
            hook = install_hook(self.target_file, "C")
        except OSError as exc:
            messagebox.showerror("Eita", str(exc))
            return
        self.notify("Verificação instalada no Git 🪝", "ok")
        self.open_in_editor(1, hook)

    def _toggle_files(self):
        self._all_files = not getattr(self, "_all_files", False)
        self.after_idle(self._render_report)        # o link clicado está dentro do que vai ser redesenhado

    def _row_click(self, row, command):
        for w in [row] + row.winfo_children():
            w.bind("<Button-1>", lambda e: command())
            w.bind("<Enter>", lambda e: [x.configure(bg=C["card_hover"]) for x in [row] + row.winfo_children()
                                         if x.cget("bg") == C["card"]])
            w.bind("<Leave>", lambda e: [x.configure(bg=C["card"]) for x in [row] + row.winfo_children()
                                         if x.cget("bg") == C["card_hover"]])

    def _select_id(self, node_id):
        idx = self._idx.get(node_id)
        if idx is None:
            self.notify(UI["jump_hidden"], "warn")
        else:
            if self.scanning:
                self.skip_scan()
            self.select(idx)

    def _more_cards(self):
        self._cards_shown += self.MAX_CARDS
        self.after_idle(self._render_report)        # o botão clicado está dentro do que vai ser redesenhado

    def _empty_state(self, parent, icon, title, text):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.pack(fill="x", pady=40)
        self._label(box, icon, "big").pack()
        self._label(box, title, "h1").pack(pady=(6, 4))
        self._label(box, text, "small", C["muted"], justify="center", wraplength=320).pack()

    def _issue_card(self, parent, issue, command, wrap=318):
        """Cartão de aviso com widgets nativos do Tk. Nenhum widget ganha `bind` próprio: todos recebem a
        etiqueta "AranhaCard" (bindtags), tratada uma vez só pra janela inteira."""
        sev = issue["severity"]
        color = SEVERITY_COLOR[sev]
        card = tk.Frame(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["border"],
                        highlightcolor=C["border"], cursor="hand2")
        card.pack(fill="x", pady=4, padx=(2, 8))
        tk.Frame(card, bg=color, width=4).pack(side="left", fill="y", padx=(8, 0), pady=10)
        body = tk.Frame(card, bg=C["card"])
        body.pack(side="left", fill="both", expand=True, padx=10, pady=8)
        where = f"{issue['file'][-28:]}:{issue['line']}" if issue.get("file") else f"linha {issue['line']}"
        head = f"{SEVERITY_ICON[sev]} {sev.upper()}   ·   {issue['category']}   ·   {where}"
        common = dict(bg=C["card"], anchor="w", justify="left", cursor="hand2")
        tk.Label(body, text=head, fg=color, font=self.tkf("ui", 9, "bold"), **common).pack(fill="x")
        tk.Label(body, text=_plain(issue["msg"]), fg=C["text"], font=self.tkf("ui", 10, "bold"),
                 wraplength=wrap, **common).pack(fill="x", pady=(3, 0))
        tk.Label(body, text="💡 " + _plain(issue["tip"]), fg=C["muted"], font=self.tkf("ui", 9),
                 wraplength=wrap, **common).pack(fill="x", pady=(3, 0))
        bar = tk.Frame(body, bg=C["card"])
        bar.pack(fill="x", pady=(6, 0))
        actions = []
        if self._fixable([issue]):
            actions.append(self._action_link(bar, "🔧 consertar", C["green"], lambda: self.fix_issue(issue)))
        actions.append(self._action_link(bar, "⋯ mais opções", C["faint"], lambda: self._issue_menu(issue)))
        tk.Label(bar, text=issue.get("rule", ""), fg=C["faint"], bg=C["card"],
                 font=self.tkf("mono", 8)).pack(side="right")
        parts = self._descendants(card)
        self._cards[str(card)] = {"card": card, "command": command, "issue": issue,
                                  "paint": [w for w in parts if w.cget("bg") == C["card"]]}
        for w in parts:
            if w not in actions:
                w.bindtags((str(w), "AranhaCard") + w.bindtags()[1:])
        return card

    def _bind_card_classes(self):
        """Uma escuta por tipo de evento pra todos os cartões (antes eram ~50 por cartão)."""
        self.bind_class("AranhaCard", "<Button-1>", lambda e: self._card_event(e, "click"))
        self.bind_class("AranhaCard", "<Enter>", lambda e: self._card_event(e, "enter"))
        self.bind_class("AranhaCard", "<Leave>", lambda e: self._card_event(e, "leave"))
        self.bind_class("AranhaCard", "<Button-3>", lambda e: self._card_event(e, "menu"))
        self.bind_class("AranhaCard", "<Control-Button-1>", lambda e: self._card_event(e, "menu"))
        self.bind_class("AranhaAction", "<Button-1>", lambda e: (e.widget.command(), "break")[1])
        self.bind_class("AranhaAction", "<Enter>", lambda e: e.widget.configure(font=self.tkf("ui", 9, "bold underline")))
        self.bind_class("AranhaAction", "<Leave>", lambda e: e.widget.configure(font=self.tkf("ui", 9, "bold")))

    def _card_info(self, w):
        while w is not None:
            info = self._cards.get(str(w))
            if info:
                return info
            w = getattr(w, "master", None)
        return None

    def _card_event(self, e, kind):
        info = self._card_info(e.widget)
        if info is None:
            return None
        if kind == "click":
            info["command"]()
        elif kind == "menu":
            return self._issue_menu(info["issue"], e)
        elif kind == "enter":
            self._paint_card(info, C["card_hover"], C["green_dark"])
        else:
            w = self.winfo_containing(e.x_root, e.y_root)
            while w is not None and w is not info["card"]:
                w = getattr(w, "master", None)
            if w is None:
                self._paint_card(info, C["card"], C["border"])
        return None

    @staticmethod
    def _paint_card(info, bg, border):
        for w in info["paint"]:
            w.configure(bg=bg)
        info["card"].configure(highlightbackground=border, highlightcolor=border)

    def _prune_cards(self):
        self._cards = {k: v for k, v in self._cards.items() if v["card"].winfo_exists()}

    @staticmethod
    def _descendants(w):
        out, stack = [], [w]
        while stack:
            x = stack.pop()
            out.append(x)
            stack.extend(x.winfo_children())
        return out

    def _action_link(self, parent, text, color, command):
        lbl = tk.Label(parent, text=text, fg=color, bg=C["card"], font=self.tkf("ui", 9, "bold"), cursor="hand2")
        lbl.pack(side="left", padx=(0, 14))
        lbl.command = command
        lbl.bindtags((str(lbl), "AranhaAction", "AranhaCard") + lbl.bindtags()[1:])
        return lbl

    def _issue_menu(self, issue, event=None):
        menu = tk.Menu(self, tearoff=0, bg=C["card_hi"], fg=C["text"], activebackground=C["green_dark"],
                       activeforeground="#ffffff", bd=0, font=self.tkf("ui", 10))
        if self._fixable([issue]):
            menu.add_command(label="🔧  " + _plain(FIX_LABELS.get(issue.get("rule"), "Consertar")),
                             command=lambda: self.fix_issue(issue))
        menu.add_command(label="🙈  Calar só esta linha (aranha: ignore)", command=lambda: self.silence_issue(issue))
        if issue.get("rule"):
            menu.add_command(label=f"🚫  Desligar a regra '{issue['rule']}' no projeto",
                             command=lambda: self.disable_rule_ui(issue))
        menu.add_separator()
        menu.add_command(label="📝  Abrir no editor nesta linha",
                         command=lambda: self.open_in_editor(issue["line"], issue.get("path")))
        menu.add_command(label="📋  Copiar o aviso",
                         command=lambda: self._copy(f"{issue.get('file', '')}:{issue['line']} {issue['msg']}"))
        x = event.x_root if event else self.winfo_pointerx()
        y = event.y_root if event else self.winfo_pointery()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
        return "break"

    def _jump_to_issue(self, issue):
        if self.scanning:
            self.skip_scan()
        idx = self._idx.get(issue.get("node"))
        if idx is None:
            idx = self._container_index(issue["line"], issue.get("file"))
        if idx is None:
            self.notify(UI["jump_hidden"], "warn")
            return
        self.select(idx)
        self._jump_line, self._jump_path = issue["line"], issue.get("path")
        self._schedule_inspector()

    # ---------------------------------------------------------- consertos
    def _read(self, path):
        try:
            return read_for_edit(path)
        except (OSError, AnalysisError) as exc:
            messagebox.showerror("Eita", str(exc))
            return None, None

    def fix_issue(self, issue):
        path = issue.get("path") or self.target_file
        text, enc = self._read(path)
        if text is None:
            return
        new = fix_text(text, issue, language_of(path), path)
        if new is None:
            self.notify(UI["cant_fix"], "warn")
            return
        self._preview([(path, text, new, enc)], _plain(FIX_LABELS.get(issue.get("rule"), "Consertar")))

    def fix_all(self):
        groups = defaultdict(list)
        for i in self._fixable([i for i in self.issues if i["severity"] in self.sev_filter]):
            groups[i.get("path") or self.target_file].append(i)
        changes, total = [], 0
        for path, issues in groups.items():
            text, enc = self._read(path)
            if text is None:
                continue
            new, done = fix_many(text, issues, language_of(path), path)
            if done:
                changes.append((path, text, new, enc))
                total += len(done)
        if not changes:
            self.notify(UI["cant_fix"], "warn")
            return
        self._preview(changes, f"{total} conserto(s) em {len(changes)} arquivo(s)")

    def _preview(self, changes, title):
        """Mostra o antes/depois e só grava se a pessoa aprovar."""
        win = ctk.CTkToplevel(self)
        win.title("Prévia do conserto")
        win.configure(fg_color=C["surface"])
        win.transient(self)
        self._label(win, f"🔧  {title}", "h1").pack(anchor="w", padx=18, pady=(16, 2))
        self._label(win, "Confere o que vai mudar. Vermelho sai, verde entra. Dá pra desfazer depois com Ctrl+Z.",
                    "small", C["muted"]).pack(anchor="w", padx=18, pady=(0, 8))
        frame = tk.Frame(win, bg=C["code_bg"])
        frame.pack(fill="both", expand=True, padx=16)
        txt = tk.Text(frame, bg=C["code_bg"], fg=C["code_fg"], bd=0, highlightthickness=0, wrap="none",
                      font=self.tkf("mono", 10), padx=10, pady=8)
        sb = ctk.CTkScrollbar(frame, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True)
        for tag, color in (("add", C["add_fg"]), ("del", C["del_fg"]), ("hunk", C["hunk"]), ("file", C["highlight"])):
            txt.tag_configure(tag, foreground=color)
        txt.tag_configure("addbg", background=C["add_bg"])
        txt.tag_configure("delbg", background=C["del_bg"])
        root = self.target_file if os.path.isdir(self.target_file or "") else os.path.dirname(self.target_file or "")
        for path, old, new, _enc in changes:
            name = os.path.relpath(path, root) if root else os.path.basename(path)
            txt.insert("end", f"📄 {name}\n", "file")
            for line in make_diff(old, new, name)[2:]:
                tag = ("add", "addbg") if line.startswith("+") else ("del", "delbg") if line.startswith("-") \
                    else ("hunk",) if line.startswith("@@") else ()
                txt.insert("end", line + "\n", tag)
            txt.insert("end", "\n")
        txt.configure(state="disabled")
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=12)

        def apply():
            self.after_idle(win.destroy)
            self._apply_changes(changes, UI["fixed"])
        ctk.CTkButton(row, text="✅  Aplicar", command=apply, width=140, height=36, corner_radius=10,
                      fg_color=C["green_dark"], hover_color=C["green_deep"], font=self.f["btn"]).pack(side="right")
        self._ghost_button(row, "Cancelar", self._later(win.destroy), 110).pack(side="right", padx=8)
        win.bind("<Escape>", self._later(win.destroy))
        self._center(win, 860, 560)
        win.after(120, win.focus_force)

    def _apply_changes(self, changes, message):
        batch = []
        try:
            for path, old, new, enc in changes:
                write_edit(path, new, enc)
                batch.append((path, old, enc))
        except OSError as exc:
            messagebox.showerror("Eita", f"Não consegui gravar: {exc}")
        if batch:
            self.undo_stack.append(batch)
            self.undo_stack = self.undo_stack[-20:]
            self.notify(message, "ok")
            self.run_spider(animate=False)

    def undo(self):
        if not self.undo_stack:
            self.notify(UI["nothing_undo"], "warn")
            return
        for path, old, enc in self.undo_stack.pop():
            try:
                write_edit(path, old, enc)
            except OSError as exc:
                messagebox.showerror("Eita", f"Não consegui desfazer: {exc}")
        self.notify(UI["undone"], "ok")
        self.run_spider(animate=False)

    def silence_issue(self, issue):
        path = issue.get("path") or self.target_file
        text, enc = self._read(path)
        if text is None:
            return
        new = ignore_line(text, issue["line"], language_of(path))
        if new is None:
            self.notify("Essa linha já tá calada", "warn")
            return
        self._apply_changes([(path, text, new, enc)], UI["silenced"])

    def disable_rule_ui(self, issue):
        rule = issue.get("rule")
        start = self.target_file
        if not messagebox.askyesno("Desligar regra", f"Desligar a regra '{rule}' em todo o projeto?\n\n"
                                   "Ela vai pra lista 'ignorar_regras' do arquivo .aranha.json "
                                   "(dá pra ligar de novo apagando de lá)."):
            return
        try:
            disable_rule(start, rule)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Eita", f"Não consegui gravar a configuração: {exc}")
            return
        self.notify(UI["rule_off"].format(rule=rule), "ok")
        self._refresh_config()
        self.run_spider(animate=False)

    # ---------------------------------------------------------- configuração do projeto
    def _refresh_config(self):
        if not self.target_file:
            return
        path = find_config(self.target_file)
        if path:
            try:
                with open(path, encoding="utf-8-sig") as f:
                    data = json.load(f)
                rules = len(data.get("ignorar_regras") or [])
                extra = f" · {rules} regra(s) desligada(s)" if rules else ""
                lim = " · limites próprios" if data.get("limites") else ""
                self.lbl_config.configure(text=f"Usando {os.path.relpath(path, os.path.dirname(os.path.dirname(path)))}"
                                               f"{extra}{lim}", text_color=C["green"])
            except (OSError, ValueError):
                self.lbl_config.configure(text="⚠️ O .aranha.json tem um erro de digitação", text_color=C["highlight"])
            self.btn_config.configure(text="📝  Abrir .aranha.json")
        else:
            self.lbl_config.configure(text="Sem .aranha.json: valem as opções daqui da barra lateral.",
                                      text_color=C["muted"])
            self.btn_config.configure(text="⚙️  Criar .aranha.json")

    def edit_config(self):
        if not self.target_file:
            self.notify(UI["need_file"], "warn")
            return
        path = find_config(self.target_file)
        if not path:
            folder = self.target_file if os.path.isdir(self.target_file) else os.path.dirname(self.target_file)
            try:
                path = write_config_template(folder)
            except OSError as exc:
                messagebox.showerror("Eita", f"Não consegui criar o arquivo: {exc}")
                return
            self.notify("Criei o .aranha.json com um modelo comentado ✔", "ok")
        self._refresh_config()
        self.open_in_editor(1, path)

    # ---------------------------------------------------------- exportar / editor
    def _report_text(self):
        info = self.score_info
        lines = [f"=== {os.path.basename(self.target_file)} [{self.analyzer.language_name}] ===",
                 UI["score"].format(grade=info["grade"], score=info["score"])]
        if len(info.get("history", [])) > 1:
            lines.append(UI["history"].format(seq=" → ".join(map(str, info["history"]))))
        if info.get("ignored"):
            lines.append(UI["ignored"].format(n=info["ignored"]))
        lines.append("")
        for i in self.issues:
            where = f"{i['file']}:{i['line']}" if i.get("file") else f"L{i['line']:<4}"
            lines.append(f"{SEVERITY_ICON[i['severity']]} {where} [{i['category']}] {i['msg']}")
            lines.append(f"      💡 {i['tip']}")
        if not self.issues:
            lines.append(UI["all_clear"])
        return "\n".join(lines) + "\n"

    def _report_markdown(self):
        info = self.score_info
        out = [f"# Relatório da Aranha: {os.path.basename(self.target_file)}", "",
               f"**{UI['score'].format(grade=info['grade'], score=info['score'])}** · "
               f"{self.analyzer.language_name}", ""]
        if not self.issues:
            out.append(UI["all_clear"])
        for i in self.issues:
            out.append(f"- {SEVERITY_ICON[i['severity']]} **L{i['line']}** [{i['category']}] {i['msg']}")
            out.append(f"  - 💡 {i['tip']}")
        return "\n".join(out) + "\n"

    def export_report(self):
        if not self.analyzer:
            self.notify(UI["export_first"], "warn")
            return
        base = os.path.splitext(os.path.basename(self.target_file))[0]
        path = filedialog.asksaveasfilename(
            defaultextension=".html", initialfile=f"relatorio_aranha_{base}.html",
            filetypes=[("Página HTML", "*.html"), ("Imagem da teia (SVG)", "*.svg"), ("Imagem da teia (PNG)", "*.png"),
                       ("Texto", "*.txt"), ("Markdown", "*.md"), ("JSON", "*.json")])
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if ext in (".svg", ".png"):
            try:
                (self._export_svg if ext == ".svg" else self._export_png)(path)
            except (OSError, ImportError) as exc:
                messagebox.showerror("Eita", f"Não consegui salvar a imagem: {exc}")
                return
            self.notify("Imagem da teia salva 🖼️", "ok")
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                if ext == ".json":
                    json.dump({"arquivo": self.target_file, "linguagem": self.analyzer.language_name,
                               "nota": dict(self.score_info), "nos": self.all_nodes,
                               "conexoes": self.connections, "pontos_de_atencao": self.issues},
                              f, ensure_ascii=False, indent=2)
                elif ext == ".md":
                    f.write(self._report_markdown())
                elif ext in (".html", ".htm"):
                    counts = {t: sum(n["type"] == t for n in self.all_nodes) for t in TYPE_ORDER}
                    lines_for = (lambda i: self.analyzer.lines_for(i.get("file"))) if self.is_project else None
                    f.write(build_html_report(self.target_file, self.score_info, self.issues, self.src_lines,
                                              counts, self.labels, self.analyzer.language, lines_for))
                else:
                    f.write(self._report_text())
        except OSError as exc:
            messagebox.showerror("Eita", f"Não consegui salvar: {exc}")
            return
        self.notify(UI["export_ok"], "ok")
        if ext in (".html", ".htm"):
            import webbrowser
            webbrowser.open(f"file://{os.path.abspath(path)}")

    def _node_path(self, node):
        if self.is_project:
            return os.path.join(self.analyzer.folder, node["file"]) if node.get("file") else None
        return self.target_file

    # ---------------------------------------------------------- imagem da teia
    def _image_layout(self, scale=1.0):
        """Posições dos nós visíveis numa folha do tamanho da teia (sem zoom/arrasto)."""
        w, h = self._view_size()
        pos = {n["id"]: ((self.world[n["id"]][0] + w / 2) * scale, (self.world[n["id"]][1] + h / 2) * scale)
               for n in self.nodes}
        return w * scale, h * scale, pos

    def _image_label(self, n):
        name = os.path.basename(n["name"]) if n["type"] == "module" else (
            n["name"] if n["type"] in ("import", "call") else n["name"].split(".")[-1])
        return name if len(name) <= 22 else name[:21] + "…"

    def _export_svg(self, path):
        from xml.sax.saxutils import escape
        w, h, pos = self._image_layout()
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" '
               f'viewBox="0 0 {w:.0f} {h:.0f}" font-family="Segoe UI, Helvetica, sans-serif">',
               f'<rect width="100%" height="100%" fill="{C["canvas"]}"/>']
        for link in self.links:
            (x1, y1), (x2, y2) = pos[link["from"]], pos[link["to"]]
            out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                       f'stroke="{LINK_COLORS.get(link["type"], C["muted"])}" stroke-opacity="0.55" stroke-width="1.2"/>')
        for n in self.nodes:
            x, y = pos[n["id"]]
            r = self._node_radius(n) / min(max(self.zoom, 0.7), 1.6)
            sev = self.issue_node.get(n["id"])
            if sev:
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r + 4:.1f}" fill="none" '
                           f'stroke="{SEVERITY_COLOR[sev]}" stroke-width="2"/>')
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{TYPE_COLORS[n["type"]]}"/>')
            out.append(f'<text x="{x:.1f}" y="{y + r + 13:.1f}" fill="{C["muted"]}" font-size="10" '
                       f'text-anchor="middle">{escape(self._image_label(n))}</text>')
        title = os.path.basename(os.path.normpath(self.target_file))
        out.append(f'<text x="16" y="26" fill="{C["text"]}" font-size="15" font-weight="bold">🕷️ {escape(title)} · '
                   f'nota {self.score_info["grade"]} ({self.score_info["score"]})</text></svg>')
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out))

    def _export_png(self, path):
        from PIL import Image, ImageDraw, ImageFont
        s = 2.0                                           # o dobro do tamanho: fica nítido em apresentação
        w, h, pos = self._image_layout(s)
        img = Image.new("RGB", (int(w), int(h)), C["canvas"])
        d = ImageDraw.Draw(img)
        font = big = None
        for name in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
            try:
                font, big = ImageFont.truetype(name, int(10 * s)), ImageFont.truetype(name, int(15 * s))
                break
            except OSError:
                continue
        font = font or ImageFont.load_default()
        big = big or font
        for link in self.links:
            d.line([pos[link["from"]], pos[link["to"]]], fill=_blend(LINK_COLORS.get(link["type"], C["muted"]),
                                                                     C["canvas"], 0.45), width=int(1.5 * s))
        for n in self.nodes:
            x, y = pos[n["id"]]
            r = self._node_radius(n) / min(max(self.zoom, 0.7), 1.6) * s
            sev = self.issue_node.get(n["id"])
            if sev:
                d.ellipse([x - r - 4 * s, y - r - 4 * s, x + r + 4 * s, y + r + 4 * s],
                          outline=SEVERITY_COLOR[sev], width=int(2 * s))
            d.ellipse([x - r, y - r, x + r, y + r], fill=TYPE_COLORS[n["type"]])
            d.text((x, y + r + 4 * s), self._image_label(n), fill=C["muted"], font=font, anchor="ma")
        title = os.path.basename(os.path.normpath(self.target_file))
        d.text((16 * s, 14 * s), f"{title} · nota {self.score_info['grade']} ({self.score_info['score']})",
               fill=C["text"], font=big)
        img.save(path)

    def _editor_target(self, line, path):
        """Qual arquivo/linha abrir: o pedido, o último aviso clicado ou o nó selecionado."""
        if path is None and line is None and self._jump_line:
            return self._jump_path or self.target_file, self._jump_line
        if path is not None:
            return path, line or 1
        node = self.nodes[self.selected] if 0 <= self.selected < len(self.nodes) else None
        path = self._node_path(node) if node else None
        if path is None and not os.path.isdir(self.target_file):
            path = self.target_file
        return path, line or (node["line"] if node else 1)

    def open_in_editor(self, line=None, path=None):
        if not self.target_file:
            self.notify(UI["need_file"], "warn")
            return
        path, line = self._editor_target(line, path)
        if path is None:
            self.notify("Escolhe um nó de algum arquivo primeiro", "warn")
            return
        launchers = {"win": lambda: os.startfile(path),  # noqa: S606 - só abre o arquivo escolhido pela pessoa
                     "darwin": lambda: subprocess.Popen(["open", path])}
        try:
            code = shutil.which("code")
            if code:
                subprocess.Popen([code, "-g", f"{path}:{line}"])
            else:
                key = "win" if sys.platform.startswith("win") else sys.platform
                launchers.get(key, lambda: subprocess.Popen(["xdg-open", path]))()
        except OSError as exc:
            messagebox.showerror("Eita", f"Não consegui abrir o editor: {exc}")

    # ---------------------------------------------------------- layouts
    LAYOUT_FUNCS = {"Árvore": "_layout_tree", "Grade": "_layout_grid", "Orgânico": "_layout_organic"}

    def rebuild(self, keep_selection=False):
        if self.scanning and not keep_selection:
            self.scanning = False
            self.walk_queue.clear()
            self._reset_launch_button()
        sel_id = (self.nodes[self.selected]["id"]
                  if keep_selection and 0 <= self.selected < len(self.nodes) else None)
        hidden, rep_of = self._collapse_map()
        self.nodes = self._visible_nodes(hidden)
        self._idx = {n["id"]: i for i, n in enumerate(self.nodes)}
        self.links = self._visible_links(rep_of)
        self.neigh = defaultdict(set)
        for link in self.links:
            a, b = self._idx[link["from"]], self._idx[link["to"]]
            self.neigh[a].add(b)
            self.neigh[b].add(a)
        self.hover = None
        getattr(self, self.LAYOUT_FUNCS.get(self.combo_layout.get(), "_layout_radial"))()
        self.node_layer = {i: (li, pi) for li, layer in enumerate(self.layers) for pi, i in enumerate(layer)}
        self.selected = self._idx.get(sel_id, -1) if keep_selection else -1
        self._set_target()
        self.invalidate()

    def _visible_nodes(self, hidden):
        """Nós que entram na teia: tipo marcado, não escondido por recolher e dentro do limite."""
        allowed = {t for t, v in self.type_vars.items() if v.get()}
        pool = [n for n in self.all_nodes if n["type"] in allowed and n["id"] not in hidden]
        limit = int(self.slider_max.get())
        self.hidden_count = max(0, len(pool) - limit)
        if self.hidden_count:      # corta pelo que mais importa: tipo e, nas funções, complexidade
            pool = sorted(pool, key=lambda n: (TYPE_RANK[n["type"]], -n.get("complexity", 0), n["line"]))[:limit]
        return sorted(pool, key=lambda n: (TYPE_RANK[n["type"]], n["line"]))

    def _visible_links(self, rep_of):
        """Fio de/para nó escondido passa pro nó recolhido que o contém (sem repetir)."""
        links, seen = [], set()
        for c in self.connections:
            a, b = rep_of.get(c["from"], c["from"]), rep_of.get(c["to"], c["to"])
            key = (a, b, c["type"])
            if a != b and a in self._idx and b in self._idx and key not in seen:
                seen.add(key)
                links.append({"from": a, "to": b, "type": c["type"]})
        return links

    def _children_map(self):
        cache = getattr(self, "_kids_cache", (None, None))
        if cache[0] is self.connections:                 # só refaz quando chega uma análise nova
            return cache[1]
        kids = defaultdict(list)
        for c in self.connections:
            if c["type"] == "contains":
                kids[c["from"]].append(c["to"])
        self._kids_cache = (self.connections, kids)
        return kids

    def _collapse_map(self):
        """(ids escondidos, {id escondido: id do nó recolhido que o representa})"""
        if not self.collapsed:
            return set(), {}
        kids = self._children_map()
        hidden, rep_of = set(), {}
        for top in self.collapsed:
            if top in hidden:
                continue
            stack = list(kids.get(top, ()))
            while stack:
                n = stack.pop()
                if n in hidden:
                    continue
                hidden.add(n)
                rep_of[n] = top
                stack.extend(kids.get(n, ()))
        # quem pertence a um recolhido que também ficou escondido sobe até o recolhido visível
        for n, r in list(rep_of.items()):
            while r in rep_of:
                r = rep_of[r]
            rep_of[n] = r
        return hidden, rep_of

    def toggle_collapse(self, node_id=None):
        if node_id is None:
            if not (0 <= self.selected < len(self.nodes)):
                return
            node_id = self.nodes[self.selected]["id"]
        if not self._children_map().get(node_id):
            self.notify("Esse nó não tem nada dentro pra recolher", "warn")
            return
        self.collapsed.symmetric_difference_update({node_id})
        self.rebuild(keep_selection=True)
        if 0 <= self.selected < len(self.nodes):
            self._schedule_inspector()

    def toggle_collapse_all(self):
        """Recolhe todas as classes (num arquivo) ou todos os arquivos (no projeto) — ou expande tudo."""
        if self.collapsed:
            self.collapsed.clear()
            self.notify("Tudo expandido", "ok")
        else:
            kind = "module" if self.is_project else "class"
            kids = self._children_map()
            self.collapsed = {n["id"] for n in self.all_nodes if n["type"] == kind and kids.get(n["id"])}
            self.notify(f"{len(self.collapsed)} nó(s) recolhido(s) · duplo clique abre um", "ok")
        self.rebuild(keep_selection=True)

    def _layout_organic(self):
        """Molas: nós ligados se atraem, todos se repelem. Posições guardadas pra não recalcular à toa."""
        self._layout_radial()                                   # camadas (teclado) e ponto de partida
        w, h = self._view_size()
        ids = [n["id"] for n in self.nodes]
        key = (tuple(ids), len(self.links))
        if self._organic_cache[0] != key:
            index = {i: k for k, i in enumerate(ids)}
            start = [(self.world[i][0] / max(w, 1), self.world[i][1] / max(h, 1)) for i in ids]
            pos = spring_layout(start, [(index[l["from"]], index[l["to"]]) for l in self.links])
            self._organic_cache = (key, dict(zip(ids, pos)))
        cache = self._organic_cache[1]
        self.world = {i: (cache[i][0] * w, cache[i][1] * h) for i in ids}

    def _view_size(self):
        return max(self.canvas.winfo_width(), 200), max(self.canvas.winfo_height(), 200)

    def _layout_radial(self):
        w, h = self._view_size()
        groups = [[i for i, n in enumerate(self.nodes) if n["type"] == t] for t in TYPE_ORDER]
        rings = []
        for g in (g for g in groups if g):            # grupos grandes viram vários anéis
            rings += [g[k:k + 18] for k in range(0, len(g), 18)]
        self.layers, self.world = rings, {}
        for li, (ring, radius) in enumerate(zip(rings, self._ring_radii(rings, min(w, h) * 0.43))):
            offset = li * 0.35
            for k, i in enumerate(ring):
                a = offset + 2 * math.pi * k / len(ring) - math.pi / 2
                self.world[self.nodes[i]["id"]] = (radius * math.cos(a), radius * math.sin(a))

    def _ring_radii(self, rings, r_max):
        """Raio de cada anel: cresce com a quantidade de nós pra os nomes não se encavalarem."""
        radii, prev = [], 0.0
        for li, ring in enumerate(rings):
            radius = max(r_max * (li + 1) / max(len(rings), 1), len(ring) * 64 / (2 * math.pi),
                         prev + 46 if prev else 0)
            if len(ring) == 1 and li == 0 and self.nodes[ring[0]]["type"] == "module":
                radius = 0                                   # o módulo sozinho fica no centro da teia
            radii.append(radius)
            prev = radius
        return radii

    def _layout_tree(self):
        w, h = self._view_size()
        children, incoming = defaultdict(list), set()
        for c in self.links:
            children[c["from"]].append(c["to"])
            incoming.add(c["to"])
        depth = {}
        q = deque((n["id"], 0) for n in self.nodes if n["id"] not in incoming)
        while q:
            nid, d = q.popleft()
            if nid in depth:
                continue
            depth[nid] = d
            q.extend((child, d + 1) for child in children.get(nid, ()))
        for n in self.nodes:
            depth.setdefault(n["id"], 0)
        by_depth = defaultdict(list)
        for nid, d in depth.items():
            by_depth[d].append(self._idx[nid])
        per_row = max(4, int(w * 0.9 / 90))
        rows, slots = [], []
        for d in sorted(by_depth):
            layer = sorted(by_depth[d], key=lambda i: self.nodes[i]["line"])
            chunks = [layer[k:k + per_row] for k in range(0, len(layer), per_row)]
            rows += chunks
            slots += [per_row if len(layer) > per_row else len(layer)] * len(chunks)
        self.layers, self.world = rows, {}
        for li, (layer, n_slots) in enumerate(zip(rows, slots)):
            y = -h * 0.42 + (h * 0.84) * (li + 0.5) / len(rows)
            step = w * 0.9 / n_slots
            for k, i in enumerate(layer):
                self.world[self.nodes[i]["id"]] = ((k - (len(layer) - 1) / 2) * step, y)

    def _layout_grid(self):
        w, h = self._view_size()
        cols = max(1, min(9, math.ceil(math.sqrt(len(self.nodes) * w / h)) if self.nodes else 1))
        self.layers = [list(range(k, min(k + cols, len(self.nodes)))) for k in range(0, len(self.nodes), cols)]
        self.world = {}
        rows = max(len(self.layers), 1)
        for li, layer in enumerate(self.layers):
            for k, i in enumerate(layer):
                x = -w * 0.42 + (w * 0.84) * (k + 0.5) / cols
                y = -h * 0.42 + (h * 0.84) * (li + 0.5) / rows
                self.world[self.nodes[i]["id"]] = (x, y)

    def _on_resize(self, _event):
        if self._cfg_job:
            self.after_cancel(self._cfg_job)
        self._cfg_job = self.after(120, self._apply_resize)

    def _apply_resize(self):
        self._cfg_job = None
        self.rebuild(keep_selection=True)

    # ---------------------------------------------------------- câmera
    def to_screen(self, x, y):
        w, h = self._view_size()
        return w / 2 + self.pan[0] + x * self.zoom, h / 2 + self.pan[1] + y * self.zoom

    def to_world(self, sx, sy):
        w, h = self._view_size()
        return (sx - w / 2 - self.pan[0]) / self.zoom, (sy - h / 2 - self.pan[1]) / self.zoom

    def _zoom_at(self, sx, sy, factor):
        wx, wy = self.to_world(sx, sy)
        self.zoom = min(4.0, max(0.3, self.zoom * factor))
        nx, ny = self.to_screen(wx, wy)
        self.pan[0] += sx - nx
        self.pan[1] += sy - ny
        self.invalidate()

    def _zoom_center(self, factor):
        w, h = self._view_size()
        self._zoom_at(w / 2, h / 2, factor)

    def on_wheel(self, e):
        self._zoom_at(e.x, e.y, 1.1 if e.delta > 0 else 1 / 1.1)

    def on_drag(self, e):
        if self._drag:
            self.pan[0] += e.x - self._drag[0]
            self.pan[1] += e.y - self._drag[1]
            self._drag = (e.x, e.y)
            self.invalidate()

    def reset_view(self):
        self.zoom, self.pan = 1.0, [0.0, 0.0]
        self.invalidate()

    def invalidate(self, *_):
        self.dirty = True

    # ---------------------------------------------------------- navegação
    def _blocked(self):
        return not self.nodes or self.scanning

    def select(self, index, switch_tab=True):
        self.selected = index
        self._jump_line = self._jump_path = None
        self._set_target()
        self.invalidate()
        if index >= 0:
            self.visited.add(index)
        if switch_tab:
            self._set_tab(inspector=True)
        self._schedule_inspector()

    def _set_target(self):
        if 0 <= self.selected < len(self.nodes):
            self.spider_target = list(self.world[self.nodes[self.selected]["id"]])
        else:
            self.spider_target = [0.0, 0.0]

    def move_in_layer(self, step):
        if self._blocked():
            return
        if self.selected < 0:
            return self.move_layer(+1)
        li, pi = self.node_layer[self.selected]
        layer = self.layers[li]
        self.select(layer[(pi + step) % len(layer)])

    def move_layer(self, step):
        if self._blocked():
            return
        if self.selected < 0:
            target = 0 if step > 0 else len(self.layers) - 1
        else:
            target = self.node_layer[self.selected][0] + step
            if target < 0:
                return self.select(-1)
            if target >= len(self.layers):
                return
        cur = self.spider
        nearest = min(self.layers[target], key=lambda i: math.dist(cur, self.world[self.nodes[i]["id"]]))
        self.select(nearest)

    def next_neighbor(self):
        if self._blocked() or self.selected < 0:
            return
        if self.selected != self._tab_last:
            self._tab_anchor, self._tab_pos = self.selected, -1
        neigh = sorted(self.neigh.get(self._tab_anchor, ()))
        if neigh:
            self._tab_pos = (self._tab_pos + 1) % len(neigh)
            self._tab_last = neigh[self._tab_pos]
            self.select(self._tab_last)

    def go_to_center(self):
        if not self.scanning:
            self.select(-1)

    def search_node(self, _event=None):
        term = self.entry_search.get().strip().lower()
        if not term or self._blocked():
            return
        start = self.selected + 1
        order = list(range(start, len(self.nodes))) + list(range(0, start))
        hit = next((i for i in order if term in self.nodes[i]["name"].lower()), None)
        if hit is None:
            self.notify(UI["no_search_hit"].format(term=term), "warn")
        else:
            self.select(hit)
            self.canvas.focus_set()

    def _node_radius(self, n):
        zf = min(max(self.zoom, 0.7), 1.6)
        base = {"module": 15, "class": 12, "import": 8, "call": 7}.get(n["type"])
        if base is None:                                    # função: maior quanto mais complexa
            base = 8 + min(n.get("complexity", 1), 20) * 0.28
        return base * zf

    def _node_at(self, sx, sy):
        for i in range(len(self.nodes) - 1, -1, -1):
            n = self.nodes[i]
            x, y = self.to_screen(*self.world[n["id"]])
            if math.hypot(x - sx, y - sy) <= max(self._node_radius(n), 9) + 3:
                return i
        return None

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self.invalidate()

    def on_mouse_move(self, e):
        self._set_hover(self._node_at(e.x, e.y))
        self.canvas.configure(cursor="hand2" if self.hover is not None else "crosshair")

    def on_double_click(self, e):
        i = self._node_at(e.x, e.y)
        if i is not None and not self.scanning:
            self.toggle_collapse(self.nodes[i]["id"])

    def on_click(self, e):
        self.canvas.focus_set()
        i = self._node_at(e.x, e.y)
        if i is not None and not self.scanning:
            self.select(i)

    # ---------------------------------------------------------- inspetor (cartões)
    def _schedule_inspector(self):
        """Espera um tiquinho antes de redesenhar: segurar a seta não trava a janela."""
        if self._insp_job:
            self.after_cancel(self._insp_job)
        self._insp_job = self.after(70, self._render_inspector)

    def _build_inspector_view(self, root):
        """Monta o Inspetor uma vez só. A cada clique só os textos mudam (antes ele era recriado inteiro)."""
        self._insp_mode = None
        self.insp_welcome = tk.Frame(root, bg=C["surface"])
        card = self._card(self.insp_welcome)
        holder = tk.Canvas(card, width=120, height=90, bg=C["card"], highlightthickness=0)
        holder.pack(pady=(18, 0))
        holder.create_oval(30, 15, 90, 75, outline=C["web"], width=2)
        holder.create_oval(45, 30, 75, 60, outline=C["web_soft"], width=2)
        draw_spider(holder, 60, 47, s=1.5, tag="w")
        self._label(card, "Aranha no centro da teia", "h1").pack(pady=(8, 2))
        self.insp_tips = self._label(card, "", "small", C["muted"], justify="center", wraplength=330)
        self.insp_tips.pack(padx=16, pady=(4, 12))
        langs = ctk.CTkFrame(card, fg_color="transparent")
        langs.pack(pady=(0, 16), padx=12)
        seen = []
        for name, color in LANGUAGES.values():
            short = name.split(" (")[0]
            if short not in seen:
                seen.append(short)
                idx = len(seen) - 1
                ctk.CTkLabel(langs, text=f" {short} ", font=self.f["tiny_b"], fg_color=_blend(color, C["card"], 0.35),
                             corner_radius=6, height=20).grid(row=idx // 5, column=idx % 5, padx=3, pady=3)

        self.insp_node = tk.Frame(root, bg=C["surface"])
        head = self._card(self.insp_node)
        top = ctk.CTkFrame(head, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 0))
        self.ins_chip = ctk.CTkLabel(top, text="", font=self.f["tiny_b"], corner_radius=6, height=22)
        self.ins_chip.pack(side="left")
        self.ins_pos = self._label(top, "", "tiny", C["faint"])
        self.ins_pos.pack(side="right")
        self.ins_name = self._label(head, "", "h1", anchor="w", justify="left", wraplength=350)
        self.ins_name.pack(fill="x", padx=14, pady=(8, 0))
        self.ins_span = self._label(head, "", "small", C["muted"], anchor="w", justify="left", wraplength=350)
        self.ins_span.pack(fill="x", padx=14)
        self.ins_grade_row = ctk.CTkFrame(head, fg_color="transparent")
        self.ins_grade = ctk.CTkLabel(self.ins_grade_row, text="", font=self.f["h2"], text_color="#111111",
                                      corner_radius=6, width=30)
        self.ins_grade.pack(side="left")
        self.ins_grade_txt = self._label(self.ins_grade_row, "", "small", C["muted"])
        self.ins_grade_txt.pack(side="left")
        self.ins_cx_row = ctk.CTkFrame(head, fg_color="transparent")
        self._label(self.ins_cx_row, "Complexidade", "small", C["muted"]).pack(side="left")
        self.ins_cx_val = self._label(self.ins_cx_row, "", "small_b")
        self.ins_cx_val.pack(side="right")
        self.ins_cx_bar = ctk.CTkProgressBar(head, fg_color=C["card_hi"], height=8, corner_radius=4)
        self.ins_btns = ctk.CTkFrame(head, fg_color="transparent")
        self._ghost_button(self.ins_btns, "📝 Abrir no editor", lambda: self.open_in_editor(), height=30).pack(side="left")
        self._ghost_button(self.ins_btns, "📋 Copiar nome", lambda: self._copy(self._sel_node()["name"]),
                           height=30).pack(side="left", padx=6)
        self.ins_collapse = self._ghost_button(self.ins_btns, "➖ Recolher",
                                               lambda: self.toggle_collapse(self._sel_node()["id"]), height=30)
        self.ins_links = tk.Frame(self.insp_node, bg=C["surface"])
        self.ins_links.pack(fill="x")
        self.ins_link_cards = [self._make_link_card(self.ins_links), self._make_link_card(self.ins_links)]
        self.ins_lists = tk.Frame(self.insp_node, bg=C["surface"])
        self.ins_lists.pack(fill="x")
        self.ins_code_card = ctk.CTkFrame(self.insp_node, fg_color=C["card"], corner_radius=14, border_width=1,
                                          border_color=C["border"])
        self.ins_code_title = ctk.CTkLabel(self.ins_code_card, text="", font=self.f["h2"], anchor="w")
        self.ins_code_title.pack(fill="x", padx=14, pady=(12, 2))
        self.ins_code = tk.Text(self.ins_code_card, height=10, bg=C["code_bg"], fg=C["code_fg"], bd=0,
                                highlightthickness=0, font=self.tkf("mono", 10), wrap="none", padx=8, pady=8,
                                insertwidth=0)
        self.ins_code.pack(fill="both", padx=10, pady=(6, 12))

    def _sel_node(self):
        return self.nodes[self.selected] if 0 <= self.selected < len(self.nodes) else {"name": "", "id": None}

    def _show_welcome(self):
        tips = ("⬆️⬇️ entram nas camadas, ⬅️➡️ andam pela camada.\n"
                "Clica num nó (ou num aviso do relatório) pra ver os detalhes aqui.")
        if not self.analyzer:
            tips = "Abre um arquivo e solta a aranha pra começar.\n\n" + tips
        self.insp_tips.configure(text=tips)
        if self._insp_mode != "welcome":
            self.insp_node.pack_forget()
            self.insp_welcome.pack(fill="x")
            self._insp_mode = "welcome"

    def _render_inspector(self):
        self._insp_job = None
        if not (0 <= self.selected < len(self.nodes)):
            self._show_welcome()
            return
        node = self.nodes[self.selected]
        if self._insp_mode != "node":
            self.insp_welcome.pack_forget()
            self.insp_node.pack(fill="x")
            self._insp_mode = "node"
        self._fill_head(node)
        self._fill_lists(node)
        self._fill_code(node)
        self.insp_scroll.to_top()

    def _fill_head(self, node):
        color = TYPE_COLORS[node["type"]]
        self.ins_chip.configure(text=f" ● {self.labels[node['type']][1]} ", fg_color=_blend(color, C["card"], 0.45))
        li, _ = self.node_layer.get(self.selected, (0, 0))
        self.ins_pos.configure(text=f"nó {self.selected + 1}/{len(self.nodes)} · camada {li + 1}/{len(self.layers)}")
        self.ins_name.configure(text=node["name"])
        end = node.get("end", node["line"])
        span = f"Linha {node['line']}" + (f" até {end}  ·  {end - node['line'] + 1} linhas" if end != node["line"] else "")
        if self.is_project and node.get("file") and node["type"] != "module":
            span = f"{node['file']}  ·  " + span
        self.ins_span.configure(text=span)
        for w in (self.ins_grade_row, self.ins_cx_row, self.ins_cx_bar, self.ins_btns):
            w.pack_forget()
        info = next((f for f in self.analyzer.files if f["node"] == node["id"]), None) if self.is_project else None
        if info:
            c = info["counts"]
            self.ins_grade.configure(text=f" {info['grade']} ", fg_color=GRADE_COLOR[info["grade"]])
            self.ins_grade_txt.configure(text=f"  {info['score']}/100 · {info['language']} · "
                                              f"🔴{c['alta']} 🟠{c['média']} 🟡{c['baixa']}")
            self.ins_grade_row.pack(fill="x", padx=14, pady=(10, 0))
        cx = node.get("complexity")
        if cx and self.analyzer:
            limit = self.analyzer.max_complexity
            bar = C["green"] if cx < limit * 0.7 else C["highlight"] if cx < limit else SEVERITY_COLOR["alta"]
            self.ins_cx_val.configure(text=f"{cx}  (limite {limit})", text_color=bar)
            self.ins_cx_bar.configure(progress_color=bar)
            self.ins_cx_bar.set(min(cx / (limit * 1.5), 1.0))
            self.ins_cx_row.pack(fill="x", padx=14, pady=(10, 0))
            self.ins_cx_bar.pack(fill="x", padx=14, pady=(4, 0))
        self.ins_btns.pack(fill="x", padx=14, pady=(12, 14))
        if self._children_map().get(node["id"]):
            self.ins_collapse.configure(text="➕ Abrir" if node["id"] in self.collapsed else "➖ Recolher")
            self.ins_collapse.pack(side="left")
        else:
            self.ins_collapse.pack_forget()

    def _fill_lists(self, node):
        """Conexões e avisos do nó, com widgets nativos do Tk (dezenas deles desenham num instante)."""
        for w in self.ins_lists.winfo_children():
            w.destroy()
        self._prune_cards()
        inc = [c for c in self.connections if c["to"] == node["id"]]
        outg = [c for c in self.connections if c["from"] == node["id"]]
        for card in self.ins_link_cards:
            card["frame"].pack_forget()
        self._fill_link_card(self.ins_link_cards[0], "⬅️  Quem chega aqui", inc, "from")
        self._fill_link_card(self.ins_link_cards[1], "➡️  Pra onde vai", outg, "to")
        related = [i for i in self.issues if i.get("node") == node["id"]]
        if not related:
            return
        tk.Label(self.ins_lists, text=f"⚠️  Pontos de atenção ({len(related)})  ·  clica pra abrir no editor",
                 bg=C["surface"], fg=C["muted"], font=self.tkf("ui", 9, "bold"), anchor="w").pack(
            fill="x", padx=6, pady=(4, 2))
        for iss in related[:6]:            # o resto fica no relatório: o clique no nó tem que ser instantâneo
            self._issue_card(self.ins_lists, iss, lambda i=iss: self.open_in_editor(i["line"], i.get("path")), wrap=310)
        if len(related) > 6:
            tk.Label(self.ins_lists, text=f"… e mais {len(related) - 6} no relatório", bg=C["surface"],
                     fg=C["faint"], font=self.tkf("ui", 9)).pack(pady=4)

    def _make_link_card(self, parent):
        frame = tk.Frame(parent, bg=C["card"], highlightthickness=1, highlightbackground=C["border"])
        title = tk.Label(frame, bg=C["card"], fg=C["text"], anchor="w", font=self.tkf("ui", 10, "bold"))
        title.pack(fill="x", padx=12, pady=(10, 4))
        more = tk.Label(frame, bg=C["card"], fg=C["faint"], font=self.tkf("ui", 8))
        spacer = tk.Frame(frame, bg=C["card"], height=6)
        return {"frame": frame, "title": title, "more": more, "spacer": spacer, "rows": []}

    def _new_link_row(self, frame):
        row = tk.Frame(frame, bg=C["card"])
        row.name_lbl = tk.Label(row, bg=C["card"], anchor="w", font=self.tkf("ui", 9))
        row.name_lbl.pack(side="left", fill="x", expand=True, padx=(4, 0), pady=2)
        row.kind_lbl = tk.Label(row, bg=C["card"], fg=C["faint"], font=self.tkf("ui", 8))
        row.kind_lbl.pack(side="right", padx=6)
        row.target = None
        self._row_click(row, lambda r=row: self.select(r.target) if r.target is not None else None)
        return row

    def _fill_link_card(self, card, title, conns, side):
        """Reaproveita as linhas já criadas: só troca texto e cor (criar widget é o que custa)."""
        if not conns:
            return
        frame, rows = card["frame"], card["rows"]
        frame.pack(fill="x", pady=(0, 10), padx=(2, 8))
        card["title"].configure(text=f"{title} ({len(conns)})")
        shown = [(c, self.by_id.get(c[side])) for c in conns[:12]]
        shown = [(c, other) for c, other in shown if other]
        while len(rows) < len(shown):
            rows.append(self._new_link_row(frame))
        for w in rows + [card["more"], card["spacer"]]:
            w.pack_forget()
        for row, (c, other) in zip(rows, shown):
            idx = self._idx.get(other["id"])
            row.target = idx
            row.name_lbl.configure(text=f"●  {other['name'][:44]}",
                                   fg=TYPE_COLORS[other["type"]] if idx is not None else C["faint"])
            row.kind_lbl.configure(text=LINK_NAMES.get(c["type"], c["type"]))
            for w in (row, row.name_lbl, row.kind_lbl):
                w.configure(cursor="hand2" if idx is not None else "")
            row.pack(fill="x", padx=6, pady=1)
        if len(conns) > 12:
            card["more"].configure(text=f"… e mais {len(conns) - 12}")
            card["more"].pack(anchor="w", padx=12)
        card["spacer"].pack()

    def _fill_code(self, node):
        lines = self._lines_of(node)
        start = node["line"]
        end = node.get("end", start)
        if node["type"] == "module":
            start, end = 1, min(len(lines), 25)
        stop = min(end, start + 39, len(lines))
        chunk = lines[start - 1:stop] if lines else []
        if not chunk:
            self.ins_code_card.pack_forget()
            return
        self.ins_code_title.configure(text=f"📄  Código (linhas {start}–{stop})")
        txt = self.ins_code
        txt.configure(state="normal", height=min(len(chunk), 22))
        txt.delete("1.0", "end")
        width = len(str(stop))
        txt.insert("end", "".join(f"{start + k:>{width}} │ {line.expandtabs(4)}\n" for k, line in enumerate(chunk)))
        self._highlight(txt, chunk, width + 3, node)
        txt.tag_remove("hit", "1.0", "end")
        if self._jump_line and start <= self._jump_line <= stop:
            row = self._jump_line - start + 1
            txt.tag_add("hit", f"{row}.0", f"{row}.end+1c")
            txt.tag_configure("hit", background=C["hit"])
        txt.configure(state="disabled")
        if not self.ins_code_card.winfo_manager():
            self.ins_code_card.pack(fill="x", pady=(0, 10), padx=(0, 4))

    def _copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.notify(UI["copied"], "ok")

    def _lines_of(self, node):
        if self.is_project:
            return self.analyzer.lines_for(node.get("file")) if node.get("file") else []
        return self.src_lines

    COMMENT_RE = {"python": r"#.*", "ruby": r"#.*", "html": r"<!--.*?-->", "css": r"/\*.*?\*/",
                  "php": r"//.*|#.*|/\*.*?\*/"}
    TOKEN_TAGS = {"c": "com", "s": "str", "n": "num"}

    def _highlight(self, txt, chunk, prefix, node=None):
        lang = self.analyzer.language if self.analyzer else "python"
        if self.is_project and node and node.get("file"):
            lang = language_of(node["file"]) or "python"
        kw_set = set(CODE_KEYWORDS["python" if lang in ("python", "ruby") else "clike"].split())
        comment = self.COMMENT_RE.get(lang, r"//.*|/\*.*?\*/")
        token_re = re.compile(rf"(?P<c>{comment})|(?P<s>'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`[^`]*`)"
                              r"|(?P<n>\b\d+(?:\.\d+)?\b)|(?P<w>[A-Za-z_]\w*)|(?P<t></?[A-Za-z][\w-]*)")
        txt.tag_configure("ln", foreground=C["faint"])
        for tag in ("kw", "str", "num", "com", "fn", "tag"):
            txt.tag_configure(tag, foreground=C["hl_" + tag])
        for row, line in enumerate(chunk, start=1):
            txt.tag_add("ln", f"{row}.0", f"{row}.{prefix}")
            line = line.expandtabs(4)
            for m in token_re.finditer(line):
                tag = self._token_tag(m, line, lang, kw_set)
                if tag:
                    txt.tag_add(tag, f"{row}.{m.start() + prefix}", f"{row}.{m.end() + prefix}")

    def _token_tag(self, m, line, lang, kw_set):
        kind = m.lastgroup
        if kind in self.TOKEN_TAGS:
            return self.TOKEN_TAGS[kind]
        if kind == "t":
            return "tag" if lang == "html" else None
        if m.group() in kw_set:
            return "kw"
        return "fn" if line[m.end():m.end() + 1] == "(" else None

    # ---------------------------------------------------------- loop de animação
    def _spider_moving(self):
        return math.dist(self.spider, self.spider_target) > 0.5

    def _loop(self):
        self.tick += 1
        self._update_spider()
        if self.state() != "iconic":
            self._draw()
            self._update_status()
        busy = self.scanning or self._spider_moving() or self._drag is not None
        self._schedule("loop", self.FPS_BUSY if busy else self.FPS_IDLE, self._loop)

    def _update_spider(self):
        speed = 0.04 + 0.025 * self.slider_speed.get()
        dx, dy = self.spider_target[0] - self.spider[0], self.spider_target[1] - self.spider[1]
        dist = math.hypot(dx, dy)
        if dist > 0.5:
            step = max(min(dist, 2.5), dist * speed)
            self.spider[0] += dx / dist * step
            self.spider[1] += dy / dist * step
            self.leg_phase += step * 0.18
            diff = (math.atan2(dy, dx) - self.heading + math.pi) % (2 * math.pi) - math.pi
            self.heading += diff * 0.2
            return
        self.spider = list(self.spider_target)
        if not self.scanning:
            return
        if self.pause_frames > 0:
            self.pause_frames -= 1
        elif self.walk_queue:
            i = self.walk_queue.popleft()
            if i < len(self.nodes):
                self.selected = i
                self.visited.add(i)
                self._set_target()
                self.invalidate()
            self.pause_frames = int(14 - self.slider_speed.get())
        else:
            self._finish_scan()

    # ---------------------------------------------------------- desenho
    def _draw(self):
        c = self.canvas
        w, h = self._view_size()
        if self.dirty:
            c.delete("static")
            self._draw_static(w, h)
            self.dirty = False
        c.delete("dyn")
        self._draw_dynamic(w, h)

    def _draw_web(self, w, h):
        c = self.canvas
        ox, oy = self.to_screen(0, 0)
        spokes, R = 16, max(w, h) * 0.75 * self.zoom
        for k in range(spokes):
            a = 2 * math.pi * k / spokes
            c.create_line(ox, oy, ox + R * math.cos(a), oy + R * math.sin(a), fill=C["web_soft"], tags="static")
        for ring in range(1, 9):
            r = ring * 60 * self.zoom
            pts = []
            for k in range(spokes + 1):
                a = 2 * math.pi * k / spokes
                sag = 0.93 if k % 2 else 1.0
                pts += [ox + r * sag * math.cos(a), oy + r * sag * math.sin(a)]
            c.create_line(*pts, fill=C["web_soft"], smooth=True, tags="static")

    def _draw_empty(self, w, h):
        c = self.canvas
        cx, cy = w / 2, h / 2
        for r, col in ((90, C["web"]), (60, C["web_soft"])):
            c.create_oval(cx - r, cy - r - 30, cx + r, cy + r - 30, outline=col, width=2, tags="static")
        draw_spider(c, cx, cy - 30, s=2.6, tag="static")
        c.create_text(cx, cy + 90, text="Escolhe um arquivo (ou uma pasta) e solta a aranha 🕸️", fill=C["text"],
                      font=self.tkf("ui", 15, "bold"), width=max(200, w - 40), justify="center", tags="static")
        langs = c.create_text(cx, cy + 116, text=SUPPORTED, fill=C["muted"], font=self.tkf("ui", 11),
                              width=max(200, w - 60), justify="center", anchor="n", tags="static")
        bottom = c.bbox(langs)[3]          # a lista quebra em duas linhas quando a janela é estreita
        hint = "Ctrl+O abre um arquivo  ·  Ctrl+Shift+O abre uma pasta inteira  ·  F1 mostra os atalhos"
        if TkinterDnD:
            hint = "Ou arrasta um arquivo ou uma pasta pra cá\n" + hint
        c.create_text(cx, bottom + 10, anchor="n", width=max(200, w - 60), text=hint, fill=C["faint"], font=self.tkf("ui", 10), justify="center",
                      tags="static")

    def _draw_static(self, w, h):
        c = self.canvas
        self._draw_web(w, h)
        if not self.nodes:
            if not self.analyzer:
                self._draw_empty(w, h)
            return
        ox, oy = self.to_screen(0, 0)
        sel_id = self.nodes[self.selected]["id"] if self.selected >= 0 else None
        hov_id = self.nodes[self.hover]["id"] if self.hover is not None and self.hover < len(self.nodes) else None
        screen = {n["id"]: self.to_screen(*self.world[n["id"]]) for n in self.nodes}

        if self.combo_layout.get() == "Radial":
            for x, y in screen.values():
                c.create_line(ox, oy, x, y, fill=C["web"], dash=(2, 4), tags="static")
        if self.var_links.get():
            self._draw_links(screen, sel_id, hov_id)
        for i, n in enumerate(self.nodes):
            self._draw_node(i, n, *screen[n["id"]])
        self._draw_legend(h)

    def _draw_links(self, screen, sel_id, hov_id):
        c = self.canvas
        for link in self.links:
            x1, y1 = screen[link["from"]]
            x2, y2 = screen[link["to"]]
            active = sel_id in (link["from"], link["to"]) or hov_id in (link["from"], link["to"])
            color = LINK_COLORS.get(link["type"], C["muted"]) if active else C["web"]
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            cx_, cy_ = mx - (y2 - y1) * 0.12, my + (x2 - x1) * 0.12
            c.create_line(x1, y1, cx_, cy_, x2, y2, smooth=True, fill=color, width=2 if active else 1,
                          arrow=tk.LAST, arrowshape=(8, 9, 3), tags="static")

    def _draw_node(self, i, n, x, y):
        color = TYPE_COLORS[n["type"]]
        selected, hovered = i == self.selected, i == self.hover
        r = self._node_radius(n) + (3 if selected else 2 if hovered else 0)
        self._draw_node_rings(n, x, y, r, color)
        self._draw_node_body(i, x, y, r, color, selected, hovered)
        if self.var_labels.get() or selected or hovered:
            self._draw_node_label(n, x, y + r + 11, color, emphasis=selected or hovered)

    def _draw_node_rings(self, n, x, y, r, color):
        """Anel da gravidade do aviso e, se recolhido, anel tracejado com quantos filhos estão escondidos."""
        c = self.canvas
        sev = self.issue_node.get(n["id"])
        if sev:
            ring = r + 4
            c.create_oval(x - ring, y - ring, x + ring, y + ring, outline=SEVERITY_COLOR[sev], width=2,
                          dash=(3, 2) if sev == "baixa" else None, tags="static")
        if n["id"] in self.collapsed:
            ring = r + 7
            c.create_oval(x - ring, y - ring, x + ring, y + ring, outline=color, width=1, dash=(4, 3), tags="static")
            c.create_text(x + r + 6, y - r - 4, text=f"+{self._hidden_count(n['id'])}", fill=color, anchor="w",
                          font=self.tkf("ui", 9, "bold"), tags="static")

    def _draw_node_body(self, i, x, y, r, color, selected, hovered):
        c = self.canvas
        lit = i in self.visited or not self.scanning
        fill = color if lit else C["web"]
        outline = C["highlight"] if selected else C["text"] if hovered else _blend(fill, "#000000", 0.25)
        c.create_oval(x - r, y - r, x + r, y + r, fill=fill, width=2, outline=outline, tags="static")
        if lit and r > 6:   # brilho: dá cara de "conta" de colar, em vez de bolinha chapada
            hr, hx, hy = r * 0.42, x - r * 0.32, y - r * 0.32
            c.create_oval(hx - hr, hy - hr, hx + hr, hy + hr, fill=_blend(color, "#ffffff", 0.4), outline="",
                          tags="static")

    @staticmethod
    def _short_label(n):
        label = n["name"] if n["type"] in ("module", "import", "call") else n["name"].split(".")[-1]
        if n["type"] == "module":
            label = os.path.basename(label)
        limit = 18 if n["type"] == "module" else 15
        return label if len(label) <= limit else label[:limit - 1] + "…"

    def _keep_inside(self, item, pad):
        """Empurra um texto para dentro da tela quando o nó está na beirada (o nome não fica cortado)."""
        c = self.canvas
        bx, w = c.bbox(item), c.winfo_width()
        if not bx or w < 50:
            return bx
        dx = (pad - bx[0]) if bx[0] < pad else (w - pad - bx[2]) if bx[2] > w - pad else 0
        if dx:
            c.move(item, dx, 0)
            bx = c.bbox(item)
        return bx

    def _draw_node_label(self, n, x, ty, color, emphasis):
        c = self.canvas
        if not emphasis:
            tid = c.create_text(x, ty, text=self._short_label(n), fill=C["muted"], font=self.tkf("mono", 8),
                                tags="static")
            self._keep_inside(tid, 4)
            return
        tid = c.create_text(x, ty, text=n["name"], fill=C["text"], font=self.tkf("mono", 10, "bold"),
                            tags="static")
        bx = self._keep_inside(tid, 12)
        rect = round_rect(c, bx[0] - 7, bx[1] - 3, bx[2] + 7, bx[3] + 3, r=8, fill=C["pill"], outline=color,
                          tags="static")
        c.tag_raise(tid, rect)

    def _hidden_count(self, node_id):
        kids, total, stack = self._children_map(), 0, [node_id]
        while stack:
            for ch in kids.get(stack.pop(), ()):
                total += 1
                stack.append(ch)
        return total

    def _draw_legend(self, h):
        c = self.canvas
        x, y = 14, h - 22
        items = [(TYPE_COLORS[t], self.labels[t][0], None) for t in TYPE_ORDER if self.type_vars[t].get()]
        if self.issue_node:
            items.append((None, "tem ponto de atenção", SEVERITY_COLOR["média"]))
        for fill, text, ring in items:
            tid = c.create_text(x + 26, y, text=text, anchor="w", fill=C["muted"], font=self.tkf("ui", 9),
                                tags="static")
            bx = c.bbox(tid)
            pill = round_rect(c, x, y - 11, bx[2] + 10, y + 11, r=10, fill=C["card"], outline=C["border"],
                              tags="static")
            c.tag_raise(tid, pill)
            if fill:
                c.create_oval(x + 9, y - 5, x + 19, y + 5, fill=fill, outline="", tags="static")
            else:
                c.create_oval(x + 9, y - 5, x + 19, y + 5, outline=ring, width=2, tags="static")
            x = bx[2] + 18

    def _draw_dynamic(self, w, h):
        c = self.canvas
        if self.nodes and 0 <= self.selected < len(self.nodes):
            pulse = (math.sin(self.tick * 0.12) + 1) / 2
            n = self.nodes[self.selected]
            x, y = self.to_screen(*self.world[n["id"]])
            g = self._node_radius(n) + 9 + pulse * 6
            c.create_oval(x - g, y - g, x + g, y + g, outline=C["highlight"], width=2, tags="dyn")
        if not self.nodes and not self.analyzer:
            return                                      # a tela vazia já tem a aranha grande desenhada
        sx, sy = self.to_screen(*self.spider)
        if self.var_thread.get():
            ox, oy = self.to_screen(0, 0)
            c.create_line(ox, oy, sx, sy, fill=C["thread"], width=1, dash=(1, 2), tags="dyn")
        s = min(max(self.zoom, 0.7), 1.5)
        draw_spider(c, sx, sy, s, self.heading, self.leg_phase, math.sin(self.tick * 0.08) * 0.08,
                    self._spider_moving())
        if self.scanning:
            txt = f"🕸️  tecendo a teia…  {len(self.visited)}/{len(self.nodes)}   ·   Esc pula"
            tid = c.create_text(w / 2, 22, text=txt, fill=C["text"], font=self.tkf("ui", 10, "bold"), tags="dyn")
            bx = c.bbox(tid)
            pill = round_rect(c, bx[0] - 14, bx[1] - 6, bx[2] + 14, bx[3] + 6, r=12, fill=C["card"],
                              outline=C["green_dark"], tags="dyn")
            c.tag_raise(tid, pill)


def _windows_identity():
    """No Windows: ícone certo na barra de tarefas (em vez do ícone do Python) e textos nítidos."""
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"AssistenteAranha.App.{info.VERSAO}")
    except Exception:  # noqa: BLE001 - só cosmético
        pass


if __name__ == "__main__":
    for _stream in ("stdout", "stderr"):          # no .exe sem terminal eles não existem
        if getattr(sys, _stream) is None:
            setattr(sys, _stream, open(os.devnull, "w", encoding="utf-8"))
    if "--versao" in sys.argv or "--version" in sys.argv:
        print(f"{info.NOME} {info.VERSAO}")
        sys.exit(0)
    if "--cli" in sys.argv:
        for _stream in (sys.stdout, sys.stderr):   # emojis na saída redirecionada do Windows
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass
        sys.exit(run_cli([a for a in sys.argv[1:] if a != "--cli"]))
    if not ctk:
        sys.exit("Não achei o tkinter/customtkinter. Instala com: pip install -r requirements.txt "
                 "(ou usa o modo terminal: --cli arquivo.py)")
    aranha_log.configurar()
    _windows_identity()
    # "Analisar com a Aranha" (botão direito numa pasta) ou arrastar algo em cima do ícone: abre já analisando
    _inicial = next((a for a in sys.argv[1:] if not a.startswith("-") and os.path.exists(a)), None)
    while True:                      # trocar tema/tamanho do texto reabre a janela
        app = SpiderApp()
        if _inicial:
            app.after(400, lambda p=os.path.abspath(_inicial): (app._set_file(p), app.run_spider()))
            _inicial = None
        app.mainloop()
        if not app.restart:
            break
