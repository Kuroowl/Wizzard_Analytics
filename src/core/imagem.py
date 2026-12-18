"""
Imagens de gráfico (PNG/JPEG) guardadas no projeto: a resolução (DPI)
gravada no próprio arquivo, e as dimensões lidas dele. Sem dependências:
só os poucos bytes de cabeçalho de cada formato.
"""
import struct
import zlib

PNG, JPEG = 'png', 'jpeg'
FORMATOS = {PNG: ('.png', 'image/png'), JPEG: ('.jpg', 'image/jpeg')}
EXTENSOES = {'.png': PNG, '.jpg': JPEG, '.jpeg': JPEG}

_ASSINATURA_PNG = b'\x89PNG\r\n\x1a\n'


class ImagemInvalida(ValueError):
    """Não é um PNG/JPEG que dê para ler."""


def formato_de(conteudo: bytes) -> str:
    if conteudo.startswith(_ASSINATURA_PNG):
        return PNG
    if conteudo.startswith(b'\xff\xd8'):
        return JPEG
    raise ImagemInvalida('A imagem não é PNG nem JPEG.')


def dimensoes(conteudo: bytes) -> tuple:
    """(largura, altura) em pixels."""
    if formato_de(conteudo) == PNG:
        return struct.unpack('>II', conteudo[16:24])
    i = 2
    while i + 9 < len(conteudo):
        if conteudo[i] != 0xFF:
            raise ImagemInvalida('JPEG danificado.')
        marcador, tamanho = conteudo[i + 1], struct.unpack('>H', conteudo[i + 2:i + 4])[0]
        if 0xC0 <= marcador <= 0xCF and marcador not in (0xC4, 0xC8, 0xCC):     # SOF: início do quadro
            altura, largura = struct.unpack('>HH', conteudo[i + 5:i + 9])
            return largura, altura
        i += 2 + tamanho
    raise ImagemInvalida('JPEG sem dimensões.')


def dpi(conteudo: bytes) -> int | None:
    """A resolução gravada no arquivo, se houver."""
    if formato_de(conteudo) == PNG:
        i = 8
        while i + 8 <= len(conteudo):
            tamanho, tipo = struct.unpack('>I4s', conteudo[i:i + 8])
            if tipo == b'pHYs':
                x, _, unidade = struct.unpack('>IIB', conteudo[i + 8:i + 17])
                return round(x * 0.0254) if unidade == 1 else None
            if tipo == b'IDAT':
                return None
            i += 12 + tamanho
        return None
    if conteudo[6:11] == b'JFIF\x00' and conteudo[13] == 1:
        return struct.unpack('>H', conteudo[14:16])[0]
    return None


def com_dpi(conteudo: bytes, valor: int) -> bytes:
    """
    A mesma imagem dizendo que tem 'valor' DPI: é o que Word, LaTeX e as
    impressoras usam para o tamanho em centímetros. Os pixels não mudam.
    """
    if formato_de(conteudo) == PNG:
        por_metro = round(valor / 0.0254)
        dados = b'pHYs' + struct.pack('>IIB', por_metro, por_metro, 1)
        bloco = struct.pack('>I', 9) + dados + struct.pack('>I', zlib.crc32(dados))
        # Depois do IHDR (sempre o primeiro bloco: 8 + 4 + 4 + 13 + 4 bytes).
        sem_antigo = _sem_blocos_png(conteudo, b'pHYs')
        return sem_antigo[:33] + bloco + sem_antigo[33:]
    densidade = b'\x01' + struct.pack('>HH', valor, valor)
    if conteudo[6:11] == b'JFIF\x00':
        return conteudo[:13] + densidade + conteudo[18:]
    app0 = b'JFIF\x00\x01\x01' + densidade + b'\x00\x00'
    return conteudo[:2] + b'\xff\xe0' + struct.pack('>H', len(app0) + 2) + app0 + conteudo[2:]


def _sem_blocos_png(conteudo, tipo_removido):
    partes, i = [conteudo[:8]], 8
    while i + 8 <= len(conteudo):
        tamanho, tipo = struct.unpack('>I4s', conteudo[i:i + 8])
        fim = i + 12 + tamanho
        if tipo != tipo_removido:
            partes.append(conteudo[i:fim])
        i = fim
    return b''.join(partes)


def nome_com_extensao(nome: str, formato: str) -> str:
    """'Figura 1' -> 'Figura 1.png'; troca .jpg por .png se o formato mudou."""
    nome = ' '.join((nome or '').split())
    base, extensao = (nome.rsplit('.', 1) + [''])[:2] if '.' in nome else (nome, '')
    if '.' + extensao.lower() in EXTENSOES:
        nome = base
    return nome + FORMATOS[formato][0]
