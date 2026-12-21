"""
Testes da fusão de arquivos (Fase 5, 5.2): src/core/fusao.py.

Rodar da raiz: python3 -m unittest tests.test_fusao
"""
import unittest

import numpy as np
import pandas as pd

from src.core.arquivo import ORIGEM_ANALISE, ORIGEM_EIXO, ORIGEM_SIGMA, StatusCanal, Arquivo
from src.core.fusao import EscolhaFusao, fundir, nome_curto
from src.core.operations import amostragem as am
from src.gui.estado import EstadoApp


def ensaio(nome, n, t0=0.0, t1=10.0, fator=1.0):
    t = np.linspace(t0, t1, n)
    df = pd.DataFrame({'t': t, 'p': fator * np.sin(t), 'temp': 20 + t})
    arq = Arquivo.criar_de_leitura(nome, df)
    arq.mover_para_eixo_x('t')
    arq.mover_para_eixo_y('p')
    return arq


def com_media_movel(arq):
    """Registra uma média móvel de 'p' e faz o Add to file. Devolve o canal."""
    params = {'n_pontos': 10, 'delta_x': 1.0}
    r = am.executar_operacao('media_movel', arq.serie_do_canal('p', 't'), params)
    no = arq.registrar_derivado('media_movel', params, r, 'p', 't')
    return arq.adicionar_canal_derivado(no.id)


def curvas(d):
    """As colunas visíveis do arquivo fundido que não são o X de um arquivo."""
    return [c for c in d.colunas_visiveis() if d.canais[c].origem != ORIGEM_EIXO]


