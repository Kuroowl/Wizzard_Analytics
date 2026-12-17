"""
Média entre curvas (Nova Amostragem, várias origens): a operação e o
registro na árvore com origens que podem ser canais e análises.

Rodar da raiz: python3 -m unittest tests.test_media_curvas
"""
import unittest

import numpy as np
import pandas as pd

from src.core.arquivo import Arquivo
from src.core.derivados import DerivadoDuplicado, Serie
from src.core.operations import amostragem as am

MEDIA = am.OPERACAO_MEDIA_CURVAS


class TestOperacao(unittest.TestCase):

    def test_ponto_a_ponto_com_os_mesmos_x(self):
        x = np.arange(5.0)
        series = [Serie(x, x), Serie(x, x + 2), Serie(x, x + 4)]
        self.assertEqual(am.delta_x_curvas(series), 1.0)
        r = am.media_entre_curvas(series, 1.0)
        np.testing.assert_allclose(r.serie.x, x)
        np.testing.assert_allclose(r.serie.y, x + 2)
        np.testing.assert_allclose(r.serie.sigma, 2.0)             # amostral: desvio de (0, 2, 4)
        self.assertEqual(r.info['n_curvas'], 3)

    def test_janela_com_uma_curva_e_descartada(self):
        x = np.arange(5.0)
        r = am.media_entre_curvas([Serie(x, x), Serie(x[2:], x[2:])], 1.0)
        np.testing.assert_allclose(r.serie.x, [2, 3, 4])
        self.assertEqual(r.info['janelas_descartadas'], 2)

    def test_curvas_com_x_diferentes_por_janelas(self):
        a = Serie(np.arange(0, 10, 1.0), np.ones(10))                # Δx 1
        b = Serie(np.arange(0.5, 10, 2.0), 3 * np.ones(5))           # Δx 2, deslocada
        dx = am.delta_x_curvas([a, b])
        self.assertEqual(dx, 2.0)
        r = am.media_entre_curvas([a, b], dx)
        np.testing.assert_allclose(r.serie.y, 2.0)                  # cada curva com UM valor por janela
        self.assertTrue((r.serie.sigma > 0).all())

    def test_recusas(self):
        x = np.arange(3.0)
        with self.assertRaisesRegex(ValueError, 'pelo menos 2'):
            am.media_entre_curvas([Serie(x, x)], 1)
        with self.assertRaisesRegex(ValueError, 'maior que zero'):
            am.media_entre_curvas([Serie(x, x), Serie(x, x)], 0)
        with self.assertRaisesRegex(ValueError, 'não se sobrepõem'):
            am.media_entre_curvas([Serie(x, x), Serie(x + 100, x)], 1)


def arquivo_teste():
    t = np.linspace(0, 10, 101)
    df = pd.DataFrame({'t': t, 'p': np.sin(t), 'q': np.sin(t) + 1, 'r': np.sin(t) + 2})
    arq = Arquivo.criar_de_leitura('a.csv', df)
    arq.mover_para_eixo_x('t')
    for c in ('p', 'q', 'r'):
        arq.mover_para_eixo_y(c)
    return arq


