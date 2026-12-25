import re
import time
from PyQt6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QTimer
from PyQt6.QtGui import QImage, QKeyEvent, QMouseEvent, QWheelEvent
from PyQt6.QtWidgets import QApplication, QWidget
_BORDE = (59, 64, 79)
_SEL = (53, 57, 73)
_SUB = (42, 47, 63)
_NOMBRE_ACTIVO = (195, 100)
_VELA_LEJOS = 9
_RUEDA = (4, 3, 3)
_RUEDA_PACIENCIA = 7
_FUERA = (38, 450)
_ANCHO_BUSCADOR = (500, 560)
_ALTO_FILA = 46
_FRANJA_COMPRA = 0.84
_FRANJA_CARTEL = 0.905
_BOTON_PORTAFOLIO = (37, 113)
_PIXEL_PORTAFOLIO = (8, 100)
_X_FILA_OP = 175
_BARRA_PORT = (57, 62, 77)
_CARTEL = (27, 34, 48)
_CARTEL_ANCHO = (130, 215)
_CARTEL_ALTO = (46, 72)
_CARTEL_MARGEN = 8
_PALABRA = ('#####...######.##....##.#####....##..###....###..##..######.##....##.########...####.', '##..##..##.....###...##.##.###...##..###....###..##..##.....###...##....##.....######', '##...##.##.....###...##.##...##..##..###...####..##..##.....###...##....##....##....#', '##...##.##.....####..##.##...##..##..####..####..##..##.....####..##....##....##....#', '######..#####..##.##.##.##...##..##..##.#..#.##..##..#####..##.##.##....##....##....#', '##.##...##.....##..####.##...##..##..##.#.##.##..##..##.....##..####....##....##....#', '##..##..##.....##..####.##...##..##..##.###..##..##..##.....##..####....##....##....#', '##..##..##.....##...###.##.###...##..##..##..##..##..##.....##...###....##.....######', '##...##.######.##....##.#####....##..##..##..##..##..######.##....##....##......####.')
_PALABRA_PALOS = [x for x in range(len(_PALABRA[0])) if all((f[x] == '#' for f in _PALABRA))]
_BLANCO = bytes((49 if v > 150 else 48 for v in range(256)))
_CARTEL_GANADA = (8, 132, 48)

def nombres_en_plataforma(activo: str):
    a = (activo or '').strip().upper()
    es_otc = a.endswith('-OTC')
    base = re.sub('-(OTC|OP)$', '', a)
    if not base:
        return ([], es_otc)
    cola = ' (otc)' if es_otc else ''
    textos = []
    if re.fullmatch('[A-Z]{6}', base):
        textos.append(f'{base[:3]}/{base[3:]}{cola}'.lower())
    textos.append(f'{base}{cola}'.lower())
    return (textos, es_otc)
