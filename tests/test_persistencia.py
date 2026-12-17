"""
Testes de salvar e reabrir um arquivo (Fase 6, 6.1): src/core/persistencia.py.

Rodar da raiz: python3 -m unittest tests.test_persistencia
"""
import json
import os
import shutil
import tempfile
import unittest
from dataclasses import fields
from unittest import mock

import numpy as np
import pandas as pd

from src.core import persistencia as ps
from src.core.arquivo import EIXO_COMUM, Arquivo, Canal, PreferenciasGrafico
from src.core.bloco import Bloco
from src.core.derivados import CanalDerivado, NoDerivado
from src.core.extractor import carregar_dados
from src.core.fusao import EscolhaFusao, Sincronia, fundir
from src.core.plotting.plotter import construir_figura_serie_temporal
from src.gui.estado import EstadoApp


def ensaio(nome='ensaio1.csv', n=201, fator=1.0):
    t = np.linspace(0, 10, n)
    df = pd.DataFrame({'t': t, 'p': fator * np.sin(t), 'temp': 20 + t, 'Hora': ['08:00'] * n})
    arq = Arquivo.criar_de_leitura(nome, df, ['um aviso'], {'encoding': 'utf-8', 'colunas_nao_numericas': ['Hora']})
    arq.mover_para_eixo_x('t')
    arq.mover_para_eixo_y('p')
    return arq


def aplicar(arq, operacao, parametros, pai=None, adicionar=True):
    arq.gerar_preview_amostragem(operacao, parametros, 'p', 't', pai=pai)
    no = arq.registrar_preview_amostragem()
    return no, arq.adicionar_canal_derivado(no.id) if adicionar else None


def ensaio_completo(nome='ensaio1.csv', fator=1.0):
    """Um arquivo com um pouco de tudo que o usuário pode fazer nele."""
    a = ensaio(nome, fator=fator)
    a.adicionar_canal_calculado('Potência (W)', a.df_editado['p'] * 2, "col['p']*2")
    media, canal = aplicar(a, 'media_movel', {'n_pontos': 20, 'delta_x': 0.5})
    aplicar(a, 'ajuste_polinomial', {'grau': 2, 'n_pontos': 30}, pai=media.id)
    aplicar(a, 'media_curvas', {'delta_x': 0.5, 'origens': [['canal', 'p'], ['canal', 'temp']]})
    a.mover_derivado_para_y(canal.nome)
    a.renomear_canal('temp', 'Temperatura')
    a.excluir_canal('temp')
    p = a.preferencias
    p.titulo.texto, p.limite_x.minimo, p.grid, p.cor_fundo = 'Ensaio', 1.5, False, '#eeeeee'
    p.ticks_y.divisoes['numero'] = 9
    p.preferencias_do_canal('p').cor = '#ff0000'
    return a


def figura(arq):
    estado = EstadoApp()
    estado.arquivos[arq.nome] = arq
    return construir_figura_serie_temporal(estado, arq.nome).to_json()


class CasoComPasta(unittest.TestCase):

    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.pasta, ignore_errors=True)

    def ida_e_volta(self, arq):
        ps.salvar_arquivo(arq, self.pasta)
        return ps.abrir_arquivo(self.pasta)

    def tabelas(self):
        return set(os.listdir(os.path.join(self.pasta, ps.PASTA_TABELAS)))

    def conferir_iguais(self, a, b):
        """Compara campo a campo: um campo esquecido na gravação aparece aqui."""
        fora = ps.NAO_SALVOS[Arquivo] | {'blocos', 'arvore', 'canais_derivados'}
        for f in fields(Arquivo):
            if f.name not in fora:
                self.assertEqual(getattr(a, f.name), getattr(b, f.name), f.name)
        self.assertEqual(list(a.canais), list(b.canais))
        self.assertEqual(len(a.blocos), len(b.blocos))
        for ba, bb in zip(a.blocos, b.blocos):
            for f in fields(Bloco):
                va, vb = getattr(ba, f.name), getattr(bb, f.name)
                if isinstance(va, pd.DataFrame):
                    pd.testing.assert_frame_equal(va, vb, check_exact=True)
                else:
                    self.assertEqual(va, vb, f.name)
        self.assertEqual(a.arvore.proximo_id, b.arvore.proximo_id)
        self.conferir_com_serie(NoDerivado, list(a.arvore), list(b.arvore))
        self.conferir_com_serie(CanalDerivado, list(a.canais_derivados.values()), list(b.canais_derivados.values()))
        self.assertEqual(figura(a), figura(b))

    def conferir_com_serie(self, classe, la, lb):
        self.assertEqual(len(la), len(lb))
        for a, b in zip(la, lb):
            for f in fields(classe):
                if f.name in ps.NAO_SALVOS.get(classe, ()):
                    continue
                va, vb = getattr(a, f.name), getattr(b, f.name)
                if f.name == 'serie':
                    for c in ps.COLUNAS_SERIE:
                        np.testing.assert_array_equal(getattr(va, c), getattr(vb, c))
                else:
                    self.assertEqual(va, vb, f.name)


