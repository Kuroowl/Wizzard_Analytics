"""Configuração do servidor: o que muda de uma instalação para outra."""
import os
from pathlib import Path

VARIAVEL_PASTA_DADOS = 'WIZZARD_DADOS'


def pasta_dos_dados() -> Path:
    """
    Onde ficam os projetos de todos os usuários. Fora da pasta do programa,
    para atualizar o código sem tocar nos dados; é esta a pasta do backup.

    Vem da variável de ambiente WIZZARD_DADOS; sem ela, 'wizzard_dados' na
    pasta do usuário que roda o programa.
    """
    configurada = os.environ.get(VARIAVEL_PASTA_DADOS, '').strip()
    pasta = Path(configurada).expanduser() if configurada else Path.home() / 'wizzard_dados'
    return pasta.resolve()
