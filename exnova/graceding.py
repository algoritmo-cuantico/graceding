import sys
import os
import json
import time
import ctypes
import asyncio
from datetime import datetime
import cuenta_grace
if __name__ == '__main__' and cuenta_grace.atender(sys.argv[1:]):
    sys.exit(0)
os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = (os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS', '') + ' --ignore-gpu-blocklist').strip()
from PyQt6.QtWidgets import QApplication, QMainWindow, QWidget, QSplitter, QVBoxLayout, QHBoxLayout, QTextEdit, QLineEdit, QPushButton, QStatusBar, QLabel, QFrame, QSystemTrayIcon, QMenu, QDialog, QSpinBox, QDoubleSpinBox, QComboBox, QDialogButtonBox, QFormLayout
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage, QWebEngineScript
from PyQt6.QtCore import Qt, QUrl, QTimer, pyqtSignal, QObject, QThread, QSize, QRect, QRectF, QPointF
from PyQt6.QtGui import QIcon, QFont, QColor, QTextCursor, QAction, QPixmap, QPainter, QPen, QBrush, QLinearGradient, QPolygonF, QCursor
import grace_engine
import listar_activo
import interfaz_grace as cara
if getattr(sys, 'frozen', False):
    EXE_DIR = os.path.dirname(sys.executable)
    BASE_DIR = sys._MEIPASS
else:
    EXE_DIR = os.path.dirname(os.path.abspath(__file__))
    BASE_DIR = EXE_DIR
ICON_PATH = os.path.join(BASE_DIR, 'grace.ico')
LOGO_PATH = os.path.join(BASE_DIR, 'assets', 'logo_grace.png')
MARCA_PATH = os.path.join(BASE_DIR, 'assets', 'franja_marca.png')
EXNOVA_URL = 'https://trade.exnova.com/traderoom'
COLORS = {'bg_dark': cara.TINTA, 'bg_panel': '#030a14', 'bg_chat': cara.TINTA, 'accent': cara.NEON, 'accent_green': cara.VERDE, 'accent_yellow': cara.AMBAR, 'text': cara.TEXTO, 'text_dim': cara.TENUE, 'input_bg': '#06101e', 'border': '#0f3a57'}
STYLESHEET = f"\n    QMainWindow {{\n        background-color: #0d5c8a;\n    }}\n    QSplitter::handle {{\n        background-color: rgba(25, 182, 255, 0.80);\n    }}\n    QStatusBar {{\n        background-color: {COLORS['bg_panel']};\n        color: {COLORS['text_dim']};\n        border-top: 1px solid rgba(25, 182, 255, 0.55);\n        min-height: 22px;\n        max-height: 22px;\n    }}\n    QStatusBar::item {{\n        border: none;\n        border-right: 1px solid rgba(25, 182, 255, 0.22);\n    }}\n    QSizeGrip {{\n        background: transparent;\n        width: 14px;\n        height: 14px;\n    }}\n"

def _letra(puntos, espacio=0.0, negrita=False, familia='Bahnschrift'):
    f = QFont(familia)
    f.setPointSizeF(puntos)
    f.setBold(negrita)
    if espacio:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, espacio)
    return f

def _barra_oscura(widget):
    try:
        hwnd = int(widget.winId())
        valor = ctypes.c_int(1)
        for atributo in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(valor), ctypes.sizeof(valor)) == 0:
                break
    except Exception:
        pass

def _ws_abierto(ws):
    if ws is None:
        return False
    try:
        if hasattr(ws, 'closed'):
            return not ws.closed
        estado = getattr(ws, 'state', None)
        if estado is not None:
            return getattr(estado, 'name', str(estado)).upper() == 'OPEN'
    except Exception:
        pass
    return True

class _PaginaPanel(QWebEnginePage):
    aviso = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cargas = 0

    def javaScriptConsoleMessage(self, level, message, line, source):
        try:
            if message.startswith(cara.PREFIJO_PAGINA):
                dato = json.loads(message[len(cara.PREFIJO_PAGINA):])
                if isinstance(dato, dict):
                    self.aviso.emit(dato)
            elif message.startswith('GRACE!'):
                print(f'[PANEL] {message}')
        except Exception:
            pass

    def acceptNavigationRequest(self, url, tipo, principal):
        if not principal:
            return True
        if url.isLocalFile() and url.toLocalFile().replace('\\', '/').endswith('/_chat.html') and (tipo != QWebEnginePage.NavigationType.NavigationTypeReload):
            self._cargas += 1
            return True
        return False