class TestNaArvore(unittest.TestCase):

    def registrar(self, arq, origens, dx=0.1):
        arq.gerar_preview_amostragem(MEDIA, {'delta_x': dx, 'origens': origens}, None, 't')
        return arq.registrar_preview_amostragem()

    def test_media_de_tres_canais(self):
        arq = arquivo_teste()
        no = self.registrar(arq, [['canal', 'p'], ['canal', 'q'], ['canal', 'r']])
        self.assertEqual(no.nome, 'Média entre curvas: p, q, r')
        self.assertEqual((no.canal_raiz, no.pai, no.outros_pais), ('p', None, []))
        np.testing.assert_allclose(no.serie.y, np.sin(arq.df_editado['t']) + 1, atol=1e-12)
        np.testing.assert_allclose(no.serie.sigma, 1.0)
        self.assertEqual(set(no.versoes_origem), {'t', 'p', 'q', 'r'})
        self.assertIsNone(arq.preview_amostragem)
        # mesma conta de novo: não duplica
        with self.assertRaises(DerivadoDuplicado):
            self.registrar(arq, [['canal', 'p'], ['canal', 'q'], ['canal', 'r']])

    def test_qualquer_origem_mudou_fica_desatualizada_e_recalcula(self):
        arq = arquivo_teste()
        no = self.registrar(arq, [['canal', 'p'], ['canal', 'q']])
        arq.sobrescrever_canal_com_calculo('q', arq.df_editado['q'] * 0, "col['q']*0")   # q não é o canal raiz
        self.assertTrue(arq.derivado_desatualizado(no.id))
        relatorio = arq.recalcular_derivado(no.id)
        self.assertEqual(relatorio.pendencias, [])
        np.testing.assert_allclose(no.serie.y, np.sin(arq.df_editado['t']) / 2, atol=1e-12)

    def test_origem_analise_e_exclusao(self):
        arq = arquivo_teste()
        s = arq.serie_do_canal('q', 't')
        ds = arq.registrar_derivado('downsampling', {'n_pontos': 101},
                                    am.executar_operacao('downsampling', s, {'n_pontos': 101}), 'q', 't')
        no = self.registrar(arq, [['canal', 'p'], ['no', ds.id]])
        self.assertEqual(no.outros_pais, [ds.id])
        self.assertEqual(no.nome, f'Média entre curvas: p, {ds.nome}')
        self.assertIn(no, arq.arvore.descendentes(ds.id))
        removidos = arq.excluir_derivado(ds.id)
        self.assertIn(no.id, removidos)                            # sai junto com a origem

    def test_primeira_origem_analise_vira_o_pai(self):
        arq = arquivo_teste()
        s = arq.serie_do_canal('q', 't')
        ds = arq.registrar_derivado('downsampling', {'n_pontos': 101},
                                    am.executar_operacao('downsampling', s, {'n_pontos': 101}), 'q', 't')
        no = self.registrar(arq, [['no', ds.id], ['canal', 'r']])
        self.assertEqual((no.canal_raiz, no.pai, no.outros_pais), ('q', ds.id, []))

    def test_no_arquivo_fundido_entre_arquivos(self):
        from src.core.arquivo import EIXO_COMUM
        from src.core.fusao import EscolhaFusao, fundir
        a = arquivo_teste()
        t = np.linspace(0.05, 10.05, 51)
        b = Arquivo.criar_de_leitura('b.csv', pd.DataFrame({'t': t, 'p': np.sin(t) + 2}))
        b.mover_para_eixo_x('t')
        d = fundir('D', [EscolhaFusao(a, colunas=['p']), EscolhaFusao(b, colunas=['p'])])
        p_a, p_b = [c for c in d.colunas_visiveis() if d.canais[c].origem != 'eixo']
        d.gerar_preview_amostragem(MEDIA, {'delta_x': 0.2, 'origens': [['canal', p_a], ['canal', p_b]]},
                                   None, EIXO_COMUM)
        no = d.registrar_preview_amostragem()
        self.assertEqual(no.eixo_x, EIXO_COMUM)
        self.assertTrue((no.info['curvas_por_ponto_min'], no.info['n_curvas']) == (2, 2))
        np.testing.assert_allclose(no.serie.y, np.sin(no.serie.x) + 1, atol=0.15)
        d.cortar_dados(EIXO_COMUM, 2, 8)
        self.assertTrue(d.derivado_desatualizado(no.id))
        self.assertEqual(d.recalcular_derivado(no.id).pendencias, [])
        self.assertTrue((no.serie.x >= 1.9).all() and (no.serie.x <= 8.1).all())


if __name__ == '__main__':
    unittest.main()