class TestFundir(unittest.TestCase):

    def setUp(self):
        self.a = ensaio('ensaio1.csv', 101)
        self.b = ensaio('ensaio2.csv', 51, 0, 5, fator=2)
        self.dobro = self.a.adicionar_canal_calculado('dobro', self.a.df_editado['p'] * 2, "col['p']*2")
        self.mm = com_media_movel(self.a)

    def fundir_padrao(self, **kw):
        return fundir('D', [
            EscolhaFusao(self.a, colunas=['p', self.dobro], analises=[self.mm.nome]),
            EscolhaFusao(self.b, colunas=['p', 'temp']),
        ], **kw)

    def test_blocos_e_x_comum(self):
        d = self.fundir_padrao()
        self.assertTrue(d.fundido)
        self.assertEqual(d.eixo_comum, 't')
        self.assertEqual([b.nome for b in d.blocos], ['ensaio1', self.mm.rotulo, 'ensaio2'])
        self.assertEqual([b.origem for b in d.blocos], ['ensaio1.csv', 'ensaio1.csv', 'ensaio2.csv'])
        self.assertEqual([len(b) for b in d.blocos], [101, 10, 51])
        for bloco in d.blocos:
            self.assertIn(bloco.eixo_x, bloco.colunas)
            self.assertEqual(d.canais[bloco.eixo_x].origem, ORIGEM_EIXO)
            # X da tabela de um arquivo: visível (editável); x′ de análise importada: escondido
            esperado = StatusCanal.OCULTO if bloco.analise else StatusCanal.VISIVEL
            self.assertEqual(d.canais[bloco.eixo_x].status, esperado)
            self.assertTrue(d.canal_protegido(bloco.eixo_x))
        self.assertEqual(d.info['fundido_de'], ['ensaio1.csv', 'ensaio2.csv'])
        self.assertEqual(len(d.arvore), 0)               # a árvore de A não vem
        self.assertEqual(d.canais_derivados, {})

    def test_rotulos_repetidos_ganham_a_origem(self):
        d = self.fundir_padrao()
        visiveis = [d.rotulo(c) for c in d.colunas_visiveis()]
        self.assertEqual(visiveis, ['t (ensaio1)', 'p (ensaio1)', 'dobro', self.mm.rotulo,
                                    't (ensaio2)', 'p (ensaio2)', 'temp'])
        self.assertEqual(len(set(d.colunas_de_dados())), len(d.colunas_de_dados()))

    def test_valores_copiados(self):
        d = self.fundir_padrao()
        b_a, b_mm, b_b = d.blocos
        p_a = next(c for c in b_a.colunas if d.rotulo(c) == 'p (ensaio1)')
        np.testing.assert_allclose(b_a.df_editado[p_a], self.a.df_editado['p'])
        y_mm = next(c for c in b_mm.colunas if d.canais[c].origem == ORIGEM_ANALISE)
        np.testing.assert_allclose(b_mm.df_editado[y_mm], self.mm.serie.y)
        np.testing.assert_allclose(b_mm.df_editado[b_mm.eixo_x], self.mm.serie.x)

    def test_sigma_da_media_movel(self):
        d = self.fundir_padrao()
        b_mm = d.blocos[1]
        y_mm = next(c for c in b_mm.colunas if d.canais[c].origem == ORIGEM_ANALISE)
        sigma = d.canais[y_mm].coluna_sigma
        self.assertEqual(d.canais[sigma].origem, ORIGEM_SIGMA)
        self.assertEqual(d.canais[sigma].status, StatusCanal.OCULTO)
        np.testing.assert_allclose(b_mm.df_editado[sigma], self.mm.serie.sigma)

    def test_calculada_guarda_a_formula_com_a_origem(self):
        d = self.fundir_padrao()
        canal = next(c for c in d.canais.values() if c.rotulo == 'dobro')
        self.assertEqual(canal.origem, 'calculado')
        self.assertEqual(canal.formula, "ensaio1.csv: col['p']*2")

    def test_copia_independente(self):
        d = self.fundir_padrao()
        antes = d.blocos[0].df_editado.copy()
        self.a.cortar_dados('t', 2, 4)
        self.a.df_editado['p'] *= 0
        pd.testing.assert_frame_equal(d.blocos[0].df_editado, antes)
        x_b = d.blocos[2].eixo_x
        d.cortar_dados(x_b, 1, 2)                         # corte em D fica em D
        self.assertEqual(len(self.b.df_editado), 51)

    def test_d_funciona_por_dentro(self):
        d = self.fundir_padrao()
        b_b = d.blocos[2]
        p_b = next(c for c in b_b.colunas if d.rotulo(c) == 'p (ensaio2)')
        s = d.serie_do_canal(p_b, b_b.eixo_x)
        no = d.registrar_derivado('downsampling', {'n_pontos': 5},
                                  am.executar_operacao('downsampling', s, {'n_pontos': 5}), p_b, b_b.eixo_x)
        self.assertEqual(len(no.serie), 5)

    def test_preferencias_acompanham(self):
        self.a.preferencias.preferencias_do_canal('p').cor = '#ff0000'
        d = self.fundir_padrao()
        p_a = next(c for c in d.canais if d.rotulo(c) == 'p (ensaio1)')
        self.assertEqual(d.preferencias.por_canal[p_a].cor, '#ff0000')
        d.preferencias.por_canal[p_a].cor = '#00ff00'
        self.assertEqual(self.a.preferencias.por_canal['p'].cor, '#ff0000')

    def test_rotulo_do_eixo_comum(self):
        self.assertEqual(self.fundir_padrao(rotulo_eixo='Tempo (s)').eixo_comum, 'Tempo (s)')

    def test_so_analises_usam_o_x_delas(self):
        d = fundir('D', [EscolhaFusao(self.a, analises=[self.mm.nome]), EscolhaFusao(self.b, colunas=['p'])])
        self.assertEqual(len(d.blocos), 2)

    def test_aviso_de_analise_desatualizada(self):
        self.a.cortar_dados('t', 1, 9)
        d = self.fundir_padrao()
        self.assertTrue(any('desatualizada' in a for a in d.avisos))


class TestFundirRecusas(unittest.TestCase):

    def setUp(self):
        self.a = ensaio('a.csv', 21)
        self.b = ensaio('b.csv', 21)

    def test_precisa_de_dois_arquivos(self):
        with self.assertRaisesRegex(ValueError, '2 arquivos'):
            fundir('D', [EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.b)])
        with self.assertRaisesRegex(ValueError, '2 arquivos'):
            fundir('D', [EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.a, colunas=['temp'])])

    def test_nome(self):
        with self.assertRaisesRegex(ValueError, 'nome'):
            fundir('  ', [EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.b, colunas=['p'])])

    def test_precisa_de_x(self):
        self.b.remover_da_selecao_eixos('t')
        with self.assertRaisesRegex(ValueError, 'X de'):
            fundir('D', [EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.b, colunas=['p'])])
        d = fundir('D', [EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.b, colunas=['p'], eixo_x='t')])
        self.assertEqual(len(d.blocos), 2)

    def test_coluna_excluida(self):
        self.b.excluir_canal('temp')
        with self.assertRaisesRegex(ValueError, 'não existe'):
            fundir('D', [EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.b, colunas=['temp'])])

    def test_analise_de_outro_x(self):
        mm = com_media_movel(self.a)
        with self.assertRaisesRegex(ValueError, 'calculada com X'):
            fundir('D', [EscolhaFusao(self.a, analises=[mm.nome], eixo_x='temp'),
                         EscolhaFusao(self.b, colunas=['p'])])


