"""
Testes do Add to file que cria um arquivo (Fase 6, 6.3.1):
src/core/analise_arquivo.py.

Rodar da raiz: python3 -m unittest tests.test_analise_arquivo
"""
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from src.core.analise_arquivo import arquivo_da_analise, nome_do_arquivo
from src.core.arquivo import Arquivo
from src.core.fusao import EscolhaFusao, fundir
from src.core.projeto import Repositorio
from src.gui.estado import EstadoApp


def analisar(arq, y, x, operacao='media_movel', **parametros):
    arq.gerar_preview_amostragem(operacao, parametros or {'n_pontos': 10, 'delta_x': 1.0}, y, x)
    return arq.adicionar_canal_derivado(arq.registrar_preview_amostragem().id)


def tabela():
    t = np.linspace(0, 10, 101)
    return pd.DataFrame({'t': t, 'p': np.sin(t)})


class TestAnaliseArquivo(unittest.TestCase):

    def setUp(self):
        self.a = Arquivo.criar_de_leitura('ensaio1.csv', tabela())

    def test_dados_erros_e_curva_pronta(self):
        canal = analisar(self.a, 'p', 't')
        novo = arquivo_da_analise(self.a, canal.nome)
        self.assertEqual(novo.nome, 'Média móvel p (ensaio1).txt')
        x, y, sigma, ep = novo.df_editado.columns
        for coluna, valores in ((x, canal.serie.x), (y, canal.serie.y), (sigma, canal.serie.sigma),
                                (ep, canal.serie.erro_padrao)):
            np.testing.assert_array_equal(novo.df_editado[coluna], valores)
        self.assertEqual([novo.rotulo(c) for c in (x, y, sigma)], ['t', 'Média móvel p', 'σ Média móvel p'])
        self.assertEqual((novo.eixo_x_manual, novo.eixos_y_manual), (x, [y]))
        self.assertEqual(novo.erros_do_canal(y), ['sigma', 'erro_padrao'])
        self.assertTrue(novo.erro_visivel(y, 'sigma'))

    def test_sem_erros_e_rotulo_igual_ao_x(self):
        canal = analisar(self.a, 'p', 't', 'downsampling', n_pontos=5)
        self.a.renomear_canal_derivado(canal.nome, 't')
        novo = arquivo_da_analise(self.a, canal.nome)
        self.assertEqual(list(novo.df_editado.columns), ['t', 't_2'])
        self.assertEqual(novo.erros_do_canal('t_2'), [])

    def test_e_uma_copia(self):
        canal = analisar(self.a, 'p', 't')
        novo = arquivo_da_analise(self.a, canal.nome)
        antes = novo.df_editado.copy()
        self.a.cortar_dados('t', 2, 5)
        self.a.recalcular_derivado(canal.no_origem)
        pd.testing.assert_frame_equal(novo.df_editado, antes)

    def test_no_fundido_o_x_e_o_comum(self):
        b = Arquivo.criar_de_leitura('b.csv', tabela())
        d = fundir('D', [EscolhaFusao(q, colunas=['p'], eixo_x='t') for q in (self.a, b)], rotulo_eixo='tempo')
        y = next(c for c in d.colunas_visiveis() if d.rotulo(c).startswith('p'))
        novo = arquivo_da_analise(d, analisar(d, y, d.eixo_x_manual).nome)
        self.assertEqual(novo.rotulo(novo.eixo_x_manual), 'tempo')
        self.assertFalse(novo.fundido)

    def test_nome_longo_cabe(self):
        nome = nome_do_arquivo(Arquivo.criar_de_leitura('x' * 140 + '.csv', tabela()), 'r' * 200)
        self.assertLessEqual(len(nome), 140)
        self.assertTrue(nome.endswith('.txt'))

    def test_entra_no_projeto_sem_abrir_aba(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        projeto = Repositorio(raiz).criar_projeto('ana', 'A')
        estado = EstadoApp(projeto)
        estado.adicionar_arquivo('ensaio1.csv', tabela())
        canal = analisar(estado.arquivos['ensaio1.csv'], 'p', 't')
        nomes = [estado.guardar_analise('ensaio1.csv', canal.nome) for _ in range(2)]
        self.assertEqual(nomes, ['Média móvel p (ensaio1).txt', 'Média móvel p (ensaio1) (2).txt'])
        self.assertEqual(list(estado.arquivos), ['ensaio1.csv'])
        info = next(i for i in projeto.arquivos() if i.nome == nomes[0])
        aba = estado.abrir_do_projeto(info.id)
        self.assertEqual(len(estado.arquivos[aba].figura.data), 3)       # curva + faixa σ
        arq = estado.arquivos[aba]                                       # é um arquivo como os outros
        arq.cortar_dados(arq.eixo_x_manual, 2, 8)
        analisar(arq, arq.eixos_y_manual[0], arq.eixo_x_manual, 'ajuste_polinomial', grau=1, n_pontos=5)


if __name__ == '__main__':
    unittest.main()
