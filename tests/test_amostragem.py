"""
Testes do core da Nova Amostragem (sem Dash).

    python -m unittest discover -s tests -v      (da raiz do repositório)
"""
import unittest

import numpy as np
import pandas as pd

from src.core.arquivo import Arquivo
from src.core.derivados import ArvoreDerivados, DerivadoDuplicado, NoDerivado, Serie
from src.core.operations import amostragem as am


def serie_linear(n=1001, inicio=0.0, fim=10.0):
    x = np.linspace(inicio, fim, n)
    return Serie(x, 2 * x + 1)


class TestSerie(unittest.TestCase):

    def test_de_colunas_descarta_nan_e_ordena(self):
        df = pd.DataFrame({'t': [3, 1, None, 2, 4], 'p': [30, 10, 99, None, 40]})
        s = Serie.de_colunas(df, 't', 'p')
        np.testing.assert_array_equal(s.x, [1, 3, 4])
        np.testing.assert_array_equal(s.y, [10, 30, 40])

    def test_tamanhos_diferentes_recusados(self):
        with self.assertRaises(ValueError):
            Serie([1, 2, 3], [1, 2])

    def test_coluna_inexistente(self):
        with self.assertRaises(KeyError):
            Serie.de_colunas(pd.DataFrame({'a': [1]}), 'a', 'b')


class TestDownsampling(unittest.TestCase):

    def test_pontos_existem_e_sao_uniformes(self):
        s = serie_linear()
        r = am.downsampling(s, 11)
        self.assertEqual(len(r.serie), 11)
        np.testing.assert_allclose(r.serie.x, np.linspace(0, 10, 11))
        # Nada interpolado: todo (x, y) do resultado existe na origem.
        for x, y in zip(r.serie.x, r.serie.y):
            i = np.flatnonzero(s.x == x)
            self.assertEqual(len(i), 1)
            self.assertEqual(s.y[i[0]], y)

    def test_inclui_extremos(self):
        r = am.downsampling(serie_linear(), 7)
        self.assertEqual(r.serie.x[0], 0)
        self.assertEqual(r.serie.x[-1], 10)

    def test_aquisicao_irregular_nao_duplica(self):
        # Muitos pontos no começo, um só no fim: alvos caem no mesmo ponto.
        x = np.concatenate([np.linspace(0, 1, 100), [10]])
        r = am.downsampling(Serie(x, x), 10)
        self.assertEqual(len(np.unique(r.serie.x)), len(r.serie))
        self.assertLess(r.info['n_obtido'], 10)
        self.assertEqual(r.info['n_pedido'], 10)

    def test_n_maior_que_serie_devolve_tudo(self):
        s = serie_linear(n=5)
        r = am.downsampling(s, 500)
        np.testing.assert_array_equal(r.serie.x, s.x)

    def test_parametros_invalidos(self):
        for n in (0, -3, 2.5, 'abc', None):
            with self.assertRaises(ValueError, msg=n):
                am.downsampling(serie_linear(), n)


class TestMediaMovel(unittest.TestCase):

    def test_constante_da_media_exata_e_sigma_zero(self):
        x = np.linspace(0, 10, 101)
        r = am.media_movel(Serie(x, np.full_like(x, 5.0)), 11, 0.5)
        np.testing.assert_allclose(r.serie.y, 5.0)
        np.testing.assert_allclose(r.serie.sigma, 0.0)
        np.testing.assert_allclose(r.serie.x, np.linspace(0, 10, 11))

    def test_janela_inclui_limites_e_trunca_nas_bordas(self):
        x = np.arange(0.0, 11.0)       # 0, 1, ..., 10
        y = x.copy()
        r = am.media_movel(Serie(x, y), 3, 1.0)   # centros 0, 5, 10
        # borda esquerda: janela [-1, 1] -> só 0 e 1 existem
        self.assertAlmostEqual(r.serie.y[0], 0.5)
        # meio: [4, 6] -> 4, 5, 6 (limites incluídos)
        self.assertAlmostEqual(r.serie.y[1], 5.0)
        self.assertAlmostEqual(r.serie.sigma[1], np.std([4, 5, 6]))
        # borda direita: [9, 11] -> 9 e 10
        self.assertAlmostEqual(r.serie.y[2], 9.5)
        self.assertEqual(r.info['pontos_por_janela_min'], 2)
        self.assertEqual(r.info['pontos_por_janela_max'], 3)

    def test_janelas_vazias_descartadas(self):
        x = np.array([0.0, 0.1, 0.2, 9.8, 9.9, 10.0])
        r = am.media_movel(Serie(x, x), 11, 0.3)
        self.assertGreater(r.info['janelas_vazias'], 0)
        self.assertEqual(len(r.serie) + r.info['janelas_vazias'], 11)

    def test_delta_x_invalido(self):
        for dx in (0, -1, 'x', None, float('nan')):
            with self.assertRaises(ValueError, msg=dx):
                am.media_movel(serie_linear(), 10, dx)

    def test_delta_x_sugerido_encosta_janelas(self):
        self.assertAlmostEqual(am.delta_x_sugerido(serie_linear(), 11), 0.5)