class TestArvoreNaTela(unittest.TestCase):
    """A média aparece uma vez, debaixo da ÚLTIMA origem; canais de origem fora do Y continuam como raízes."""

    def test_posicao_e_raizes(self):
        from src.gui.amostragem import _faixas_dos_bracos, _linhas_da_arvore, raizes_da_arvore
        arq = arquivo_teste()
        arq.gerar_preview_amostragem(MEDIA, {'delta_x': 0.1, 'origens': [['canal', 'p'], ['canal', 'r']]}, None, 't')
        no = arq.registrar_preview_amostragem()
        linhas = _linhas_da_arvore(arq, raizes_da_arvore(arq))
        ordem = [(l[0], l[1] if l[0] != 'no' else l[1].id) for l in linhas]
        self.assertEqual(ordem, [('raiz', 'p'), ('vazio', 'p'), ('raiz', 'q'), ('vazio', 'q'),
                                 ('raiz', 'r'), ('no', no.id)])
        segmentos = _faixas_dos_bracos(linhas)
        self.assertEqual([s[0] if s else None for s in segmentos],
                         ['inicio', 'passa', 'passa', 'passa', 'pai', 'fim'])
        arq.remover_da_selecao_eixos('r')                       # r sai do Y: continua raiz (é origem)
        self.assertIn('r', raizes_da_arvore(arq))


class TestFitVariasCurvas(unittest.TestCase):
    """Polynomial Fit com várias curvas de origem: ajuste sobre todos os pontos juntos."""

    def test_operacao_junta_os_pontos(self):
        x = np.arange(10.0)
        a, b = Serie(x, 2 * x + 1), Serie(x + 0.5, 2 * (x + 0.5) + 1)
        r = am.ajuste_polinomial([a, b], 1, 50)
        np.testing.assert_allclose(r.info['coeficientes'], [2, 1], atol=1e-9)
        self.assertEqual((r.info['n_curvas'], r.info['n_origem']), (2, 20))
        self.assertAlmostEqual(r.serie.x[0], 0) ; self.assertAlmostEqual(r.serie.x[-1], 9.5)
        self.assertEqual(am.ajuste_polinomial(a, 1, 5).info['n_curvas'], 1)    # uma série: como sempre

    def test_cada_ponto_pesa_igual(self):
        # 'a' com 100 pontos em y=0, 'b' com 1 ponto em y=10: a reta horizontal fica perto de 0.1
        a = Serie(np.linspace(0, 1, 100), np.zeros(100))
        b = Serie([0.5], [10.0])
        r = am.ajuste_polinomial([a, b], 1, 2)
        self.assertAlmostEqual(np.mean(r.serie.y), 10 / 101, places=6)

    def test_na_arvore(self):
        arq = arquivo_teste()
        params = {'grau': 1, 'n_pontos': 20, 'origens': [['canal', 'p'], ['canal', 'q']]}
        arq.gerar_preview_amostragem('ajuste_polinomial', params, None, 't')
        no = arq.registrar_preview_amostragem()
        self.assertEqual(no.nome, 'Polynomial Fit: p, q')
        self.assertEqual(no.info['n_curvas'], 2)
        arq.sobrescrever_canal_com_calculo('q', arq.df_editado['q'] * 2, "col['q']*2")
        self.assertTrue(arq.derivado_desatualizado(no.id))
        self.assertEqual(arq.recalcular_derivado(no.id).pendencias, [])
        # uma curva só: o nó de sempre (sem 'origens', nome de sempre)
        s = arq.serie_do_canal('r', 't')
        unico = arq.registrar_derivado('ajuste_polinomial', {'grau': 1, 'n_pontos': 20},
                                       am.executar_operacao('ajuste_polinomial', s, {'grau': 1, 'n_pontos': 20}), 'r', 't')
        self.assertEqual(unico.nome, 'Polynomial Fit r')
        self.assertNotIn('origens', unico.parametros)
