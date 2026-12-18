"""
Exportar (Fase 6, 6.7): os arquivos do projeto como CSV/TXT, as imagens
como estão, e o TXT/CSV original de cada um, como foi enviado.

    - Dentro do projeto, o usuário escolhe os arquivos, a versão
      (modificado e/ou original) e o formato: exportar_selecao().
    - Na tela de projetos, o projeto inteiro num .zip, na mesma
      estrutura da árvore de arquivos: zip_do_projeto().
"""
import io
import posixpath
import re
import zipfile

import pandas as pd

from src.core.arquivo import ORIGEM_EIXO_COMUM, StatusCanal
from src.core.projeto import TIPO_IMAGEM

# Formato dos dados: (extensão, separador, decimal, codificação)
CSV = 'csv'
CSV_EXCEL = 'csv-excel'          # Excel em português: ';' e vírgula decimal
TXT = 'txt'
FORMATOS = {
    CSV: ('.csv', ',', '.', 'utf-8'),
    CSV_EXCEL: ('.csv', ';', ',', 'utf-8-sig'),     # o BOM faz o Excel ler os acentos
    TXT: ('.txt', '\t', '.', 'utf-8'),
}

MODIFICADO = 'modificado'
ORIGINAL = 'original'

PASTA_ORIGINAIS = 'originais'


def tabela_exportada(arquivo) -> pd.DataFrame:
    """
    Os dados como estão no app: cortes aplicados, colunas calculadas e
    renomeadas (cabeçalho = nome mostrado), sem as colunas excluídas.
    Arquivo fundido com várias tabelas: lado a lado, cada uma com o seu
    tamanho (as linhas que sobram ficam vazias).
    """
    partes = []
    for bloco in arquivo.blocos:
        colunas = [c for c in bloco.colunas
                   if (canal := arquivo.canais.get(c)) is None
                   or (canal.status != StatusCanal.EXCLUIDO and canal.origem != ORIGEM_EIXO_COMUM)]
        if colunas:
            partes.append(bloco.df_editado[colunas].reset_index(drop=True))
    tabela = pd.concat(partes, axis=1) if partes else pd.DataFrame()
    tabela.columns = _sem_repetidos([arquivo.rotulo(c) for c in tabela.columns])
    return tabela


def _sem_repetidos(nomes):
    vistos, saida = set(), []
    for nome in nomes:
        novo, n = nome, 1
        while novo in vistos:
            n += 1
            novo = f'{nome} ({n})'
        vistos.add(novo)
        saida.append(novo)
    return saida


def texto_da_tabela(tabela: pd.DataFrame, formato: str) -> bytes:
    _, separador, decimal, codificacao = FORMATOS[formato]
    return tabela.to_csv(index=False, sep=separador, decimal=decimal, lineterminator='\r\n').encode(codificacao)


def nome_exportado(nome: str, formato: str) -> str:
    """'ensaio1.csv' em TXT -> 'ensaio1.txt'; 'Média (ensaio1).txt' em CSV -> 'Média (ensaio1).csv'."""
    base = re.sub(r'\.(csv|txt|dat|tsv)$', '', nome, flags=re.IGNORECASE)
    return base + FORMATOS[formato][0]


def _seguro(nome: str) -> str:
    """Nome válido no Windows, no Mac e no Linux (sem / \\ : * ? " < > |)."""
    nome = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', nome).strip(' .')
    return nome or 'arquivo'


class _Zip:
    """Um .zip em memória que não repete caminhos ('a.csv', 'a (2).csv')."""

    def __init__(self):
        self.memoria = io.BytesIO()
        self.zip = zipfile.ZipFile(self.memoria, 'w', zipfile.ZIP_DEFLATED)
        self.usados = set()

    def adicionar(self, caminho, conteudo):
        pasta, nome = posixpath.split(caminho)
        base, extensao = posixpath.splitext(nome)
        livre, n = caminho, 1
        while livre.lower() in self.usados:
            n += 1
            livre = posixpath.join(pasta, f'{base} ({n}){extensao}')
        self.usados.add(livre.lower())
        self.zip.writestr(livre, conteudo)

    def bytes(self):
        self.zip.close()
        return self.memoria.getvalue()


def _itens(projeto, info, abrir, versoes, formato):
    """[(nome, conteúdo)] de um arquivo do projeto."""
    if info.tipo == TIPO_IMAGEM:
        return [(info.nome, projeto.ler_imagem(info.id))]
    itens = []
    if MODIFICADO in versoes:
        itens.append((nome_exportado(info.nome, formato), texto_da_tabela(tabela_exportada(abrir(info.id)), formato)))
    if ORIGINAL in versoes and info.nome_original is not None:
        original = projeto.ler_original(info.id)
        itens.append((posixpath.join(PASTA_ORIGINAIS, info.nome_original) if MODIFICADO in versoes
                      else info.nome_original, original))
    return itens


def exportar_selecao(projeto, ids, versoes, formato, abrir) -> tuple:
    """
    (nome do download, conteúdo) dos arquivos 'ids'. Um item só sai
    direto; mais de um, num .zip. 'abrir(id)' devolve o Arquivo (o da aba,
    se estiver aberto). ValueError se não sobrar nada para exportar.
    """
    if formato not in FORMATOS:
        raise ValueError(f'formato desconhecido: {formato!r}')
    if not versoes:
        raise ValueError('Marque a versão: modificado, original ou os dois.')
    itens = []
    for info in [i for i in projeto.arquivos() if i.id in set(ids)]:
        itens += _itens(projeto, info, abrir, versoes, formato)
    if not itens:
        raise ValueError('Nada para exportar: os arquivos marcados não têm a versão escolhida '
                         '(só arquivos enviados têm original).')
    if len(itens) == 1:
        nome, conteudo = itens[0]
        return _seguro(posixpath.basename(nome)), conteudo
    pacote = _Zip()
    for nome, conteudo in itens:
        pacote.adicionar('/'.join(_seguro(p) for p in nome.split('/')), conteudo)
    return f'{_seguro(projeto.info.titulo)} - exportação.zip', pacote.bytes()


def zip_do_projeto(projeto, abrir, formato=CSV) -> tuple:
    """
    O projeto inteiro, na estrutura da árvore de arquivos: cada arquivo de
    dados numa pasta com o nome dele, com os dados modificados, o original
    (em 'originais/') e o que está debaixo dele na árvore.
    """
    arquivos = projeto.arquivos()
    filhos = {}
    ids = {i.id for i in arquivos}
    for info in arquivos:
        filhos.setdefault(info.pai_id if info.pai_id in ids else None, []).append(info)
    raiz = _seguro(projeto.info.titulo)
    pacote = _Zip()

    def descer(pai, pasta):
        for info in filhos.get(pai, []):
            if info.tipo == TIPO_IMAGEM:
                pacote.adicionar(posixpath.join(pasta, _seguro(info.nome)), projeto.ler_imagem(info.id))
                continue
            propria = posixpath.join(pasta, _seguro(re.sub(r'\.(csv|txt|dat|tsv)$', '', info.nome, flags=re.I)))
            for nome, conteudo in _itens(projeto, info, abrir, (MODIFICADO, ORIGINAL), formato):
                pacote.adicionar(posixpath.join(propria, *map(_seguro, nome.split('/'))), conteudo)
            descer(info.id, propria)
    descer(None, raiz)
    if not arquivos:
        pacote.adicionar(posixpath.join(raiz, 'LEIA-ME.txt'), 'Projeto vazio.\r\n'.encode())
    return f'{raiz}.zip', pacote.bytes()