_TIT_Y = (92, 110)
_TIT_X = (84, 420)
_TIT_BLANCO = 150
_TIT_TOL = 8
_TITULOS = {'CHFJPY': '003e000ff801c1c0180c0180c0180c00c1800e38000000000001ffc01ffc001800018000180001800018001ffc01ffc000000000001ffc01ffc0018c0018c0018c0018c0000c0100001e00003c0000780000c000000040000c0001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0018c0018c000f800070000000000c0003c000f801fc001fc0000f00003c0000c', 'ETHUSD': '01ffc01ffc0198c0198c0198c0198c0180c000000000c0000c0000c01ffc01ffc0000c0000c0000c0000c0000001ffc01ffc001800018000180001800018001ffc01ffc000000100001e00003c0000780000c00000007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'EURAUD': '01ffc01ffc0198c0198c0198c0198c0180c00000007fc00ffc0180001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0038c00f8c01ef801870000000100001e00003c0000780000c000000100001e0000fc0007f80063c0063c007f800fc001e000100000000007fc00ffc0180001800018000180000ffc007fc000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'EURGBP': '01ffc01ffc0198c0198c0198c0198c0180c00000007fc00ffc0180001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0038c00f8c01ef801870000000100001e00003c0000780000c00000003e000ff800c180180c0180c0198c0198c00fb800f90000000000001ffc01ffc0198c0198c0198c019cc00ff800e70000000000001ffc01ffc0018c0018c0018c0018c000f800070', 'EURJPY': '01ffc01ffc0198c0198c0198c0198c0180c00000007fc00ffc0180001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0038c00f8c01ef801870000000100001e00003c0000780000c000000040000c0001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0018c0018c000f800070000000000c0003c000f801fc001fc0000f00003c0000c', 'EURUSD': '01ffc01ffc0198c0198c0198c0198c0180c00000007fc00ffc0180001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0038c00f8c01ef801870000000100001e00003c0000780000c00000007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'GBPAUD': '003e000ff800c180180c0180c0198c0198c00fb800f90000000000001ffc01ffc0198c0198c0198c019cc00ff800e70000000000001ffc01ffc0018c0018c0018c0018c000f800070000000100001e00003c0000780000c000000100001e0000fc0007f80063c0063c007f800fc001e000100000000007fc00ffc0180001800018000180000ffc007fc000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'GBPCAD': '003e000ff800c180180c0180c0198c0198c00fb800f90000000000001ffc01ffc0198c0198c0198c019cc00ff800e70000000000001ffc01ffc0018c0018c0018c0018c000f800070000000100001e00003c0000780000c00000003e000ff801c1c0180c0180c0180c00c1800e38000000100001e0000fc0007f80063c0063c007f800fc001e00010000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'GBPJPY': '003e000ff800c180180c0180c0198c0198c00fb800f90000000000001ffc01ffc0198c0198c0198c019cc00ff800e70000000000001ffc01ffc0018c0018c0018c0018c000f800070000000100001e00003c0000780000c000000040000c0001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0018c0018c000f800070000000000c0003c000f801fc001fc0000f00003c0000c', 'GBPUSD': '003e000ff800c180180c0180c0198c0198c00fb800f90000000000001ffc01ffc0198c0198c0198c019cc00ff800e70000000000001ffc01ffc0018c0018c0018c0018c000f800070000000100001e00003c0000780000c00000007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'NZDUSD': '01ffc01ffc00038000f0001c00078000e0001ffc01ffc000000180c01e0c01f0c01bcc018ec0187c0181c0180c0000001ffc01ffc0180c0180c0180c00c1800ff8003e0000000100001e00003c0000780000c00000007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'USDBRL': '007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0000000100001e00003c0000780000c000000000001ffc01ffc0198c0198c0198c019cc00ff800e70000000000001ffc01ffc0018c0018c0038c00f8c01ef801870000000000001ffc01ffc0180001800018000180001800', 'USDCAD': '007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0000000100001e00003c0000780000c00000003e000ff801c1c0180c0180c0180c00c1800e38000000100001e0000fc0007f80063c0063c007f800fc001e00010000000001ffc01ffc0180c0180c0180c00c1800ff8003e0', 'USDCHF': '007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0000000100001e00003c0000780000c00000003e000ff801c1c0180c0180c0180c00c1800e38000000000001ffc01ffc001800018000180001800018001ffc01ffc000000000001ffc01ffc0018c0018c0018c0018c0000c', 'USDJPY': '007fc00ffc0180001800018000180000ffc007fc000000043000c78018cc018cc0198c0198c00f9800f10000000000001ffc01ffc0180c0180c0180c00c1800ff8003e0000000100001e00003c0000780000c000000040000c0001800018000180000ffc007fc000000000001ffc01ffc0018c0018c0018c0018c000f800070000000000c0003c000f801fc001fc0000f00003c0000c'}
_TIT_OTC = '00fc003ff00701c0c00400000003e000ff800c180180c0180c0180c00c1800ff8003e0000000000c0000c0000c01ffc01ffc0000c0000c0000c0000c00000003e000ff801c1c0180c0180c0180c00c1800e3800000000000c0040701c03ff800fe0'
_TIT_FLECHA = '00040000c0001c0003c0007c000fc0007c0003c0001c000040'

def _formas(texto):
    return [int(texto[i:i + 5], 16) for i in range(0, len(texto), 5)]
_FORMAS = {nombre: _formas(t) for nombre, t in _TITULOS.items()}
_F_OTC, _F_FLECHA = (_formas(_TIT_OTC), _formas(_TIT_FLECHA))

def _parecida(a, b, tol=_TIT_TOL):
    return len(a) == len(b) and sum((bin(x ^ y).count('1') for x, y in zip(a, b))) <= tol

def _es_flecha(t):
    if not 8 <= len(t) <= 11:
        return False
    t = [0, 0] + list(t) + [0, 0]
    return min((sum((bin((t[i] << s if s >= 0 else t[i] >> -s) ^ (_F_FLECHA[i - k] if 0 <= i - k < len(_F_FLECHA) else 0)).count('1') for i in range(len(t)))) for k in range(0, 5) for s in (-1, 0, 1))) <= 8

def _tramo(cols, i):
    n = len(cols)
    while i < n and (not cols[i]):
        i += 1
    if i >= n:
        return None
    ini = fin = i
    vacias = 0
    while i < n:
        if cols[i]:
            fin, vacias = (i, 0)
        else:
            vacias += 1
            if vacias >= 4:
                break
        i += 1
    return (ini, fin)

def base_y_tipo(activo: str):
    a = (activo or '').strip().upper()
    return (re.sub('-(OTC|OP)$', '', a), a.endswith('-OTC'))
_TIT_SUBE = (0, 2)

def leer_titulo(px):
    for sube in _TIT_SUBE:
        leido = _leer_titulo_en(px, sube)
        if leido is not None:
            return leido
    return None

def _leer_titulo_en(px, sube):
    (x0, x1), (y0, y1) = (_TIT_X, _TIT_Y)
    cols = []
    for x in range(x0, x1):
        m = 0
        for y in range(y0, y1):
            if min(px(x, y - sube)) > _TIT_BLANCO:
                m |= 1 << y - y0
        cols.append(m)
    i = 0
    while True:
        t = _tramo(cols, i)
        if t is None:
            return None
        a, b = t
        trozo = cols[a:b + 1]
        for nombre, forma in _FORMAS.items():
            if not _parecida(forma, trozo):
                continue
            sig = _tramo(cols, b + 1)
            if sig is None or not 4 <= sig[0] - b - 1 <= 9:
                return None
            resto = cols[sig[0]:sig[1] + 1]
            if _parecida(resto, _F_OTC):
                return (nombre, True)
            if _es_flecha(resto):
                return (nombre, False)
            return None
        i = b + 1
_BUSC_BLANCO = 150
_ESPERA_TEXTO = 3.0
_ESPERA_CLIC = 2.0
_ESPERA_FILA = 1.5
_ESPERA_LISTA = 8.0
_MIRADA = 110
_TOPE_REINTENTO = 14.0
_BUSC_ANCHO = {'CHFJPY': (39, 69), 'ETHUSD': (43, 74), 'EURAUD': (43, 74), 'EURGBP': (45, 76), 'EURJPY': (39, 69), 'EURUSD': (42, 73), 'GBPAUD': (49, 80), 'GBPCAD': (49, 80), 'GBPJPY': (45, 75), 'GBPUSD': (48, 79), 'NZDUSD': (45, 76), 'USDBRL': (39, 70), 'USDCAD': (46, 77), 'USDCHF': (43, 73), 'USDJPY': (42, 72)}
_BUSC_LETRA = {'a': 7, 'b': 8, 'c': 7, 'd': 8, 'e': 7, 'f': 5, 'g': 8, 'h': 7, 'i': 4, 'j': 4, 'k': 7, 'l': 4, 'm': 11, 'n': 7, 'o': 8, 'p': 8, 'q': 8, 'r': 4, 's': 7, 't': 5, 'u': 7, 'v': 6, 'w': 10, 'x': 6, 'y': 6, 'z': 7, '/': 5, '(': 4, ')': 5, '-': 4, '.': 3, ' ': 3}

def ancho_esperado(texto):
    m = re.fullmatch('([a-z]{3})/([a-z]{3})( \\(otc\\))?', texto)
    if m:
        par = _BUSC_ANCHO.get((m.group(1) + m.group(2)).upper())
        if par:
            return (par[1 if m.group(3) else 0], True)
    return (sum((_BUSC_LETRA.get(ch, 7) for ch in texto)) - 2, False)

def tinta_buscador(px, caja):
    y0, x0, x1 = caja
    ini = fin = None
    for x in range(x0 + 24, x1 - 30):
        for y in range(y0 + 7, y0 + 25):
            if min(px(x, y)) > _BUSC_BLANCO:
                if ini is None:
                    ini = x
                fin = x
                break
    return 0 if ini is None else fin - ini + 1

def leer_fila(px, caja, n):
    y0, x0, _ = caja
    yc = y0 + 101 + _ALTO_FILA * n
    alto = _TIT_Y[1] - _TIT_Y[0]
    for sube in (0, 1, -1):
        cols = []
        for x in range(x0 + 42, x0 + 215):
            m = 0
            for k in range(alto):
                if min(px(x, yc - 14 + k - sube)) > _TIT_BLANCO:
                    m |= 1 << k
            cols.append(m)
        t = _tramo(cols, 0)
        if t is None:
            return None
        a, b = t
        trozo = cols[a:b + 1]
        for nombre, forma in _FORMAS.items():
            if not _parecida(forma, trozo):
                continue
            sig = _tramo(cols, b + 1)
            if sig is None or sig[0] - b - 1 > 9:
                return (nombre, False)
            if _parecida(cols[sig[0]:sig[1] + 1], _F_OTC):
                return (nombre, True)
            return None
    return None
_PEST_BANDA = (12, 24)
_PEST_SUBRAYADO = (54, 64)

def _es_naranja(c):
    return c[0] > 200 and 90 < c[1] < 190 and (c[2] < 90)

def _equis(val, a, b, y0):
    filas = len(val[0])
    fondo = min((min(val[x]) for x in range(a, b + 1)))
    tope = max((max(val[x]) for x in range(a, b + 1)))
    if tope - fondo < 60:
        return None
    fuerte = lambda x, f: val[x][f] >= fondo + 0.6 * (tope - fondo)
    flojo = lambda x, f: val[x][f] <= fondo + 0.45 * (tope - fondo)
    pts = [(x, f) for x in range(a, b + 1) for f in range(filas) if fuerte(x, f)]
    izq, der = (min((x for x, _ in pts)), max((x for x, _ in pts)))
    arr, aba = (min((f for _, f in pts)), max((f for _, f in pts)))
    if not (5 <= der - izq + 1 <= 9 and 5 <= aba - arr + 1 <= 9):
        return None
    cxs = sorted({(izq + der) // 2, (izq + der + 1) // 2})
    cfs = sorted({(arr + aba) // 2, (arr + aba + 1) // 2})
    if not all((fuerte(x, f) for x in cxs for f in cfs)):
        return None
    if not all((flojo(x, arr) and flojo(x, aba) for x in cxs)):
        return None
    if not all((flojo(izq, f) and flojo(der, f) for f in cfs)):
        return None
    brazos = [(izq + 1, arr + 1), (der - 1, arr + 1), (izq + 1, aba - 1), (der - 1, aba - 1)]
    if sum((1 for x, f in brazos if not flojo(x, f))) < 3:
        return None
    return ((izq + der) / 2, y0 + (arr + aba) / 2)

def leer_pestanas(px, ancho):
    x0, x1 = (90, int(ancho * 0.75))
    y0, y1 = _PEST_BANDA
    val = [[min(px(x, y)) for y in range(y0, y1)] for x in range(x0, x1)]
    tinta = [sum((1 for v in col if v - min(col) >= 40)) >= 2 for col in val]
    marcas, i, n = ([], 0, len(val))
    while i < n:
        if not tinta[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and tinta[j + 1]:
            j += 1
        if 5 <= j - i + 1 <= 10:
            m = _equis(val, i, j, y0)
            if m:
                marcas.append((x0 + m[0], m[1]))
        i = j + 1
    naranjas = [x for y in range(*_PEST_SUBRAYADO) for x in range(x0, x1) if _es_naranja(px(x, y))]
    if len(naranjas) < 40:
        return (marcas, None)
    if not marcas:
        return (marcas, 0)
    izq = min(naranjas)
    for k, (cx, _) in enumerate(marcas):
        if izq - 3 <= cx <= izq + 15:
            return (marcas, k)
    return (marcas, None)
_PEST_NOMBRE = (39, 5, 19)
_PEST_RENGLON = (39, 22, 35)
_PEST_ICONO = (5, 31, 5, 33)
_PEST_ANCHO = 125
_PEST_IGUAL = (12, 16, 10)
_PEST_COLOR = 100

def _pest_bits(px, x0, x1, y0, y1, canal=min):
    val = [[canal(px(x, y)) for y in range(y0, y1)] for x in range(x0, x1)]
    plano = sorted((v for col in val for v in col))
    fondo, tope = (plano[len(plano) // 2], plano[-1])
    if tope - fondo < 60:
        return [0] * len(val)
    u = fondo + 0.5 * (tope - fondo)
    return [sum((1 << f for f, v in enumerate(col) if v >= u)) for col in val]

def _pest_firma(px, marcas, k):
    cx, cy = (int(round(marcas[k][0])), int(round(marcas[k][1])))
    fin = int(round(marcas[k + 1][0])) - 11 if k + 1 < len(marcas) else cx + _PEST_ANCHO
    if fin - (cx + _PEST_NOMBRE[0]) < 12:
        return None
    ix0, ix1, iy0, iy1 = _PEST_ICONO
    ico = [[px(x, y) for y in range(cy + iy0, cy + iy1)] for x in range(cx + ix0, cx + ix1)]
    return {'ico': ico, 'color': sum((1 for col in ico for p in col if max(p) - min(p) > 70)), 'nom': _pest_bits(px, cx + _PEST_NOMBRE[0], fin, cy + _PEST_NOMBRE[1], cy + _PEST_NOMBRE[2]), 'ren': _pest_bits(px, cx + _PEST_RENGLON[0], fin, cy + _PEST_RENGLON[1], cy + _PEST_RENGLON[2], max)}

def _pest_dif_bits(a, b, filas):
    n, m, mejor = (min(len(a), len(b)), (1 << filas) - 1, None)
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            d = 0
            for x in range(n):
                vb = b[x + dx] if 0 <= x + dx < len(b) else 0
                vb = vb << dy if dy >= 0 else vb >> -dy
                d += bin((a[x] ^ vb) & m).count('1')
            if mejor is None or d < mejor:
                mejor = d
    return mejor

def _pest_dif_icono(a, b, tol=45):
    mejor = None
    for dx in range(-1, 2):
        for dy in range(-1, 2):
            d = 0
            for x in range(1, len(a) - 1):
                for y in range(1, len(a[0]) - 1):
                    p, q = (a[x][y], b[x + dx][y + dy])
                    if abs(p[0] - q[0]) > tol or abs(p[1] - q[1]) > tol or abs(p[2] - q[2]) > tol:
                        d += 1
            if mejor is None or d < mejor:
                mejor = d
    return mejor

def _pest_iguales(f1, f2):
    if f1 is None or f2 is None or f1['color'] < _PEST_COLOR or (f2['color'] < _PEST_COLOR):
        return False
    if not any(f1['nom']) or not any(f2['nom']):
        return False
    return _pest_dif_icono(f1['ico'], f2['ico']) <= _PEST_IGUAL[0] and _pest_dif_bits(f1['nom'], f2['nom'], _PEST_NOMBRE[2] - _PEST_NOMBRE[1]) <= _PEST_IGUAL[1] and (_pest_dif_bits(f1['ren'], f2['ren'], _PEST_RENGLON[2] - _PEST_RENGLON[1]) <= _PEST_IGUAL[2])

def pestanas_sobrantes(px, marcas, activa, anterior):
    firmas = {k: _pest_firma(px, marcas, k) for k in range(len(marcas)) if k != activa}
    sobran = set()
    if anterior is not None and anterior != activa and (anterior in firmas):
        sobran.add(anterior)
        sobran.update((k for k in firmas if k != anterior and _pest_iguales(firmas[k], firmas[anterior])))
    quedan = []
    for k in sorted(firmas):
        if k in sobran:
            continue
        if any((_pest_iguales(firmas[k], firmas[q]) for q in quedan)):
            sobran.add(k)
        else:
            quedan.append(k)
    return sorted(sobran, reverse=True)

def _cerca(c, ref, tol=8):
    return abs(c[0] - ref[0]) <= tol and abs(c[1] - ref[1]) <= tol and (abs(c[2] - ref[2]) <= tol)

class _Foto:

    def __init__(self, webview):
        img = webview.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
        self.img = img
        self.dpr = img.devicePixelRatio() or 1.0
        self.w = int(img.width() / self.dpr)
        self.h = int(img.height() / self.dpr)

    def px(self, x, y):
        xi, yi = (int(x * self.dpr), int(y * self.dpr))
        if xi < 0 or yi < 0 or xi >= self.img.width() or (yi >= self.img.height()):
            return (0, 0, 0)
        c = self.img.pixel(xi, yi)
        return (c >> 16 & 255, c >> 8 & 255, c & 255)

    def buscador(self):
        tope_y = min(self.h - 45, 380)
        for y in range(40, tope_y):
            if not (_cerca(self.px(500, y), _BORDE) and _cerca(self.px(600, y), _BORDE) and _cerca(self.px(700, y), _BORDE)):
                continue
            a = 600
            while a > 60 and _cerca(self.px(a - 1, y), _BORDE):
                a -= 1
            b = 600
            while b < self.w - 2 and _cerca(self.px(b + 1, y), _BORDE):
                b += 1
            if a < 200 or b > self.w - 60 or (not _ANCHO_BUSCADOR[0] <= b - a + 1 <= _ANCHO_BUSCADOR[1]):
                continue
            for dy in range(28, 35):
                n = sum((1 for x in range(a + 6, b - 6, 12) if _cerca(self.px(x, y + dy), _BORDE)))
                if n >= (b - a - 12) // 12 * 0.9:
                    return (y, a, b)
        return None

    def filas_naranjas(self, x0, x1, y0, y1):
        img, d = (self.img, self.dpr)
        xa, xb = (max(0, int(x0 * d)), min(img.width(), int(x1 * d)))
        ya, yb = (max(0, int(y0 * d)), min(img.height(), int(y1 * d)))
        if xb <= xa or yb <= ya:
            return []
        ptr = img.constBits()
        ptr.setsize(img.sizeInBytes())
        buf, bpl = (bytes(ptr), img.bytesPerLine())
        out = []
        for y in range(ya, yb):
            linea = buf[y * bpl + xa * 4:y * bpl + xb * 4]
            rojos = linea[2::4]
            if max(rojos) <= 200:
                continue
            n = sum((1 for r, g, b in zip(rojos, linea[1::4], linea[0::4]) if r > 200 and 90 < g < 190 and (b < 90)))
            if n >= 2:
                out.append(y / d)
        return out

    def panel_portafolio(self):
        seguidas = 0
        for y in range(self.h // 3, self.h - 38):
            if _cerca(self.px(300, y), _BARRA_PORT, 6) and _cerca(self.px(700, y), _BARRA_PORT, 6):
                seguidas += 1
                continue
            if seguidas >= 10:
                arriba, abajo = (y + 1, self.h - 45)
                return (arriba, abajo) if abajo - arriba >= 80 else None
            seguidas = 0
        return None

    def _cartel_por_palabra(self, x_max, y_min, y_max):
        if self.dpr != 1.0:
            return None
        ancho, paso = (self.img.width(), self.img.bytesPerLine())
        datos = self.img.constBits().asstring(paso * self.img.height())
        filas = [int(datos[y * paso:y * paso + ancho * 4:4].translate(_BLANCO), 2) for y in range(y_min, y_max)]
        alto, largo = (len(_PALABRA), len(_PALABRA[0]))
        for n in range(len(filas) - alto + 1):
            v = filas[n]
            for k in range(1, alto):
                v &= filas[n + k]
                if not v:
                    break
            if not v:
                continue
            sitios = v
            for p in _PALABRA_PALOS:
                sitios &= v << p
                if not sitios:
                    break
            while sitios:
                x = ancho - sitios.bit_length()
                sitios &= (1 << sitios.bit_length() - 1) - 1
                y = y_min + n
                if x + largo + 45 > x_max + 12:
                    continue
                iguales = sum(((self.px(x + i, y + j)[2] > 150) == (fila[i] == '#') for j, fila in enumerate(_PALABRA) for i in range(largo)))
                if iguales < alto * largo * 0.93:
                    continue
                cx, cy = (x + 123.5, y - 1.5)
                gris = sum((1 for yy in range(int(cy) - 6, int(cy) + 7) for xx in range(int(cx) - 6, int(cx) + 7) if self.px(xx, yy)[0] >= 90 and self.px(xx, yy)[1] >= 100))
                if gris >= 40:
                    return (cx, cy)
        return None

    def cartel_resultado(self, y_tope=None):
        x_min, x_max = (78, int(self.w * _FRANJA_CARTEL) - 2)
        y_min, y_max = (104, int(y_tope if y_tope is not None else self.h - 60))
        hallado = self._cartel_por_palabra(x_max, y_min, y_max)
        if hallado is not None:
            return hallado
        px = self.px

        def posible(c):
            if abs(c[0] - _CARTEL[0]) <= 6 and abs(c[1] - _CARTEL[1]) <= 6 and (abs(c[2] - _CARTEL[2]) <= 6):
                return 'oscuro'
            if abs(c[0] - _CARTEL_GANADA[0]) <= 10 and abs(c[1] - _CARTEL_GANADA[1]) <= 10 and (abs(c[2] - _CARTEL_GANADA[2]) <= 10):
                return 'verde'
            return None

        def tramo(x, y, horizontal, lo, hi, igual):
            leer = (lambda v: px(v, y)) if horizontal else lambda v: px(x, v)
            p = x if horizontal else y
            a = b = p
            while True:
                k = next((k for k in (1, 2, 3, 4) if a - k >= lo and igual(leer(a - k))), None)
                if k is None:
                    break
                a -= k
            while True:
                k = next((k for k in (1, 2, 3, 4) if b + k <= hi and igual(leer(b + k))), None)
                if k is None:
                    break
                b += k
            return (a, b)
        for y in range(y_min + 16, y_max, 6):
            x = x_min
            while x < x_max:
                c0 = px(x, y)
                tipo = posible(c0)
                if not tipo:
                    x += 8
                    continue
                igual = lambda c, ref=c0: _cerca(c, ref, 2)
                if not any((all((igual(px(x + dx, y + s * dy)) for dx in (5, 11, 17, 23) for dy in (0, 2, 4))) for s in (1, -1))):
                    x += 8
                    continue
                a, b = tramo(x, y, True, x_min, x_max, igual)
                x = b + 8
                if not _CARTEL_ANCHO[0] <= b - a + 1 <= _CARTEL_ANCHO[1]:
                    continue
                altos = [tramo(xc, y, False, y_min, y_max, igual) for xc in (a + 2, a + 3, a + 4, a + 5, b - 5, b - 4, b - 3, b - 2)]
                tops = [v[0] for v in altos if sum((1 for w in altos if w[0] == v[0])) >= 2]
                bots = [v[1] for v in altos if sum((1 for w in altos if w[1] == v[1])) >= 2]
                if not tops or not bots:
                    continue
                arriba, abajo = (min(tops), max(bots))
                if not _CARTEL_ALTO[0] <= abajo - arriba + 1 <= _CARTEL_ALTO[1]:
                    continue
                ym, xm = ((arriba + abajo) // 2, (a + b) // 2)
                lados = [[px(a - d, yy) for d in range(3, 9) for yy in (arriba + 6, ym, abajo - 6)], [px(b + d, yy) for d in range(3, 9) for yy in (arriba + 6, ym, abajo - 6)], [px(xx, arriba - d) for d in range(3, 9) for xx in (a + 20, xm, b - 20)], [px(xx, abajo + d) for d in range(3, 9) for xx in (a + 20, xm, b - 20)]]
                if tipo == 'oscuro':
                    luz = sum(c0)
                    if min((max((sum(c) for c in lado)) for lado in lados)) < luz + _CARTEL_MARGEN:
                        continue
                elif any((sum((1 for c in lado if not _cerca(c, c0, 30))) < 10 for lado in lados)):
                    continue
                blancas = sum((1 for yy in range(arriba + 10, abajo - 4, 2) for xx in range(a + 8, b - 24, 2) if min(px(xx, yy)) > 190))
                if blancas < 25:
                    continue
                if tipo == 'oscuro':
                    es_equis = lambda c: 100 <= min(c) and max(c) <= 195 and (max(c) - min(c) <= 30)
                else:
                    es_equis = lambda c: c[0] >= 90 and c[1] >= 150 and (c[2] >= 100)
                gris = [(xx, yy) for yy in range(arriba + 4, arriba + 24) for xx in range(b - 24, b - 3) if es_equis(px(xx, yy))]
                if len(gris) < 14:
                    continue
                gx, gy = ([p[0] for p in gris], [p[1] for p in gris])
                cx, cy = (sum(gx) / len(gris), sum(gy) / len(gris))
                if not (6 <= max(gx) - min(gx) <= 15 and 6 <= max(gy) - min(gy) <= 15):
                    continue
                if not (b - 19 <= cx <= b - 7 and arriba + 7 <= cy <= arriba + 19):
                    continue
                return (cx, cy)
        return None

    def ancho_de_vela(self):
        panel = self.panel_portafolio()
        abajo = int(min(self.h * 0.95, panel[0] - 40 if panel else self.h * 0.8))
        fin, anchos = (int(self.w * 0.8), [])
        verde = lambda p: p[1] > 145 and p[0] < 75 and (p[2] < 95)
        rojo = lambda p: p[0] > 165 and p[1] < 60 and (p[2] < 45)
        for y in range(180, abajo, 9):
            x = 130
            while x < fin:
                p = self.px(x, y)
                es = verde if verde(p) else rojo if rojo(p) else None
                if es is None:
                    x += 3
                    continue
                a = b = x
                while a > 130 and es(self.px(a - 1, y)):
                    a -= 1
                while b < fin and es(self.px(b + 1, y)):
                    b += 1
                if 4 <= b - a + 1 <= 120:
                    anchos.append(b - a + 1)
                x = b + 2
        return sorted(anchos)[len(anchos) // 2] if len(anchos) >= 6 else None

    def plataforma_a_la_vista(self):
        for y in range(self.h - 36, self.h - 5, 2):
            n = 0
            for x in range(6, 100, 2):
                r, g, b = self.px(x, y)
                if r > 150 and g < 95 and (b < 95):
                    n += 1
            if n >= 14:
                return True
        return False

    def submenu(self, caja):
        y0, x0, _ = caja
        col = x0 - 227
        blitz, bina, digi = (self.px(col, y0 + 121), self.px(col, y0 + 167), self.px(col, y0 + 212))
        es_sub = lambda c: _cerca(c, _SUB, 6) or _cerca(c, _SEL, 6)
        if es_sub(blitz) and es_sub(bina) and es_sub(digi):
            return 'binarias' if _cerca(bina, _SEL, 6) else 'abierto'
        return 'cerrado'

    def fila(self, caja, n):
        y0, x0, _ = caja
        yc = y0 + 101 + _ALTO_FILA * n
        blancos = 0
        for y in range(yc - 13, yc + 3):
            for x in range(x0 + 45, x0 + 220, 2):
                if min(self.px(x, y)) > 215:
                    blancos += 1
        naranjas = 0
        for y in range(yc, yc + 17):
            for x in range(x0 + 5, x0 + 40):
                r, g, b = self.px(x, y)
                if r > 200 and 90 < g < 170 and (b < 60):
                    naranjas += 1
        return (blancos >= 12, naranjas >= 40)

class ListadorActivo(QObject):

    def __init__(self, webview, log=None, parent=None):
        super().__init__(parent or webview)
        self.web = webview
        self._log = log or (lambda *_: None)
        self._ocupado = False
        self._turno = 0

    def _destino(self):
        w = self.web.focusProxy()
        if w is None:
            hijos = self.web.findChildren(QWidget)
            w = hijos[0] if hijos else self.web
        return w

    def _raton(self, tipo, x, y, boton, botones):
        w = self._destino()
        ev = QMouseEvent(tipo, QPointF(x, y), QPointF(w.mapToGlobal(QPoint(int(x), int(y)))), boton, botones, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(w, ev)

    def _mover(self, x, y):
        self._raton(QEvent.Type.MouseMove, x, y, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton)

    def _rueda(self, x, y, muescas):
        w = self._destino()
        ev = QWheelEvent(QPointF(x, y), QPointF(w.mapToGlobal(QPoint(int(x), int(y)))), QPoint(0, 0), QPoint(0, 120 * muescas), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(w, ev)

    def _clic(self, x, y, tope=_FRANJA_COMPRA):
        if x > self.web.width() * tope:
            raise RuntimeError(f'clic rechazado en ({int(x)},{int(y)}): franja de los botones de compra')
        self._mover(x, y)
        self._raton(QEvent.Type.MouseButtonPress, x, y, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton)
        self._raton(QEvent.Type.MouseButtonRelease, x, y, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton)
    _TECLAS = {'/': Qt.Key.Key_Slash, ' ': Qt.Key.Key_Space, '(': Qt.Key.Key_ParenLeft, ')': Qt.Key.Key_ParenRight, '-': Qt.Key.Key_Minus, '.': Qt.Key.Key_Period}

    def _tecla(self, key, texto=''):
        w = self._destino()
        QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, int(key), Qt.KeyboardModifier.NoModifier, texto))
        QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyRelease, int(key), Qt.KeyboardModifier.NoModifier, texto))

    def _letra(self, ch):
        if ch in self._TECLAS:
            key = self._TECLAS[ch]
        elif ch.isalpha():
            key = getattr(Qt.Key, f'Key_{ch.upper()}')
        elif ch.isdigit():
            key = getattr(Qt.Key, f'Key_{ch}')
        else:
            return
        self._tecla(key.value if hasattr(key, 'value') else key, ch)

    def _luego(self, ms, fn):
        turno = self._turno
        QTimer.singleShot(int(ms), lambda: self._seguro(fn) if turno == self._turno else None)

    def _suelta_recogida(self):
        if self._ocupado and getattr(self, '_activo', None) in ('fin de ronda', 'cartel del resultado', 'de lejos'):
            self._fin(True, 'lo dejé a medias: la ventana tiene otra cosa que hacer')

    def _seguro(self, fn):
        if not self._ocupado:
            return
        try:
            fn()
        except Exception as e:
            self._fin(False, f'error al manejar la plataforma: {e}')

    def _muestra(self, foto=None):
        return leer_titulo((foto or _Foto(self.web)).px)

    def poner(self, activo, active_id, al_terminar):
        self._suelta_recogida()
        if self._ocupado:
            al_terminar(False, 'ya estaba poniendo otro activo')
            return
        self._ocupado = True
        self._turno += 1
        self._cb = al_terminar
        self._activo = activo
        self._t0 = time.time()
        self._textos, self._otc = nombres_en_plataforma(activo)
        self._quiere = base_y_tipo(activo)
        self._vuelta = 0
        if not self._textos:
            self._fin(False, f'no sé cómo se llama {activo} en la plataforma')
            return
        if self._quiere[0] not in _FORMAS:
            self._fin(False, f'no tengo la muestra del nombre de {activo} para reconocerlo en el gráfico')
            return
        self._seguro(self._paso_ya_esta)

    def _paso_ya_esta(self):
        foto = _Foto(self.web)
        if self._muestra(foto) == self._quiere:
            if foto.buscador() is not None:
                self._tecla(Qt.Key.Key_Escape.value)
                self._luego(500, self._confirmar_ya_estaba)
            else:
                self._fin(True, 'ya estaba en el gráfico')
            return
        self._intento_abrir = 0
        self._abrir()

    def _confirmar_ya_estaba(self):
        if self._muestra() == self._quiere:
            self._fin(True, 'ya estaba en el gráfico')
        else:
            self._fin(False, f'el gráfico dejó de mostrar {self._activo} al cerrar el selector')

    def _abrir(self):
        if _Foto(self.web).buscador() is not None:
            self._buscar(0)
            return
        self._intento_abrir += 1
        self._clic(*_NOMBRE_ACTIVO)
        self._espera_selector(time.time() + 3.0)

    def _espera_selector(self, limite):
        if _Foto(self.web).buscador() is not None:
            self._luego(250, lambda: self._buscar(0))
        elif time.time() < limite:
            self._luego(150, lambda: self._espera_selector(limite))
        elif self._intento_abrir < 2:
            self._abrir()
        else:
            self._fin(False, 'no se abrió el selector de activos (ventana muy pequeña o algo lo tapa)')

    def _buscar(self, i_texto, otra_vez=False):
        caja = _Foto(self.web).buscador()
        if caja is None:
            self._otra_vez('el selector de activos se cerró solo')
            return
        y0, x0, x1 = caja
        self._i_texto = i_texto
        if not otra_vez:
            self._reescrito = False
        texto = self._textos[i_texto]
        self._ancho_texto = ancho_esperado(texto)
        self._clic(x1 - 15, y0 + 15)

        def escribir():
            c = _Foto(self.web).buscador()
            if c is None:
                self._otra_vez('el selector de activos se cerró solo')
                return
            self._clic(c[1] + 150, c[0] + 15)
            for k, ch in enumerate(texto):
                self._luego(120 + 28 * k, lambda ch=ch: self._letra(ch))
            self._luego(120 + 28 * len(texto) + 60, self._lista_empieza)
        self._luego(180, escribir)

    def _lista_empieza(self):
        ahora = time.time()
        self._t_texto = ahora
        self._lim_lista = ahora + _ESPERA_LISTA
        self._ancho_antes, self._t_ancho = (-1, ahora)
        self._pulsado = None
        self._t_binarias = None
        self._fila_antes = None
        self._lista()

    def _lista(self):
        foto = _Foto(self.web)
        caja = foto.buscador()
        if caja is None:
            self._otra_vez('el selector de activos se cerró solo')
            return
        y0, x0, _ = caja
        ahora = time.time()
        texto = self._textos[self._i_texto]
        esperado, exacto = self._ancho_texto
        ancho = tinta_buscador(foto.px, caja)
        if ancho != self._ancho_antes:
            self._ancho_antes, self._t_ancho = (ancho, ahora)
        quieto = ahora - self._t_ancho
        entero = exacto and abs(ancho - esperado) <= 1 and (quieto >= 0.09) or (ancho >= 0.9 * esperado and quieto >= 0.8)
        sobra = exacto and ancho > esperado + 2 and (quieto >= 0.4)
        falta = not entero and quieto >= 0.4 and (ahora - self._t_texto > _ESPERA_TEXTO)
        if sobra or falta:
            if not self._reescrito:
                self._reescrito = True
                self._buscar(self._i_texto, otra_vez=True)
                return
            entero = True
        estado = foto.submenu(caja)
        n, leida = self._fila_del_activo(foto, caja) if estado == 'binarias' else (None, False)
        misma = n is not None and n == self._fila_antes
        self._fila_antes = n
        if entero and estado == 'binarias':
            if self._t_binarias is None:
                self._t_binarias = ahora
            lleva = ahora - self._t_binarias
            if misma and (leida or lleva >= 1.0):
                self._clic(x0 + 100, y0 + 101 + _ALTO_FILA * n)
                self._espera_grafico(time.time() + 6.0)
                return
            if n is None and lleva > _ESPERA_FILA:
                if self._i_texto + 1 < len(self._textos):
                    self._buscar(self._i_texto + 1)
                else:
                    self._fin(False, f'{self._activo} no aparece abierto en Binarias')
                return
        elif entero:
            self._t_binarias = None
            espera = self._pulsado is not None and self._pulsado[0] == estado and (ahora - self._pulsado[1] < _ESPERA_CLIC)
            if not espera:
                if estado == 'abierto':
                    self._clic(x0 - 150, y0 + 167)
                else:
                    self._clic(x0 - 150, y0 + 73)
                self._pulsado = (estado, ahora)
        if ahora < self._lim_lista:
            self._luego(_MIRADA, self._lista)
        elif not entero:
            self._otra_vez(f'el buscador no terminó de escribir «{texto}» (la plataforma iba lenta)')
        elif estado != 'binarias':
            self._otra_vez('no pude entrar a Opciones → Binarias en el selector')
        else:
            self._fin(False, f'{self._activo} no aparece abierto en Binarias')

    def _fila_del_activo(self, foto, caja):
        sin_leer = None
        for k in range(3):
            existe, otc = foto.fila(caja, k)
            if not existe:
                continue
            nombre = leer_fila(foto.px, caja, k)
            if nombre == self._quiere:
                return (k, True)
            if nombre is None and otc == self._otc and (sin_leer is None):
                sin_leer = k
        if sin_leer is not None and (not foto.fila(caja, 3)[0]):
            return (sin_leer, False)
        return (None, False)

    def _otra_vez(self, motivo):
        if self._vuelta >= 1 or time.time() - self._t0 > _TOPE_REINTENTO:
            self._fin(False, motivo)
            return
        self._vuelta += 1
        self._log(f'↻ Gráfico → {self._activo}: {motivo}; lo intento otra vez')
        if _Foto(self.web).buscador() is not None:
            self._tecla(Qt.Key.Key_Escape.value)
        self._mover(*_FUERA)
        self._luego(500, self._paso_ya_esta)

    def _espera_grafico(self, limite):
        foto = _Foto(self.web)
        visto = self._muestra(foto)
        abierto = foto.buscador() is not None
        if visto == self._quiere and (not abierto):
            self._mover(*_FUERA)
            self._luego(2300, self._cerrar_bien)
        elif abierto and time.time() > limite - 3.5:
            self._otra_vez(f'el clic en {self._activo} no hizo efecto (el selector siguió abierto)')
        elif time.time() < limite:
            self._luego(250, lambda: self._espera_grafico(limite))
        else:
            self._otra_vez(f'el gráfico no quedó en {self._activo} ({self._dice(visto)})')

    @staticmethod
    def _dice(visto):
        if not visto:
            return 'no se reconoce el nombre que muestra'
        return f"muestra {visto[0]}{('-OTC' if visto[1] else '')}"

    def _cerrar_bien(self):
        if _Foto(self.web).buscador() is not None:
            self._tecla(Qt.Key.Key_Escape.value)
            self._luego(400, self._confirmar_puesto)
        else:
            self._confirmar_puesto()

    def _confirmar_puesto(self):
        visto = self._muestra()
        if visto == self._quiere:
            self._fin(True, 'puesto')
        else:
            self._fin(False, f'el gráfico no quedó en {self._activo} ({self._dice(visto)})')

    def listar_op(self, al_terminar=None):
        self._suelta_recogida()
        if self._ocupado:
            if al_terminar:
                al_terminar(False, 'estaba poniendo un activo en el gráfico')
            return
        self._ocupado = True
        self._turno += 1
        self._cb = al_terminar
        self._activo = 'operación'
        self._t0 = time.time()
        self._seguro(lambda: self._op_portafolio(0))

    def _op_portafolio(self, vueltas):
        foto = _Foto(self.web)
        if foto.buscador() is not None and vueltas < 2:
            self._tecla(Qt.Key.Key_Escape.value)
            self._luego(500, lambda: self._op_portafolio(vueltas + 1))
            return
        self._port_abierto = foto.px(*_PIXEL_PORTAFOLIO)[0] > 38
        if self._port_abierto:
            self._op_fila(0)
        else:
            self._clic(*_BOTON_PORTAFOLIO)
            self._luego(800, lambda: self._op_fila(0))

    def _op_fila(self, intento):
        foto = _Foto(self.web)
        panel = foto.panel_portafolio()
        ys = foto.filas_naranjas(76, foto.w - 10, panel[0], panel[1]) if panel else []
        if ys:
            grupo = [ys[0]]
            for y in ys[1:]:
                if y - grupo[-1] > 3:
                    break
                grupo.append(y)
            y_fila = (grupo[0] + grupo[-1]) / 2
            self._antes = (leer_pestanas(foto.px, foto.w), leer_titulo(foto.px))
            self._clic(_X_FILA_OP, y_fila)
            como = 'portafolio ya abierto' if self._port_abierto else 'clic en Portafolio'
            self._hecho = f'listada arriba ({como}, clic en la op en y={y_fila:.0f})'
            self._luego(1500, lambda: self._op_repetida(time.time() + 12.0))
        elif intento < 4:
            self._luego(500, lambda: self._op_fila(intento + 1))
        elif panel is None:
            self._fin(False, 'el panel del portafolio no quedó abierto (no se clicó)')
        else:
            self._fin(False, 'no encontré la fila de la operación en el panel (no se clicó)')

    def _op_repetida(self, limite):
        (xs0, a0), t0 = self._antes
        if a0 is None or t0 is None:
            self._fin(True, f'{self._hecho}; no cerré ninguna pestaña (no vi cuál estaba activa antes del clic)')
            return
        foto = _Foto(self.web)
        xs1, a1 = leer_pestanas(foto.px, foto.w)
        t1 = leer_titulo(foto.px)
        n0, n1 = (max(1, len(xs0)), max(1, len(xs1)))
        if n1 == n0 + 1 and a1 is not None and (a1 != a0) and (t1 == t0) and (a0 < len(xs1)):
            self._sobran = pestanas_sobrantes(foto.px, xs1, a1, a0)
            self._cerradas = 0
            self._op_cerrar(n1, t0)
        elif time.time() < limite:
            self._luego(500, lambda: self._op_repetida(limite))
        elif n1 != n0 + 1:
            self._fin(True, f'{self._hecho}; no cerré ninguna pestaña (no apareció una pestaña nueva: había {n0}, hay {n1})')
        elif t1 != t0:
            self._fin(True, f'{self._hecho}; no cerré ninguna pestaña (la de antes era de otro activo)')
        else:
            self._fin(True, f'{self._hecho}; no cerré ninguna pestaña (no reconocí cuál es la activa)')

    def _op_dice_cierres(self, t0):
        if self._cerradas == 1:
            return f'cerrada la otra pestaña de {t0[0]}'
        return f'cerradas {self._cerradas} pestañas repetidas (la otra de {t0[0]} y las que estaban de más)'

    def _op_cerrar(self, n, t0):
        if not self._sobran:
            self._fin(True, f'{self._hecho}; {self._op_dice_cierres(t0)}')
            return
        foto = _Foto(self.web)
        xs, act = leer_pestanas(foto.px, foto.w)
        k = self._sobran[0]
        if max(1, len(xs)) != n or act is None or k >= len(xs) or (k == act) or (leer_titulo(foto.px) != t0):
            hechas = f'{self._op_dice_cierres(t0)} y paré' if self._cerradas else 'no cerré ninguna pestaña'
            self._fin(True, f'{self._hecho}; {hechas} (la barra de pestañas cambió mientras tanto)')
            return
        self._sobran.pop(0)
        self._clic(*xs[k])
        self._luego(400, lambda: self._op_confirma_cierre(time.time() + 2.5, n - 1, t0))

    def _op_confirma_cierre(self, limite, n, t0):
        foto = _Foto(self.web)
        xs2, _ = leer_pestanas(foto.px, foto.w)
        if max(1, len(xs2)) == n and leer_titulo(foto.px) == t0:
            self._cerradas += 1
            self._op_cerrar(n, t0)
        elif time.time() < limite:
            self._luego(300, lambda: self._op_confirma_cierre(limite, n, t0))
        elif self._cerradas:
            self._fin(True, f'{self._hecho}; {self._op_dice_cierres(t0)}; pulsé cerrar otra y no pude confirmar que se cerró')
        else:
            self._fin(True, f'{self._hecho}; pulsé cerrar la otra pestaña pero no pude confirmar que se cerró')

    def recoger(self, al_terminar=None, _vez=0):
        if self._ocupado and getattr(self, '_activo', None) == 'cartel del resultado' and (_vez < 6):
            QTimer.singleShot(600, lambda: self.recoger(al_terminar, _vez + 1))
            return
        if self._ocupado:
            if al_terminar:
                al_terminar(False, 'la ventana estaba ocupada con la plataforma')
            return
        self._ocupado = True
        self._turno += 1
        self._cb = al_terminar
        self._activo = 'fin de ronda'
        self._t0 = time.time()
        self._hechos = []
        self._seguro(lambda: self._rec_cartel(0))

    def _rec_cartel(self, intento):
        foto = _Foto(self.web)
        if foto.buscador() is not None:
            self._fin(True, 'no toqué nada (el selector de activos está abierto)')
            return
        panel = foto.panel_portafolio()
        if panel and foto.filas_naranjas(76, foto.w - 10, panel[0], panel[1]):
            self._fin(True, 'no toqué nada (queda una operación abierta)')
            return
        equis = foto.cartel_resultado(panel[0] - 30 if panel else None)
        if equis and intento < 2:
            self._clic(*equis, tope=_FRANJA_CARTEL)
            self._luego(600, lambda: self._rec_cartel(intento + 1))
            return
        if equis:
            self._hechos.append('pulsé la «x» del cartel del resultado y sigue ahí')
        elif intento:
            self._hechos.append('cartel del resultado cerrado')
        if panel is not None and foto.px(*_PIXEL_PORTAFOLIO)[0] > 38:
            self._clic(*_BOTON_PORTAFOLIO)
            self._mover(*_FUERA)
            self._luego(800, lambda: self._rec_confirma(time.time() + 2.0))
        else:
            self._rec_fin()

    def _rec_confirma(self, limite):
        if _Foto(self.web).panel_portafolio() is None:
            self._hechos.append('portafolio plegado')
            self._rec_fin()
        elif time.time() < limite:
            self._luego(300, lambda: self._rec_confirma(limite))
        else:
            self._hechos.append('pulsé Portafolio y no pude confirmar que se plegó')
            self._rec_fin()

    def _rec_fin(self):
        self._fin(True, '; '.join(self._hechos) if self._hechos else 'no había nada que recoger')

    def quitar_cartel(self, al_terminar, espera=0.0):
        if self._ocupado:
            al_terminar(False, 'la ventana estaba ocupada con la plataforma')
            return
        if not espera:
            try:
                foto = _Foto(self.web)
                panel = foto.panel_portafolio()
                hay = foto.cartel_resultado(panel[0] - 30 if panel else None) is not None
            except Exception as e:
                al_terminar(False, f'no pude mirar el gráfico: {e}')
                return
            debia = getattr(self, '_cartel_pendiente', False)
            self._cartel_pendiente = False
            if not hay:
                if debia:
                    self._log('⚠️ Gráfico → cartel del resultado: no lo vi antes de la captura de la señal')
                al_terminar(True, '')
                return
        self._ocupado = True
        self._turno += 1
        self._cb = al_terminar
        self._activo = 'cartel del resultado'
        self._t0 = time.time()
        self._seguro(lambda: self._cartel_paso(0, time.time() + espera))

    def alejar(self, al_terminar=None):
        listo = al_terminar or (lambda *_: None)
        if self._ocupado:
            listo(False, 'la ventana estaba ocupada con la plataforma')
            return
        try:
            ancho = _Foto(self.web).ancho_de_vela()
        except Exception as e:
            listo(False, f'no pude medir las velas: {e}')
            return
        if ancho is None or ancho <= _VELA_LEJOS:
            listo(True, '')
            return
        self._ocupado = True
        self._turno += 1
        self._cb = listo
        self._activo = 'de lejos'
        self._t0 = time.time()
        self._seguro(lambda: self._alejar_paso(ancho, ancho, -1, 0))

    def _alejar_paso(self, inicial, ancho, sentido, pasos):
        foto = _Foto(self.web)
        if pasos:
            ahora = foto.ancho_de_vela()
            if ahora is None or ahora <= _VELA_LEJOS:
                self._fin(True, f"velas de {inicial} a {(ahora if ahora is not None else 'menos de 3')} px")
                return
            if ahora > ancho * 1.05 and pasos <= 3:
                sentido = -sentido
            elif pasos == _RUEDA_PACIENCIA and abs(ahora - inicial) <= 1:
                self._fin(False, f'la ruedita no movió el gráfico (velas de {ahora} px)')
                return
            ancho = ahora
        if pasos >= 25 or time.time() - self._t0 > 5:
            self._fin(False, f'se quedó a medias (velas de {inicial} a {ancho} px)')
            return
        x, y = (foto.w * 0.72, 90 + ((foto.panel_portafolio() or (foto.h,))[0] - 90) * 0.55)
        self._mover(x, y)
        self._rueda(x, y, sentido * (_RUEDA[0] if ancho > 30 else _RUEDA[1] if ancho > 14 else _RUEDA[2]))
        self._luego(170, lambda: self._alejar_paso(inicial, ancho, sentido, pasos + 1))

    def esperar_cartel(self, al_terminar, espera=2.0):
        t0 = time.time()
        self._cartel_pendiente = True

        def mirar():
            try:
                foto = _Foto(self.web)
                panel = foto.panel_portafolio()
                visto = foto.cartel_resultado(panel[0] - 30 if panel else None) is not None
            except Exception as e:
                self._log(f'⚠️ Gráfico → captura del resultado: no pude mirar el cartel: {e}')
                al_terminar(False)
                return
            seg = time.time() - t0
            if visto or seg >= espera:
                self._log(f"✅ Gráfico → captura del resultado: {('con el cartel a la vista' if visto else 'no vi el cartel')} ({seg:.1f}s)")
                al_terminar(visto)
            else:
                QTimer.singleShot(350, mirar)
        mirar()

    def _cartel_paso(self, clics, limite):
        foto = _Foto(self.web)
        if foto.buscador() is not None:
            self._fin(True, 'no toqué nada (el selector de activos está abierto)')
            return
        panel = foto.panel_portafolio()
        equis = foto.cartel_resultado(panel[0] - 30 if panel else None)
        if equis is None:
            if clics:
                self._luego(250, lambda: self._fin(True, 'cerrado'))
            elif time.time() < limite:
                self._luego(350, lambda: self._cartel_paso(0, limite))
            else:
                self._fin(True, 'no lo vi')
            return
        if clics >= 3:
            self._fin(True, 'pulsé su «x» y sigue ahí')
            return
        self._clic(*equis, tope=_FRANJA_CARTEL)
        self._mover(*_FUERA)
        self._luego(450, lambda: self._cartel_paso(clics + 1, limite))

    def _fin(self, ok, motivo):
        if not self._ocupado:
            return
        self._ocupado = False
        try:
            if not ok and _Foto(self.web).buscador() is not None:
                self._tecla(Qt.Key.Key_Escape.value)
            self._mover(*_FUERA)
        except Exception:
            pass
        seg = time.time() - self._t0
        self._log(f"{('✅' if ok else '⚠️')} Gráfico → {self._activo}: {motivo} ({seg:.1f}s)")
        cb, self._cb = (self._cb, None)
        if cb:
            cb(ok, motivo)

def plataforma_a_la_vista(webview) -> bool:
    return _Foto(webview).plataforma_a_la_vista()