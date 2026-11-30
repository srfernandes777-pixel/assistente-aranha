"""
🕷️ Assistente Aranha · relatório em HTML (uma página só, abre em qualquer navegador)
"""

import html
import os
import re
import time

import aranha_info as _info

from aranha_core import GRADE_COLOR, LANGUAGES, SEVERITY_COLOR, SEVERITY_ICON, SEVERITY_RANK

SCORE_TXT = "Nota da teia: {grade}  ({score}/100)"
HISTORY_TXT = "📊 Últimas notas: {seq}"
IGNORED_TXT = "🙈 {n} aviso(s) calado(s) com aranha: ignore"
CLEAR_TXT = "Teia limpa, nada de errado por aqui ✨"


def _md_code(text):
    """Escapa o texto e transforma `trecho` em <code>trecho</code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))


def build_html_report(path, info, issues, src_lines, counts, labels=None, language=None, lines_for=None):
    sev_count = {s: sum(i["severity"] == s for i in issues) for s in SEVERITY_RANK}
    cards = []
    for i in issues:
        ln = i["line"]
        snippet = []
        lines = lines_for(i) if lines_for else src_lines      # no modo projeto cada aviso é de um arquivo
        for k in range(max(1, ln - 1), min(len(lines), ln + 1) + 1):
            cls = ' class="hit"' if k == ln else ""
            snippet.append(f"<span{cls}><b>{k:>4}</b> {html.escape(lines[k - 1])}</span>")
        where = f"{html.escape(i['file'])}:{ln}" if i.get("file") else f"linha {ln}"
        cards.append(
            f'<article class="card {i["severity"]}" data-sev="{i["severity"]}">'
            f'<header><span class="sev">{SEVERITY_ICON[i["severity"]]} {i["severity"]}</span>'
            f'<span class="cat">{html.escape(i["category"])}</span><span class="ln">{where}</span></header>'
            f'<p class="msg">{_md_code(i["msg"])}</p><p class="tip">💡 {_md_code(i["tip"])}</p>'
            + (f'<pre>{"".join(snippet)}</pre>' if snippet else "") + "</article>")
    grade = info["grade"]
    hist = info.get("history") or []
    hist_html = (f'<p class="muted">{html.escape(HISTORY_TXT.format(seq=" → ".join(map(str, hist))))}</p>'
                 if len(hist) > 1 else "")
    ign = (f'<p class="muted">{html.escape(IGNORED_TXT.format(n=info["ignored"]))}</p>'
           if info.get("ignored") else "")
    stats = " · ".join(f"{(labels or {}).get(t, (t,))[0]}: {c}" for t, c in counts.items())
    lang_name, lang_color = LANGUAGES.get(language, (language or "", "#555"))
    badge = (f'<span class="lang" style="background:{lang_color}">{html.escape(lang_name)}</span>'
             if language else "")
    buttons = "".join(f'<button data-f="{s}" class="on">{SEVERITY_ICON[s]} {s} ({sev_count[s]})</button>'
                      for s in SEVERITY_RANK)
    body = "".join(cards) or f'<p class="clear">{html.escape(CLEAR_TXT)}</p>'
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Relatório da Aranha · {html.escape(os.path.basename(path))}</title>
<style>
:root{{--bg:#12141a;--card:#1b1f2a;--line:#2a3040;--text:#e6e6e6;--muted:#8a93a6}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
main{{max-width:900px;margin:0 auto;padding:32px 20px 60px}}
.top{{display:flex;gap:20px;align-items:center;margin-bottom:8px}}
.grade{{width:84px;height:84px;border-radius:18px;display:grid;place-items:center;
font:700 44px/1 system-ui;color:#111;background:{GRADE_COLOR[grade]}}}
h1{{margin:0;font-size:22px}}.muted{{color:var(--muted);margin:2px 0}}
.filters{{margin:22px 0 14px;display:flex;gap:8px;flex-wrap:wrap}}
button{{background:var(--card);color:var(--muted);border:1px solid var(--line);border-radius:20px;
padding:6px 14px;font:inherit;cursor:pointer}}button.on{{color:var(--text);border-color:#4a5468}}
.card{{background:var(--card);border:1px solid var(--line);border-left:4px solid;border-radius:10px;
padding:14px 16px;margin:10px 0}}.card.alta{{border-left-color:{SEVERITY_COLOR["alta"]}}}
.card.média{{border-left-color:{SEVERITY_COLOR["média"]}}}.card.baixa{{border-left-color:{SEVERITY_COLOR["baixa"]}}}
.card header{{display:flex;gap:12px;font-size:13px;color:var(--muted)}}.ln{{margin-left:auto}}
.cat{{background:#262c3a;border-radius:6px;padding:0 8px}}.msg{{margin:8px 0 4px;font-weight:600}}
.tip{{margin:0;color:#b9c2d3}}.lang{{font-size:12px;font-weight:600;color:#fff;border-radius:6px;padding:2px 8px;vertical-align:middle}}code{{background:#262c3a;border-radius:4px;padding:1px 5px;font-size:.92em}}
pre{{background:#0e1015;border-radius:8px;padding:10px 12px;margin:10px 0 0;overflow-x:auto;font-size:13px}}
pre span{{display:block;color:#9aa3b5}}pre span.hit{{color:var(--text);background:#2a2412}}
pre b{{color:#555e70;font-weight:400;margin-right:10px}}.clear{{font-size:18px;text-align:center;padding:40px}}
footer{{margin-top:40px;color:var(--muted);font-size:13px;text-align:center}}
</style></head><body><main>
<div class="top"><div class="grade">{grade}</div><div>
<h1>🕷️ {html.escape(os.path.basename(path))} {badge}</h1>
<p class="muted">{html.escape(SCORE_TXT.format(grade=grade, score=info["score"]))} · {len(issues)} ponto(s) de atenção</p>
{hist_html}{ign}<p class="muted">{html.escape(stats)}</p></div></div>
<div class="filters">{buttons}</div>
{body}
<footer>Gerado pelo Assistente Aranha {_info.VERSAO} em {time.strftime("%d/%m/%Y %H:%M")} · <a href="{_info.SITE}">{_info.SITE}</a></footer>
</main><script>
document.querySelectorAll("button[data-f]").forEach(b=>b.onclick=()=>{{
b.classList.toggle("on");const on=new Set([...document.querySelectorAll("button.on")].map(x=>x.dataset.f));
document.querySelectorAll(".card").forEach(c=>c.style.display=on.has(c.dataset.sev)?"":"none");}});
</script></body></html>
"""


# ====================================================================
#  Modo terminal (bom pra CI)