class ChatPanel(QWidget):
    message_sent = pyqtSignal(str)
    operar_pedido = pyqtSignal()
    stop_pedido = pyqtSignal()
    modelo_pedido = pyqtSignal(str)
    esfuerzo_pedido = pyqtSignal(str)
    TOPE_TARJETAS = 400

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tarjetas = []
        self._marcador = (0, 0, 0)
        self._ronda = {'total': 0, 'res': [], 'encurso': 0, 'activa': 0, 'texto': 'EN ESPERA'}
        self._vivo = (False, 'CONECTANDO')
        self._modelo = ('', '')
        self._pensando_n = 0
        self._quieta = False
        self._chat_loaded = False
        self._chat_messages_html = ''
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.chat_display = QWebEngineView()
        self._pagina = _PaginaPanel(self.chat_display)
        self._pagina.setBackgroundColor(QColor(cara.TINTA))
        self._pagina.aviso.connect(self._on_aviso_pagina)
        self.chat_display.setPage(self._pagina)
        self.chat_display.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        _bg_path = os.path.join(BASE_DIR, 'fondo_chat.png').replace('\\', '/')
        _logo = LOGO_PATH if os.path.exists(LOGO_PATH) else ICON_PATH
        _logo_path = _logo.replace('\\', '/')
        _chat_html_path = os.path.join(EXE_DIR, '_chat.html')
        with open(_chat_html_path, 'w', encoding='utf-8') as _f:
            _f.write(cara.html_panel(f'file:///{_bg_path}', f'file:///{_logo_path}'))
        self.chat_display.loadFinished.connect(self._on_chat_loaded)
        self.chat_display.setUrl(QUrl.fromLocalFile(_chat_html_path))
        layout.addWidget(self.chat_display)

    def _on_aviso_pagina(self, dato):
        orden, valor = (dato.get('c'), dato.get('v'))
        if orden == 'lista':
            self._pagina_lista()
        elif orden == 'decir':
            texto = str(valor or '').strip()
            if texto:
                self.add_message('OPERADOR', texto, is_user=True)
                self.message_sent.emit(texto)
        elif orden == 'boton':
            if valor in ('win', 'loss', 'draw', 'otra'):
                self.send_action(valor)
            elif valor == 'analizar':
                self.send_action('Analiza el mercado y dime cual es el mejor activo')
            elif valor == 'senal':
                self.send_action('Dame una señal para ese activo')
            elif valor == 'operar':
                self.operar_pedido.emit()
            elif valor == 'stop':
                self.stop_pedido.emit()
        elif orden == 'modelo':
            self.modelo_pedido.emit(str(valor or ''))
        elif orden == 'esfuerzo':
            self.esfuerzo_pedido.emit(str(valor or ''))

    def send_action(self, action):
        self.add_message('OPERADOR', action, is_user=True)
        self.message_sent.emit(action)

    @staticmethod
    def _js_dato(dato):
        return json.dumps(dato, ensure_ascii=False).replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')

    def _js(self, codigo):
        if self._chat_loaded:
            try:
                self._pagina.runJavaScript(codigo)
            except Exception:
                pass

    def _on_chat_loaded(self, ok=True):
        self._pagina_lista()

    def _pagina_lista(self):
        self._chat_loaded = True
        self._js('G.limpiar();G.varios(%s);' % self._js_dato(self._tarjetas))
        self._js('G.marcador(%d,%d,%d);' % self._marcador)
        self._js('G.ronda(%s);' % self._js_dato(self._ronda))
        self._js('G.vivo(%s,%s);' % ('true' if self._vivo[0] else 'false', self._js_dato(self._vivo[1])))
        self._js('G.quieta(%s);' % ('true' if self._quieta else 'false'))
        self._js('G.modelos(%s,%s);' % (self._js_dato([list(m) for m in cara.MODELOS]), self._js_dato([list(e) for e in cara.ESFUERZOS])))
        self._js('G.modelo(%s,%s);' % (self._js_dato(self._modelo[0]), self._js_dato(self._modelo[1])))

    def _poner(self, tarjeta):
        k = tarjeta.get('k')
        hay = next((i for i, t in enumerate(self._tarjetas) if t.get('k') == 'pensando'), None)
        if k == 'pensando' and hay is not None:
            return
        if k == 'sys' and hay is not None:
            self._tarjetas.insert(hay, tarjeta)
        else:
            if k != 'pensando' and k != 'yo':
                self._tarjetas = [t for t in self._tarjetas if t.get('k') != 'pensando']
            self._tarjetas.append(tarjeta)
        if len(self._tarjetas) > self.TOPE_TARJETAS:
            self._tarjetas = self._tarjetas[-self.TOPE_TARJETAS:]
        self._js('G.add(%s);' % self._js_dato(tarjeta))
        if k not in ('pensando', 'yo', 'sys') and self._pensando_n > 0:
            self._poner({'k': 'pensando', 'h': cara.hora()})

    def add_message(self, sender, text, is_user=False):
        if is_user:
            self._poner({'k': 'yo', 'h': cara.hora(), 't': str(text)})
            return
        for tarjeta in cara.clasificar(text):
            self._poner(tarjeta)

    def nota(self, texto, icono='◈', tono=''):
        self._poner({'k': 'sys', 'i': icono, 'tono': tono, 't': str(texto)})

    def cerrar(self):
        try:
            self._chat_loaded = False
            self._pagina.aviso.disconnect()
        except Exception:
            pass
        try:
            from PyQt6 import sip
            self.chat_display.setPage(None)
            sip.delete(self._pagina)
        except Exception:
            pass

    def quitar_pensando(self):
        self._tarjetas = [t for t in self._tarjetas if t.get('k') != 'pensando']
        self._js('G.quitaPensando();')

    def pensando(self, si):
        self._pensando_n = max(0, self._pensando_n + (1 if si else -1))
        if self._pensando_n > 0:
            self._poner({'k': 'pensando', 'h': cara.hora()})
        else:
            self.quitar_pensando()

    def quieta(self, si):
        si = bool(si)
        if si != self._quieta:
            self._quieta = si
            self._js('G.quieta(%s);' % ('true' if si else 'false'))

    def update_score(self, wins, losses, draws=0):
        nuevo = (int(wins), int(losses), int(draws))
        if nuevo != self._marcador:
            self._marcador = nuevo
            self._js('G.marcador(%d,%d,%d);' % nuevo)

    def set_ronda(self, ronda):
        if ronda != self._ronda:
            self._ronda = dict(ronda)
            self._js('G.ronda(%s);' % self._js_dato(self._ronda))

    def set_vivo(self, si, texto):
        nuevo = (bool(si), str(texto))
        if nuevo != self._vivo:
            self._vivo = nuevo
            self._js('G.vivo(%s,%s);' % ('true' if nuevo[0] else 'false', self._js_dato(nuevo[1])))

    def set_modelo(self, modelo, esfuerzo):
        nuevo = (str(modelo or ''), str(esfuerzo or ''))
        if nuevo != self._modelo:
            self._modelo = nuevo
            self._js('G.modelo(%s,%s);' % (self._js_dato(nuevo[0]), self._js_dato(nuevo[1])))

