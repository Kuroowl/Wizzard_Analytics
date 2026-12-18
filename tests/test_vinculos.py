"""
Testes do arquivo vinculado à análise de origem (Fase 6, 6.5): árvore
aninhada, propagação mãe <-> filha, Lixeira e Desvincular.

Rodar da raiz: python3 -m unittest tests.test_vinculos
"""
import logging
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing

import numpy as np
import pandas as pd

from src.core import projeto as pj
from src.core.projeto import DONO_LOCAL, Repositorio
from src.gui.estado import EstadoApp


def tabela(n=101):
    t = np.linspace(0, 10, n)
    return pd.DataFrame({'t': t, 'p': np.sin(t)})


class Caso(unittest.TestCase):

    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz, ignore_errors=True)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        self.projeto = Repositorio(self.raiz).criar_projeto(DONO_LOCAL, 'A')
        self.e = EstadoApp(self.projeto)
        self.e.adicionar_arquivo('ensaio.csv', tabela())
        self.mae = self.e.arquivos['ensaio.csv']
        self.mae.mover_para_eixo_x('t')
        self.mae.mover_para_eixo_y('p')
        self.canal = self.analise()
        self.nome_filha = self.e.guardar_analise('ensaio.csv', self.canal.nome)
        self.e.salvar()

    def analise(self, n=10):
        self.mae.gerar_preview_amostragem('media_movel', {'n_pontos': n, 'delta_x': 1.0}, 'p', 't')
        return self.mae.adicionar_canal_derivado(self.mae.registrar_preview_amostragem().id)

    def info(self, nome=None):
        return next(i for i in self.projeto.arquivos() if i.nome == (nome or self.nome_filha))

    def filha_no_disco(self):
        return self.projeto.abrir(self.info().id)

    def recalcular(self, vinculada=True):
        self.mae.cortar_dados('t', 2, 6)
        self.e.salvar()
        self.assertEqual(self.info().pendente, vinculada)
        self.mae.recalcular_derivado(self.canal.no_origem)
        self.e.salvar()


class TestArvore(Caso):

    def test_filha_debaixo_da_mae_e_vinculada(self):
        filha, mae = self.info(), self.info('ensaio.csv')
        self.assertEqual((filha.pai_id, filha.canal_vinculo, mae.pai_id), (mae.id, self.canal.nome, None))
        self.assertFalse(filha.pendente)

    def test_neta(self):
        aba = self.e.abrir_do_projeto(self.info().id)
        filha = self.e.arquivos[aba]
        x, y = filha.vinculo['colunas'][:2]
        filha.gerar_preview_amostragem('downsampling', {'n_pontos': 5}, y, x)
        neta = self.e.guardar_analise(aba, filha.adicionar_canal_derivado(filha.registrar_preview_amostragem().id).nome)
        self.assertEqual(self.info(neta).pai_id, self.info().id)


class TestPropagacao(Caso):

    def test_recalcular_com_a_filha_fechada(self):
        self.recalcular()
        filha = self.filha_no_disco()
        np.testing.assert_array_equal(filha.df_editado[filha.vinculo['y']], self.canal.serie.y)
        self.assertFalse(self.info().pendente)

    def test_recalcular_com_a_filha_aberta(self):
        aba = self.e.abrir_do_projeto(self.info().id)
        self.recalcular()
        filha = self.e.arquivos[aba]
        np.testing.assert_array_equal(filha.df_editado[filha.vinculo['y']], self.canal.serie.y)
        self.assertEqual(len(filha.figura.data[0].x), len(self.canal.serie.x))      # o gráfico continua aberto
        self.assertEqual(len(self.filha_no_disco().df_editado), len(self.canal.serie.y))

    def test_manter_tira_o_aviso_sem_mudar_os_dados(self):
        antes = self.filha_no_disco().df_editado.copy()
        self.mae.cortar_dados('t', 2, 6)
        self.e.salvar()
        self.assertTrue(self.e.arvore_mudou)
        self.mae.manter_derivado(self.canal.no_origem)
        self.e.salvar()
        self.assertFalse(self.info().pendente)
        pd.testing.assert_frame_equal(self.filha_no_disco().df_editado, antes)

    def test_nome_da_filha_chega_na_mae_fechada(self):
        self.e.remover_arquivo('ensaio.csv')
        aba = self.e.abrir_do_projeto(self.info().id)
        filha = self.e.arquivos[aba]
        filha.renomear_canal(filha.vinculo['y'], 'Pressão média')
        self.e.salvar()
        mae = self.projeto.abrir(self.info('ensaio.csv').id)
        self.assertEqual(mae.canais_derivados[self.canal.nome].rotulo, 'Pressão média')

    def test_nome_da_mae_chega_na_filha_fechada(self):
        self.mae.renomear_canal_derivado(self.canal.nome, 'Média')
        self.e.salvar()
        filha = self.filha_no_disco()
        self.assertEqual(filha.rotulo(filha.vinculo['y']), 'Média')