class TestAjustePolinomial(unittest.TestCase):

    def test_recupera_coeficientes(self):
        x = np.linspace(-3, 3, 200)
        for grau, coefs in ((1, [2, 1]), (2, [0.5, -1, 3]), (3, [1, 0, -2, 4])):
            r = am.ajuste_polinomial(Serie(x, np.polyval(coefs, x)), grau, 50)
            np.testing.assert_allclose(r.info['coeficientes'], coefs, atol=1e-8)
            self.assertAlmostEqual(r.info['r2'], 1.0)
            self.assertEqual(len(r.serie), 50)
            self.assertEqual(r.serie.x[0], -3)
            self.assertEqual(r.serie.x[-1], 3)

    def test_x_grande_nao_perde_precisao(self):
        x = 1.7e9 + np.linspace(0, 100, 500)     # timestamp em segundos
        y = 3e-4 * (x - 1.7e9) ** 2 + 2
        r = am.ajuste_polinomial(Serie(x, y), 2, 10)
        np.testing.assert_allclose(r.serie.y, 3e-4 * (r.serie.x - 1.7e9) ** 2 + 2, rtol=1e-6)

    def test_coeficiente_zero_no_fim_nao_some(self):
        x = np.linspace(-1, 1, 50)
        r = am.ajuste_polinomial(Serie(x, x ** 2), 2, 10)     # y = x² + 0x + 0
        self.assertEqual(len(r.info['coeficientes']), 3)

    def test_equacao(self):
        self.assertEqual(am._equacao([2, -0.5, 1]), 'y = 2·x² − 0.5·x + 1')
        self.assertEqual(am._equacao([-1, 0, 0, 3]), 'y = −1·x³ + 0·x² + 0·x + 3')

    def test_invalidos(self):
        with self.assertRaises(ValueError):
            am.ajuste_polinomial(serie_linear(), 4, 10)
        with self.assertRaises(ValueError):
            am.ajuste_polinomial(serie_linear(), 1, 1)
        with self.assertRaises(ValueError):       # 2 valores de x, grau 2
            am.ajuste_polinomial(Serie([1, 1, 2], [1, 2, 3]), 2, 10)


class TestCatalogo(unittest.TestCase):

    def test_executar_e_parametros_iniciais(self):
        s = serie_linear()
        for chave, op in am.OPERACOES.items():
            entrada = [s, s] if op.multiplas_origens else s      # média entre curvas: uma lista
            parametros = am.parametros_iniciais(chave, entrada)
            r = am.executar_operacao(chave, entrada, parametros)
            self.assertFalse(r.serie.vazia, chave)

    def test_parametro_faltando(self):
        with self.assertRaises(ValueError):
            am.executar_operacao('media_movel', serie_linear(), {'n_pontos': 10})

    def test_operacao_desconhecida(self):
        with self.assertRaises(ValueError):
            am.executar_operacao('model_fit', serie_linear(), {})

    def test_nome_padrao(self):
        self.assertEqual(am.nome_padrao('downsampling', 'Pressão'), 'Downsampling Pressão')


def _no(arvore, canal='p', pai=None):
    return arvore.adicionar(NoDerivado(
        id=arvore.novo_id(), nome='n', canal_raiz=canal, eixo_x='t', pai=pai,
        operacao='downsampling', parametros={}, serie=Serie([1], [1])))


class TestArvore(unittest.TestCase):

    def test_hierarquia_e_exclusao_em_cascata(self):
        a = ArvoreDerivados()
        n1 = _no(a)
        n2 = _no(a, pai=n1.id)
        n3 = _no(a, pai=n2.id)
        n4 = _no(a)
        _no(a, canal='q')
        self.assertEqual([n.id for n in a.filhos(None, 'p')], [n1.id, n4.id])
        self.assertEqual([n.id for n in a.ancestrais(n3.id)], [n3.id, n2.id, n1.id])
        self.assertEqual(a.canais_com_derivados(), ['p', 'q'])
        self.assertEqual(a.excluir(n1.id), [n1.id, n2.id, n3.id])
        self.assertEqual(len(a), 2)

    def test_filho_com_outro_canal_raiz_recusado(self):
        a = ArvoreDerivados()
        n1 = _no(a)
        with self.assertRaises(ValueError):
            _no(a, canal='q', pai=n1.id)

    def test_pai_inexistente(self):
        with self.assertRaises(KeyError):
            _no(ArvoreDerivados(), pai='d99')


def arquivo_teste():
    t = np.linspace(0, 10, 101)
    df = pd.DataFrame({'t': t, 'p': np.sin(t), 'q': t ** 2})
    return Arquivo.criar_de_leitura('a.csv', df)


