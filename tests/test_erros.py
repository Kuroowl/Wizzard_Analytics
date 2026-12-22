"""
Erros das análises (5.11): σ e erro padrão, cada um ligando/desligando no
gráfico — numa análise de 'Análises do arquivo' e numa análise importada
de um arquivo fundido.

Rodar da raiz: python3 -m unittest tests.test_erros
"""
import unittest

import numpy as np
import pandas as pd

from src.core.arquivo import Arquivo
from src.core.derivados import ERRO_PADRAO, ERRO_SIGMA, Serie
from src.core.fusao import EscolhaFusao, fundir
from src.core.operations import amostragem as am
from src.core.plotting.plotter import construir_figura_serie_temporal
from src.gui.estado import EstadoApp


def arquivo(nome='a.csv'):
    t = np.linspace(0, 10, 101)
    df = pd.DataFrame({'t': t, 'p': np.sin(t), 'q': np.sin(t) + 1, 'r': np.sin(t) + 2})
    arq = Arquivo.criar_de_leitura(nome, df)
    arq.mover_para_eixo_x('t')
    arq.mover_para_eixo_y('p')
    return arq


def media_movel(arq):
    params = {'n_pontos': 10, 'delta_x': 1.0}
    no = arq.registrar_derivado('media_movel', params,
                                am.executar_operacao('media_movel', arq.serie_do_canal('p', 't'), params), 'p', 't')
    return arq.adicionar_canal_derivado(no.id)


def media_curvas(arq):
    arq.gerar_preview_amostragem(am.OPERACAO_MEDIA_CURVAS,
                                 {'delta_x': 0.5, 'origens': [['canal', 'p'], ['canal', 'q'], ['canal', 'r']]},
                                 None, 't')
    return arq.adicionar_canal_derivado(arq.registrar_preview_amostragem().id)


def curvas(fig):
    return [t for t in fig.data if t.showlegend is not False]


class TestErroPadrao(unittest.TestCase):

    def test_media_movel(self):
        x = np.arange(9.0)
        y = np.array([0, 3, 6] * 3, dtype=float)
        r = am.media_movel(Serie(x, y), 3, 1.0)                      # centros 0, 4, 8 (Δx 1)
        # cada janela: erro padrão = desvio amostral / √n
        for centro, ep in zip(r.serie.x, r.serie.erro_padrao):
            janela = y[np.abs(x - centro) <= 1.0]
            self.assertAlmostEqual(ep, janela.std(ddof=1) / np.sqrt(len(janela)))

    def test_media_entre_curvas(self):
        x = np.arange(5.0)
        r = am.media_entre_curvas([Serie(x, x), Serie(x, x + 2), Serie(x, x + 4)], 1.0)
        np.testing.assert_allclose(r.serie.erro_padrao, 2 / np.sqrt(3))

    def test_tamanho_conferido(self):
        with self.assertRaisesRegex(ValueError, 'erro_padrao'):
            Serie([0, 1], [0, 1], erro_padrao=[1])


class TestLigaDesliga(unittest.TestCase):

    def setUp(self):
        self.estado = EstadoApp()
        self.a = arquivo()
        self.estado.adicionar_arquivo_fundido(self.a)

    def test_padroes_do_add_to_file(self):
        mm, mc = media_movel(self.a), media_curvas(self.a)
        self.assertEqual(self.a.erros_do_canal(mm.nome), [ERRO_SIGMA, ERRO_PADRAO])
        self.assertTrue(self.a.erro_visivel(mm.nome, ERRO_SIGMA))      # média móvel: σ, como sempre foi
        self.assertFalse(self.a.erro_visivel(mm.nome, ERRO_PADRAO))
        self.assertTrue(self.a.erro_visivel(mc.nome, ERRO_PADRAO))     # média entre curvas: erro padrão
        self.assertFalse(self.a.erro_visivel(mc.nome, ERRO_SIGMA))

    def test_sem_erro_sem_icone(self):
        params = {'n_pontos': 20}
        no = self.a.registrar_derivado('downsampling', params, am.executar_operacao(
            'downsampling', self.a.serie_do_canal('p', 't'), params), 'p', 't')
        ds = self.a.adicionar_canal_derivado(no.id)
        self.assertEqual(self.a.erros_do_canal(ds.nome), [])
        with self.assertRaises(ValueError):
            self.a.alternar_erro(ds.nome, ERRO_SIGMA)

    def test_desenho(self):
        mm = media_movel(self.a)
        self.a.mover_derivado_para_y(mm.nome)
        fig = construir_figura_serie_temporal(self.estado, self.a.nome)
        self.assertEqual(len(fig.data), 4)                              # p, faixa σ (2), análise
        self.assertIsNone(curvas(fig)[1].error_y.array)
        # liga o erro padrão (barras) e desliga o σ (faixa some)
        self.assertTrue(self.a.alternar_erro(mm.nome, ERRO_PADRAO))
        self.assertFalse(self.a.alternar_erro(mm.nome, ERRO_SIGMA))
        fig = construir_figura_serie_temporal(self.estado, self.a.nome)
        self.assertEqual(len(fig.data), 2)
        np.testing.assert_allclose(np.asarray(fig.data[1].error_y.array), mm.serie.erro_padrao)
        # os dois desligados: só a curva
        self.a.alternar_erro(mm.nome, ERRO_PADRAO)
        fig = construir_figura_serie_temporal(self.estado, self.a.nome)
        self.assertIsNone(fig.data[1].error_y.array)

    def test_recalcular_mantem_a_escolha(self):
        mm = media_movel(self.a)
        self.a.alternar_erro(mm.nome, ERRO_PADRAO)
        self.a.sobrescrever_canal_com_calculo('p', self.a.df_editado['p'] * 2, "col['p']*2")
        self.a.recalcular_derivado(mm.no_origem)
        self.assertEqual(self.a.canal_derivado(mm.nome).erros_visiveis, {ERRO_SIGMA, ERRO_PADRAO})


