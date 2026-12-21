"""Desfazer / Refazer (EstadoApp.desfazer/refazer, por arquivo)."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

from src.core.projeto import DONO_LOCAL, Repositorio
from src.gui import estado as modulo_estado
from src.gui.estado import PASSOS_DESFAZER, EstadoApp


def tabela(n=20):
    t = np.arange(n, dtype=float)
    return pd.DataFrame({'t': t, 'p': np.sin(t), 'q': t * 2})


class TestDesfazer(unittest.TestCase):

    def setUp(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        self.projeto = Repositorio(raiz).criar_projeto(DONO_LOCAL, 'P')
        self.e = EstadoApp(self.projeto)
        self.e.adicionar_arquivo('ensaio.csv', tabela())
        self.e.aba_ativa = 'ensaio.csv'
        # Cada salvar é um passo (sem juntar pedidos em menos de 1 s).
        janela = mock.patch.object(modulo_estado, 'JANELA_PASSO', -1)
        janela.start()
        self.addCleanup(janela.stop)
        self.e.salvar()

    @property
    def a(self):
        return self.e.arquivos['ensaio.csv']

    def rotulo(self, nome):
        return self.a.canais[nome].rotulo

    def test_desfaz_e_refaz_um_passo(self):
        self.a.renomear_canal('p', 'Pressão')
        self.e.salvar()
        self.assertEqual(self.e.pode_desfazer('ensaio.csv'), 1)
        self.assertTrue(self.e.desfazer('ensaio.csv'))
        self.assertEqual(self.rotulo('p'), 'p')
        self.assertEqual(self.e.pode_refazer('ensaio.csv'), 1)
        self.assertTrue(self.e.refazer('ensaio.csv'))
        self.assertEqual(self.rotulo('p'), 'Pressão')
        self.assertFalse(self.e.refazer('ensaio.csv'))

    def test_desfazer_um_corte_volta_os_dados(self):
        antes = len(self.a.df_editado)
        self.a.cortar_dados('t', 5, 12)
        self.e.salvar()
        self.assertLess(len(self.a.df_editado), antes)
        self.e.desfazer('ensaio.csv')
        self.assertEqual(len(self.a.df_editado), antes)
        # e o que voltou fica gravado: reabrir o projeto mostra o mesmo
        reaberto = self.projeto.abrir(self.e.id_da_aba('ensaio.csv'))
        self.assertEqual(len(reaberto.df_editado), antes)
        self.e.refazer('ensaio.csv')
        self.assertLess(len(self.a.df_editado), antes)

    def test_acao_nova_apaga_o_refazer(self):
        self.a.renomear_canal('p', 'A')
        self.e.salvar()
        self.e.desfazer('ensaio.csv')
        self.a.renomear_canal('q', 'B')
        self.e.salvar()
        self.assertEqual(self.e.pode_refazer('ensaio.csv'), 0)

    def test_guarda_no_maximo_os_passos_combinados(self):
        for i in range(PASSOS_DESFAZER + 3):
            self.a.renomear_canal('p', f'p{i}')
            self.e.salvar()
        self.assertEqual(self.e.pode_desfazer('ensaio.csv'), PASSOS_DESFAZER)
        while self.e.desfazer('ensaio.csv'):
            pass
        self.assertEqual(self.rotulo('p'), 'p2')         # o mais antigo que ficou

    def test_pedidos_seguidos_viram_um_passo(self):
        with mock.patch.object(modulo_estado, 'JANELA_PASSO', 60):
            self.a.renomear_canal('p', 'A')
            self.e.salvar()
            self.a.renomear_canal('q', 'B')
            self.e.salvar()
        self.assertEqual(self.e.pode_desfazer('ensaio.csv'), 1)
        self.e.desfazer('ensaio.csv')
        self.assertEqual((self.rotulo('p'), self.rotulo('q')), ('p', 'q'))

    def test_tabelas_dos_passos_antigos_nao_somem(self):
        pasta = os.path.join(self.projeto._pasta(self.e.id_da_aba('ensaio.csv')), 'tabelas')
        inicio = set(os.listdir(pasta))
        self.a.cortar_dados('t', 2, 5, modo='excluir')
        self.e.salvar()
        meio = set(os.listdir(pasta)) - inicio
        self.a.cortar_dados('t', 10, 14, modo='excluir')
        self.e.salvar()
        self.assertTrue(meio <= set(os.listdir(pasta)))      # a versão do meio continua na pasta
        self.e.desfazer('ensaio.csv')
        self.e.desfazer('ensaio.csv')
        self.assertEqual(len(self.a.df_editado), 20)

    def test_sem_historico(self):
        self.assertFalse(self.e.desfazer('ensaio.csv'))
        self.assertFalse(self.e.desfazer('nao-existe.csv'))


if __name__ == '__main__':
    unittest.main()