class TestArquivoDerivados(unittest.TestCase):

    def test_cadeia_de_operacoes(self):
        arq = arquivo_teste()
        s = arq.serie_de_origem('p', 't')
        r1 = am.executar_operacao('media_movel', s, {'n_pontos': 20, 'delta_x': 0.3})
        n1 = arq.registrar_derivado('media_movel', {'n_pontos': 20, 'delta_x': 0.3}, r1, 'p', 't')
        self.assertEqual(n1.nome, 'Média móvel p')

        s2 = arq.serie_de_origem('p', 't', n1.id)
        self.assertEqual(len(s2), len(r1.serie))
        r2 = am.executar_operacao('ajuste_polinomial', s2, {'grau': 3, 'n_pontos': 50})
        # O filho herda canal raiz e eixo X do pai, mesmo se o chamador mandar outros.
        n2 = arq.registrar_derivado('ajuste_polinomial', {'grau': 3, 'n_pontos': 50}, r2,
                                    'q', 'outro', pai=n1.id)
        self.assertEqual((n2.canal_raiz, n2.eixo_x), ('p', 't'))
        self.assertEqual(n2.nome, 'Polynomial Fit Média móvel p')
        # O df não ganhou coluna nenhuma: derivado não é canal.
        self.assertEqual(list(arq.df_editado.columns), ['t', 'p', 'q'])

    def test_corte_marca_cadeia_desatualizada(self):
        arq = arquivo_teste()
        r = am.downsampling(arq.serie_do_canal('p', 't'), 10)
        n1 = arq.registrar_derivado('downsampling', {'n_pontos': 10}, r, 'p', 't')
        self.assertFalse(arq.derivado_desatualizado(n1.id))
        arq.cortar_dados('t', 8, 2, modo='aparar')       # ordem dos cliques não importa
        self.assertEqual(arq.df_editado['t'].min(), 2)
        self.assertTrue(arq.derivado_desatualizado(n1.id))
        # Filho criado DEPOIS do corte, mas de um pai velho: também velho.
        n2 = arq.registrar_derivado('downsampling', {'n_pontos': 5},
                                    am.downsampling(n1.serie, 5), 'p', 't', pai=n1.id)
        self.assertTrue(arq.derivado_desatualizado(n2.id))
        # Nó novo direto do canal: em dia. O resultado antigo não mudou.
        # (Os mesmos parâmetros do n1 seriam recusados como duplicata.)
        n3 = arq.registrar_derivado('downsampling', {'n_pontos': 12},
                                    am.downsampling(arq.serie_do_canal('p', 't'), 12), 'p', 't')
        self.assertFalse(arq.derivado_desatualizado(n3.id))
        self.assertEqual(n1.serie.x[0], 0)

    def test_sobrescrever_so_afeta_quem_usa_a_coluna(self):
        arq = arquivo_teste()
        np_ = arq.registrar_derivado('downsampling', {}, am.downsampling(arq.serie_do_canal('p', 't'), 5), 'p', 't')
        nq = arq.registrar_derivado('downsampling', {}, am.downsampling(arq.serie_do_canal('q', 't'), 5), 'q', 't')
        arq.sobrescrever_canal_com_calculo('q', arq.df_editado['q'] * 2, 'q*2')
        self.assertFalse(arq.derivado_desatualizado(np_.id))
        self.assertTrue(arq.derivado_desatualizado(nq.id))

    def test_excluir_derivado(self):
        arq = arquivo_teste()
        r = am.downsampling(arq.serie_do_canal('p', 't'), 5)
        n1 = arq.registrar_derivado('downsampling', {}, r, 'p', 't')
        arq.registrar_derivado('downsampling', {}, r, 'p', 't', pai=n1.id)
        self.assertEqual(len(arq.excluir_derivado(n1.id)), 2)
        self.assertEqual(len(arq.arvore), 0)

    def test_arvores_independentes_por_arquivo(self):
        a, b = arquivo_teste(), arquivo_teste()
        a.registrar_derivado('downsampling', {}, am.downsampling(a.serie_do_canal('p', 't'), 5), 'p', 't')
        self.assertEqual(len(b.arvore), 0)



