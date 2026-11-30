# -*- mode: python ; coding: utf-8 -*-
# Gera o app:  python -m PyInstaller AssistenteAranha.spec --noconfirm   (ou só rode o gerar_exe.bat)
#
# Resultado: dist\AssistenteAranha\  com
#   AssistenteAranha.exe  → a janela
#   aranha.exe            → modo terminal (CI, gancho do Git):  aranha.exe pasta --min-nota C
# É uma pasta (não um .exe único) de propósito: abre mais rápido e o antivírus desconfia bem menos.
# O instalador (instalador.iss) empacota essa pasta num Setup.exe só.
import os
import sys

sys.path.insert(0, os.path.abspath('.'))
from PyInstaller.utils.hooks import collect_all

import version_info

datas = [('icone.ico', '.'), ('LICENSE', '.'), ('TERCEIROS.txt', '.')]
binaries = []
hiddenimports = ['aranha_rules', 'aranha_git', 'aranha_info', 'aranha_log']

# Interface + leitores de cada linguagem (as gramáticas do tree-sitter têm partes compiladas)
for pkg in ('customtkinter', 'tkinterdnd2', 'tree_sitter', 'tree_sitter_javascript', 'tree_sitter_typescript',
            'tree_sitter_java', 'tree_sitter_c_sharp', 'tree_sitter_c', 'tree_sitter_cpp',
            'tree_sitter_html', 'tree_sitter_css', 'tree_sitter_go', 'tree_sitter_php', 'tree_sitter_kotlin',
            'tree_sitter_rust', 'tree_sitter_ruby'):
    try:
        d, b, h = collect_all(pkg)
    except Exception:          # pacote não instalado: o app funciona, só sem aquela linguagem
        continue
    datas += d; binaries += b; hiddenimports += h

EXCLUDES = ['pytest', '_pytest', 'test_spider_analyzer', 'test_linguagens', 'test_novidades', 'test_rodada7',
            'test_publicar', 'unittest', 'pydoc_data']

def analysis(script):
    return Analysis([script], pathex=[], binaries=binaries, datas=datas, hiddenimports=hiddenimports,
                    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=EXCLUDES, noarchive=False, optimize=1)

janela = analysis('spider_analyzer.py')
terminal = analysis('aranha_terminal.py')

def exe(a, name, console, desc):
    return EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name, debug=False,
               bootloader_ignore_signals=False, strip=False,
               upx=False,               # UPX faz antivírus acusar falso positivo: deixe desligado
               console=console, disable_windowed_traceback=False, argv_emulation=False, target_arch=None,
               codesign_identity=None, entitlements_file=None, icon=['icone.ico'],
               version=version_info.gerar(f'build/version_{name}.txt', f'{name}.exe', desc))

os.makedirs('build', exist_ok=True)
exe_janela = exe(janela, 'AssistenteAranha', False, 'Assistente Aranha')
exe_terminal = exe(terminal, 'aranha', True, 'Assistente Aranha (modo terminal)')

coll = COLLECT(exe_janela, janela.binaries, janela.datas,
               exe_terminal, terminal.binaries, terminal.datas,
               strip=False, upx=False, name='AssistenteAranha')
