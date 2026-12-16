"""
Bloco: uma tabela de dados cujas colunas se alinham linha a linha.

Por que existe (Fase 5, Fundir arquivos)
    Um arquivo lido do disco é uma tabela só: todas as colunas têm o mesmo
    número de linhas e a linha i de 'tempo' corresponde à linha i de
    'pressão'. Ao fundir A, B e C num arquivo D, as tabelas de cada um NÃO
    se alinham (outros tamanhos, outros instantes) — juntá-las numa tabela
    só exigiria inventar dados (preencher com vazio ou interpolar).

    Então um Arquivo passa a ter uma LISTA de blocos:
      - arquivo comum (lido do disco): 1 bloco — tudo como sempre;
      - arquivo fundido: um bloco por origem, cada um com a sua tabela.

    Dentro de um bloco vale tudo o que já valia para a tabela do arquivo
    (calculadora coluna a coluna, corte pelo X, séries canal × X). Entre
    blocos, só o que for explícito (ver claude/fase5-merge-plano.md).

    Os nomes internos das colunas são únicos no ARQUIVO inteiro (não só no
    bloco): canais, eixos, preferências e a árvore continuam identificando
    uma coluna só pelo nome, e o bloco dela sai de Arquivo.bloco_da_coluna.
"""

from dataclasses import dataclass

import pandas as pd


@dataclass(eq=False)
class Bloco:
    """
    nome         identificação do bloco (num arquivo comum, o nome do arquivo)
    df_original  a tabela como lida — nunca modificada
    df_editado   cópia de trabalho: colunas calculadas entram aqui, cortes
                 (aparar/excluir) mexem aqui
    origem       de que arquivo o bloco veio num merge (None = lido do disco)
    eixo_x       num arquivo fundido, a coluna deste bloco que é o X comum
                 (Arquivo.eixo_comum). None num arquivo comum: lá o X é
                 qualquer coluna que o usuário escolher.
    analise      num arquivo fundido, o bloco é uma análise importada (x′,
                 y′, σ): resultado pronto, não é cortado junto com os dados.
    """
    nome: str
    df_original: pd.DataFrame
    df_editado: pd.DataFrame
    origem: str | None = None
    eixo_x: str | None = None
    analise: bool = False

    @classmethod
    def de_tabela(cls, nome: str, df: pd.DataFrame, origem: str | None = None,
                  eixo_x: str | None = None, analise: bool = False) -> 'Bloco':
        """Bloco novo a partir de uma tabela: original e cópia de trabalho iguais."""
        return cls(nome=nome, df_original=df.copy(), df_editado=df.copy(), origem=origem,
                   eixo_x=eixo_x, analise=analise)

    @property
    def colunas(self) -> list:
        return list(self.df_editado.columns)

    def tem_coluna(self, nome_interno: str) -> bool:
        return nome_interno in self.df_editado.columns

    def __len__(self):
        return len(self.df_editado)