class TestEstado(unittest.TestCase):

    def test_abrir_fundido(self):
        estado = EstadoApp()
        estado.adicionar_arquivo('a.csv', pd.DataFrame({'t': [0.0, 1.0], 'p': [1.0, 2.0]}))
        estado.adicionar_arquivo('b.csv', pd.DataFrame({'t': [0.0, 1.0], 'p': [3.0, 4.0]}))
        a, b = estado.arquivos['a.csv'], estado.arquivos['b.csv']
        nome = estado.nome_livre('a.csv')
        self.assertEqual(nome, 'a (2).csv')
        d = fundir(nome, [EscolhaFusao(a, colunas=['p'], eixo_x='t'), EscolhaFusao(b, colunas=['p'], eixo_x='t')])
        estado.adicionar_arquivo_fundido(d)
        self.assertIs(estado.arquivos['a (2).csv'], d)
        with self.assertRaisesRegex(ValueError, 'Já existe'):
            estado.adicionar_arquivo_fundido(d)

    def test_nome_curto(self):
        self.assertEqual(nome_curto('ensaio1.csv'), 'ensaio1')
        self.assertEqual(nome_curto('dados'), 'dados')


if __name__ == '__main__':
    unittest.main()


class TestPlanoEPrevia(unittest.TestCase):
    """O plano (sem copiar dados) e as regras da tela do merge (src/gui/fusao.py)."""

    def setUp(self):
        self.estado = EstadoApp()
        for nome, n in (('ensaio1.csv', 41), ('ensaio2.csv', 21)):
            t = np.linspace(0, 4, n)
            self.estado.adicionar_arquivo(nome, pd.DataFrame({'t': t, 'p': np.sin(t), 'temp': 20 + t}))
        self.a = self.estado.arquivos['ensaio1.csv']
        self.b = self.estado.arquivos['ensaio2.csv']
        self.a.mover_para_eixo_x('t')
        self.a.mover_para_eixo_y('p')
        self.mm = com_media_movel(self.a)

    def test_plano_agrupa_por_arquivo_e_nao_le_dados(self):
        from src.core.fusao import planejar_fusao
        plano = planejar_fusao([EscolhaFusao(self.a, colunas=['p'], analises=[self.mm.nome]),
                                EscolhaFusao(self.b, colunas=['p'], eixo_x='t')])
        grupos = [(arq, [i.rotulo for i in itens]) for arq, itens in plano.grupos()]
        self.assertEqual(grupos, [('ensaio1.csv', ['p (ensaio1)', self.mm.rotulo]), ('ensaio2.csv', ['p (ensaio2)'])])
        self.assertEqual([i.ref for i in plano.grupos()[0][1]], [('coluna', 'p'), ('analise', self.mm.nome)])
        self.assertTrue(all(callable(i.ler) for i in plano.itens))

    def test_selecao_normalizada(self):
        from src.gui.fusao import selecao_normalizada
        sel = selecao_normalizada(self.estado, {})
        self.assertEqual(sel['ensaio1.csv'], {'eixo_x': 't', 'colunas': [], 'analises': []})
        self.assertEqual(sel['ensaio2.csv']['eixo_x'], 't')          # sem gráfico: 1ª coluna numérica
        sel = selecao_normalizada(self.estado, {'ensaio1.csv': {'eixo_x': 't', 'colunas': ['p', 'sumiu'],
                                                                'analises': ['analise_99']},
                                                'fechado.csv': {'eixo_x': 'x', 'colunas': ['y'], 'analises': []}})
        self.assertEqual(sel['ensaio1.csv']['colunas'], ['p'])
        self.assertEqual(sel['ensaio1.csv']['analises'], [])
        self.assertNotIn('fechado.csv', sel)

    def test_situacao_diz_o_que_falta(self):
        from src.gui.fusao import selecao_normalizada, situacao
        sel = selecao_normalizada(self.estado, {})
        self.assertEqual(situacao(self.estado, sel, 'D', '')[1], 'Destaque dados de pelo menos 2 arquivos.')
        sel['ensaio1.csv']['colunas'] = ['p']
        sel['ensaio2.csv']['colunas'] = ['temp']
        plano, problema, eixo = situacao(self.estado, sel, 'D', '')
        self.assertIsNone(problema)
        self.assertEqual(eixo, 't')
        self.assertIn('Já existe', situacao(self.estado, sel, 'ensaio1.csv', '')[1])
        self.assertEqual(situacao(self.estado, sel, ' ', 'Tempo')[1:], ('Dê um nome ao arquivo novo.', 'Tempo'))
        sel['ensaio1.csv']['eixo_x'] = 'temp'
        sel['ensaio1.csv']['analises'] = [self.mm.nome]                 # análise de outro X
        self.assertIn('calculada com X', situacao(self.estado, sel, 'D', '')[1])