class TestIdaEVolta(CasoComPasta):

    def test_arquivo_recem_carregado(self):
        a = ensaio()
        self.conferir_iguais(a, self.ida_e_volta(a))

    def test_arquivo_com_tudo(self):
        a = ensaio_completo()
        self.conferir_iguais(a, self.ida_e_volta(a))

    def test_corte_guarda_original_e_editado(self):
        a = ensaio()
        a.cortar_dados('t', 2, 5)
        b = self.ida_e_volta(a)
        self.conferir_iguais(a, b)
        self.assertEqual(len(b.df_original), 201)
        self.assertLess(len(b.df_editado), 201)

    def test_indice_implicito(self):
        a = Arquivo.criar_de_leitura('um.txt', pd.DataFrame({'v': [1.0, 2.0, np.nan]}))
        b = self.ida_e_volta(a)
        self.conferir_iguais(a, b)
        self.assertEqual(b.indice_implicito, a.indice_implicito)

    def test_fundido_concatenado_e_sincronizado(self):
        a, b = ensaio_completo(), ensaio('ensaio2.csv', 51, fator=2)
        analise = next(iter(a.canais_derivados))
        escolhas = [EscolhaFusao(a, colunas=['p'], analises=[analise]), EscolhaFusao(b, colunas=['p', 'temp'])]
        grade = Sincronia(base='ensaio1.csv')
        for sincronia in (None, grade):
            with self.subTest(sincronia=sincronia):
                d = fundir('D', escolhas, sincronia=sincronia)
                for coluna in [c for c in d.colunas_visiveis() if c != EIXO_COMUM][:3]:
                    d.mover_para_eixo_y(coluna)
                d.cortar_dados(EIXO_COMUM, 1, 4)
                volta = self.ida_e_volta(d)
                self.conferir_iguais(d, volta)
                self.assertTrue(volta.fundido)

    def test_arquivos_lidos_do_disco(self):
        textos = {
            'virgula.txt': 'Data;Hora;P1;P2\n01/02/2026;08:00:00;1,5;2\n01/02/2026;08:00:01;1,6;\n'
                           '01/02/2026;08:00:02;1,7;4\n',
            'texto.csv': 'x,y,obs\n1,2,ok\n2,3,\n3,4,12\n4,5,falha é\n',
        }
        for nome, texto in textos.items():
            with self.subTest(nome):
                caminho = os.path.join(self.pasta, nome)
                with open(caminho, 'w', encoding='utf-8') as f:
                    f.write(texto)
                with mock.patch('builtins.print'):
                    a = Arquivo.criar_de_leitura(nome, *carregar_dados(caminho))
                self.conferir_iguais(a, self.ida_e_volta(a))


