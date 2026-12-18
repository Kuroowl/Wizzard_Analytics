"""
Testes do Exportar (Fase 6, 6.7): src/core/exportar.py e o .zip do
projeto na tela de projetos.

Rodar da raiz: python3 -m unittest tests.test_exportar
"""
import io
import shutil
import tempfile
import unittest
import zipfile

import numpy as np
import pandas as pd

from src.core import exportar as ex
from src.core.arquivo import Arquivo
from src.core.fusao import EscolhaFusao, fundir
from src.core.projeto import DONO_LOCAL, Repositorio
from src.gui.app import criar_app
from src.gui.estado import EstadoApp
from src.gui.sessoes import Sessoes

ORIGINAL = 'tempo;pressão\r\n0;1,5\r\n1;1,6\r\n2;1,7\r\n3;1,8\r\n'.encode('cp1252')
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 30


def tabela(n=5):
    t = np.arange(float(n))
    return pd.DataFrame({'t': t, 'p': t * 1.5, 'q': t})


def ler(conteudo, formato):
    _, separador, decimal, codificacao = ex.FORMATOS[formato]
    return pd.read_csv(io.StringIO(conteudo.decode(codificacao)), sep=separador, decimal=decimal)


class Caso(unittest.TestCase):

    def setUp(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        self.repo = Repositorio(raiz)
        self.projeto = self.repo.criar_projeto(DONO_LOCAL, 'Bancada: ensaio/1')
        self.e = EstadoApp(self.projeto)
        self.e.adicionar_arquivo('ensaio1.csv', tabela(), original=ORIGINAL)
        a = self.a = self.e.arquivos['ensaio1.csv']
        a.renomear_canal('p', 'Pressão (bar)')
        a.adicionar_canal_calculado('dobro', a.df_editado['p'] * 2, "col['p']*2")
        a.excluir_canal('q')
        a.cortar_dados('t', 1, 3)
        a.mover_para_eixo_x('t')
        a.mover_para_eixo_y('p')
        a.gerar_preview_amostragem('downsampling', {'n_pontos': 2}, 'p', 't')
        canal = a.adicionar_canal_derivado(a.registrar_preview_amostragem().id)
        self.analise = self.e.guardar_analise('ensaio1.csv', canal.nome)
        self.imagem = self.e.salvar_imagem('ensaio1.csv', 'Fig.png', PNG).nome
        self.e.salvar()

    def id(self, nome):
        return next(i.id for i in self.projeto.arquivos() if i.nome == nome)

    def exportar(self, nomes, versoes=(ex.MODIFICADO,), formato=ex.CSV):
        return ex.exportar_selecao(self.projeto, [self.id(n) for n in nomes], list(versoes), formato,
                                   lambda i: self.e._arquivo(i)[0])


class TestTabela(Caso):

    def test_como_no_app(self):
        tabela_ = ex.tabela_exportada(self.a)
        self.assertEqual(list(tabela_.columns), ['t', 'Pressão (bar)', 'dobro'])
        self.assertEqual(list(tabela_['t']), [1, 2, 3])
        self.assertEqual(list(tabela_['dobro']), [3, 6, 9])

    def test_formatos(self):
        for formato in ex.FORMATOS:
            with self.subTest(formato):
                nome, conteudo = self.exportar(['ensaio1.csv'], formato=formato)
                self.assertEqual(nome, 'ensaio1' + ex.FORMATOS[formato][0])
                pd.testing.assert_frame_equal(ler(conteudo, formato), ex.tabela_exportada(self.a),
                                              check_dtype=False)
        self.assertIn(b';1,5;', self.exportar(['ensaio1.csv'], formato=ex.CSV_EXCEL)[1].replace(b'\r\n', b';'))

    def test_fundido_lado_a_lado(self):
        outro = Arquivo.criar_de_leitura('b.csv', tabela(8))
        d = fundir('D', [EscolhaFusao(self.a, colunas=['p'], eixo_x='t'), EscolhaFusao(outro, colunas=['p'], eixo_x='t')])
        tabela_ = ex.tabela_exportada(d)
        self.assertEqual(len(tabela_), 8)
        self.assertEqual(tabela_.iloc[:, :2].dropna().shape[0], 3)


class TestSelecao(Caso):

    def test_um_arquivo_baixa_direto(self):
        self.assertEqual(self.exportar(['ensaio1.csv'], [ex.ORIGINAL]), ('ensaio1.csv', ORIGINAL))
        self.assertEqual(self.exportar([self.imagem]), ('Fig.png', PNG))

    def test_varios_num_zip(self):
        nome, conteudo = self.exportar(['ensaio1.csv', self.analise, self.imagem], [ex.MODIFICADO, ex.ORIGINAL], ex.TXT)
        self.assertEqual(nome, 'Bancada_ ensaio_1 - exportação.zip')
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            self.assertEqual(sorted(z.namelist()), sorted(['ensaio1.txt', 'originais/ensaio1.csv', 'Fig.png',
                                                           'Downsampling Pressão (bar) (ensaio1).txt']))
            self.assertEqual(z.read('originais/ensaio1.csv'), ORIGINAL)

    def test_sem_nada_para_exportar(self):
        with self.assertRaisesRegex(ValueError, 'original'):
            self.exportar([self.analise], [ex.ORIGINAL])
        with self.assertRaisesRegex(ValueError, 'versão'):
            self.exportar(['ensaio1.csv'], [])

    def test_aba_aberta_sai_como_esta_na_memoria(self):
        self.a.renomear_canal('t', 'tempo (s)')                # ainda não salvo
        self.assertTrue(ler(self.exportar(['ensaio1.csv'])[1], ex.CSV).columns[0] == 'tempo (s)')


class TestProjetoInteiro(Caso):

    def test_zip_na_estrutura_da_arvore(self):
        nome, conteudo = ex.zip_do_projeto(self.projeto, self.projeto.abrir)
        self.assertEqual(nome, 'Bancada_ ensaio_1.zip')
        with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
            nomes = set(z.namelist())
        raiz = 'Bancada_ ensaio_1/ensaio1/'
        self.assertEqual(nomes, {raiz + 'ensaio1.csv', raiz + 'originais/ensaio1.csv', raiz + 'Fig.png',
                                 raiz + 'Downsampling Pressão (bar) (ensaio1)/Downsampling Pressão (bar) (ensaio1).csv'})

    def test_projeto_vazio(self):
        vazio = self.repo.criar_projeto(DONO_LOCAL, 'Vazio')
        with zipfile.ZipFile(io.BytesIO(ex.zip_do_projeto(vazio, vazio.abrir)[1])) as z:
            self.assertEqual(z.namelist(), ['Vazio/LEIA-ME.txt'])

    def test_endereco_so_para_o_dono(self):
        cliente = criar_app(Sessoes(self.repo)).server.test_client()
        resposta = cliente.get(f'/baixar/projeto/{self.projeto.id}')
        self.assertEqual((resposta.status_code, resposta.mimetype), (200, 'application/zip'))
        self.assertIn('attachment', resposta.headers['Content-Disposition'])
        alheio = self.repo.criar_projeto('bia', 'B')
        self.assertEqual(cliente.get(f'/baixar/projeto/{alheio.id}').status_code, 404)


if __name__ == '__main__':
    unittest.main()