class TestRecalcularManter(unittest.TestCase):
    """Decisões da Fase 4: alerta ⚠ -> Recalcular (mesma sequência) ou Manter."""

    def cadeia(self):
        arq = arquivo_teste()                    # t = 0..10, 101 pontos
        p_mm = {'n_pontos': 21, 'delta_x': 0.5}
        mm = arq.registrar_derivado('media_movel', p_mm,
                                    am.executar_operacao('media_movel', arq.serie_do_canal('p', 't'), p_mm), 'p', 't')
        p_fit = {'grau': 3, 'n_pontos': 30}
        fit = arq.registrar_derivado('ajuste_polinomial', p_fit,
                                     am.executar_operacao('ajuste_polinomial', mm.serie, p_fit), 'p', 't', pai=mm.id)
        ds = arq.registrar_derivado('downsampling', {'n_pontos': 10},
                                    am.downsampling(mm.serie, 10), 'p', 't', pai=mm.id)
        return arq, mm, fit, ds

    def test_recalcular_refaz_a_cadeia_com_os_mesmos_parametros(self):
        arq, mm, fit, ds = self.cadeia()
        arq.cortar_dados('t', 2, 8)
        self.assertTrue(all(arq.derivado_desatualizado(n.id) for n in (mm, fit, ds)))
        # Pedir no neto recalcula desde o topo desatualizado, e os irmãos também.
        rel = arq.recalcular_derivado(fit.id)
        self.assertTrue(rel.concluido)
        self.assertEqual(rel.recalculados, [mm.id, fit.id, ds.id])
        self.assertFalse(any(arq.derivado_desatualizado(n.id) for n in (mm, fit, ds)))
        self.assertAlmostEqual(mm.serie.x[0], 2)          # sobre os dados cortados
        self.assertAlmostEqual(fit.serie.x[-1], 8)
        self.assertEqual(mm.parametros, {'n_pontos': 21, 'delta_x': 0.5})
        # O resultado é o mesmo de fazer tudo de novo à mão.
        esperado = am.executar_operacao('media_movel', arq.serie_do_canal('p', 't'), mm.parametros)
        np.testing.assert_allclose(mm.serie.y, esperado.serie.y)

    def test_recalcular_para_no_no_que_falha_e_os_outros_ramos_seguem(self):
        arq = arquivo_teste()
        ds = arq.registrar_derivado('downsampling', {'n_pontos': 10},
                                    am.downsampling(arq.serie_do_canal('p', 't'), 10), 'p', 't')
        p_fit = {'grau': 3, 'n_pontos': 20}
        fit = arq.registrar_derivado('ajuste_polinomial', p_fit,
                                     am.executar_operacao('ajuste_polinomial', ds.serie, p_fit), 'p', 't', pai=ds.id)
        neto = arq.registrar_derivado('downsampling', {'n_pontos': 5},
                                      am.downsampling(fit.serie, 5), 'p', 't', pai=fit.id)
        irmao = arq.registrar_derivado('downsampling', {'n_pontos': 2},
                                       am.downsampling(ds.serie, 2), 'p', 't', pai=ds.id)
        antigo = fit.serie
        arq.cortar_dados('t', 2, 2.2)      # sobram 3 pontos: o fit de grau 3 precisa de 4
        rel = arq.recalcular_derivado(fit.id)
        self.assertFalse(rel.concluido)
        self.assertEqual([(x.id, x.motivo) for x in rel.pendencias], [(fit.id, 'erro')])
        self.assertIn('grau 3', rel.pendencias[0].mensagem)
        self.assertEqual(rel.recalculados, [ds.id, irmao.id])   # o outro ramo seguiu
        self.assertEqual(rel.aguardando, [neto.id])
        self.assertIs(fit.serie, antigo)                         # resultado antigo fica, com ⚠
        self.assertTrue(arq.derivado_desatualizado(fit.id))
        self.assertTrue(arq.derivado_desatualizado(neto.id))
        # O usuário ajusta o grau no painel e a cadeia continua dali.
        rel2 = arq.recalcular_derivado(fit.id, parametros={'grau': 2, 'n_pontos': 20})
        self.assertTrue(rel2.concluido)
        self.assertEqual(rel2.recalculados, [fit.id, neto.id])
        self.assertEqual(fit.parametros['grau'], 2)
        self.assertFalse(arq.derivado_desatualizado(neto.id))

    def test_filhos_de_pendencia_ficam_aguardando(self):
        arq, mm, fit, ds = self.cadeia()
        arq.sobrescrever_canal_com_calculo('t', arq.df_editado['t'] / 60, 't/60')   # s -> min
        rel = arq.recalcular_derivado(ds.id)
        # A média móvel usa Δx: com X reescrito, pede revisão antes de tudo.
        self.assertEqual([(x.id, x.motivo) for x in rel.pendencias], [(mm.id, 'revisar')])
        self.assertIn('Δx = 0.5', rel.pendencias[0].mensagem)
        self.assertEqual(rel.recalculados, [])
        self.assertEqual(rel.aguardando, [fit.id, ds.id])
        # Revisado (0.5 s -> 0.5/60 min), a cadeia inteira segue.
        rel2 = arq.recalcular_derivado(mm.id, parametros={'n_pontos': 21, 'delta_x': 0.5 / 60})
        self.assertTrue(rel2.concluido)
        self.assertEqual(rel2.recalculados, [mm.id, fit.id, ds.id])
        self.assertAlmostEqual(mm.serie.x[-1], 10 / 60)

    def test_corte_nao_pede_revisao_de_delta_x(self):
        arq, mm, fit, ds = self.cadeia()
        arq.cortar_dados('t', 1, 9)
        self.assertTrue(arq.recalcular_derivado(mm.id).concluido)

    def test_reescrever_y_nao_pede_revisao_de_delta_x(self):
        arq, mm, fit, ds = self.cadeia()
        arq.sobrescrever_canal_com_calculo('p', arq.df_editado['p'] * 2, 'p*2')
        self.assertTrue(arq.recalcular_derivado(mm.id).concluido)

    def test_manter_tira_o_alerta_sem_recalcular(self):
        arq, mm, fit, ds = self.cadeia()
        antes = fit.serie
        arq.cortar_dados('t', 2, 8)
        afetados = arq.manter_derivado(fit.id)
        self.assertEqual(set(afetados), {fit.id, mm.id})
        self.assertIs(fit.serie, antes)
        self.assertFalse(arq.derivado_desatualizado(fit.id))
        self.assertFalse(arq.derivado_desatualizado(mm.id))
        # O irmão não foi mantido: continua com o alerta... pela própria origem.
        self.assertTrue(arq.derivado_desatualizado(ds.id))
        # Manter também aceita um X reescrito: não pede mais revisão de Δx.
        arq.sobrescrever_canal_com_calculo('t', arq.df_editado['t'] / 60, 't/60')
        arq.manter_derivado(mm.id)
        self.assertTrue(arq.recalcular_derivado(mm.id).concluido)

    def test_recalcular_no_em_dia_so_refaz_ele_e_abaixo(self):
        arq, mm, fit, ds = self.cadeia()
        rel = arq.recalcular_derivado(ds.id)
        self.assertEqual(rel.recalculados, [ds.id])

    def test_compativel_com_x(self):
        arq, mm, fit, ds = self.cadeia()
        self.assertTrue(arq.derivado_compativel_com_x(fit.id, 't'))
        self.assertFalse(arq.derivado_compativel_com_x(fit.id, 'q'))



