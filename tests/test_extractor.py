"""
Testes da leitura de TXT/CSV: src/core/extractor.py.

Rodar da raiz: python3 -m unittest tests.test_extractor
"""
import os
import tempfile
import unittest

from src.core.arquivo import Arquivo
from src.core.extractor import _numerar_repetidos, carregar_dados


def ler(texto):
    with tempfile.TemporaryDirectory() as pasta:
        caminho = os.path.join(pasta, 'a.csv')
        with open(caminho, 'w', encoding='utf-8') as f:
            f.write(texto)
        return carregar_dados(caminho)


class TestColunasRepetidas(unittest.TestCase):

    def test_repetidas_sao_numeradas_com_os_dados_certos(self):
        df, avisos, info = ler('x,p1,p1,p1\n1,2,3,4\n2,3,4,5\n3,4,5,6\n')
        self.assertEqual(list(df.columns), ['x', 'p1', 'p1 (2)', 'p1 (3)'])
        self.assertEqual(list(df.iloc[0]), [1, 2, 3, 4])
        self.assertIn('p1 (2), p1 (3)', ' '.join(avisos))
        self.assertEqual(len(Arquivo.criar_de_leitura('a', df, avisos, info).colunas_visiveis()), 4)

    def test_nao_colide_com_nome_que_ja_existe(self):
        avisos = []
        self.assertEqual(_numerar_repetidos(['p', 'p', 'p (2)'], avisos), ['p', 'p (3)', 'p (2)'])
        self.assertEqual(len(avisos), 1)

    def test_sem_repetidas_nada_muda(self):
        avisos = []
        self.assertEqual(_numerar_repetidos(['t', 'p'], avisos), ['t', 'p'])
        self.assertEqual(avisos, [])


if __name__ == '__main__':
    unittest.main()