class TestFundidoFunciona(unittest.TestCase):
    """5.4: o arquivo fundido nasce com o X comum e desenha cada curva com o X da tabela dela."""

    def setUp(self):
        from src.core.arquivo import EIXO_COMUM
        self.EIXO_COMUM = EIXO_COMUM
        self.estado = EstadoApp()
        self.a = ensaio('ensaio1.csv', 101)
        self.b = ensaio('ensaio2.csv', 51, 0.5, 1.5)
        self.mm = com_media_movel(self.a)
        self.d = fundir('D', [EscolhaFusao(self.a, colunas=['p'], analises=[self.mm.nome]),
                              EscolhaFusao(self.b, colunas=['p'])], rotulo_eixo='Tempo (s)')
        self.estado.adicionar_arquivo_fundido(self.d)
        self.p_a, self.y_mm, self.p_b = curvas(self.d)

    def test_nasce_com_o_x_comum(self):
        self.assertEqual(self.d.eixo_x_manual, self.EIXO_COMUM)
        self.assertEqual(self.d.rotulo(self.EIXO_COMUM), 'Tempo (s)')
        self.assertTrue(self.d.canal_protegido(self.EIXO_COMUM))
        self.d.remover_da_selecao_eixos(self.EIXO_COMUM)            # não sai do X
        self.assertEqual(self.d.eixo_x_manual, self.EIXO_COMUM)
        self.d.excluir_canal(self.EIXO_COMUM)
        self.assertFalse(self.d.canais[self.EIXO_COMUM].excluido)
        self.assertNotIn(self.EIXO_COMUM, self.d.colunas_disponiveis_calculo())
        self.d.renomear_canal(self.EIXO_COMUM, 't')
        self.assertEqual(self.d.rotulo(self.EIXO_COMUM), 't')

    def test_serie_com_o_x_comum(self):
        s = self.d.serie_do_canal(self.p_b, self.EIXO_COMUM)
        self.assertEqual(len(s), 51)
        self.assertAlmostEqual(s.x[0], 0.5)

    def test_grafico_cada_curva_com_o_seu_x(self):
        from src.core.plotting.plotter import construir_figura_serie_temporal
        for coluna in (self.p_a, self.y_mm, self.p_b):
            self.d.mover_para_eixo_y(coluna)
        fig = construir_figura_serie_temporal(self.estado, 'D')
        curvas = [t for t in fig.data if t.showlegend is not False]   # sem a faixa σ
        nomes = [t.name for t in curvas]
        self.assertEqual(nomes, ['p (ensaio1)', self.mm.rotulo, 'p (ensaio2)'])
        x_a, x_mm, x_b = (np.asarray(t.x) for t in curvas)
        self.assertEqual((len(x_a), len(x_mm), len(x_b)), (101, 10, 51))
        self.assertAlmostEqual(x_b[0], 0.5)                          # B no lugar dele, sem mudar nada
        # A média móvel veio com o σ ligado: faixa y ± σ (2 traços sem legenda) antes da curva.
        baixo, cima = fig.data[1], fig.data[2]
        np.testing.assert_allclose(np.asarray(cima.y) - np.asarray(curvas[1].y), self.mm.serie.sigma)
        np.testing.assert_allclose(np.asarray(curvas[1].y) - np.asarray(baixo.y), self.mm.serie.sigma)
        self.assertIsNone(curvas[1].error_y.array)                    # erro padrão desligado
        self.assertEqual(curvas[1].mode, 'lines+markers')            # análise importada: linha com pontos
        self.assertIsNone(curvas[0].error_y.array)

    def test_calculadora_na_tabela_das_colunas(self):
        from src.core.operations.calculadora import avaliar_calculo
        r = avaliar_calculo(f"Derivada(col['{self.p_b}'])", self.d, self.estado)
        self.assertEqual(len(r.valores), 51)
        self.assertIs(r.bloco, self.d.bloco_da_coluna(self.p_b))
        nome = self.d.adicionar_canal_calculado('dp', r.valores.tolist(), 'x', bloco=r.bloco)
        self.assertIn(nome, r.bloco.colunas)
        with self.assertRaisesRegex(ValueError, 'linhas'):
            self.d.adicionar_canal_calculado('errado', r.valores.tolist(), 'x', bloco=self.d.bloco_da_coluna(self.p_a))
        with self.assertRaisesRegex(ValueError, 'pelo menos uma coluna'):
            avaliar_calculo('2+3', self.d, self.estado)


