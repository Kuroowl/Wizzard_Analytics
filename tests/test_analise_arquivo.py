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

from src.core.analise_arquivo import arquivo_da_analise, nome_do_arquivo, sincronizar
from src.core.arquivo import Arquivo, ErroVinculo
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

    def test_acompanha_o_recalcular_e_refaz_as_contas(self):
        canal = analisar(self.a, 'p', 't')
        filha = arquivo_da_analise(self.a, canal.nome)
        x, y = filha.vinculo['colunas'][:2]
        filha.adicionar_canal_calculado('dobro', filha.df_editado[y] * 2, f"col['{y}']*2")
        self.assertEqual(sincronizar(self.a, filha, canal.nome), (False, False))     # nada mudou
        self.a.cortar_dados('t', 2, 5)
        self.a.recalcular_derivado(canal.no_origem)
        self.assertEqual(sincronizar(self.a, filha, canal.nome), (False, True))
        np.testing.assert_array_equal(filha.df_editado[y], canal.serie.y)
        np.testing.assert_array_equal(filha.df_original[x], canal.serie.x)
        np.testing.assert_allclose(filha.df_editado['dobro'], canal.serie.y * 2)
        self.assertEqual(filha.erros_do_canal(y), ['sigma', 'erro_padrao'])

    def test_conta_que_nao_da_mais_sai_com_aviso(self):
        canal = analisar(self.a, 'p', 't')
        filha = arquivo_da_analise(self.a, canal.nome)
        filha.adicionar_canal_calculado('fixa', np.arange(len(filha.df_editado)), 'col[nao_existe]')
        self.a.cortar_dados('t', 2, 5)
        self.a.recalcular_derivado(canal.no_origem)
        sincronizar(self.a, filha, canal.nome)
        self.assertNotIn('fixa', filha.colunas_visiveis())
        self.assertIn('fixa', filha.avisos[-1])

    def test_nome_nos_dois_sentidos(self):
        canal = analisar(self.a, 'p', 't')
        filha = arquivo_da_analise(self.a, canal.nome)
        y, sigma = filha.vinculo['colunas'][1:3]
        filha.renomear_canal(y, 'Pressão média')
        self.assertEqual(sincronizar(self.a, filha, canal.nome), (True, True))
        self.assertEqual(canal.rotulo, 'Pressão média')
        self.a.renomear_canal_derivado(canal.nome, 'Média')
        sincronizar(self.a, filha, canal.nome)
        self.assertEqual((filha.rotulo(y), filha.rotulo(sigma)), ('Média', 'σ Média'))

    def test_protegido_ate_desvincular(self):
        canal = analisar(self.a, 'p', 't')
        filha = arquivo_da_analise(self.a, canal.nome)
        x, y = filha.vinculo['colunas'][:2]
        with self.assertRaises(ErroVinculo):
            filha.cortar_dados(x, 2, 5)
        with self.assertRaises(ErroVinculo):
            filha.sobrescrever_canal_com_calculo(y, filha.df_editado[y] * 2, 'x')
        filha.excluir_canal(y)
        self.assertIn(y, filha.eixos_y_manual)
        filha.renomear_canal(y, 'outro nome')                  # renomear pode
        filha.desvincular()
        filha.cortar_dados(x, 2, 5)
        filha.excluir_canal(y)
        self.assertNotIn(y, filha.eixos_y_manual)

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
        arq.desvincular()
        arq.cortar_dados(arq.eixo_x_manual, 2, 8)
        analisar(arq, arq.eixos_y_manual[0], arq.eixo_x_manual, 'ajuste_polinomial', grau=1, n_pontos=5)


if __name__ == '__main__':
    unittest.main()