class Franja(QWidget):
    ALTO = 34
    ANCHO_BOTON = 46

    def __init__(self, ventana):
        super().__init__(ventana)
        self._ventana = ventana
        self.setFixedHeight(self.ALTO)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._marca = QPixmap(MARCA_PATH) if os.path.exists(MARCA_PATH) else QPixmap()
        self._vivo = False
        self._vivo_txt = 'CONECTANDO'
        self._ronda_txt = ''
        self._encima = -1
        self._apretado = -1

    def set_estado(self, vivo, vivo_txt, ronda_txt):
        nuevo = (bool(vivo), str(vivo_txt), str(ronda_txt))
        if nuevo != (self._vivo, self._vivo_txt, self._ronda_txt):
            self._vivo, self._vivo_txt, self._ronda_txt = nuevo
            self.update()

    def _boton_en(self, pos):
        x = pos.x() - (self.width() - 3 * self.ANCHO_BOTON)
        if x < 0 or pos.y() < 0 or pos.y() >= self.ALTO:
            return -1
        return min(2, int(x // self.ANCHO_BOTON))

    def _ficha(self, p, x, texto, color):
        p.setFont(_letra(7.6, 1.8))
        ancho = p.fontMetrics().horizontalAdvance(texto) + 22
        alto, y, sesgo = (18, (self.ALTO - 18) / 2.0, 4.5)
        forma = QPolygonF([QPointF(x + sesgo, y), QPointF(x + ancho + sesgo, y), QPointF(x + ancho - sesgo, y + alto), QPointF(x - sesgo, y + alto)])
        fondo = QColor(color)
        fondo.setAlpha(22)
        borde = QColor(color)
        borde.setAlpha(150)
        p.setBrush(QBrush(fondo))
        p.setPen(QPen(borde, 1))
        p.drawPolygon(forma)
        p.setPen(QColor(color))
        p.drawText(QRectF(x, y, ancho, alto), Qt.AlignmentFlag.AlignCenter, texto)
        return x + ancho + 10

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        ancho, alto = (self.width(), self.height())
        fondo = QLinearGradient(0, 0, 0, alto)
        fondo.setColorAt(0.0, QColor('#081526'))
        fondo.setColorAt(1.0, QColor('#030a14'))
        p.fillRect(self.rect(), QBrush(fondo))
        for i, alfa in enumerate((200, 75, 30, 10)):
            p.setPen(QPen(QColor(25, 182, 255, alfa), 1))
            p.drawLine(0, alto - 1 - i, ancho, alto - 1 - i)
        x = 6.0
        if not self._marca.isNull():
            w = self._marca.width() * (alto / float(self._marca.height()))
            p.drawPixmap(QRectF(x, 0, w, alto), self._marca, QRectF(self._marca.rect()))
            x += w + 4
        else:
            p.setFont(_letra(11, 5, True))
            p.setPen(QColor('#ffffff'))
            p.drawText(QRectF(x + 6, 0, 200, alto), Qt.AlignmentFlag.AlignVCenter, 'GRACEDING')
            x += 210
        x = self._ficha(p, x, ('● ' if self._vivo else '○ ') + self._vivo_txt, cara.VERDE if self._vivo else cara.AMBAR)
        if self._ronda_txt:
            self._ficha(p, x, self._ronda_txt, cara.NEON2)
        x0 = ancho - 3 * self.ANCHO_BOTON
        for i in range(3):
            caja = QRectF(x0 + i * self.ANCHO_BOTON, 0, self.ANCHO_BOTON, alto - 1)
            if i == self._encima:
                p.fillRect(caja, QColor(255, 59, 92, 215) if i == 2 else QColor(25, 182, 255, 46))
            cx, cy = (caja.center().x(), caja.center().y())
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor('#ffffff') if i == 2 and i == self._encima else QColor('#ff8ea0') if i == 2 else QColor('#a9dcff'), 1.3))
            if i == 0:
                p.drawLine(QPointF(cx - 5, cy + 1), QPointF(cx + 5, cy + 1))
            elif i == 1:
                if getattr(self._ventana, '_maxi', False):
                    p.drawRect(QRectF(cx - 5.5, cy - 2.5, 8, 8))
                    p.drawLine(QPointF(cx - 2.5, cy - 5.5), QPointF(cx + 5.5, cy - 5.5))
                    p.drawLine(QPointF(cx + 5.5, cy - 5.5), QPointF(cx + 5.5, cy + 2.5))
                else:
                    p.drawRect(QRectF(cx - 5, cy - 5, 10, 10))
            else:
                p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
                p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx - 5, cy + 5))
        p.end()

    def mouseMoveEvent(self, ev):
        b = self._boton_en(ev.position().toPoint())
        if b != self._encima:
            self._encima = b
            self.update()

    def leaveEvent(self, ev):
        if self._encima != -1:
            self._encima = -1
            self.update()

    def mousePressEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        b = self._boton_en(ev.position().toPoint())
        self._apretado = b
        if b == -1 and (not getattr(self._ventana, '_maxi', False)):
            try:
                handle = self._ventana.windowHandle()
                if handle is not None:
                    handle.startSystemMove()
            except Exception:
                pass

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        b = self._boton_en(ev.position().toPoint())
        if b != -1 and b == self._apretado:
            if b == 0:
                self._ventana.showMinimized()
            elif b == 1:
                self._ventana.alternar_maximizado()
            else:
                self._ventana.close()
        self._apretado = -1

    def mouseDoubleClickEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton and self._boton_en(ev.position().toPoint()) == -1:
            self._ventana.alternar_maximizado()
_exnova_profile = None

def get_exnova_profile():
    global _exnova_profile
    if _exnova_profile is None:
        storage_path = os.path.join(EXE_DIR, 'web_data')
        os.makedirs(storage_path, exist_ok=True)
        _exnova_profile = QWebEngineProfile('graceding_session')
        _exnova_profile.setPersistentStoragePath(storage_path)
        _exnova_profile.setCachePath(os.path.join(storage_path, 'cache'))
        _exnova_profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        _exnova_profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
    return _exnova_profile
_WS_HOOK_JS = "\n(function() {\n    if (window.__grace_ws_hooked) return;\n    window.__grace_ws_hooked = true;\n    window.__grace_ws_url = '';\n    window.__grace_ws_ssid = '';\n\n    var OrigSend = WebSocket.prototype.send;\n    WebSocket.prototype.send = function(data) {\n        try {\n            if (this.url) {\n                window.__grace_ws_url = this.url;\n                try {\n                    var msg = JSON.parse(data);\n                    if (msg.name === 'ssid' && msg.msg) {\n                        window.__grace_ws_ssid = msg.msg;\n                    }\n                    if (msg.name === 'authenticate' && msg.msg && msg.msg.ssid) {\n                        window.__grace_ws_ssid = msg.msg.ssid;\n                    }\n                } catch(e) {}\n            }\n        } catch(e) {}\n        return OrigSend.call(this, data);\n    };\n})();\n"
_WS_EXTRACT_JS = "\n(function() {\n    return JSON.stringify({\n        ws_url: window.__grace_ws_url || '',\n        ssid: window.__grace_ws_ssid || '',\n        hooked: !!window.__grace_ws_hooked\n    });\n})();\n"

