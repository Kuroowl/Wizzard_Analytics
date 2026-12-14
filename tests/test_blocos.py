"""
Testes de Bloco (Fase 5, 5.1): um arquivo é uma lista de tabelas.

Arquivo comum = 1 bloco, tudo como antes. Arquivo com vários blocos (o
fundido, que a 5.2 vai criar): cada coluna mora num bloco, colunas de
blocos diferentes não se combinam linha a linha, e o atalho "a tabela do
arquivo" (df_editado/df_original) falha alto.

Rodar da raiz: python3 -m unittest tests.test_blocos
"""
import unittest

import numpy as np
import pandas as pd

from src.core.arquivo import Arquivo, ArquivoComVariosBlocos
from src.core.bloco import Bloco
from src.core.operations import amostragem as am
from src.gui.estado import EstadoApp


def arquivo_comum():
    t = np.linspace(0, 10, 101)
    return Arquivo.criar_de_leitura('a.csv', pd.DataFrame({'t': t, 'p': np.sin(t)}))


def arquivo_dois_blocos():
    """A: t, p (101 linhas); B: tb, pb (51 linhas, outro intervalo de X)."""
    t = np.linspace(0, 10, 101)
    tb = np.linspace(5, 30, 51)
    return Arquivo(nome='d', blocos=[
        Bloco.de_tabela('A', pd.DataFrame({'t': t, 'p': np.sin(t)}), origem='a.csv'),
        Bloco.de_tabela('B', pd.DataFrame({'tb': tb, 'pb': tb * 2}), origem='b.csv'),
    ])


class TestArquivoComum(unittest.TestCase):

    def test_um_bloco_e_atalhos(self):
        arq = arquivo_comum()
        self.assertEqual(len(arq.blocos), 1)
        bloco = arq.blocos[0]
        self.assertEqual(bloco.nome, 'a.csv')
        self.assertIsNone(bloco.origem)
        self.assertIs(arq.df_editado, bloco.df_editado)
        self.assertIs(arq.df_original, bloco.df_original)
        self.assertIsNot(bloco.df_editado, bloco.df_original)
        self.assertIs(arq.bloco_da_coluna('p'), bloco)

    def test_corte_e_calculada_na_tabela_unica(self):
        arq = arquivo_comum()
        nome = arq.adicionar_canal_calculado('dobro', arq.df_editado['p'] * 2, "col['p']*2")
        self.assertIn(nome, arq.blocos[0].colunas)
        arq.cortar_dados('t', 2, 4)
        self.assertEqual(arq.df_editado['t'].min(), 2)
        self.assertEqual(len(arq.df_original), 101)        # original intocado
        self.assertEqual(arq.versoes_colunas[nome], 1)      # coluna calculada também foi cortada

    def test_estado_cria_arquivo_de_um_bloco(self):
        estado = EstadoApp()
        estado.adicionar_arquivo('x.csv', pd.DataFrame({'a': [1, 2, 3], 'b': [4, 5, 6]}))
        self.assertEqual(len(estado.arquivos['x.csv'].blocos), 1)


