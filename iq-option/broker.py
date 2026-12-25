NOMBRE = 'IQ Option'
TITULO = 'GRACEDING IQ'
SITIO = 'https://iqoption.com/traderoom'
ORIGEN = 'https://iqoption.com'
SESION = 'graceding_iq_session'
BARRA_PORT = (48, 43, 40)
PORT_ABIERTO = 50

def vela_sube(p):
    return p[0] < 45 and p[1] > 105 and (75 < p[2] < 135) or (p[1] > 145 and p[0] < 75 and (p[2] < 95))

def vela_baja(p):
    return 118 < p[0] < 185 and max(p) - min(p) < 9 or (p[0] > 165 and p[1] < 60 and (p[2] < 45))
BORDE = (50, 45, 42)
BORDE_TOL = 4

def zona_menu(c):
    if max(abs(c[0] - 34), abs(c[1] - 30), abs(c[2] - 27)) > 5:
        return None
    s = sum(c)
    return 'elegida' if s >= 95 else 'submenu' if s >= 87 else None
NOTA_VELAS = 'En la captura, las velas verdes son las que suben y las rojas o grises las que bajan.'
RUEDA = (4, 3, 3)
RUEDA_PACIENCIA = 7
PALABRA = ('######..######..#####..##...##..##.....########...##.....#####.....####..', '#######.######.#######.##...##..##.....########...###....######...######.', '##...##.##.....##...##.##...##..##........##.....####....##...##.##....#.', '##..###.##......##.....##...##..##........##.....##.##...##...##.##....##', '######..#####....####..##...##..##........##.....##.##...##...##.##....##', '##.###..##.........###.##...##..##........##....######...##...##.##....##', '##..##..##.....##...##.##...##..##........##....#######..##...##.##....#.', '##..##..######.#######.#######..######....##....##...##..######...######.', '##...##.######..#####...####....######....##...##....###.#####.....####..')
PALABRA_EQUIS = (124.5, -1.0)