class TestContinuarTrabalhando(CasoComPasta):

    def test_desatualizado_e_recalcular(self):
        a = ensaio_completo()
        a.cortar_dados('t', 1, 9)
        b = self.ida_e_volta(a)
        primeiro = next(iter(b.arvore)).id
        self.assertTrue(b.derivado_desatualizado(primeiro))
        for arq in (a, b):
            self.assertTrue(arq.recalcular_derivado(primeiro).concluido)
        self.assertFalse(b.derivado_desatualizado(primeiro))
        self.conferir_iguais(a, b)

    def test_analise_da_calculadora_recalcula(self):
        a = ensaio()
        c1 = aplicar(a, 'media_movel', {'n_pontos': 10, 'delta_x': 1.0})[1]
        codigo = f"der['{c1.nome}']*2"
        refs = a.origens_da_expressao(codigo)
        no = a.registrar_analise_calculada('dobro', codigo, 'dobro', refs, c1.serie.x, c1.serie.y * 2)
        a.cortar_dados('t', 1, 9)
        b = self.ida_e_volta(a)
        b.recalcular_derivado(no.id)
        np.testing.assert_allclose(b.arvore.no(no.id).serie.y, b.canais_derivados[c1.nome].serie.y * 2)

    def test_analise_repetida_continua_bloqueada(self):
        b = self.ida_e_volta(ensaio_completo())
        for operacao, parametros in (('media_movel', {'n_pontos': 20, 'delta_x': 0.5}),
                                     ('media_curvas', {'delta_x': 0.5, 'origens': [['canal', 'p'], ['canal', 'temp']]})):
            b.gerar_preview_amostragem(operacao, parametros, 'p', 't')
            with self.assertRaises(ValueError):
                b.registrar_preview_amostragem()

    def test_numero_de_analise_excluida_nao_volta(self):
        a = ensaio()
        no, _ = aplicar(a, 'downsampling', {'n_pontos': 10})
        a.excluir_derivado(no.id)
        b = self.ida_e_volta(a)
        self.assertNotEqual(aplicar(b, 'downsampling', {'n_pontos': 10})[0].id, no.id)

    def test_estado_de_tela_nao_volta(self):
        a = ensaio()
        no, _ = aplicar(a, 'downsampling', {'n_pontos': 10})
        a.alternar_visibilidade_derivado(no.id)
        a.gerar_preview_amostragem('downsampling', {'n_pontos': 20}, 'p', 't')
        a.figura = object()
        b = self.ida_e_volta(a)
        self.assertFalse(b.grafico_gerado)
        self.assertTrue(b.reabrir_grafico)           # estava aberto: quem abre redesenha
        self.assertIsNone(b.preview_amostragem)
        self.assertFalse(b.arvore.no(no.id).visivel)


class TestMemoria(CasoComPasta):
    """Salvar a cada clique: rápido quando nada mudou, e sem perder nada."""

    def salvar(self, arq, memoria):
        with mock.patch.object(pd.DataFrame, 'to_parquet', autospec=True,
                               side_effect=pd.DataFrame.to_parquet) as converter:
            mudou = ps.salvar_arquivo(arq, self.pasta, memoria)
        return mudou, converter.call_count

    def test_sem_mudanca_nao_converte_nem_grava(self):
        a, memoria = ensaio_completo(), ps.Memoria()
        self.assertTrue(self.salvar(a, memoria)[0])
        self.assertEqual(self.salvar(a, memoria), (False, 0))
        a.preferencias.grid = True
        self.assertEqual(self.salvar(a, memoria), (True, 0))

    def test_reabrir_nao_conta_como_mudanca(self):
        ps.salvar_arquivo(ensaio_completo(), self.pasta)
        self.assertFalse(ps.salvar_arquivo(ps.abrir_arquivo(self.pasta), self.pasta))

    def test_toda_mudanca_de_dados_e_percebida(self):
        a, memoria = ensaio_completo(), ps.Memoria()
        self.salvar(a, memoria)
        canal = next(iter(a.canais_derivados.values()))
        mudancas = {
            'coluna nova': lambda: a.adicionar_canal_calculado('nova', a.df_editado['p'] + 1, 'p+1'),
            'sobrescrever': lambda: a.sobrescrever_canal_com_calculo('p', a.df_editado['p'] * 3, 'p*3'),
            'cortar': lambda: a.cortar_dados('t', 1, 9),
            'recalcular': lambda: a.recalcular_derivado(next(iter(a.arvore)).id),
            'análise editada': lambda: a.sobrescrever_canal_derivado(canal.nome, 'y', canal.serie.y * 2, 'y*2'),
        }
        for nome, mudar in mudancas.items():
            with self.subTest(nome):
                mudar()
                mudou, convertidas = self.salvar(a, memoria)
                self.assertTrue(mudou)
                self.assertGreater(convertidas, 0)
                self.conferir_iguais(a, ps.abrir_arquivo(self.pasta))

    def test_tabela_que_sumiu_do_disco_e_regravada(self):
        a, memoria = ensaio(), ps.Memoria()
        self.salvar(a, memoria)
        shutil.rmtree(os.path.join(self.pasta, ps.PASTA_TABELAS))
        self.salvar(a, memoria)
        self.conferir_iguais(a, ps.abrir_arquivo(self.pasta))