class TestPreview(unittest.TestCase):

    def test_preview_nao_entra_na_arvore(self):
        arq = arquivo_teste()
        pv = arq.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        self.assertIs(arq.preview_amostragem, pv)
        self.assertEqual(len(pv.serie), 10)
        self.assertEqual(len(arq.arvore), 0)
        self.assertEqual((pv.canal_y, pv.eixo_x, pv.pai), ('p', 't', None))

    def test_preview_novo_substitui_e_erro_mantem_o_anterior(self):
        arq = arquivo_teste()
        arq.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        pv2 = arq.gerar_preview_amostragem('downsampling', {'n_pontos': 20}, 'p', 't')
        self.assertIs(arq.preview_amostragem, pv2)
        with self.assertRaises(ValueError):
            arq.gerar_preview_amostragem('media_movel', {'n_pontos': 10, 'delta_x': -1}, 'p', 't')
        self.assertIs(arq.preview_amostragem, pv2)

    def test_preview_de_um_no(self):
        arq = arquivo_teste()
        mm = arq.registrar_derivado('media_movel', {}, am.media_movel(arq.serie_do_canal('p', 't'), 20, 0.3), 'p', 't')
        pv = arq.gerar_preview_amostragem('ajuste_polinomial', {'grau': 2, 'n_pontos': 30}, 'q', 'outro', pai=mm.id)
        self.assertEqual((pv.canal_y, pv.eixo_x, pv.pai), ('p', 't', mm.id))

    def test_ok_registra_o_preview(self):
        arq = arquivo_teste()
        with self.assertRaises(ValueError):
            arq.registrar_preview_amostragem()
        pv = arq.gerar_preview_amostragem('media_movel', {'n_pontos': 20, 'delta_x': 0.3}, 'p', 't')
        no = arq.registrar_preview_amostragem()
        self.assertIsNone(arq.preview_amostragem)
        self.assertIs(no.serie, pv.serie)
        self.assertEqual(no.parametros, {'n_pontos': 20, 'delta_x': 0.3})
        self.assertEqual(no.nome, 'Média móvel p')
        # Preview a partir do nó, e OK: vira filho dele.
        arq.gerar_preview_amostragem('ajuste_polinomial', {'grau': 1, 'n_pontos': 10}, 'p', 't', pai=no.id)
        filho = arq.registrar_preview_amostragem()
        self.assertEqual(filho.pai, no.id)
        self.assertEqual(filho.nome, 'Polynomial Fit Média móvel p')

    def test_limpar_e_corte_tiram_o_preview(self):
        arq = arquivo_teste()
        self.assertFalse(arq.limpar_preview_amostragem())
        arq.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        self.assertTrue(arq.limpar_preview_amostragem())
        self.assertIsNone(arq.preview_amostragem)
        arq.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        arq.cortar_dados('t', 2, 8)
        self.assertIsNone(arq.preview_amostragem)



