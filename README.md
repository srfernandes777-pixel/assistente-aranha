<div align="center">

# 🕷️ Assistente Aranha

**Analisador visual de código: desenha a teia do seu projeto e aponta o que pode melhorar.**

[![Última versão](https://img.shields.io/github/v/release/srfernandes777-pixel/assistente-aranha?label=vers%C3%A3o&color=2ecc71)](https://github.com/srfernandes777-pixel/assistente-aranha/releases/latest)
[![Testes](https://github.com/srfernandes777-pixel/assistente-aranha/actions/workflows/testes.yml/badge.svg)](https://github.com/srfernandes777-pixel/assistente-aranha/actions/workflows/testes.yml)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-2ecc71)](LICENSE)
![Windows 10 e 11](https://img.shields.io/badge/Windows-10%20%7C%2011-1e8449)

[**⬇ Baixar para Windows**](https://github.com/srfernandes777-pixel/assistente-aranha/releases/latest/download/AssistenteAranha-Setup.exe) ·
[Versão portátil](https://github.com/srfernandes777-pixel/assistente-aranha/releases/latest/download/AssistenteAranha-Portatil.zip) ·
[Página do app](https://www.ggpd.com.br/assistente-aranha.html)

<img src="site/img/aranha/captura-teia.png" alt="Janela do Assistente Aranha mostrando a teia de um projeto e o Inspetor" width="900">

</div>

O Assistente Aranha lê o seu código **sem executar nada**, desenha como arquivos, classes e funções se
conectam e aponta problemas de qualidade, segurança e performance, com uma dica de como resolver cada um.
🔒 Funciona offline: o seu código nunca sai do seu computador.

## ✨ Recursos

- 🕸️ **Teia interativa** de arquivos, classes, funções, imports e chamadas (de um arquivo ou de uma pasta inteira)
- 🎯 **Nota de A a F**, com histórico para ver se você melhorou
- 🛡️ **Segurança e qualidade**: `eval`, `shell=True`, segredos no código, SQL montado com texto, funções complexas, código morto, imports sem uso e muito mais
- 🔧 **Consertos automáticos** seguros, com antes/depois e desfazer
- 🌿 **Git**: analise só o que mudou desde o último commit ou confira antes de cada commit
- 📤 **Relatórios** em HTML e PNG; ⌨️ **modo terminal** com JSON e nota mínima para integração contínua

**Linguagens:** Python · JavaScript · TypeScript · Java · C# · C · C++ · Go · Rust · Kotlin · PHP · Ruby · HTML · CSS

## 📥 Instalar

Baixe o [**instalador**](https://github.com/srfernandes777-pixel/assistente-aranha/releases/latest/download/AssistenteAranha-Setup.exe)
(Windows 10 e 11, 64 bits). Não precisa de Python. Se o Windows mostrar "O Windows protegeu o computador",
clique em **Mais informações → Executar assim mesmo** (o app ainda não tem assinatura digital paga).
Os códigos SHA-256 de cada arquivo estão na [página da versão](https://github.com/srfernandes777-pixel/assistente-aranha/releases/latest).

## ⌨️ Modo terminal

```powershell
aranha minha_pasta                     # analisa a pasta toda
aranha app.js --html relatorio.html    # relatório em HTML
aranha . --git --min-nota B            # só o que mudou; falha se a nota ficar abaixo de B
aranha . --json                        # saída para outras ferramentas
```

(Marque "Permitir usar o comando aranha no terminal" na instalação.)

## 🧑‍💻 Rodar pelo código-fonte

Precisa de Python 3.10 ou mais novo.

```bash
git clone https://github.com/srfernandes777-pixel/assistente-aranha.git
cd assistente-aranha
pip install -r requirements.txt
python spider_analyzer.py          # abre a janela
python -m pytest -q                # roda os testes
```

O manual completo está no [LEIA-ME.md](LEIA-ME.md), e o processo de lançamento no [PUBLICAR.md](PUBLICAR.md).

## 🤝 Contribuir

Achou um erro ou tem uma ideia? [Abra uma issue](https://github.com/srfernandes777-pixel/assistente-aranha/issues/new/choose).
No app, **ℹ️ Sobre → 📋 Copiar info** copia tudo o que ajuda a investigar.

## 📜 Licença

[MIT](LICENSE) © 2026 Daniel Alves Fernandes · [GGPD Tecnologia](https://www.ggpd.com.br).
As bibliotecas usadas e suas licenças estão em [TERCEIROS.txt](TERCEIROS.txt).