class TestCorteNoFundido(unittest.TestCase):
    """5.5: no arquivo fundido o corte vale para todas as tabelas de dados; as análises não são cortadas."""

    def setUp(self):
        from src.core.arquivo import EIXO_COMUM
        self.X = EIXO_COMUM
        self.a = ensaio('ensaio1.csv', 101)                 # t de 0 a 10
        self.b = ensaio('ensaio2.csv', 51, 5, 30)           # t de 5 a 30
        self.mm = com_media_movel(self.a)
        self.d = fundir('D', [EscolhaFusao(self.a, colunas=['p'], analises=[self.mm.nome]),
                              EscolhaFusao(self.b, colunas=['p'])])
        self.bloco_a, self.bloco_mm, self.bloco_b = self.d.blocos

    def test_marca_os_blocos_de_analise(self):
        self.assertEqual([b.analise for b in self.d.blocos], [False, True, False])

    def test_aparar_corta_cada_tabela_no_seu_x(self):
        vazios = self.d.cortar_dados(self.X, 8, 6, modo='aparar')
        self.assertEqual(vazios, [])
        x_a = self.bloco_a.df_editado[self.bloco_a.eixo_x]
        x_b = self.bloco_b.df_editado[self.bloco_b.eixo_x]
        self.assertTrue(((x_a >= 6) & (x_a <= 8)).all())
        self.assertTrue(((x_b >= 6) & (x_b <= 8)).all())
        self.assertEqual(len(self.bloco_mm), 10)            # a análise importada não muda
        self.assertEqual(len(self.a.df_editado), 101)       # nem o arquivo de origem

    def test_excluir_e_tabela_que_fica_vazia(self):
        vazios = self.d.cortar_dados(self.X, 12, 40, modo='aparar')
        self.assertEqual(vazios, ['ensaio1'])
        self.assertEqual(len(self.bloco_a), 0)
        self.d.cortar_dados(self.X, 15, 20, modo='excluir')
        x_b = self.bloco_b.df_editado[self.bloco_b.eixo_x]
        self.assertFalse(((x_b >= 15) & (x_b <= 20)).any())

    def test_analise_feita_no_fundido_fica_desatualizada_e_recalcula(self):
        p_b = next(c for c in self.bloco_b.colunas if c != self.bloco_b.eixo_x)
        s = self.d.serie_do_canal(p_b, self.X)
        no = self.d.registrar_derivado('downsampling', {'n_pontos': 5},
                                       am.executar_operacao('downsampling', s, {'n_pontos': 5}), p_b, self.X)
        self.d.cortar_dados(self.X, 10, 20)
        self.assertTrue(self.d.derivado_desatualizado(no.id))
        relatorio = self.d.recalcular_derivado(no.id)
        self.assertEqual(relatorio.pendencias, [])
        self.assertTrue(((no.serie.x >= 10) & (no.serie.x <= 20)).all())


