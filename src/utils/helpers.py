import base64
import binascii
import os
import tempfile

from src.core.extractor import carregar_dados


def conteudo_do_upload(content_string) -> bytes:
    """
    Os bytes do arquivo enviado, a partir do que o dcc.Upload do Dash manda
    (string 'data:<mediatype>;base64,<dados>').
    """
    try:
        _, dados_codificados = content_string.split(',', 1)
        return base64.b64decode(dados_codificados)
    except (ValueError, binascii.Error):
        raise ValueError("Formato de upload inesperado (esperava 'data:...;base64,...').") from None


def carregar_dados_de_bytes(conteudo_bytes, nome_arquivo):
    """
    Lê o conteúdo de um TXT/CSV e devolve (df, avisos, info):
      - df: o DataFrame carregado;
      - avisos: lista de avisos de sanitização (cabeçalho/colunas/NaN),
        pra alimentar a caixinha de alerta do rodapé;
      - info: dict com 'encoding', 'delimitador', 'n_linhas', 'n_colunas',
        pra alimentar o texto de status do rodapé.

    O extractor.carregar_dados espera um CAMINHO de arquivo em disco (ele
    reabre o arquivo várias vezes: uma pra detectar encoding, outra pra
    achar o cabeçalho, etc.) — então gravamos num arquivo TEMPORÁRIO só
    pelo tempo do processamento e apagamos logo em seguida. (Quem guarda o
    original é o projeto, ver src/core/projeto.py.)
    """
    sufixo = os.path.splitext(nome_arquivo)[1] or '.txt'
    arquivo_temp = tempfile.NamedTemporaryFile(suffix=sufixo, delete=False)
    try:
        arquivo_temp.write(conteudo_bytes)
        arquivo_temp.close()
        df, avisos, info = carregar_dados(arquivo_temp.name)
        return df, avisos, info
    finally:
        os.remove(arquivo_temp.name)  # apaga o temporário, sempre — mesmo se der erro no meio
