"""Árvore de arquivos do projeto (src/gui/arvore_arquivos.py): estrutura aninhada e ícones."""
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from src.core.arquivo import Arquivo
from src.core.projeto import DONO_LOCAL, Repositorio
from src.gui.app import criar_app
from src.gui.arvore_arquivos import renderizar_arvore
from src.gui.sessoes import Sessoes


class _Estado:
    """Só o que a árvore usa do EstadoApp."""
    def __init__(self, projeto):
        self.projeto, self.aba_ativa = projeto, None

    def aba_do_id(self, _id):
        return None


def _arquivo(nome):
    t = np.arange(10.)
    return Arquivo.criar_de_leitura(nome, pd.DataFrame({'t': t, 'v': t}))


def _blocos(componente, classe):
    """Todos os componentes com 'classe' na className, em ordem."""
    achados = []
    if classe in (getattr(componente, 'className', '') or '').split():
        achados.append(componente)
    filhos = getattr(componente, 'children', None)
    for f in filhos if isinstance(filhos, list) else [filhos] if filhos is not None else []:
        achados += _blocos(f, classe)
    return achados


class TestArvoreAninhada(unittest.TestCase):

    def setUp(self):
        self.raiz = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.raiz)
        repositorio = Repositorio(self.raiz)
        criar_app(Sessoes(repositorio))        # os ícones precisam do app (get_asset_url)
        self.projeto = repositorio.criar_projeto(DONO_LOCAL, 'P')
        self.mae = self.projeto.adicionar(_arquivo('mae.csv'))
        self.filho = self.projeto.adicionar(_arquivo('filho.csv'), pai_id=self.mae.id)
        self.projeto.adicionar_imagem('fig.png', b'\x89PNG', pai_id=self.filho.id)
        self.projeto.adicionar(_arquivo('solto.csv'))

    def test_filhos_ficam_dentro_do_bloco_da_mae(self):
        titulo, lista, _lixeira = renderizar_arvore(_Estado(self.projeto))
        raizes = lista.children
        self.assertEqual(len(raizes), 2)                                   # mae.csv e solto.csv
        mae = raizes[0]
        self.assertNotIn('folha', mae.className)
        filhos = mae.children[1]
        self.assertEqual(filhos.className, 'arvore-filhos')
        self.assertEqual(len(_blocos(filhos, 'arvore-no')), 2)             # filho.csv e, dentro dele, fig.png
        self.assertIn('folha', raizes[1].className)
        self.assertEqual(len(_blocos(lista, 'arvore-filhos')), 2)

    def test_recolhido_esconde_os_filhos(self):
        _t, lista, _l = renderizar_arvore(_Estado(self.projeto), recolhidos=[self.mae.id])
        self.assertEqual(_blocos(lista, 'arvore-filhos'), [])
        self.assertIn('recolhida', _blocos(lista, 'arvore-seta')[0].className)

    def test_icones_svg_no_lugar_dos_emojis(self):
        texto = str(renderizar_arvore(_Estado(self.projeto)))
        for emoji in ('📄', '🖼', '📈', '〰', '▸', '▾', '🔗', '✏️', '🗑'):
            self.assertNotIn(emoji, texto)
        self.assertIn('blank-file-icon.svg', texto)
        self.assertIn('image-icon.svg', texto)


if __name__ == '__main__':
    unittest.main()