class TestVariosBlocos(unittest.TestCase):

    def test_canais_de_todos_os_blocos(self):
        arq = arquivo_dois_blocos()
        self.assertEqual(arq.colunas_de_dados(), ['t', 'p', 'tb', 'pb'])
        self.assertEqual(set(arq.canais), {'t', 'p', 'tb', 'pb'})
        self.assertEqual(arq.bloco_da_coluna('pb').nome, 'B')
        self.assertTrue(arq.tem_coluna('tb'))
        self.assertFalse(arq.tem_coluna('zz'))
        with self.assertRaises(KeyError):
            arq.bloco_da_coluna('zz')

    def test_sem_tabela_unica(self):
        arq = arquivo_dois_blocos()
        with self.assertRaises(ArquivoComVariosBlocos):
            arq.df_editado
        with self.assertRaises(ArquivoComVariosBlocos):
            arq.df_original

    def test_nomes_unicos_entre_blocos(self):
        with self.assertRaisesRegex(ValueError, 'repetidas'):
            Arquivo(nome='d', blocos=[Bloco.de_tabela('A', pd.DataFrame({'t': [1.0], 'p': [2.0]})),
                                      Bloco.de_tabela('B', pd.DataFrame({'t': [1.0]}))])
        with self.assertRaisesRegex(ValueError, 'bloco'):
            Arquivo(nome='vazio')

    def test_bloco_das_colunas(self):
        arq = arquivo_dois_blocos()
        self.assertEqual(arq.bloco_das_colunas(['t', 'p']).nome, 'A')
        with self.assertRaisesRegex(ValueError, 'tabelas diferentes'):
            arq.bloco_das_colunas(['p', 'pb'])

    def test_nome_livre_olha_todos_os_blocos(self):
        arq = arquivo_dois_blocos()
        self.assertEqual(arq.nome_interno_livre('pb'), 'pb_2')

    def test_calculada_vai_para_o_bloco_dado(self):
        arq = arquivo_dois_blocos()
        bloco_b = arq.blocos[1]
        nome = arq.adicionar_canal_calculado('pb/2', bloco_b.df_editado['pb'] / 2, "col['pb']/2", bloco=bloco_b)
        self.assertIn(nome, bloco_b.colunas)
        self.assertNotIn(nome, arq.blocos[0].colunas)
        with self.assertRaises(ArquivoComVariosBlocos):      # sem dizer o bloco, num arquivo fundido
            arq.adicionar_canal_calculado('x', [1], 'x')

    def test_sobrescrever_na_tabela_da_coluna(self):
        arq = arquivo_dois_blocos()
        arq.sobrescrever_canal_com_calculo('pb', arq.tabela_da_coluna('pb')['pb'] * 0, "col['pb']*0")
        self.assertTrue((arq.blocos[1].df_editado['pb'] == 0).all())
        self.assertEqual(arq.versoes_colunas, {'pb': 1})

    def test_corte_so_no_bloco_do_x(self):
        arq = arquivo_dois_blocos()
        arq.cortar_dados('tb', 10, 20)
        self.assertEqual(arq.blocos[1].df_editado['tb'].min(), 10)
        self.assertEqual(len(arq.blocos[0]), 101)            # A não muda
        self.assertEqual(set(arq.versoes_colunas), {'tb', 'pb'})

    def test_serie_e_analise_dentro_do_bloco(self):
        arq = arquivo_dois_blocos()
        s = arq.serie_do_canal('pb', 'tb')
        self.assertEqual(len(s), 51)
        r = am.executar_operacao('downsampling', s, {'n_pontos': 10})
        no = arq.registrar_derivado('downsampling', {'n_pontos': 10}, r, 'pb', 'tb')
        arq.cortar_dados('tb', 10, 20)
        self.assertTrue(arq.derivado_desatualizado(no.id))
        self.assertFalse(arq.recalcular_derivado(no.id).pendencias)
        with self.assertRaisesRegex(ValueError, 'tabelas diferentes'):
            arq.serie_do_canal('pb', 't')                    # X de outra tabela

    def test_calculadora_por_bloco(self):
        from src.core.operations.calculadora import avaliar_calculo
        estado, arq = EstadoApp(), arquivo_dois_blocos()
        r = avaliar_calculo("col['pb']+col['tb']", arq, estado)
        self.assertEqual(len(r.valores), 51)
        with self.assertRaisesRegex(ValueError, 'tabelas diferentes'):
            avaliar_calculo("col['p']+col['pb']", arq, estado)
        with self.assertRaisesRegex(ValueError, 'não foi encontrada'):
            avaliar_calculo("col['pb']+col['sumiu']", arq, estado)


if __name__ == '__main__':
    unittest.main()
