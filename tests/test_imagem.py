"""
Testes do Salvar gráfico como imagem (Fase 6, 6.6): src/core/imagem.py, a
imagem no projeto e o endereço que a entrega.

Rodar da raiz: python3 -m unittest tests.test_imagem
"""
import io
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd
from src.core import imagem as im
from src.core.projeto import DONO_LOCAL, TIPO_IMAGEM, ErroDeProjeto, Repositorio
from src.gui.app import criar_app
from src.gui.estado import EstadoApp
from src.gui.sessoes import Sessoes

try:            # só para os testes: o programa não usa o Pillow
    from PIL import Image
except ImportError:
    Image = None

precisa_pillow = unittest.skipIf(Image is None, 'Pillow não instalado (pip install pillow)')


def figura(formato='PNG', tamanho=(300, 200), **opcoes):
    saida = io.BytesIO()
    Image.new('RGB', tamanho, (200, 30, 30)).save(saida, formato, **opcoes)
    return saida.getvalue()


@precisa_pillow
class TestFormato(unittest.TestCase):

    def test_dimensoes_e_formato(self):
        for formato, nome in (('PNG', im.PNG), ('JPEG', im.JPEG)):
            conteudo = figura(formato, (321, 123))
            self.assertEqual((im.formato_de(conteudo), im.dimensoes(conteudo)), (nome, (321, 123)))
        with self.assertRaises(im.ImagemInvalida):
            im.formato_de(b'GIF89a')

    def test_dpi_gravado_e_lido_por_outro_programa(self):
        for formato, opcoes in (('PNG', {}), ('PNG', {'dpi': (72, 72)}), ('JPEG', {}), ('JPEG', {'dpi': (72, 72)})):
            with self.subTest(formato=formato, opcoes=opcoes):
                conteudo = im.com_dpi(figura(formato, **opcoes), 300)
                self.assertEqual(im.dpi(conteudo), 300)
                lida = Image.open(io.BytesIO(conteudo))
                lida.load()                                       # os pixels continuam legíveis
                self.assertEqual(lida.size, (300, 200))
                self.assertEqual(round(lida.info['dpi'][0]), 300)

    def test_sem_dpi(self):
        self.assertIsNone(im.dpi(figura('PNG')))

    def test_nome_com_extensao(self):
        casos = [('Figura 1', im.PNG, 'Figura 1.png'), ('Figura 1.jpg', im.PNG, 'Figura 1.png'),
                 ('a.b', im.JPEG, 'a.b.jpg'), ('  x  ', im.JPEG, 'x.jpg'), ('Fig.PNG', im.PNG, 'Fig.png')]
        for nome, formato, esperado in casos:
            self.assertEqual(im.nome_com_extensao(nome, formato), esperado)


@precisa_pillow
class TestNoProjeto(unittest.TestCase):

    def setUp(self):
        raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        self.repo = Repositorio(raiz)
        self.projeto = self.repo.criar_projeto(DONO_LOCAL, 'A')
        self.e = EstadoApp(self.projeto)
        t = np.arange(10.0)
        self.e.adicionar_arquivo('ensaio1.csv', pd.DataFrame({'t': t, 'p': t}))

    def test_debaixo_do_arquivo_e_numerada(self):
        conteudo = figura()
        info = self.e.salvar_imagem('ensaio1.csv', 'Fig.png', conteudo)
        self.assertEqual((info.tipo, info.pai_id), (TIPO_IMAGEM, self.e.id_da_aba('ensaio1.csv')))
        self.assertEqual(self.projeto.ler_imagem(info.id), conteudo)
        self.assertEqual(self.e.salvar_imagem('ensaio1.csv', 'Fig.png', conteudo).nome, 'Fig (2).png')
        with self.assertRaises(ErroDeProjeto):
            self.projeto.abrir(info.id)                            # imagem não abre como aba
        with self.assertRaises(ErroDeProjeto):
            self.projeto.ler_imagem(self.e.id_da_aba('ensaio1.csv'))

    def test_vai_e_volta_da_lixeira_com_o_arquivo(self):
        info = self.e.salvar_imagem('ensaio1.csv', 'Fig.png', figura())
        self.e.excluir_do_projeto(self.e.id_da_aba('ensaio1.csv'))
        [item] = self.projeto.lixeira()
        self.assertEqual(item.n_dependentes, 1)
        self.e.restaurar_do_projeto(item.arquivo.id)
        self.assertEqual(self.projeto.ler_imagem(info.id)[:4], b'\x89PNG')

    def test_endereco_so_para_o_dono(self):
        info = self.e.salvar_imagem('ensaio1.csv', 'Fig.jpg', figura('JPEG'))
        cliente = criar_app(Sessoes(self.repo)).server.test_client()
        base = f'/projeto/{self.projeto.id}/imagem/'
        resposta = cliente.get(base + info.id)
        self.assertEqual((resposta.status_code, resposta.mimetype), (200, 'image/jpeg'))
        self.assertNotIn('attachment', resposta.headers.get('Content-Disposition', ''))
        self.assertIn('attachment', cliente.get(base + info.id + '?baixar=1').headers['Content-Disposition'])
        self.assertEqual(cliente.get(base + self.e.id_da_aba('ensaio1.csv')).status_code, 404)
        alheio = self.repo.criar_projeto('bia', 'B')
        self.assertEqual(cliente.get(f'/projeto/{alheio.id}/imagem/{info.id}').status_code, 404)


if __name__ == '__main__':
    unittest.main()