class TestDuplicataNomeVisibilidade(unittest.TestCase):

    def test_mesma_analise_nao_entra_duas_vezes(self):
        arq = arquivo_teste()
        r = am.media_movel(arq.serie_do_canal('p', 't'), 20, 0.3)
        n1 = arq.registrar_derivado('media_movel', {'n_pontos': 20, 'delta_x': 0.3}, r, 'p', 't')
        with self.assertRaises(DerivadoDuplicado) as ctx:
            arq.registrar_derivado('media_movel', {'n_pontos': 20.0, 'delta_x': 0.30000000001}, r, 'p', 't')
        self.assertIs(ctx.exception.existente, n1)
        self.assertEqual(len(arq.arvore), 1)
        # Mudando qualquer coisa, entra: outro parâmetro, outra origem, outro X, filho.
        arq.registrar_derivado('media_movel', {'n_pontos': 21, 'delta_x': 0.3}, r, 'p', 't')
        arq.registrar_derivado('media_movel', {'n_pontos': 20, 'delta_x': 0.3}, r, 'q', 't')
        arq.registrar_derivado('media_movel', {'n_pontos': 20, 'delta_x': 0.3}, r, 'p', 'u')
        arq.registrar_derivado('media_movel', {'n_pontos': 20, 'delta_x': 0.3}, r, 'p', 't', pai=n1.id)
        self.assertEqual(len(arq.arvore), 5)

    def test_ok_do_mesmo_preview_duas_vezes(self):
        arq = arquivo_teste()
        arq.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        n1 = arq.registrar_preview_amostragem()
        arq.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        with self.assertRaises(DerivadoDuplicado) as ctx:
            arq.registrar_preview_amostragem()
        self.assertIs(ctx.exception.existente, n1)

    def test_nomes_automaticos_repetidos_sao_numerados(self):
        arq = arquivo_teste()
        s = arq.serie_do_canal('p', 't')
        nomes = [arq.registrar_derivado('downsampling', {'n_pontos': n}, am.downsampling(s, n), 'p', 't').nome
                 for n in (5, 10, 20)]
        self.assertEqual(nomes, ['Downsampling p', 'Downsampling p (2)', 'Downsampling p (3)'])

    def test_renomear(self):
        arq = arquivo_teste()
        n1 = arq.registrar_derivado('downsampling', {'n_pontos': 5},
                                    am.downsampling(arq.serie_do_canal('p', 't'), 5), 'p', 't')
        arq.renomear_derivado(n1.id, '  Amostra rápida ')
        self.assertEqual(n1.nome, 'Amostra rápida')
        with self.assertRaises(ValueError):
            arq.renomear_derivado(n1.id, '   ')
        self.assertEqual(n1.nome, 'Amostra rápida')

    def test_sair_da_amostragem_apaga_preview_e_olhos(self):
        arq = arquivo_teste()
        n1 = arq.registrar_derivado('downsampling', {'n_pontos': 5},
                                    am.downsampling(arq.serie_do_canal('p', 't'), 5), 'p', 't')
        self.assertFalse(arq.sair_da_amostragem())            # nada desenhado
        arq.alternar_visibilidade_derivado(n1.id)
        arq.gerar_preview_amostragem('downsampling', {'n_pontos': 9}, 'p', 't')
        self.assertTrue(arq.sair_da_amostragem())
        self.assertIsNone(arq.preview_amostragem)
        self.assertFalse(n1.visivel)

    def test_visibilidade(self):
        arq = arquivo_teste()
        n1 = arq.registrar_derivado('downsampling', {'n_pontos': 5},
                                    am.downsampling(arq.serie_do_canal('p', 't'), 5), 'p', 't')
        self.assertFalse(n1.visivel)
        self.assertTrue(arq.alternar_visibilidade_derivado(n1.id))
        self.assertFalse(arq.alternar_visibilidade_derivado(n1.id))



class TestCanalDerivado(unittest.TestCase):
    """Add: a análise vira um par (x', y') em 'Análises do arquivo'."""

    def base(self):
        arq = arquivo_teste()
        arq.mover_para_eixo_x('t')
        n = arq.registrar_derivado('downsampling', {'n_pontos': 10},
                                   am.downsampling(arq.serie_do_canal('p', 't'), 10), 'p', 't')
        return arq, n

    def test_add_cria_canal_com_x_proprio(self):
        arq, n = self.base()
        c = arq.adicionar_canal_derivado(n.id)
        self.assertEqual((c.rotulo, c.eixo_x, c.canal_raiz, c.no_origem), ('Downsampling p', 't', 'p', n.id))
        self.assertEqual(len(c.serie), 10)
        self.assertNotIn(c.nome, arq.df_editado.columns)      # não entra na tabela
        self.assertIs(arq.canal_da_analise(n.id), c)
        with self.assertRaises(ValueError):                   # uma vez só
            arq.adicionar_canal_derivado(n.id)

    def test_y_so_com_o_mesmo_x(self):
        arq, n = self.base()
        c = arq.adicionar_canal_derivado(n.id)
        arq.mover_derivado_para_y(c.nome)
        self.assertEqual(arq.eixos_y_derivados, [c.nome])
        arq.remover_derivado_do_y(c.nome)
        arq.mover_para_eixo_x('q')
        with self.assertRaises(ValueError) as ctx:
            arq.mover_derivado_para_y(c.nome)
        self.assertIn("X = 't'", str(ctx.exception))
        self.assertEqual(arq.eixos_y_derivados, [])

    def test_acompanha_o_recalcular_e_mostra_o_alerta(self):
        arq, n = self.base()
        c = arq.adicionar_canal_derivado(n.id)
        antiga = c.serie
        arq.cortar_dados('t', 2, 8)
        self.assertTrue(arq.canal_derivado_desatualizado(c.nome))
        self.assertIs(c.serie, antiga)                        # o corte não mexe no canal
        arq.recalcular_derivado(n.id)
        self.assertIs(c.serie, n.serie)
        self.assertFalse(arq.canal_derivado_desatualizado(c.nome))
        self.assertGreaterEqual(c.serie.x[0], 2)

    def test_excluir_analise_tira_do_arquivo_e_excluir_canal_nao_mexe_na_arvore(self):
        arq, n = self.base()
        c = arq.adicionar_canal_derivado(n.id)
        arq.mover_derivado_para_y(c.nome)
        filho = arq.registrar_derivado('downsampling', {'n_pontos': 3},
                                       am.downsampling(n.serie, 3), 'p', 't', pai=n.id)
        cf = arq.adicionar_canal_derivado(filho.id)
        self.assertEqual({x.nome for x in arq.canais_da_cadeia(n.id)}, {c.nome, cf.nome})
        arq.excluir_derivado(n.id)
        self.assertNotIn(c.nome, arq.canais_derivados)        # sai do arquivo junto
        self.assertNotIn(cf.nome, arq.canais_derivados)       # e o da análise que saiu dela
        self.assertEqual(arq.eixos_y_derivados, [])
        n2 = arq.registrar_derivado('downsampling', {'n_pontos': 7},
                                    am.downsampling(arq.serie_do_canal('p', 't'), 7), 'p', 't')
        c2 = arq.adicionar_canal_derivado(n2.id)
        arq.excluir_canal_derivado(c2.nome)
        self.assertIn(n2.id, arq.arvore)
        self.assertIsNone(arq.canal_da_analise(n2.id))
        arq.adicionar_canal_derivado(n2.id)                   # pode virar canal de novo

    def test_renomear_canal(self):
        arq, n = self.base()
        c = arq.adicionar_canal_derivado(n.id)
        arq.renomear_canal_derivado(c.nome, ' Amostra ')
        self.assertEqual(c.rotulo, 'Amostra')
        self.assertEqual(n.nome, 'Downsampling p')            # a análise não muda
        with self.assertRaises(ValueError):
            arq.renomear_canal_derivado(c.nome, '')



