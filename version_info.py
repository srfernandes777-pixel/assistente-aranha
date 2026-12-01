"""Gera version_info.txt (as "Propriedades → Detalhes" do .exe no Windows) a partir do aranha_info.py.

O AssistenteAranha.spec chama isto sozinho; não precisa rodar à mão.
"""
import aranha_info as info

MODELO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', {autor!r}),
      StringStruct('FileDescription', {desc!r}),
      StringStruct('FileVersion', {ver!r}),
      StringStruct('InternalName', {interno!r}),
      StringStruct('LegalCopyright', {copy!r}),
      StringStruct('OriginalFilename', {arquivo!r}),
      StringStruct('ProductName', {nome!r}),
      StringStruct('ProductVersion', {ver!r})])]),
    VarFileInfo([VarStruct('Translation', [1046, 1200])])
  ]
)
"""


def gerar(destino, arquivo="AssistenteAranha.exe", descricao=None):
    texto = MODELO.format(v=info.versao_tupla(), autor=info.AUTOR, desc=descricao or info.NOME, ver=info.VERSAO,
                          interno=arquivo.rsplit(".", 1)[0], copy=f"© {info.ANO} {info.AUTOR} · Licença {info.LICENCA}",
                          arquivo=arquivo, nome=info.NOME)
    with open(destino, "w", encoding="utf-8") as fh:
        fh.write(texto)
    return destino


if __name__ == "__main__":
    info.saida_utf8()
    print(gerar("version_info.txt"))
