"""
🕷️ Assistente Aranha · escolhe o analisador certo pra cada arquivo
"""

from aranha_core import LANGUAGES, AnalysisError, language_of
from aranha_python import SpiderAnalyzer


def create_analyzer(path, intensity=5, config=None):
    """Devolve o analisador da linguagem do arquivo (pela extensão). Chame `.scan(foco)` nele."""
    lang = language_of(path)
    if lang is None:
        known = ", ".join(sorted({v[0] for v in LANGUAGES.values()}))
        raise AnalysisError(f"Ainda não sei ler esse tipo de arquivo.\n\nLinguagens suportadas: {known}.")
    if lang == "python":
        return SpiderAnalyzer(path, intensity, config)
    from aranha_langs import CssAnalyzer, HtmlAnalyzer, TreeSitterAnalyzer   # só carrega se precisar
    if lang == "html":
        return HtmlAnalyzer(path, intensity, config)
    if lang == "css":
        return CssAnalyzer(path, intensity, config)
    return TreeSitterAnalyzer(path, intensity, lang, config)
