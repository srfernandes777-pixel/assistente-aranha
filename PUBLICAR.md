# 🚀 Como publicar o Assistente Aranha

O código fica num repositório público no **GitHub**. A cada versão nova, o GitHub roda os testes, gera o
instalador e o `.zip` portátil e publica tudo em **Releases**, sozinho. A página do site baixa de lá
(sempre a última versão) e mostra versão, tamanho e SHA-256 atualizados, sem precisar reenviar nada.

---

## 1. Seus dados

No **`aranha_info.py`**:

```python
VERSAO = "1.0.0"
AUTOR = "Daniel Alves Fernandes"
SITE = "https://www.ggpd.com.br/assistente-aranha.html"
CONTATO = "contato@ggpd.com.br"
REPO = "srfernandes777-pixel/assistente-aranha"
```

O **`REPO`** vai para os links do README, da tela Sobre, do instalador e da página do site
(o `preparar_lancamento.py` troca os links do README sozinho). **Não mude o `ID_INSTALADOR`** depois de
publicar: é por ele que o Windows reconhece uma atualização.

## 2. Criar o repositório e enviar o código (uma vez só)

1. Em <https://github.com/new>, crie um repositório **público** chamado `assistente-aranha`,
   **sem** README, sem .gitignore e sem licença (o projeto já tem os três).
2. No PyCharm: **Git → GitHub → Share Project on GitHub** (ou, se a pasta já for um repositório Git,
   adicione o endereço em **Git → Manage Remotes** e faça **Push**).
   Pelo terminal, dá no mesmo:

   ```powershell
   git init
   git add .
   git commit -m "Assistente Aranha 1.0.0"
   git branch -M main
   git remote add origin https://github.com/srfernandes777-pixel/assistente-aranha.git
   git push -u origin main
   ```

3. Abra a aba **Actions** do repositório: o fluxo **Testes** deve ficar verde ✅ em alguns minutos.

> O `.gitignore` já deixa de fora o ambiente virtual, `build/`, `dist/`, `instalador/` e os `.exe`.

## 3. Publicar a versão (o GitHub gera o instalador)

1. Confira se o `CHANGELOG.md` tem a seção `## [1.0.0]` (já tem) e se a `VERSAO` está certa.
2. Crie a **etiqueta (tag)** da versão e envie:
   - no PyCharm: **Git → New Tag…** → `v1.0.0`, depois **Git → Push** marcando **Push Tags**;
   - ou no terminal:

     ```powershell
     git tag v1.0.0
     git push origin v1.0.0
     ```

3. Na aba **Actions**, acompanhe o fluxo **Lançamento** (uns 10 minutos). No fim aparece em
   **Releases** a versão com `AssistenteAranha-Setup.exe`, `AssistenteAranha-Portatil.zip`,
   a lista de novidades e os SHA-256.

> **Quer testar antes de publicar?** Em **Actions → Lançamento → Run workflow**, ele gera tudo sem
> publicar; os arquivos ficam para baixar no fim da execução (em *Artifacts*).
> Se a etiqueta não bater com a `VERSAO` do `aranha_info.py`, o fluxo para e avisa.

## 4. Testar num Windows "limpo" ✅

O teste mais importante: num computador **sem Python instalado** (de um amigo, ou uma máquina virtual —
o Windows 11 Pro tem a **Área Restrita do Windows**, que serve perfeitamente).

Baixe o instalador pela página do Release.

- [ ] O instalador abre, mostra a licença e instala sem pedir senha de administrador
- [ ] O atalho no Menu Iniciar abre o app com o ícone da aranha (também na barra de tarefas)
- [ ] Analisar um arquivo **de cada linguagem** que você quer anunciar (Python, JS, Java, C#…)
- [ ] Analisar uma pasta inteira; exportar o relatório HTML e PNG
- [ ] **ℹ️ Sobre** mostra seu nome, a versão certa, e os botões Licença e Créditos abrem o texto
- [ ] Trocar tema e tamanho do texto
- [ ] (Se marcou) botão direito numa pasta → **Analisar com a Aranha**
- [ ] (Se marcou) num terminal novo: `aranha --versao`
- [ ] Desinstalar pelo Windows (Configurações → Aplicativos) remove tudo

## 5. Conferir no VirusTotal

Envie o `AssistenteAranha-Setup.exe` em <https://www.virustotal.com>. É normal 0 a 3 antivírus pouco conhecidos acusarem
programas novos feitos em Python ("falso positivo"). Se algum dos grandes acusar (Microsoft, Kaspersky,
Avast, ESET…), envie o arquivo como falso positivo no site deles — a Microsoft tem um formulário em
<https://www.microsoft.com/wdsi/filesubmission>. O app já foi preparado para diminuir isso
(sem UPX e em formato de pasta, não um `.exe` único).

## 6. O aviso azul do Windows (SmartScreen)

Programas sem **assinatura digital** mostram "O Windows protegeu o computador" nas primeiras vezes.
Dois caminhos:

- **Sem custo:** explique na página de download: *clique em "Mais informações" → "Executar assim mesmo"*.
  O aviso costuma diminuir conforme mais pessoas baixam.
- **Com custo (mais profissional):** comprar um certificado de assinatura de código e assinar o
  `AssistenteAranha-Setup.exe` e os `.exe` de dentro com o `signtool`. Pesquise os preços atuais; existem também
  opções gratuitas para projetos de código aberto (como o SignPath Foundation).

## 7. Página no site da GGPD (uma vez só)

A página `assistente-aranha.html` já está no estilo do site, e os botões apontam para
`github.com/srfernandes777-pixel/assistente-aranha/releases/latest/download/...`, ou seja, **sempre a última versão**.
Para gerar a página de novo (se mudar o texto ou as capturas) e copiar para a pasta do site:

```powershell
python montar_pagina.py --site "C:\caminho\SITEGGPD"
```

Publique o site como de costume. Nas próximas versões **não precisa mexer no site**: a página consulta o
GitHub e atualiza sozinha versão, tamanho e SHA-256. Só rode o comando de novo se mudar o texto da página
(o modelo fica em `site\assistente-aranha.html`) ou as capturas de tela.

## 8. Lançar uma versão nova

1. Mude `VERSAO` no `aranha_info.py` (`1.0.0` → `1.1.0` com novidades; só correções → `1.0.1`)
2. Escreva a seção da versão no topo do `CHANGELOG.md`
3. Commit, push, e crie e envie a etiqueta (`v1.1.0`)

Pronto: o GitHub publica, a página do site já mostra a versão nova, e quem tem o app instalado só roda o
novo instalador: ele atualiza no lugar, sem desinstalar.

## Gerar no seu próprio PC (opcional)

O `gerar_exe.bat` faz o mesmo que o GitHub, localmente: testes, programa, instalador (precisa do
[Inno Setup 6](https://jrsoftware.org/isdl.php)), `.zip` portátil e SHA-256, tudo na pasta `instalador\`.
Rode pelo terminal do PyCharm com o `(.venv)` ativo: `.\gerar_exe.bat`.

## Se alguém relatar um erro

No app, **ℹ️ Sobre → 📋 Copiar info** copia versão, sistema e linguagens disponíveis. Se apareceu a
janela "A aranha tropeçou num fio", o botão **Copiar detalhes** traz o erro completo. O repositório já tem
formulários prontos em **Issues → New issue** ("Relatar um erro" e "Sugerir uma ideia"). O registro fica em
`%LOCALAPPDATA%\Assistente Aranha\aranha.log` (botão **🗂️ Pasta do log**).