class TestLixeiraEDesvincular(Caso):

    def test_excluir_a_mae_leva_as_filhas_e_restaurar_traz(self):
        aba = self.e.abrir_do_projeto(self.info().id)
        id_mae = self.info('ensaio.csv').id
        self.assertEqual(self.e.excluir_do_projeto(id_mae), ('ensaio.csv', 1))
        self.assertNotIn(aba, self.e.arquivos)
        self.assertEqual(self.projeto.arquivos(), [])
        [item] = self.projeto.lixeira()
        self.assertEqual((item.arquivo.nome, item.n_dependentes), ('ensaio.csv', 1))
        self.e.restaurar_do_projeto(id_mae)
        self.assertTrue(self.info().vinculado)
        self.mae = self.e.arquivos[self.e.abrir_do_projeto(id_mae)]
        self.canal = self.mae.canais_derivados[self.canal.nome]
        self.recalcular()                                     # continua acompanhando
        filha = self.filha_no_disco()
        np.testing.assert_array_equal(filha.df_editado[filha.vinculo['y']], self.canal.serie.y)

    def test_excluir_a_filha_tira_a_analise_da_mae(self):
        self.e.excluir_do_projeto(self.info().id)
        self.assertNotIn(self.canal.nome, self.mae.canais_derivados)
        self.assertIn(self.canal.no_origem, self.mae.arvore)   # o histórico continua
        info, desvinculado = self.e.restaurar_do_projeto(self.projeto.lixeira()[0].arquivo.id)
        self.assertTrue(desvinculado)
        self.assertEqual((info.pai_id, info.canal_vinculo), (None, None))
        self.assertIsNone(self.filha_no_disco().vinculo)

    def test_analise_tirada_na_mae_manda_a_filha_para_a_lixeira(self):
        self.mae.excluir_canal_derivado(self.canal.nome)
        self.e.salvar()
        self.assertEqual([i.arquivo.nome for i in self.projeto.lixeira()], [self.nome_filha])
        self.assertTrue(self.e.arvore_mudou)

    def test_desvincular(self):
        aba = self.e.abrir_do_projeto(self.info().id)
        self.e.desvincular_no_projeto(self.info().id)
        info = self.info()
        self.assertEqual((info.pai_id, info.canal_vinculo), (None, None))
        filha = self.e.arquivos[aba]
        filha.cortar_dados(filha.eixo_x_manual, 2, 4)        # agora pode
        antes = filha.df_editado.copy()
        self.recalcular(vinculada=False)
        pd.testing.assert_frame_equal(filha.df_editado, antes)

    def test_desvincular_fechada(self):
        self.e.desvincular_no_projeto(self.info().id)
        self.assertIsNone(self.filha_no_disco().vinculo)


class TestBancoAntigo(unittest.TestCase):

    def test_banco_da_versao_1_e_atualizado(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        with closing(sqlite3.connect(os.path.join(raiz, pj.NOME_BANCO))) as banco, banco:
            pj._executar(banco, pj._TABELAS)
            banco.execute("INSERT INTO projetos VALUES ('p', 'local', 'Velho', '2026-01-01T00:00:00.000000+00:00', "
                          "'2026-01-01T00:00:00.000000+00:00', NULL)")
            banco.execute("INSERT INTO arquivos (id, projeto_id, nome, tipo, criado_em, modificado_em) VALUES "
                          "('a', 'p', 'a.csv', 'dados', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')")
            banco.execute('PRAGMA user_version = 1')
        projeto = Repositorio(raiz).projeto(DONO_LOCAL, 'p')
        [info] = projeto.arquivos()
        self.assertEqual((info.nome, info.pai_id, info.vinculado), ('a.csv', None, False))
        with closing(sqlite3.connect(os.path.join(raiz, pj.NOME_BANCO))) as banco:
            self.assertEqual(banco.execute('PRAGMA user_version').fetchone()[0], pj.VERSAO_BANCO)


if __name__ == '__main__':
    unittest.main()
