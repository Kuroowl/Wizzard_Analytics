"""
Testes do Salvar gráfico (Fase 6, 6.6): src/core/grafico_salvo.py.

Rodar da raiz: python3 -m unittest tests.test_grafico_salvo
"""
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from src.core.grafico_salvo import copia_do_grafico
from src.core.plotting.plotter import construir_figura_serie_temporal
from src.core.projeto import DONO_LOCAL, TIPO_GRAFICO, Repositorio
from src.gui.estado import EstadoApp


def tabela(n=20000):
    t = np.linspace(0, 100, n)
    return pd.DataFrame({'t': t, 'p': np.sin(t), 'q': np.cos(t), 'r': t})


class TestGraficoSalvo(unittest.TestCase):

    def setUp(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        self.projeto = Repositorio(raiz).criar_projeto(DONO_LOCAL, 'A')
        self.e = EstadoApp(self.projeto)
        self.e.adicionar_arquivo('ensaio1.csv', tabela())
        a = self.a = self.e.arquivos['ensaio1.csv']
        a.mover_para_eixo_x('t')
        a.mover_para_eixo_y('p')
        a.mover_para_eixo_y('q')
        a.gerar_preview_amostragem('media_movel', {'n_pontos': 50, 'delta_x': 2.0}, 'p', 't')
        canal = a.adicionar_canal_derivado(a.registrar_preview_amostragem().id)
        a.mover_derivado_para_y(canal.nome)
        a.gerar_preview_amostragem('downsampling', {'n_pontos': 10}, 'p', 't')
        a.adicionar_canal_derivado(a.registrar_preview_amostragem().id)        # fora do gráfico
        a.preferencias.titulo.texto = 'Ensaio'
        a.preferencias.preferencias_do_canal('p').cor = '#ff0000'
        a.figura = construir_figura_serie_temporal(self.e, 'ensaio1.csv')

    def figura(self, nome):
        return construir_figura_serie_temporal(self.e, nome).to_dict()

    def test_salva_debaixo_do_arquivo_e_abre_igual(self):
        antes = self.figura('ensaio1.csv')
        info = self.e.salvar_grafico('ensaio1.csv')
        self.assertEqual((info.nome, info.tipo, info.pai_id, info.vinculado),
                         ('Gráfico ensaio1', TIPO_GRAFICO, self.e.id_da_aba('ensaio1.csv'), False))
        aba = self.e.abrir_do_projeto(info.id)
        grafico = self.e.arquivos[aba]
        self.assertTrue(grafico.grafico_gerado)
        depois = self.figura(aba)
        self.assertEqual(antes['data'], depois['data'])
        self.assertEqual(antes['layout']['title'], depois['layout']['title'])
        self.assertEqual(len(grafico.canais_derivados), 1)                    # só a que estava no gráfico
        self.assertEqual(len(grafico.arvore), 0)
        self.assertEqual(len(grafico.df_editado), 20000)                      # todos os pontos

    def test_e_uma_copia(self):
        info = self.e.salvar_grafico('ensaio1.csv')
        self.a.cortar_dados('t', 10, 20)
        self.a.preferencias.preferencias_do_canal('p').cor = '#00ff00'
        self.e.salvar()
        grafico = self.projeto.abrir(info.id)
        self.assertEqual(len(grafico.df_editado), 20000)
        self.assertEqual(grafico.preferencias.preferencias_do_canal('p').cor, '#ff0000')

    def test_nomes_numerados_e_grafico_de_grafico(self):
        self.e.salvar_grafico('ensaio1.csv')
        segundo = self.e.salvar_grafico('ensaio1.csv')
        self.assertEqual(segundo.nome, 'Gráfico ensaio1 (2)')
        aba = self.e.abrir_do_projeto(segundo.id)
        self.assertEqual(self.e.salvar_grafico(aba).pai_id, segundo.id)

    def test_sem_grafico_nao_salva(self):
        self.a.figura = None
        with self.assertRaises(ValueError):
            copia_do_grafico(self.a, 'x')

    def test_de_um_arquivo_vinculado_sai_independente(self):
        canal = next(iter(self.a.canais_derivados))
        nome = self.e.guardar_analise('ensaio1.csv', canal)
        filha = self.e.arquivos[self.e.abrir_do_projeto(next(i.id for i in self.projeto.arquivos() if i.nome == nome))]
        copia = copia_do_grafico(filha, 'g')
        self.assertIsNone(copia.vinculo)
        copia.cortar_dados(copia.eixo_x_manual, 10, 20)

    def test_excluir_o_arquivo_leva_o_grafico(self):
        info = self.e.salvar_grafico('ensaio1.csv')
        self.e.excluir_do_projeto(self.e.id_da_aba('ensaio1.csv'))
        [item] = self.projeto.lixeira()
        self.assertEqual(item.n_dependentes, 1)
        self.e.restaurar_do_projeto(item.arquivo.id)
        self.assertEqual(self.projeto.arquivo_info(info.id).pai_id, item.arquivo.id)


if __name__ == '__main__':
    unittest.main()