class ExnovaWebView(QWebEngineView):

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ws_credentials = {'ws_url': '', 'ssid': ''}
        profile = get_exnova_profile()
        page = QWebEnginePage(profile, self)
        self.setPage(page)
        script = QWebEngineScript()
        script.setName('grace_ws_hook')
        script.setSourceCode(_WS_HOOK_JS)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(True)
        page.scripts().insert(script)
        self.loadFinished.connect(self._on_load_finished)
        self.load(QUrl(EXNOVA_URL))
        self._cred_timer = QTimer(self)
        self._cred_timer.timeout.connect(self._poll_ws_credentials)
        self._cred_timer.start(10000)

    def _on_load_finished(self, ok):
        if ok:
            self.page().runJavaScript(_WS_HOOK_JS)
            QTimer.singleShot(5000, self._poll_ws_credentials)

    def _poll_ws_credentials(self):

        def _on_result(val):
            try:
                if val:
                    parsed = json.loads(val)
                    ws_url = parsed.get('ws_url', '')
                    ssid = parsed.get('ssid', '')
                    hooked = parsed.get('hooked', False)
                    if ws_url and ssid:
                        if ws_url != self._ws_credentials.get('ws_url') or ssid != self._ws_credentials.get('ssid'):
                            print(f'[WS-POLL] ✅ CAPTURADO: URL={ws_url[:60]} SSID=...{ssid[-8:]}')
                        self._ws_credentials = {'ws_url': ws_url, 'ssid': ssid}
                    else:
                        print(f"[WS-POLL] hook={('SI' if hooked else 'NO')} url={('SI' if ws_url else 'NO')} ssid={('SI' if ssid else 'NO')}")
            except Exception as e:
                print(f'[WS-POLL] Error: {e}')
        try:
            self.page().runJavaScript(_WS_EXTRACT_JS, 0, _on_result)
        except Exception:
            pass

    def get_ws_credentials(self) -> dict:
        return dict(self._ws_credentials)

    def capture_screenshot(self, callback):
        self.grab().then(callback) if hasattr(self.grab(), 'then') else callback(self.grab())

class _EngineBridge(QObject):
    chat_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    listar_signal = pyqtSignal(str, int)
    listar_op_signal = pyqtSignal()
    pensando_signal = pyqtSignal(bool)
    recoger_signal = pyqtSignal()
    captura_signal = pyqtSignal()

class GracedingWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.wins = 0
        self.losses = 0
        self._maxi = False
        self._geo_normal = None
        self._ronda_ui = None
        self._ronda_activa_antes = False
        self.setup_window()
        self.setup_ui()
        self.setup_tray()
        self.setup_status_bar()
        self.setup_franja()
        self.setup_engine()
        self.setup_refresco()
        self.setup_vista_plataforma()
        QApplication.instance().aboutToQuit.connect(self._al_salir)

    def _al_salir(self):
        try:
            self._tanteo.stop()
            self._refresco.stop()
            self._vista_reloj.stop()
        except Exception:
            pass
        self.chat.cerrar()

    def setup_window(self):
        self.setWindowTitle('GRACEDING')
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowSystemMenuHint | Qt.WindowType.WindowMinMaxButtonsHint)
        self.setMinimumSize(1200, 700)
        self.resize(1600, 900)
        try:
            pantalla = QApplication.primaryScreen().availableGeometry()
            ancho, alto = (min(1600, pantalla.width()), min(900, pantalla.height()))
            self.setGeometry(pantalla.x() + (pantalla.width() - ancho) // 2, pantalla.y() + (pantalla.height() - alto) // 2, ancho, alto)
        except Exception:
            pass
        try:
            self._geo_normal = self.geometry()
            self.setGeometry(self._zona_completa(QApplication.primaryScreen()))
            self._maxi = True
        except Exception:
            pass

    @staticmethod
    def _zona_completa(pantalla):
        zona = pantalla.availableGeometry()
        if zona == pantalla.geometry():
            zona.setHeight(zona.height() - 1)
        return zona

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(1, 1, 1, 0)
        main_layout.setSpacing(0)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(2)
        self.webview = ExnovaWebView()
        splitter.addWidget(self.webview)
        self.chat = ChatPanel()
        self.chat.setMinimumWidth(380)
        self.chat.setMaximumWidth(500)
        self.chat.message_sent.connect(self.on_user_message)
        self.chat.operar_pedido.connect(self.on_operar_click)
        self.chat.stop_pedido.connect(self.on_stop_click)
        self.chat.modelo_pedido.connect(self.on_modelo_elegido)
        self.chat.esfuerzo_pedido.connect(self.on_esfuerzo_elegido)
        splitter.addWidget(self.chat)
        splitter.setSizes([1100, 420])
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        main_layout.addWidget(splitter)
        self.setStyleSheet(STYLESHEET)

    def setup_tray(self):
        if QSystemTrayIcon.isSystemTrayAvailable() and os.path.exists(ICON_PATH):
            self.tray = QSystemTrayIcon(QIcon(ICON_PATH), self)
            tray_menu = QMenu()
            show_action = QAction('Mostrar', self)
            show_action.triggered.connect(self.show)
            tray_menu.addAction(show_action)
            quit_action = QAction('Salir', self)
            quit_action.triggered.connect(QApplication.quit)
            tray_menu.addAction(quit_action)
            self.tray.setContextMenu(tray_menu)
            self.tray.activated.connect(self._on_tray_activated)
            self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.show()
            self.raise_()
            self.activateWindow()

    def setup_status_bar(self):
        self.status = self.statusBar()

        def _rotulo(texto, color, negrita=False):
            r = QLabel(texto)
            r.setFont(_letra(7.8, 1.6, negrita))
            r.setStyleSheet(f'color: {color}; padding: 0 14px;')
            return r
        self.status_mode = _rotulo('◢ SEMI-AUTO', COLORS['accent_yellow'], True)
        self.status.addWidget(self.status_mode)
        self.status_asset = _rotulo('GRACE SIN ACTIVO', cara.NEON2)
        self.status.addWidget(self.status_asset)
        self.status_signal = _rotulo('SIN SEÑAL', COLORS['text_dim'])
        self.status.addWidget(self.status_signal)
        self.status_risk = _rotulo('● CONECTANDO', COLORS['accent_yellow'], True)
        self.status.addPermanentWidget(self.status_risk)
        self._barra_antes = None

    def setup_franja(self):
        self._franja = Franja(self)
        self._franja.setGeometry(0, 0, self.width(), Franja.ALTO)
        self._franja.raise_()
        self._borde_desde = None
        self._fuera_desde = None
        self._franja_fija_hasta = time.monotonic() + 3.0
        self._tanteo = QTimer(self)
        self._tanteo.timeout.connect(self._tantear)
        self._tanteo.start(60)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, '_franja'):
            self._franja.setGeometry(0, 0, self.width(), Franja.ALTO)
            self._franja.raise_()

    def _tantear(self):
        try:
            if not self.isVisible() or self.isMinimized():
                return
            ahora = time.monotonic()
            p = self.mapFromGlobal(QCursor.pos())
            dentro_x = 0 <= p.x() < self.width()
            if not self._franja.isVisible():
                if dentro_x and 0 <= p.y() <= 5:
                    if self._borde_desde is None:
                        self._borde_desde = ahora
                    elif ahora - self._borde_desde >= 0.18:
                        self._fuera_desde = None
                        self._franja.show()
                        self._franja.raise_()
                else:
                    self._borde_desde = None
            else:
                encima = dentro_x and 0 <= p.y() < Franja.ALTO
                apretado = bool(QApplication.mouseButtons() & Qt.MouseButton.LeftButton)
                if encima or apretado or ahora < self._franja_fija_hasta:
                    self._fuera_desde = None
                elif self._fuera_desde is None:
                    self._fuera_desde = ahora
                elif ahora - self._fuera_desde >= 0.45:
                    self._franja.hide()
                    self._borde_desde = None
        except Exception:
            pass

    def alternar_maximizado(self):
        try:
            if self._maxi and self._geo_normal is not None:
                self.setGeometry(self._geo_normal)
                self._maxi = False
            else:
                self._geo_normal = self.geometry()
                self.setGeometry(self._zona_completa(self.screen() or QApplication.primaryScreen()))
                self._maxi = True
            self._franja.update()
        except Exception:
            pass

    def setup_engine(self):
        self._bridge = _EngineBridge()
        self._bridge.chat_signal.connect(self._on_engine_chat)
        self._bridge.status_signal.connect(self._on_engine_status)
        grace_engine.set_ui_callback('on_chat_message', lambda text: self._bridge.chat_signal.emit(str(text)))
        grace_engine.set_ui_callback('on_status', lambda text: self._bridge.status_signal.emit(str(text)))
        self._bridge.pensando_signal.connect(self.chat.pensando)
        grace_engine.set_ui_callback('on_pensando', lambda si: self._bridge.pensando_signal.emit(bool(si)))
        grace_engine.set_ui_callback('on_screenshot_request', self._capture_webview)
        grace_engine.set_ui_callback('on_ws_credentials_request', self._get_ws_credentials)
        self._listador = listar_activo.ListadorActivo(self.webview, log=self._log_listador)
        self._listar_pedido = None
        self._bridge.listar_signal.connect(self._on_listar_pedido)
        grace_engine.set_ui_callback('on_list_asset_request', self._listar_desde_motor)
        self._bridge.listar_op_signal.connect(self._on_listar_op)
        grace_engine.set_ui_callback('on_list_op_request', lambda: self._bridge.listar_op_signal.emit())
        self._bridge.recoger_signal.connect(self._on_recoger)
        grace_engine.set_ui_callback('on_tidy_request', lambda: self._bridge.recoger_signal.emit())
        self._captura_pedido = None
        self._bridge.captura_signal.connect(self._on_captura_pedido)
        grace_engine.set_ui_callback('on_capture_request', self._capturar_desde_motor)
        import threading
        self._engine_thread = threading.Thread(target=grace_engine.start_engine, daemon=True)
        self._engine_thread.start()

    def setup_refresco(self):
        self._refresco = QTimer(self)
        self._refresco.timeout.connect(self._refrescar)
        self._refresco.start(1500)
        QTimer.singleShot(300, self._refrescar)

    def _leer_senales(self):
        try:
            with open(grace_engine.CLAUDE_MEMORY_PATH, 'r', encoding='utf-8') as f:
                mem = json.load(f)
            senales = mem.get('signals', [])
            if not isinstance(senales, list):
                return None
            self._sesion = mem.get('sesion')
            return senales
        except Exception:
            return None

    def _refrescar(self):
        try:
            motor = grace_engine
            senales = self._leer_senales()
            if senales is not None:
                sesion = getattr(self, '_sesion', None)
                de_sesion = [s for s in senales if sesion and isinstance(s, dict) and (s.get('sesion') == sesion)]
                w = sum((1 for s in de_sesion if s.get('result') == 'WIN'))
                l = sum((1 for s in de_sesion if s.get('result') == 'LOSS'))
                d = sum((1 for s in de_sesion if s.get('result') == 'DRAW'))
                self.wins, self.losses = (w, l)
                self.chat.update_score(w, l, d)
            self.chat.set_modelo(getattr(motor, 'CLAUDE_MODEL_ID', ''), getattr(motor, 'CLAUDE_EFFORT_ELEGIDO', ''))
            activa = bool(getattr(motor, 'IS_AUTOTRADING_ACTIVE', False))
            quedan = int(getattr(motor, 'AUTOTRADE_OPERATIONS_REMAINING', 0) or 0)
            hechas = int(getattr(motor, 'AUTOTRADE_OPERATIONS_DONE', 0) or 0)
            en_curso = bool(getattr(motor, '_AUTOTRADE_SIGNAL_ACTIVE', False))
            if activa and (not self._ronda_activa_antes):
                self._ronda_ui = {'n0': len(senales) if senales is not None else None, 'inicio': datetime.now().strftime('%Y-%m-%d %H:%M'), 'total': quedan + hechas, 'monto': float(getattr(motor, 'AUTOTRADE_BASE_AMOUNT', 0) or 0), 'modo': str(getattr(motor, 'TRADE_MODE', '') or '')}
            self._ronda_activa_antes = activa
            ronda_txt = ''
            if self._ronda_ui is None:
                self.chat.set_ronda({'total': 0, 'res': [], 'encurso': 0, 'activa': 0, 'texto': 'EN ESPERA'})
            else:
                r = self._ronda_ui
                if senales is not None:
                    if r['n0'] is not None and len(senales) >= r['n0']:
                        de_la_ronda = senales[r['n0']:]
                    else:
                        de_la_ronda = [s for s in senales if str(s.get('time', '')) >= r['inicio']]
                    letra = {'WIN': 'W', 'LOSS': 'L', 'DRAW': 'D'}
                    r['res'] = [letra[s.get('result')] for s in de_la_ronda if s.get('result') in letra][:r['total']]
                res = r.get('res', [])
                pendiente = en_curso and len(res) < r['total']
                if activa:
                    texto = 'QUEDA 1' if quedan == 1 else f'QUEDAN {quedan}'
                elif pendiente:
                    texto = 'EN CURSO'
                elif quedan <= 0:
                    texto = 'TERMINADA'
                else:
                    texto = 'DETENIDA'
                self.chat.set_ronda({'total': r['total'], 'res': res, 'encurso': 1 if pendiente else 0, 'activa': 1 if activa else 0, 'texto': texto})
                ronda_txt = f"{r['modo']} · ${r['monto']:g} × {r['total']}"
            vivo = _ws_abierto(getattr(motor, 'GLOBAL_WS', None))
            vivo_txt = 'EN VIVO' if vivo else 'CONECTANDO'
            self.chat.set_vivo(vivo, vivo_txt)
            self._franja.set_estado(vivo, vivo_txt, ronda_txt)
            ordenes = getattr(motor, 'AUTOTRADE_PENDING_ORDERS', None) or {}
            sola = activa or (en_curso and bool(ordenes))
            activo = getattr(motor, '_session_asset', None) or getattr(motor, '_last_recommended_asset', None)
            if not activo:
                activo = next((o.get('symbol') for o in list(ordenes.values()) if o.get('symbol')), None)
            if activo:
                self.status_asset.setText(f'GRACE EN {str(activo).upper()}')
            elif not activa:
                self.status_asset.setText('GRACE SIN ACTIVO')
            elif getattr(motor, '_AUTO_ASK_RUNNING', False) or en_curso:
                self.status_asset.setText('GRACE ELIGIENDO ACTIVO')
            else:
                self.status_asset.setText('ESPERANDO EL CIERRE DE LA VELA')
            if (sola, vivo) != self._barra_antes:
                self._barra_antes = (sola, vivo)
                self.status_mode.setText('◢ OPERA SOLA' if sola else '◢ SEMI-AUTO')
                self.status_mode.setStyleSheet(f"color: {(COLORS['accent_green'] if sola else COLORS['accent_yellow'])}; padding: 0 14px;")
                self.status_risk.setText('● EN VIVO' if vivo else '● CONECTANDO')
                self.status_risk.setStyleSheet(f"color: {(COLORS['accent_green'] if vivo else COLORS['accent_yellow'])}; padding: 0 14px;")
        except Exception:
            pass

    def _on_engine_chat(self, text):
        self.chat.add_message('GRACE', text)
        QTimer.singleShot(400, self._refrescar)

    def _on_engine_status(self, text):
        self.status_signal.setText(str(text).upper())

    def _get_ws_credentials(self) -> dict:
        try:
            creds = self.webview.get_ws_credentials()
            url = creds.get('ws_url', '')
            ssid = creds.get('ssid', '')
            if url or ssid:
                print(f"[WS-HOOK] Credenciales capturadas: URL={url[:50]}... SSID={'*' * 10}{(ssid[-8:] if ssid else 'EMPTY')}")
            else:
                print('[WS-HOOK] Credenciales vacías — hook aún no capturó WS de Exnova')
            return creds
        except Exception as e:
            print(f'[WS-HOOK] Error: {e}')
            return {'ws_url': '', 'ssid': ''}

    def _log_listador(self, texto):
        try:
            grace_engine.logger.info(texto)
        except Exception:
            print(texto)

    def _listar_desde_motor(self, activo, active_id):
        import threading
        pedido = {'listo': threading.Event(), 'ok': False, 'motivo': '', 'captura': None}
        self._listar_pedido = pedido
        self._bridge.listar_signal.emit(str(activo), int(active_id))
        if not pedido['listo'].wait(45):
            pedido['motivo'] = 'la ventana no respondió a tiempo'
        return {'ok': pedido['ok'], 'motivo': pedido['motivo'], 'captura': pedido['captura']}

    def _capturar_desde_motor(self):
        import threading
        pedido = {'listo': threading.Event(), 'captura': None}
        self._captura_pedido = pedido
        self._bridge.captura_signal.emit()
        pedido['listo'].wait(8)
        return pedido['captura']

    def _on_captura_pedido(self):
        pedido = self._captura_pedido
        if pedido is None:
            return

        def sacar(*_):
            if pedido['listo'].is_set():
                return
            try:
                if not (self.isMinimized() or not self.isVisible()):
                    pedido['captura'] = self._grab_webview_b64()
            except Exception:
                pass
            finally:
                pedido['listo'].set()
        try:
            if self.isMinimized() or not self.isVisible():
                sacar()
            else:
                self._listador.esperar_cartel(sacar, espera=2.0)
        except Exception:
            sacar()

    def _on_listar_pedido(self, activo, active_id):
        pedido = self._listar_pedido
        if pedido is None:
            return

        def cerrar(ok, motivo):
            if pedido['listo'].is_set():
                return
            self.chat.quieta(False)
            pedido['ok'], pedido['motivo'] = (bool(ok), str(motivo))
            if ok:
                pedido['captura'] = self._grab_webview_b64()
                if not pedido['captura']:
                    pedido['ok'], pedido['motivo'] = (False, 'no pude sacar la captura del gráfico')
            pedido['listo'].set()

        def fin(ok, motivo):
            if ok:
                try:
                    self._listador.quitar_cartel(lambda *_: self._listador.alejar(lambda *_: cerrar(ok, motivo)))
                    return
                except Exception:
                    pass
            cerrar(ok, motivo)
        try:
            if self.isMinimized() or not self.isVisible():
                fin(False, 'la ventana del programa está minimizada u oculta (déjala abierta, aunque quede detrás)')
                return
            self.chat.quieta(True)
            self._listador.poner(activo, active_id, fin)
        except Exception as e:
            fin(False, f'error de la ventana: {e}')

    def _on_listar_op(self):

        def ahora():
            try:
                if self.isMinimized() or not self.isVisible():
                    self._log_listador('⚠️ Operación no listada arriba: la ventana está minimizada u oculta')
                    return
                self._listador.listar_op(lambda *_: self._listador.alejar())
            except Exception as e:
                self._log_listador(f'⚠️ Operación no listada arriba: {e}')
        QTimer.singleShot(1500, ahora)

    def _on_recoger(self):

        def ahora():
            try:
                if getattr(grace_engine, 'IS_AUTOTRADING_ACTIVE', False):
                    return
                if self.isMinimized() or not self.isVisible():
                    return
                self._listador.recoger(None)
            except Exception as e:
                self._log_listador(f'⚠️ Fin de ronda: no recogí la plataforma: {e}')
        QTimer.singleShot(1200, ahora)

    def setup_vista_plataforma(self):
        self._vista_t0 = time.monotonic()
        self._vista_reloj = QTimer(self)
        self._vista_reloj.timeout.connect(self._mirar_plataforma)
        self._vista_reloj.start(400)

    def _mirar_plataforma(self):
        try:
            if listar_activo.plataforma_a_la_vista(self.webview):
                self._vista_reloj.stop()
                self._log_listador('🖥️ Plataforma a la vista')
            elif time.monotonic() - self._vista_t0 > 180:
                self._vista_reloj.stop()
        except Exception:
            pass

    def _capture_webview(self):
        import io, base64
        pixmap = self.webview.grab()
        buf = io.BytesIO()
        pixmap.save(buf, 'PNG')
        return base64.b64encode(buf.getvalue()).decode('utf-8')

    def _grab_webview_b64(self):
        try:
            import io as _io, base64 as _b64
            pixmap = self.webview.grab()
            if pixmap.isNull():
                return None
            buf = _io.BytesIO()
            ba = pixmap.toImage()
            qbuf = pixmap.toImage()
            from PyQt6.QtCore import QBuffer, QIODevice
            qba = QBuffer()
            qba.open(QIODevice.OpenModeFlag.WriteOnly)
            pixmap.save(qba, 'PNG')
            png_bytes = qba.data().data()
            return _b64.b64encode(png_bytes).decode('utf-8')
        except Exception:
            return None

    def on_user_message(self, text):
        self.chat.pensando(True)
        needs_chart = any((k in text.lower() for k in ['señal', 'senal', 'signal', 'analiz', 'mercado', 'activo', 'otra', 'gráfico', 'grafico', 'dame', 'win', 'loss', 'draw', 'empate', 'mg1', 'mg2', 'mg3', 'mg4'])) or text.lower().strip() in ('si', 'sí', 'no')

        class GraceWorker(QThread):
            finished = pyqtSignal(str)

            def __init__(self, msg, parent=None, captura=None):
                super().__init__(parent)
                self.msg = msg
                self.captura = captura

            def run(self):
                grace_engine._CAPTURA_DEL_HILO.img = self.captura
                try:
                    reply = grace_engine._chat_with_claude(self.msg)
                    self.finished.emit(reply)
                except Exception as e:
                    self.finished.emit(f'Error: {e}')
        enviado = []

        def enviar(*_):
            if enviado:
                return
            enviado.append(True)
            captura = self._grab_webview_b64() if needs_chart or grace_engine._session_asset else None
            if needs_chart and captura:
                grace_engine._last_webview_screenshot = captura
            self._worker = GraceWorker(text, self, captura)
            self._worker.finished.connect(self._on_grace_reply)
            self._worker.start()
        _txt = text.lower()
        pide_senal = any((k in _txt for k in ['señal', 'senal', 'signal', 'analiz', 'mercado', 'otra', 'dame'])) or _txt.strip() in ('si', 'sí')
        es_resultado = any((k in _txt for k in ['win', 'loss', 'draw', 'empate', 'mg1', 'mg2', 'mg3', 'mg4']))
        if needs_chart and pide_senal and (not es_resultado) and (not (self.isMinimized() or not self.isVisible())):
            try:
                self._listador.quitar_cartel(enviar)
                return
            except Exception:
                pass
        enviar()

    def _operar_recordado(self):
        try:
            with open(os.path.join(EXE_DIR, 'operar.json'), 'r', encoding='utf-8') as f:
                d = json.load(f)
            return (min(10000.0, max(1.0, float(d.get('monto', 1.0)))), min(100, max(1, int(d.get('ops', 5)))))
        except Exception:
            return (1.0, 5)

    def _operar_recordar(self, monto, ops):
        try:
            with open(os.path.join(EXE_DIR, 'operar.json'), 'w', encoding='utf-8') as f:
                json.dump({'monto': float(monto), 'ops': int(ops)}, f)
        except Exception:
            pass

    def on_operar_click(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Operar')
        dialog.setStyleSheet(f"\n            QDialog {{ background-color: {cara.TINTA}; color: {COLORS['text']};\n                       border: 1px solid {COLORS['accent']}; }}\n            QLabel {{ color: {cara.NEON2}; }}\n            QLabel#titulo {{ color: #ffffff; padding: 2px 0 8px 0;\n                             border-bottom: 1px solid rgba(25, 182, 255, 0.55); }}\n            QSpinBox, QDoubleSpinBox, QComboBox {{\n                background-color: {COLORS['input_bg']}; color: #ffffff;\n                border: 1px solid rgba(25, 182, 255, 0.60); border-radius: 0px;\n                padding: 7px 8px; font-family: Bahnschrift; font-size: 15px; font-weight: bold; min-width: 150px;\n                selection-background-color: {COLORS['accent']}; selection-color: #00121d;\n            }}\n            QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border: 1px solid {cara.NEON2}; }}\n            QComboBox QAbstractItemView {{\n                background-color: {COLORS['input_bg']}; color: {COLORS['text']};\n                selection-background-color: {COLORS['accent']}; selection-color: #00121d;\n            }}\n            QPushButton {{\n                background-color: {COLORS['input_bg']}; color: {COLORS['text']};\n                border: 1px solid rgba(25, 182, 255, 0.60); padding: 8px 20px;\n                font-family: Bahnschrift; font-size: 13px; font-weight: bold; min-width: 96px;\n            }}\n            QPushButton:hover {{ background-color: #0c2a42; border: 1px solid {cara.NEON2}; }}\n            QPushButton:default {{\n                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #19b6ff, stop:1 #5fe1ff);\n                color: #00121d; border: 1px solid #b9f1ff; }}\n            QPushButton:default:hover {{\n                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #45c6ff, stop:1 #8aecff); }}\n        ")
        _barra_oscura(dialog)
        form = QFormLayout(dialog)
        form.setContentsMargins(22, 16, 22, 18)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        titulo = QLabel('OPERAR SOLA')
        titulo.setObjectName('titulo')
        _f = _letra(14.5, 4.5, True)
        _f.setItalic(True)
        titulo.setFont(_f)
        form.addRow(titulo)
        monto0, ops0 = self._operar_recordado()
        amount_spin = QDoubleSpinBox()
        amount_spin.setRange(1.0, 10000.0)
        amount_spin.setValue(monto0)
        amount_spin.setPrefix('$ ')
        amount_spin.setDecimals(2)
        form.addRow('MONTO POR OPERACIÓN', amount_spin)
        ops_spin = QSpinBox()
        ops_spin.setRange(1, 100)
        ops_spin.setValue(ops0)
        form.addRow('CANTIDAD DE OPERACIONES', ops_spin)
        mode_combo = QComboBox()
        mode_combo.addItems(['DEMO', 'REAL'])
        form.addRow('MODO', mode_combo)
        for campo in (amount_spin, ops_spin, mode_combo):
            form.labelForField(campo).setFont(_letra(8.6, 1.5))
        buttons = QDialogButtonBox()
        b_si = buttons.addButton('▶  OPERAR', QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton('CANCELAR', QDialogButtonBox.ButtonRole.RejectRole)
        b_si.setDefault(True)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            amount = amount_spin.value()
            ops = ops_spin.value()
            mode = mode_combo.currentText()
            self._operar_recordar(amount, ops)
            self.chat.add_message('OPERADOR', f"Operar: ${amount:.2f} x {ops} {('op' if ops == 1 else 'ops')} ({mode})", is_user=True)
            grace_engine.start_autotrade(amount, ops, mode)
            self._refrescar()

    def on_modelo_elegido(self, modelo):
        try:
            if modelo == getattr(grace_engine, 'CLAUDE_MODEL_ID', None):
                return
            if grace_engine.elegir_modelo(modelo):
                self.chat.nota(f'Modelo: {cara.nombre_modelo(modelo)}. Vale desde la próxima respuesta.', '◆', 'go')
            else:
                self.chat.nota('No pude cambiar el modelo.', '◆', 'amb')
        except Exception as e:
            self.chat.add_message('GRACE', f'Error: {e}')
        self._refrescar()

    def on_esfuerzo_elegido(self, nivel):
        try:
            if nivel == getattr(grace_engine, 'CLAUDE_EFFORT_ELEGIDO', None):
                return
            if grace_engine.elegir_esfuerzo(nivel):
                self.chat.nota(f'Esfuerzo: {cara.nombre_esfuerzo(nivel)}. Vale desde la próxima respuesta.', '◆', 'go')
            else:
                self.chat.nota('No pude cambiar el esfuerzo.', '◆', 'amb')
        except Exception as e:
            self.chat.add_message('GRACE', f'Error: {e}')
        self._refrescar()

    def on_stop_click(self):
        try:
            if getattr(grace_engine, 'IS_AUTOTRADING_ACTIVE', False):
                self.chat.add_message('OPERADOR', 'STOP', is_user=True)
                grace_engine.logger.info('🛑 STOP pulsado: se detiene el modo operar')
                grace_engine.stop_autotrade()
            else:
                self.chat.nota('No hay ronda en marcha.', '■', 'stop')
        except Exception as e:
            self.chat.add_message('GRACE', f'Error: {e}')
        self._refrescar()

    def _on_grace_reply(self, text):
        self.chat.pensando(False)
        self.chat.add_message('GRACE', text)
        self._refrescar()

    def closeEvent(self, event):
        if hasattr(self, 'tray') and self.tray.isVisible():
            self.hide()
            if getattr(grace_engine, 'IS_AUTOTRADING_ACTIVE', False):
                self.tray.showMessage('GRACEDING', 'Ronda en marcha: con la ventana escondida Grace no puede poner el activo en el gráfico y no toma operaciones. Ábrela desde este ícono (puede quedar detrás de otras).', QSystemTrayIcon.MessageIcon.Warning, 6000)
            event.ignore()
        else:
            event.accept()

def main():
    app = QApplication(sys.argv)
    app.setApplicationName('GRACEDING')
    if os.path.exists(ICON_PATH):
        app.setWindowIcon(QIcon(ICON_PATH))
    window = GracedingWindow()
    window.show()
    sys.exit(app.exec())
if __name__ == '__main__':
    main()