class TestSincronia(unittest.TestCase):
    """5.6: X comum sincronizado (src/core/operations/sincronia.py e fundir(sincronia=...))."""

    def test_desenho_do_usuario(self):
        from src.core.operations import sincronia as sinc
        base, b, c = np.arange(1, 8.0), np.arange(2, 13, 2.0), np.array([0, 3.0])
        grade = sinc.montar_grade(base)
        np.testing.assert_allclose(grade, base)                     # 7 marcações, as do base
        for x, interp, extrap in ((base, 0, 0), (b - 1, 3, 0), (c + 1, 2, 3)):
            valores, i, e = sinc.reamostrar(x, 2 * x + 1, grade)
            np.testing.assert_allclose(valores, 2 * grade + 1)        # reta: interpola e extrapola exato
            self.assertEqual((i, e), (interp, extrap))
            self.assertEqual(sinc.contagem(x, grade), (interp, extrap))

    def test_grade_ajustada_e_recusas(self):
        from src.core.operations import sincronia as sinc
        base = np.array([0.0, 1.0, 2.0, 3.0])
        self.assertEqual(sinc.grade_padrao(base), (0.0, 1.0, 4))
        np.testing.assert_allclose(sinc.montar_grade(base, delta=0.5, n=3), [0, 0.5, 1])
        for kw, msg in (({'delta': 0}, 'Δt'), ({'n': 1}, '2 pontos'), ({'n': 10 ** 7}, 'no máximo'),
                        ({'n': 2.5}, 'inteiro')):
            with self.assertRaisesRegex(ValueError, msg):
                sinc.montar_grade(base, **kw)
        with self.assertRaisesRegex(ValueError, '2 pontos'):
            sinc.reamostrar([1.0], [2.0], base)

    def test_extrapola_pela_tendencia_dos_ultimos_pontos(self):
        from src.core.operations import sincronia as sinc
        x = np.arange(10.0)
        y = np.where(x < 5, 0.0, x - 5)                             # plano, depois sobe com inclinação 1
        valores, _, e = sinc.reamostrar(x, y, [12.0, -2.0])
        self.assertEqual(e, 2)
        self.assertAlmostEqual(valores[0], 7.0)                     # segue a subida dos últimos 5
        self.assertAlmostEqual(valores[1], 0.0)                     # segue o plano dos primeiros 5

    def setUp(self):
        self.a = ensaio('a.csv', 11, 0, 10)            # t = 0..10, Δt 1
        self.b = ensaio('b.csv', 6, 100, 105)          # t = 100..105, Δt 1 (começa bem depois, mais curto)
        self.mm = com_media_movel(self.a)

    def test_fundir_sincronizado(self):
        from src.core.fusao import Sincronia
        d = fundir('D', [EscolhaFusao(self.a, colunas=['p', 'temp'], analises=[self.mm.nome]),
                         EscolhaFusao(self.b, colunas=['p'])], sincronia=Sincronia(base='a.csv'))
        tabela, analise = d.blocos
        self.assertFalse(tabela.analise)
        self.assertTrue(analise.analise)
        self.assertEqual(len(tabela), 11)                            # a grade = os 11 instantes de a.csv
        np.testing.assert_allclose(tabela.df_editado[tabela.eixo_x], np.arange(11.0))
        p_b = next(c for c in tabela.colunas if d.rotulo(c) == 'p (b)')
        # b.csv deslocado para começar em 0: p(b) no instante 2 é o 3º ponto de b
        self.assertAlmostEqual(tabela.df_editado[p_b].iloc[2], self.b.df_editado['p'].iloc[2])
        # b vai só até 5 depois do deslocamento: os instantes 6..10 foram extrapolados
        self.assertTrue(any("5 ponto(s) de 'b.csv' foram extrapolados" in a for a in d.avisos))
        self.assertTrue(any('análises importadas vão como estão' in a for a in d.avisos))
        np.testing.assert_allclose(analise.df_editado[analise.eixo_x], self.mm.serie.x)   # análise como está
        # tudo na mesma tabela: a conta A − B funciona
        from src.core.operations.calculadora import avaliar_calculo
        p_a = next(c for c in tabela.colunas if d.rotulo(c) == 'p (a)')
        r = avaliar_calculo(f"col['{p_a}']-col['{p_b}']", d, EstadoApp())
        self.assertEqual(len(r.valores), 11)
        self.assertEqual({d.canais[c].arquivo_origem for c in (p_a, p_b)}, {'a.csv', 'b.csv'})

    def test_estatisticas_para_o_painel(self):
        from src.core.fusao import Sincronia, planejar_fusao
        plano = planejar_fusao([EscolhaFusao(self.a, colunas=['p']), EscolhaFusao(self.b, colunas=['p'])])
        sem = plano.estatisticas()
        self.assertEqual([(e.arquivo, e.resumo.n, e.resumo.delta) for e in sem], [('a.csv', 11, 1.0), ('b.csv', 6, 1.0)])
        com = plano.estatisticas(Sincronia(base='b.csv'))
        a, b = com
        self.assertEqual((b.deslocamento, b.interpolados, b.extrapolados), (0.0, 0, 0))
        self.assertEqual(a.deslocamento, 100.0)
        self.assertEqual((a.interpolados, a.extrapolados), (0, 0))   # os instantes de b existem em a
        a, b = plano.estatisticas(Sincronia(base='a.csv'))
        self.assertEqual((b.interpolados, b.extrapolados), (0, 5))   # b só vai até 5 na grade 0..10
        a, b = plano.estatisticas(Sincronia(base='a.csv', delta=0.5, n_pontos=21))
        self.assertEqual((a.interpolados, a.extrapolados), (10, 0))  # grade de 0,5 em 0,5: metade nova
        with self.assertRaisesRegex(ValueError, 'base'):
            plano.grade(Sincronia(base='zzz.csv'))