class TestCalculadoraComAnalises(unittest.TestCase):
    """4.7: a calculadora opera sobre pares (x', y') com o mesmo x'."""

    def base(self):
        from src.gui.estado import EstadoApp
        estado = EstadoApp()
        arq = arquivo_teste()
        estado.arquivos['a.csv'] = arq
        arq.mover_para_eixo_x('t')
        s_p, s_q = arq.serie_do_canal('p', 't'), arq.serie_do_canal('q', 't')
        mp = arq.registrar_derivado('media_movel', {'n_pontos': 11, 'delta_x': 0.5},
                                    am.media_movel(s_p, 11, 0.5), 'p', 't')
        mq = arq.registrar_derivado('media_movel', {'n_pontos': 11, 'delta_x': 0.5},
                                    am.media_movel(s_q, 11, 0.5), 'q', 't')
        dp = arq.registrar_derivado('downsampling', {'n_pontos': 7}, am.downsampling(s_p, 7), 'p', 't')
        cp, cq, cd = (arq.adicionar_canal_derivado(n.id) for n in (mp, mq, dp))
        return estado, arq, cp, cq, cd

    def test_pares_com_o_mesmo_x_se_combinam(self):
        from src.core.operations.calculadora import avaliar_calculo
        estado, arq, cp, cq, cd = self.base()
        r = avaliar_calculo(f"der[{cp.nome!r}]-der[{cq.nome!r}]*2", arq, estado)
        self.assertEqual(r.analise, cp.nome)
        np.testing.assert_allclose(r.valores.to_numpy(), cp.serie.y - 2 * cq.serie.y)
        # x' do próprio par e funções
        r = avaliar_calculo(f"derx[{cp.nome!r}]/60", arq, estado)
        np.testing.assert_allclose(r.valores.to_numpy(), cp.serie.x / 60)
        r = avaliar_calculo(f"Maximo(der[{cp.nome!r}])", arq, estado)
        self.assertEqual(len(r.valores), 11)
        self.assertTrue((r.valores == cp.serie.y.max()).all())
        r = avaliar_calculo(f"Derivada(derx[{cp.nome!r}])", arq, estado)   # dx/dx = 1 no x' dele
        np.testing.assert_allclose(r.valores.to_numpy(), 1.0)
        r = avaliar_calculo("2+3", arq, estado)                             # sem dado: tabela, como antes
        self.assertIsNone(r.analise)
        self.assertEqual(len(r.valores), len(arq.df_editado))

    def test_misturas_bloqueadas(self):
        from src.core.operations.calculadora import avaliar_calculo, avaliar_expressao_calculadora
        estado, arq, cp, cq, cd = self.base()
        with self.assertRaisesRegex(ValueError, 'misturar'):
            avaliar_calculo(f"der[{cp.nome!r}]+col['p']", arq, estado)
        with self.assertRaisesRegex(ValueError, "mesmo x'"):
            avaliar_calculo(f"der[{cp.nome!r}]+der[{cd.nome!r}]", arq, estado)
        with self.assertRaisesRegex(ValueError, 'não cabe'):
            avaliar_expressao_calculadora(f"der[{cp.nome!r}]*2", arq, estado)
        with self.assertRaisesRegex(ValueError, 'não existe mais'):
            avaliar_calculo("der['analise_99']*2", arq, estado)

    def test_nova_analise_calculada(self):
        estado, arq, cp, cq, cd = self.base()
        novo = arq.adicionar_canal_derivado_calculado('Diferença', cp.serie.x, cp.serie.y - cq.serie.y,
                                                      cp.eixo_x, cp.canal_raiz, 'der-der')
        self.assertFalse(novo.vinculado)
        self.assertEqual(novo.formula, 'der-der')
        np.testing.assert_array_equal(novo.serie.x, cp.serie.x)

    def test_editar_desvincula(self):
        estado, arq, cp, cq, cd = self.base()
        no_id = cp.no_origem
        arq.sobrescrever_canal_derivado(cp.nome, 'y', cp.serie.y * 10, 'der*10')
        self.assertFalse(cp.vinculado)
        self.assertFalse(cp.x_editado)
        arq.cortar_dados('t', 2, 8)
        arq.recalcular_derivado(no_id)                        # o Recalcular não apaga a edição
        self.assertEqual(len(cp.serie), 11)
        self.assertFalse(arq.canal_derivado_desatualizado(cp.nome))
        arq.sobrescrever_canal_derivado(cq.nome, 'x', cq.serie.x / 60, 'derx/60')
        self.assertTrue(cq.x_editado)
        with self.assertRaises(ValueError):                   # tamanho errado
            arq.sobrescrever_canal_derivado(cd.nome, 'y', [1, 2, 3], 'x')
        # a análise de origem pode virar canal de novo
        arq.adicionar_canal_derivado(no_id)