class TestNoArquivoFundido(unittest.TestCase):

    def setUp(self):
        self.estado = EstadoApp()
        self.a, self.b = arquivo('ensaio1.csv'), arquivo('ensaio2.csv')
        self.mm = media_movel(self.a)
        self.a.alternar_erro(self.mm.nome, ERRO_PADRAO)                # σ e EP ligados em A
        self.a.alternar_erro(self.mm.nome, ERRO_SIGMA)                 # ... só o EP
        self.d = fundir('D', [EscolhaFusao(self.a, analises=[self.mm.nome]), EscolhaFusao(self.b, colunas=['p'])])
        self.estado.adicionar_arquivo_fundido(self.d)
        self.y = next(c for c, canal in self.d.canais.items() if canal.rotulo == self.mm.rotulo)

    def test_leva_as_duas_colunas_e_a_escolha(self):
        canal = self.d.canais[self.y]
        self.assertEqual(self.d.rotulo(canal.coluna_sigma), f'σ {self.mm.rotulo}')
        self.assertEqual(self.d.rotulo(canal.coluna_erro_padrao), f'EP {self.mm.rotulo}')
        self.assertEqual(self.d.erros_do_canal(self.y), [ERRO_SIGMA, ERRO_PADRAO])
        self.assertEqual(canal.erros_visiveis, {ERRO_PADRAO})
        self.assertIsNot(canal.erros_visiveis, self.mm.erros_visiveis)    # cópia: D não mexe em A

    def test_liga_desliga_no_fundido(self):
        self.d.mover_para_eixo_y(self.y)
        fig = construir_figura_serie_temporal(self.estado, 'D')
        self.assertEqual(len(fig.data), 1)
        np.testing.assert_allclose(np.asarray(fig.data[0].error_y.array), self.mm.serie.erro_padrao)
        self.d.alternar_erro(self.y, ERRO_SIGMA)
        fig = construir_figura_serie_temporal(self.estado, 'D')
        self.assertEqual(len(fig.data), 3)                              # faixa σ + curva
        self.assertEqual(self.mm.erros_visiveis, {ERRO_PADRAO})


if __name__ == '__main__':
    unittest.main()


class TestEstiloMarcador(unittest.TestCase):
    """Marcadores no estilo do matplotlib (plotter.estilo_marcador)."""

    def test_cada_tipo(self):
        from src.core.plotting.plotter import COR_BORDA_MARCADOR, estilo_marcador
        self.assertEqual(estilo_marcador('none', '#123456', 7)['size'], 0)
        ponto = estilo_marcador('point', '#123456', 8)
        self.assertEqual((ponto['symbol'], ponto['size'], ponto['line']['width']), ('circle', 4.0, 0))
        fino = estilo_marcador('x-thin', '#123456', 8)
        self.assertEqual((fino['symbol'], fino['line']['color']), ('x-thin', '#123456'))   # traço na cor da curva
        for cheio in ('circle', 'x', 'cross', 'square', 'diamond', 'triangle-up'):
            m = estilo_marcador(cheio, '#123456', 8)
            self.assertEqual((m['color'], m['line']['color']), ('#123456', COR_BORDA_MARCADOR))   # face na cor, borda preta