class TestXDoArquivoEditavel(unittest.TestCase):
    """5.9: no arquivo fundido, o X de cada arquivo aparece na lista e pode ser recalculado."""

    def test_deslocar_o_tempo_de_um_arquivo(self):
        from src.core.arquivo import EIXO_COMUM
        from src.core.operations.calculadora import avaliar_calculo
        a, b = ensaio('a.csv', 11, 0, 10), ensaio('b.csv', 11, 0, 10)
        d = fundir('D', [EscolhaFusao(a, colunas=['p']), EscolhaFusao(b, colunas=['p'])])
        x_b = d.blocos[1].eixo_x
        self.assertIn(x_b, d.colunas_disponiveis_calculo())          # entra na calculadora
        r = avaliar_calculo(f"col['{x_b}']+100", d, EstadoApp())
        d.sobrescrever_canal_com_calculo(x_b, r.valores, f"col['{x_b}']+100")
        s = d.serie_do_canal(curvas(d)[1], EIXO_COMUM)
        self.assertAlmostEqual(s.x[0], 100.0)                         # b agora começa em 100
        d.renomear_canal(x_b, 'tempo de b')
        self.assertEqual(d.rotulo(x_b), 'tempo de b')
        d.excluir_canal(x_b)                                         # protegido: não sai
        self.assertFalse(d.canais[x_b].excluido)


class TestNomesDeArquivosDoAddToFile(unittest.TestCase):
    """Fundir os arquivos criados pelo Add to file: o sufixo é o ensaio de origem."""

    def setUp(self):
        from src.core.analise_arquivo import arquivo_da_analise
        self.a, self.b = ensaio('ensaioA.csv', 40), ensaio('ensaioB.csv', 60)
        self.fa = arquivo_da_analise(self.a, com_media_movel(self.a).nome)
        self.fb = arquivo_da_analise(self.b, com_media_movel(self.b).nome)

    def rotulos(self, d):
        return sorted(c.rotulo for c in d.canais.values() if c.origem in (ORIGEM_ANALISE, ORIGEM_EIXO))

    def test_sufixo_vira_o_ensaio_de_origem(self):
        self.assertIn('(ensaioA)', self.fa.nome)          # o nome do arquivo já leva o ensaio
        d = fundir('D', [EscolhaFusao(self.fa, colunas=list(self.fa.blocos[0].colunas)[1:2]),
                         EscolhaFusao(self.fb, colunas=list(self.fb.blocos[0].colunas)[1:2])])
        rotulos = self.rotulos(d)
        self.assertTrue(all(r.count('(') == 1 for r in rotulos), rotulos)   # nada de '(... (ensaioA))'
        self.assertTrue(any(r.endswith('(ensaioA)') for r in rotulos))
        self.assertTrue(any(r.endswith('(ensaioB)') for r in rotulos))

    def test_com_o_proprio_ensaio_junto_mantem_o_nome_inteiro(self):
        # ensaioA e o arquivo da média dele na mesma fusão: '(ensaioA)' ficaria
        # igual nos dois, então o arquivo da média mantém o nome completo.
        d = fundir('D', [EscolhaFusao(self.a, colunas=['temp']),
                         EscolhaFusao(self.fa, colunas=list(self.fa.blocos[0].colunas)[1:2])])
        rotulos = [c.rotulo for c in d.canais.values() if c.origem == ORIGEM_EIXO]
        self.assertEqual(len(set(rotulos)), len(rotulos), rotulos)