class TestDisco(CasoComPasta):

    def test_mudar_estilo_nao_regrava_dados(self):
        a = ensaio_completo()
        ps.salvar_arquivo(a, self.pasta)
        antes = self.tabelas()
        a.preferencias.preferencias_do_canal('p').cor = '#00ff00'
        with mock.patch.object(ps, 'gravar_com_seguranca', wraps=ps.gravar_com_seguranca) as gravar:
            ps.salvar_arquivo(a, self.pasta)
        self.assertEqual([os.path.basename(c.args[0]) for c in gravar.call_args_list], [ps.NOME_ESTADO])
        self.assertEqual(self.tabelas(), antes)

    def test_tabelas_sem_uso_saem(self):
        a = ensaio()
        ps.salvar_arquivo(a, self.pasta)
        self.assertEqual(len(self.tabelas()), 1)          # original e editado iguais
        a.cortar_dados('t', 2, 8)
        ps.salvar_arquivo(a, self.pasta)
        a.cortar_dados('t', 3, 7)
        ps.salvar_arquivo(a, self.pasta)
        self.assertEqual(len(self.tabelas()), 2)

    def test_queda_no_meio_mantem_a_versao_anterior(self):
        a = ensaio()
        ps.salvar_arquivo(a, self.pasta)
        a.cortar_dados('t', 2, 8)
        original = ps.gravar_com_seguranca

        def falhar_no_estado(caminho, conteudo):
            if caminho.endswith(ps.NOME_ESTADO):
                raise OSError('disco cheio')
            original(caminho, conteudo)
        with mock.patch.object(ps, 'gravar_com_seguranca', falhar_no_estado), self.assertRaises(OSError):
            ps.salvar_arquivo(a, self.pasta)
        self.assertEqual(len(ps.abrir_arquivo(self.pasta).df_editado), 201)

    def test_campo_novo_usa_o_padrao_e_campo_desconhecido_e_ignorado(self):
        ps.salvar_arquivo(ensaio(), self.pasta)
        self.mudar_estado(lambda e: (e['preferencias'].pop('grid'), e['canais'][0].pop('formula'),
                                     e.update(campo_do_futuro=1)))
        b = ps.abrir_arquivo(self.pasta)
        self.assertEqual(b.preferencias.grid, PreferenciasGrafico().grid)
        self.assertIsNone(b.canais['t'].formula)

    def mudar_estado(self, mudar):
        caminho = os.path.join(self.pasta, ps.NOME_ESTADO)
        with open(caminho, encoding='utf-8') as f:
            estado = json.load(f)
        mudar(estado)
        with open(caminho, 'w', encoding='utf-8') as f:
            json.dump(estado, f)

    def test_erros_ao_abrir(self):
        with self.assertRaisesRegex(ps.ErroAoAbrir, 'nenhum arquivo salvo'):
            ps.abrir_arquivo(self.pasta)

        ps.salvar_arquivo(ensaio(), self.pasta)
        self.mudar_estado(lambda e: e.update(versao_formato=ps.VERSAO_FORMATO + 1))
        with self.assertRaisesRegex(ps.ErroAoAbrir, 'versão mais nova'):
            ps.abrir_arquivo(self.pasta)

        ps.salvar_arquivo(ensaio(), self.pasta)
        tabela = os.path.join(self.pasta, ps.PASTA_TABELAS, next(iter(self.tabelas())))
        with open(tabela, 'wb') as f:
            f.write(b'lixo')
        with self.assertRaisesRegex(ps.ErroAoAbrir, 'danificados'):
            ps.abrir_arquivo(self.pasta)
        os.remove(tabela)
        with self.assertRaisesRegex(ps.ErroAoAbrir, 'Faltam dados'):
            ps.abrir_arquivo(self.pasta)

        with open(os.path.join(self.pasta, ps.NOME_ESTADO), 'w') as f:
            f.write('{"nome": ')
        with self.assertRaisesRegex(ps.ErroAoAbrir, 'danificado'):
            ps.abrir_arquivo(self.pasta)


class TestValoresSimples(unittest.TestCase):

    def test_tipos_voltam_iguais(self):
        valor = {'t': (1, 'a'), 'c': {'b', 'a'}, 'l': [1.5, None, True], 'n': np.float64(2.5), 'd': {'x': (1,)}}
        volta = ps._de_json(json.loads(json.dumps(ps._para_json(valor))))
        self.assertEqual(volta, valor)
        self.assertIsInstance(volta['t'], tuple)
        vetor = ps._de_json(json.loads(json.dumps(ps._para_json(np.array([1, 2])))))
        np.testing.assert_array_equal(vetor, [1, 2])

    def test_tipo_desconhecido_falha_ao_salvar(self):
        for valor in (object(), {1: 'a'}, Canal('a', 'a')):
            with self.assertRaises(TypeError):
                ps._para_json(valor)


if __name__ == '__main__':
    unittest.main()