class TestAnaliseCalculada(unittest.TestCase):
    """Calculadora sobre análises da árvore: nó com várias origens (A + B)."""

    def base(self):
        from src.gui.estado import EstadoApp
        estado = EstadoApp()
        arq = arquivo_teste()
        estado.arquivos['a.csv'] = arq
        arq.mover_para_eixo_x('t')
        p = {'n_pontos': 11, 'delta_x': 0.5}
        a = arq.registrar_derivado('media_movel', p, am.media_movel(arq.serie_do_canal('p', 't'), 11, 0.5), 'p', 't')
        b = arq.registrar_derivado('media_movel', p, am.media_movel(arq.serie_do_canal('q', 't'), 11, 0.5), 'q', 't')
        ca, cb = arq.adicionar_canal_derivado(a.id), arq.adicionar_canal_derivado(b.id)
        codigo = f"der[{ca.nome!r}]+der[{cb.nome!r}]"
        refs = arq.origens_da_expressao(codigo)
        c = arq.registrar_analise_calculada('Soma', codigo, 'y′ A + y′ B', refs,
                                            a.serie.x, a.serie.y + b.serie.y)
        return estado, arq, a, b, c, codigo, refs

    def test_no_com_duas_origens(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        self.assertEqual(c.pais, [a.id, b.id])
        self.assertEqual(c.operacao, 'calculadora')
        self.assertIn(c, arq.arvore.filhos(a.id))
        self.assertIn(c, arq.arvore.filhos(b.id))
        self.assertIn(c, arq.arvore.descendentes(b.id))
        self.assertEqual({n.id for n in arq.arvore.ancestrais(c.id)}, {c.id, a.id, b.id})
        with self.assertRaises(DerivadoDuplicado):
            arq.registrar_analise_calculada('Soma', codigo, '', refs, a.serie.x, a.serie.y)

    def test_origem_nao_ligada_nao_entra_na_arvore(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        solta = arq.adicionar_canal_derivado_calculado('Solta', a.serie.x, a.serie.y, 't', 'p', 'x')
        self.assertIsNone(arq.origens_da_expressao(f"der[{solta.nome!r}]*2"))

    def test_serve_de_origem_pra_nova_analise(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        pv = arq.gerar_preview_amostragem('downsampling', {'n_pontos': 5}, 'x', 'x', pai=c.id)
        self.assertEqual(len(pv.serie), 5)
        filho = arq.registrar_preview_amostragem()
        self.assertEqual(filho.pai, c.id)

    def test_excluir_uma_origem_leva_a_calculada(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        removidos = arq.excluir_derivado(b.id)
        self.assertEqual(set(removidos), {b.id, c.id})
        self.assertIn(a.id, arq.arvore)

    def test_recalcular_refaz_a_conta_depois_das_duas_origens(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        arq.cortar_dados('t', 2, 8)
        self.assertTrue(arq.derivado_desatualizado(c.id))
        rel = arq.recalcular_derivado(c.id)
        self.assertTrue(rel.concluido, rel.pendencias)
        self.assertEqual(rel.recalculados, [a.id, b.id, c.id])
        np.testing.assert_allclose(c.serie.y, a.serie.y + b.serie.y)
        self.assertAlmostEqual(c.serie.x[0], 2)
        self.assertFalse(arq.derivado_desatualizado(c.id))

    def test_recalcular_uma_origem_so_deixa_a_calculada_aguardando(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        arq.cortar_dados('t', 2, 8)
        rel = arq.recalcular_derivado(a.id)
        self.assertEqual(rel.recalculados, [a.id])
        self.assertEqual(rel.aguardando, [c.id])          # B ainda está desatualizada
        rel = arq.recalcular_derivado(b.id)
        self.assertEqual(rel.recalculados, [b.id, c.id])
        np.testing.assert_allclose(c.serie.y, a.serie.y + b.serie.y)

    def test_origens_com_x_diferente_param_o_recalcular(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        arq.cortar_dados('t', 2, 8)
        arq.recalcular_derivado(a.id, parametros={'n_pontos': 7, 'delta_x': 0.5})   # A muda de pontos
        rel = arq.recalcular_derivado(b.id)
        self.assertEqual([(p.id, p.motivo) for p in rel.pendencias], [(c.id, 'erro')])
        self.assertIn("mesmo x'", rel.pendencias[0].mensagem)

    def test_canal_da_calculada_acompanha(self):
        estado, arq, a, b, c, codigo, refs = self.base()
        canal = arq.adicionar_canal_derivado(c.id)
        arq.cortar_dados('t', 2, 8)
        arq.recalcular_derivado(c.id)
        self.assertIs(canal.serie, c.serie)


if __name__ == '__main__':
    unittest.main()
