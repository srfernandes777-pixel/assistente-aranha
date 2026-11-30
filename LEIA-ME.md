# 🕷️ Assistente Aranha (versão 1.0.0)

_© 2026 Daniel Alves Fernandes · Licença MIT · <https://www.ggpd.com.br/assistente-aranha.html> · funciona offline: o seu código nunca sai do seu computador._

Analisador visual de código: lê o arquivo (ou a pasta inteira) sem executar nada, desenha a teia de
arquivos, classes, funções, imports e chamadas, aponta problemas de qualidade, segurança e performance,
e conserta sozinho o que dá pra consertar com segurança.

**Linguagens:** Python · JavaScript · TypeScript (JSX/TSX) · Java · C# · C · C++ · Go · Rust · Kotlin · PHP · Ruby · HTML · CSS

## Instalar (uma vez só, e de novo quando o requirements.txt mudar)

No terminal do PyCharm, dentro da pasta do projeto, com o `(.venv)` ativo:

```powershell
pip install -r requirements.txt
```

## Abrir o app

```powershell
python spider_analyzer.py
```

No PyCharm: abra a aba `spider_analyzer.py`, clique com o botão direito no código e escolha
**Run 'spider_analyzer'**. Rodar os arquivos `test_*.py` não abre a janela, só roda os testes.

## O que dá pra fazer

- **📄 Arquivo** ou **📁 Pasta** (Ctrl+O / Ctrl+Shift+O), ou arrastar e soltar na janela.
- **Modo projeto:** com uma pasta, cada arquivo vira um nó e os fios mostram quem importa/chama quem.
  O relatório lista os arquivos do pior pro melhor.
- **🔧 consertar** em cada aviso (ou **Consertar tudo que der**): mostra o antes/depois e só grava se
  você aprovar. **Ctrl+Z** desfaz.
- **Botão direito num aviso:** consertar, calar a linha (`aranha: ignore`) ou desligar a regra no projeto.
- **Exportar:** relatório em HTML/TXT/Markdown/JSON ou a teia como imagem SVG/PNG.
- **Git:** "🌿 Só o que mudou" analisa só os arquivos alterados desde o último commit; o relatório mostra a nota
  de antes e a de agora; "🪝 Conferir antes de cada commit" bloqueia commit com nota abaixo de C.
- **Teia:** layouts Radial, Árvore, Grade e Orgânico; duplo clique num nó recolhe o que tem dentro
  (ou "Recolher / expandir tudo" pra ver só os arquivos de um projeto grande).
- **Aparência:** tema escuro ou claro e tamanho do texto (A-, A, A+) no cartão 🎨 da barra lateral.
- **Inspetor rápido:** clicar num nó mostra até 6 avisos dele na hora; a lista completa fica no **Relatório**.

## Configuração por projeto (`.aranha.json`)

Clique em **⚙️ Criar .aranha.json** na barra lateral (ou crie na raiz do projeto):

```json
{
  "rigor": 6,
  "ignorar_regras": ["todo", "no_doc"],
  "ignorar_pastas": ["migrations", "tests/fixtures"],
  "ignorar_arquivos": ["*.min.js", "*_pb2.py"],
  "limites": {"complexidade": 10, "linhas_funcao": 55, "parametros": 6, "metodos_classe": 15},
  "gravidade": {"print_debug": "média"}
}
```

O nome de cada regra aparece no canto de baixo de cada aviso.

## Gerar o .exe e o instalador

As versões oficiais são geradas pelo **GitHub Actions** ao criar uma etiqueta `vX.Y.Z` (veja o **`PUBLICAR.md`**).
Para gerar no seu PC, rode **`.\gerar_exe.bat`** pelo terminal do PyCharm: ele testa e gera o programa, o
instalador e o SHA-256 na pasta `instalador\`.

## Modo terminal

```powershell
python spider_analyzer.py --cli minha_pasta                  # analisa a pasta toda
python spider_analyzer.py --cli minha_pasta --consertar      # aplica os consertos seguros (grava!)
python spider_analyzer.py --cli app.js 7 --html relatorio.html
python spider_analyzer.py --cli minha_pasta --linguagem java --min-nota B
python spider_analyzer.py --cli . --git                         # só o que mudou desde o último commit
python spider_analyzer.py --cli . --instalar-hook --min-nota C  # confere antes de cada git commit
```

No app instalado, o mesmo modo terminal é o **`aranha.exe`** (sem o `--cli`):
`aranha.exe minha_pasta --min-nota B`.

## Rodar os testes

```powershell
python -m pytest -q
```

## Arquivos

| Arquivo | O que faz |
|---|---|
| `spider_analyzer.py` | a janela (é ele que você roda) |
| `aranha_core.py` | textos dos avisos, nota A–F, `.aranha.json` e a base comum |
| `aranha_python.py` | analisador de Python |
| `aranha_langs.py` | JS/TS, Java, C#, C/C++, HTML e CSS |
| `aranha_project.py` | modo projeto (pasta inteira) |
| `aranha_fix.py` | consertos automáticos |
| `aranha_git.py` | integração com o Git |
| `aranha_rules.py` | regras de cada linguagem, em tabelas (é aqui que se cria regra nova) |
| `aranha_engine.py` | escolhe o analisador pela extensão |
| `aranha_report.py` | relatório em HTML |
| `aranha_cli.py` | modo terminal |
| `aranha_terminal.py` | entrada do `aranha.exe` (modo terminal empacotado) |
| `aranha_info.py` | **nome, versão, autor e site** — o único lugar para mudar ao lançar versão nova |
| `aranha_log.py` | registro de erros (`%LOCALAPPDATA%\Assistente Aranha\aranha.log`) |
| `LICENSE` · `TERCEIROS.txt` | licença MIT do app e licenças das bibliotecas usadas |
| `gerar_exe.bat` | gera programa + instalador + SHA-256 de uma vez |
| `preparar_lancamento.py` · `gerar_creditos.py` · `version_info.py` | usados pelo `gerar_exe.bat` |
| `AssistenteAranha.spec` · `instalador.iss` | receitas do PyInstaller e do instalador (Inno Setup) |
| `PUBLICAR.md` | passo a passo para publicar (GitHub + site) |
| `README.md` · `CHANGELOG.md` | página do repositório no GitHub e lista de novidades de cada versão |
| `.github\` · `notas_lancamento.py` | automação do GitHub (testes e lançamento) e formulários de issue |
| `site\` · `montar_pagina.py` | página do app no site da GGPD (modelo) e o script que a preenche |
