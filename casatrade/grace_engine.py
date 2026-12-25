import asyncio
import configparser
import json
import time
import os
import csv
import sys
import ssl
import certifi
import urllib.request
import pandas as pd
import logging
import websockets
from collections import deque
from datetime import datetime, timezone, timedelta
import pytz
import json as json_module
import broker
import cuenta_grace
import re

def analyze_smart_money_flow(*a, **kw):
    return {'ready': False, 'reason': 'SMF desactivado'}

def build_brain_memory(*a, **kw):
    pass

def evaluate_signal_with_brain(*a, **kw):
    return {'pattern_found': False, 'suggested_direction': None, 'suggested_duration': None, 'changed_direction': False, 'changed_duration': False, 'reason': 'Brain desactivado', 'pattern': {}, 'stats': None}

def _build_pattern_signature(*a, **kw):
    return {}

def append_closed_signal_to_brain(*a, **kw):
    return False

def read_regime(*a, **kw):
    return {'regime': 'UNKNOWN', 'confidence': 0, 'slope_atr': 0, 'displacement_atr': 0}

def is_incoherent(*a, **kw):
    return (False, '')

def read_perception(*a, **kw):
    return {'direction': None, 'confidence': 0, 'tradeable': True, 'reason': 'Percepción desactivada'}
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE_PATH = os.path.join(BASE_DIR, 'bot.log')
LOCK_FILE_PATH = os.path.join(BASE_DIR, 'grace.lock')
_ui_callbacks = {'on_chat_message': None, 'on_signal': None, 'on_signal_result': None, 'on_status': None, 'on_screenshot_request': None, 'on_ws_credentials_request': None, 'on_list_asset_request': None, 'on_list_op_request': None, 'on_pensando': None, 'on_tidy_request': None, 'on_capture_request': None}

def set_ui_callback(name, fn):
    if name in _ui_callbacks:
        _ui_callbacks[name] = fn

def _notify_ui(name, *args):
    cb = _ui_callbacks.get(name)
    if cb:
        try:
            if name == 'on_chat_message':
                args = tuple((_con_su_nombre(a) for a in args))
            cb(*args)
        except Exception:
            pass
import queue as _stdlib_queue
_ui_message_queue = _stdlib_queue.Queue()

async def _ui_message_listener():
    global _session_asset, _session_asset_time, _observation_task
    while True:
        try:
            text_msg = _ui_message_queue.get_nowait()
        except _stdlib_queue.Empty:
            await asyncio.sleep(0.1)
            continue
        try:
            if not text_msg.strip():
                continue
            logger.info(f'💬 Mensaje recibido: {text_msg[:50]}...')
            _msg_lower_auto = text_msg.lower().strip()
            if _msg_lower_auto in ('aprobar', 'aprobar leccion', 'aprobar lección'):
                mem = _load_claude_memory()
                pending = mem.get('pending_lessons', [])
                if pending:
                    approved = pending.pop(0)
                    mem.setdefault('lessons', []).append(approved)
                    mem['lessons'] = mem['lessons'][-15:]
                    mem['pending_lessons'] = pending
                    _save_claude_memory(mem)
                    _notify_ui('on_chat_message', f'✅ Regla activada: "{approved}"')
                else:
                    _notify_ui('on_chat_message', 'No hay ninguna lección pendiente.')
                continue
            if _msg_lower_auto in ('rechazar', 'rechazar leccion', 'rechazar lección'):
                mem = _load_claude_memory()
                pending = mem.get('pending_lessons', [])
                if pending:
                    rejected = pending.pop(0)
                    mem['pending_lessons'] = pending
                    _save_claude_memory(mem)
                    _notify_ui('on_chat_message', f'🗑 Lección descartada: "{rejected}"')
                else:
                    _notify_ui('on_chat_message', 'No hay ninguna lección pendiente.')
                continue
            if any((kw in _msg_lower_auto for kw in ['loss en mg', 'loss en el mg', 'perdió mg', 'perdio mg', 'loss mg'])):
                _resolve_pending_signal('LOSS')
            elif _msg_lower_auto in ('win', 'win.', 'win!') or _msg_lower_auto.startswith('win '):
                _resolve_pending_signal('WIN')
            elif _msg_lower_auto in ('loss', 'loss.', 'loss!') or _msg_lower_auto.startswith('loss '):
                _resolve_pending_signal('LOSS')
            obs_req = _parse_observation_request(text_msg)
            if obs_req:
                if _observation_task and (not _observation_task.done()):
                    _observation_task.cancel()
                obs_min = obs_req['minutes']
                obs_max = obs_req['max_ops']
                _observation_task = asyncio.create_task(_run_observation(obs_min, obs_max))
                ops_text = f' con máximo {obs_max} operaciones' if obs_max else ''
                _notify_ui('on_chat_message', f'🔍 Observando el mercado {obs_min} minutos{ops_text}.')
                _chat_history.append({'role': 'user', 'content': text_msg})
                continue
            reply = await asyncio.to_thread(_chat_with_claude, text_msg)
            if len(reply) > 4000:
                reply = reply[:4000] + '...'
            _notify_ui('on_chat_message', reply)
        except Exception as e:
            logger.error(f'❌ Error procesando mensaje UI: {e}')
            _notify_ui('on_chat_message', f'Error: {e}')

def send_ui_message(text):
    _ui_message_queue.put(text)

def _pid_vivo(pid: int) -> bool:
    try:
        if os.name == 'nt':
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 4096
            h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                return False
            code = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            ctypes.windll.kernel32.CloseHandle(h)
            return code.value == 259
        else:
            os.kill(pid, 0)
            return True
    except Exception:
        return False

def adquirir_candado():
    if os.path.exists(LOCK_FILE_PATH):
        try:
            with open(LOCK_FILE_PATH, 'r', encoding='utf-8') as f:
                viejo_pid = int((f.read() or '0').strip() or 0)
        except Exception:
            viejo_pid = 0
        if viejo_pid and viejo_pid != os.getpid() and _pid_vivo(viejo_pid):
            msg = f'⛔ Ya hay un bot corriendo (PID {viejo_pid}). Esta instancia (PID {os.getpid()}) se cierra para no duplicar. Cierra el otro antes de relanzar.'
            print(msg)
            try:
                logger.critical(msg)
            except Exception:
                pass
            sys.exit(0)
    with open(LOCK_FILE_PATH, 'w', encoding='utf-8') as f:
        f.write(str(os.getpid()))

def liberar_candado():
    try:
        if os.path.exists(LOCK_FILE_PATH):
            with open(LOCK_FILE_PATH, 'r', encoding='utf-8') as f:
                if (f.read() or '').strip() == str(os.getpid()):
                    os.remove(LOCK_FILE_PATH)
    except Exception:
        pass
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w', encoding='utf-8')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w', encoding='utf-8')
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
logger = logging.getLogger()
logger.setLevel(logging.INFO)
console_handler = logging.StreamHandler(sys.stdout)
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter('%(levelname)s - %(message)s'))
file_handler = logging.FileHandler(LOG_FILE_PATH, encoding='utf-8')
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logging.getLogger('websockets').setLevel(logging.WARNING)
logger.handlers.clear()
logger.addHandler(console_handler)
logger.addHandler(file_handler)
logger.info('🔧 Logger inicializado correctamente.')
config = configparser.ConfigParser()
config.read('config.ini')
WEBSOCKET_URL = config['EXNOVA']['WS_URL']
SSID = config['EXNOVA']['SSID']
CANDLE_SIZE_SECONDS = 60
SIGNAL_DURATION_MINUTES = 1
FILTRO_OPCION_A_ACTIVO = True
FILTRO_SIN_5M = True
FILTRO_VOLATILIDAD = True
FILTRO_BANDA = True
FILTRO_CONTADOR = {'5m': 0, 'volatilidad': 0, 'banda': 0}
FILTROS_ACTIVADOS_TS = 1783347481
CANDLE_CSV_COLUMNS = ['timestamp', 'start_time', 'open', 'high', 'low', 'close', 'tick_count', 'up_ticks', 'down_ticks', 'flat_ticks', 'first_tick_time', 'last_tick_time', 'final_window_ticks', 'final_window_up_ticks', 'final_window_down_ticks', 'ticks_per_second', 'tick_pressure', 'final_tick_pressure', 'avg_tick_movement', 'final_tick_movement', 'tick_acceleration']
HISTORY_CSV_DIR = os.path.join(BASE_DIR, 'history_data')
os.makedirs(HISTORY_CSV_DIR, exist_ok=True)
EXNOVA_ASSET_ID_MAP = {}
EXNOVA_ID_TO_SYMBOL_MAP = {}
CURRENT_CANDLES = {}
CANDLE_HISTORY = {}
CANDLE_HISTORY_SIZE = 500
REQUEST_COUNTER = 0
USER_ID = None
BALANCE_ID = None
BALANCE_ID_DEMO = None
BALANCE_ID_REAL = None
ASSET_WHITELIST = []
ASSET_WHITELIST_OP = []
CURRENT_CANDLES_ALL = {}
message_queue = asyncio.Queue(maxsize=10000)
SIGNAL_LOCK = asyncio.Lock()
_CLAUDE_LAST_ROUND_TS = 0
SIGNAL_HISTORY_PATH = os.path.join(BASE_DIR, 'signal_history.json')
BRAIN_MEMORY_PATH = os.path.join(BASE_DIR, 'brain_memory.json')
RISK_STATE_PATH = os.path.join(BASE_DIR, 'risk_state.json')
TELEGRAM_BOT_TOKEN = config.get('TELEGRAM', 'BOT_TOKEN', fallback='').strip()
TELEGRAM_CHAT_ID = config.get('TELEGRAM', 'CHAT_ID', fallback='').strip()
REGIME_MODE = config.get('REGIME', 'MODE', fallback='SHADOW').strip().upper()
REGIME_WINDOW = config.getint('REGIME', 'WINDOW', fallback=50)
REGIME_MIN_CONFIDENCE = config.getfloat('REGIME', 'MIN_CONFIDENCE', fallback=65.0)
REGIME_MIN_DISPLACEMENT_ATR = config.getfloat('REGIME', 'MIN_DISPLACEMENT_ATR', fallback=1.5)
REGIME_STRONG_DISPLACEMENT_ATR = config.getfloat('REGIME', 'STRONG_DISPLACEMENT_ATR', fallback=3.0)
BRAIN_ENABLED = config.getboolean('BRAIN', 'ENABLED', fallback=True)
PERCEPTION_MODE = config.get('PERCEPTION', 'MODE', fallback='OFF').strip().upper()
PERCEPTION_WINDOW = config.getint('PERCEPTION', 'WINDOW', fallback=50)
PERCEPTION_DIR_MIN_CONFIDENCE = config.getfloat('PERCEPTION', 'DIRECTION_MIN_CONFIDENCE', fallback=60.0)
PERCEPTION_CHOPPY_MAX_DISPLACEMENT_ATR = config.getfloat('PERCEPTION', 'CHOPPY_MAX_DISPLACEMENT_ATR', fallback=1.0)
CLAUDE_ENABLED = config.getboolean('CLAUDE', 'ENABLED', fallback=False)
CLAUDE_AUTO_SIGNALS = config.getboolean('CLAUDE', 'AUTO_SIGNALS', fallback=False)
CLAUDE_PROVIDER = config.get('CLAUDE', 'PROVIDER', fallback='azure').strip().lower()
CLAUDE_MODEL_ID = config.get('CLAUDE', 'MODEL', fallback='us.anthropic.claude-opus-4-20250514').strip()
CLAUDE_FOUNDRY_RESOURCE = config.get('CLAUDE', 'RESOURCE', fallback='').strip()
CLAUDE_FOUNDRY_ENDPOINT = config.get('CLAUDE', 'ENDPOINT', fallback='').strip()
CLAUDE_FOUNDRY_API_KEY = config.get('CLAUDE', 'API_KEY', fallback='').strip()
AWS_REGION = config.get('CLAUDE', 'AWS_REGION', fallback='us-east-1').strip()
AWS_ACCESS_KEY_ID = config.get('CLAUDE', 'AWS_ACCESS_KEY_ID', fallback='').strip()
AWS_SECRET_ACCESS_KEY = config.get('CLAUDE', 'AWS_SECRET_ACCESS_KEY', fallback='').strip()
CLAUDE_THINK = config.getboolean('CLAUDE', 'THINK', fallback=True)
CLAUDE_THINK_EFFORT = config.get('CLAUDE', 'THINK_EFFORT', fallback='max').strip().lower()
if CLAUDE_THINK_EFFORT not in ('low', 'medium', 'high', 'xhigh', 'max'):
    CLAUDE_THINK_EFFORT = 'max'
CLAUDE_MODEL_CONFIG = CLAUDE_MODEL_ID
CLAUDE_EFFORT_ELEGIDO = ''
_ESFUERZOS = ('low', 'medium', 'high', 'xhigh', 'max')
_MODELO_VALIDO = re.compile('^[A-Za-z0-9][A-Za-z0-9._:/\\-]{2,120}$')
MODELO_ELEGIDO_PATH = os.path.join(BASE_DIR, 'modelo.json')

def _cargar_modelo_elegido():
    global CLAUDE_MODEL_ID, CLAUDE_EFFORT_ELEGIDO
    try:
        with open(MODELO_ELEGIDO_PATH, 'r', encoding='utf-8') as f:
            dato = json_module.load(f)
    except Exception:
        return
    if not isinstance(dato, dict):
        return
    esfuerzo = str(dato.get('esfuerzo') or '').strip().lower()
    if esfuerzo in _ESFUERZOS:
        CLAUDE_EFFORT_ELEGIDO = esfuerzo
    modelo = str(dato.get('modelo') or '').strip()
    if modelo and _MODELO_VALIDO.match(modelo) and (str(dato.get('config') or '') == CLAUDE_MODEL_CONFIG):
        CLAUDE_MODEL_ID = modelo

def _guardar_modelo_elegido() -> bool:
    try:
        with open(MODELO_ELEGIDO_PATH, 'w', encoding='utf-8') as f:
            json_module.dump({'modelo': CLAUDE_MODEL_ID if CLAUDE_MODEL_ID != CLAUDE_MODEL_CONFIG else '', 'config': CLAUDE_MODEL_CONFIG, 'esfuerzo': CLAUDE_EFFORT_ELEGIDO}, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        logger.error(f'❌ No pude guardar modelo.json: {e}')
        return False

def elegir_modelo(modelo: str) -> bool:
    global CLAUDE_MODEL_ID
    modelo = str(modelo or '').strip()
    if not _MODELO_VALIDO.match(modelo):
        return False
    if modelo != CLAUDE_MODEL_ID:
        logger.info(f'🔀 Modelo cambiado desde la ventana: {CLAUDE_MODEL_ID} → {modelo}')
        CLAUDE_MODEL_ID = modelo
    _guardar_modelo_elegido()
    return True

def elegir_esfuerzo(nivel: str) -> bool:
    global CLAUDE_EFFORT_ELEGIDO
    nivel = str(nivel or '').strip().lower()
    if nivel and nivel not in _ESFUERZOS:
        return False
    if nivel != CLAUDE_EFFORT_ELEGIDO:
        logger.info(f"🔀 Esfuerzo cambiado desde la ventana: {CLAUDE_EFFORT_ELEGIDO or 'automático'} → {nivel or 'automático'}")
        CLAUDE_EFFORT_ELEGIDO = nivel
    _guardar_modelo_elegido()
    return True
_cargar_modelo_elegido()
CUENTA = cuenta_grace.leer(BASE_DIR) if CLAUDE_PROVIDER == 'cuenta' else None
NOMBRE_USUARIO = config.get('USUARIO', 'NOMBRE', fallback='').strip()

def _con_su_nombre(texto):
    if NOMBRE_USUARIO == 'OPERADOR' or not isinstance(texto, str) or 'OPERADOR' not in texto:
        return texto
    if NOMBRE_USUARIO:
        return texto.replace('OPERADOR', NOMBRE_USUARIO)
    texto = texto.replace('Listo OPERADOR', 'Listo').replace('Tu usuario (OPERADOR) es', 'Tu usuario es')
    return re.sub('\\b([Aa]|[Dd]e) OPERADOR\\b', '\\1l trader', texto).replace('OPERADOR', 'el trader')

def _contenido_con_su_nombre(c):
    if isinstance(c, str):
        return _con_su_nombre(c)
    return [dict(x, text=_con_su_nombre(x.get('text'))) if isinstance(x, dict) and 'text' in x else x for x in c] if isinstance(c, list) else c
_claude_client = None

class _TextBlock:

    def __init__(self, text: str):
        self.text = text

class _ChatResponse:

    def __init__(self, text: str):
        self.content = [_TextBlock(text)]
        self.pensado = None
_THINKING_EXTRA_TOKENS = 16000
_MARGEN_POR_ESFUERZO = {'low': 16000, 'medium': 16000, 'high': 24000, 'xhigh': 32000, 'max': 48000}
_MARGEN_TOPE = 60000

def _resumen_para_registro(resumen) -> str:
    r = str(resumen or '')
    return r if len(r) <= 1800 else r[:500] + ' […] ' + r[-1300:]
_THINKING_MODEL_HINT = re.compile('fable|mythos|(opus|sonnet|haiku)-5', re.IGNORECASE)

def _is_access_denied(error) -> bool:
    try:
        return (getattr(error, 'response', None) or {}).get('Error', {}).get('Code') in ('AccessDeniedException', 'AccessDenied')
    except Exception:
        return False

def _is_request_rejected(error) -> bool:
    try:
        return (getattr(error, 'response', None) or {}).get('Error', {}).get('Code') == 'ValidationException'
    except Exception:
        return False

def _es_openai(model) -> bool:
    return 'openai.' in str(model or '')

def _nombre_openai(model) -> str:
    partes = str(model).split('openai.')[-1].split('-')
    return ' '.join(['-'.join(partes[:2]).upper()] + [x.capitalize() for x in partes[2:]])

def _mensajes_converse(messages) -> list:
    import base64
    salida = []
    for m in messages or []:
        rol, contenido, bloques = (m.get('role', 'user'), m.get('content', ''), [])
        for x in [{'type': 'text', 'text': contenido}] if isinstance(contenido, str) else contenido or []:
            if x.get('type') == 'text' and (x.get('text') or '').strip():
                bloques.append({'text': x['text']})
            elif x.get('type') == 'image' and rol == 'user':
                datos = base64.b64decode((x.get('source') or {}).get('data') or '')
                if datos:
                    formato = 'jpeg' if datos[:2] == b'\xff\xd8' else 'webp' if datos[8:12] == b'WEBP' else 'png'
                    bloques.append({'image': {'format': formato, 'source': {'bytes': datos}}})
        if not bloques or (not salida and rol != 'user'):
            continue
        if salida and salida[-1]['role'] == rol:
            salida[-1]['content'].extend(bloques)
        else:
            salida.append({'role': rol, 'content': bloques})
    return salida

class _BedrockMessages:

    def __init__(self, client):
        self._client = client

    def create(self, model, max_tokens=2000, system=None, messages=None, think=False):
        if NOMBRE_USUARIO != 'OPERADOR':
            system = _contenido_con_su_nombre(system)
            messages = [dict(m, content=_contenido_con_su_nombre(m.get('content'))) for m in messages or []]
        return self._client._create(model, max_tokens, system, messages or [], think=think)

class _ClaudeCodeClient:

    def __init__(self, ruta, timeout: float=240.0):
        self.messages = _BedrockMessages(self)
        self._cc = cuenta_grace.ClienteClaudeCode(ruta, registro=logger.info, espera=timeout)

    def _por_aws(self):
        if getattr(self, '_aws', None) is None:
            perfiles = {x['perfil']: x['region'] for x in cuenta_grace.perfiles_aws()}
            perfil = config.get('CLAUDE', 'PERFIL_AWS', fallback='').strip() or os.environ.get('AWS_PROFILE') or (next(iter(perfiles)) if len(perfiles) == 1 else '')
            if perfil not in perfiles:
                raise RuntimeError('los modelos de OpenAI van por AWS y en esta PC no sé qué perfil de AWS usar')
            logger.info(f'🔀 Los modelos de OpenAI van por AWS (perfil {perfil})')
            self._aws = _BedrockClient(cuenta_grace.region_util(perfiles[perfil]), '', '', timeout=240.0, perfil=perfil)
        return self._aws

    def _create(self, model, max_tokens, system, messages, think=False):
        if _es_openai(model):
            return self._por_aws()._create(model, max_tokens, system, messages, think=think)
        if isinstance(system, list):
            system = '\n\n'.join((str(x.get('text', '')) for x in system if isinstance(x, dict)))
        r, esfuerzo = self._cc.crear(model, system or '', messages, think, CLAUDE_THINK, CLAUDE_EFFORT_ELEGIDO, CLAUDE_THINK_EFFORT)
        respuesta = _ChatResponse(r['texto'])
        if think and CLAUDE_THINK and r['pensado']:
            respuesta.pensado = {'segundos': r['segundos'], 'esfuerzo': esfuerzo, 'resumen': r['pensado'], 'tokens': r['tokens']}
        return respuesta

class _BedrockClient:

    def __init__(self, region: str, access_key: str, secret_key: str, timeout: float=240.0, perfil=None):
        import boto3
        from botocore.config import Config
        self.messages = _BedrockMessages(self)
        self._thinking_models = set()
        self._no_think_models = set()
        self._no_effort_models = set()
        self._no_resumen_models = set()
        self._sin_flujo = False
        _quien = boto3.Session(profile_name=perfil) if perfil else boto3
        self._boto_client = _quien.client('bedrock-runtime', region_name=region, aws_access_key_id=None if perfil else access_key, aws_secret_access_key=None if perfil else secret_key, config=Config(read_timeout=timeout, retries={'total_max_attempts': 1}))

    def _invocar(self, model, body):
        datos = json_module.dumps(body, ensure_ascii=False)
        por_partes = getattr(self._boto_client, 'invoke_model_with_response_stream', None)
        if por_partes is not None and (not getattr(self, '_sin_flujo', False)):
            try:
                respuesta = por_partes(modelId=model, contentType='application/json', accept='application/json', body=datos)
            except Exception as e:
                if not _is_access_denied(e):
                    raise
                self._sin_flujo = True
                logger.warning(f'⚠️ Sin permiso para recibir la respuesta por partes ({str(e)[:160]}); sigo con la llamada normal.')
            else:
                return self._leer_flujo(respuesta.get('body') or [])
        response = self._boto_client.invoke_model(modelId=model, contentType='application/json', accept='application/json', body=datos)
        return json_module.loads(response['body'].read())

    @staticmethod
    def _leer_flujo(flujo):
        bloques, uso, stop = ({}, {}, None)
        for evento in flujo:
            trozo = (evento or {}).get('chunk')
            if not trozo:
                for nombre, detalle in (evento or {}).items():
                    mensaje = (detalle or {}).get('message', '') if isinstance(detalle, dict) else ''
                    raise RuntimeError(f'Bedrock cortó la respuesta ({nombre}): {str(mensaje)[:200]}')
                continue
            d = json_module.loads(trozo['bytes'])
            tipo = d.get('type')
            if tipo == 'message_start':
                uso.update((d.get('message') or {}).get('usage') or {})
            elif tipo == 'content_block_start':
                bloques[d.get('index', len(bloques))] = dict(d.get('content_block') or {})
            elif tipo == 'content_block_delta':
                bloque = bloques.setdefault(d.get('index', 0), {'type': 'text', 'text': ''})
                delta = d.get('delta') or {}
                if delta.get('type') == 'text_delta':
                    bloque['text'] = (bloque.get('text') or '') + (delta.get('text') or '')
                elif delta.get('type') == 'thinking_delta':
                    bloque['thinking'] = (bloque.get('thinking') or '') + (delta.get('thinking') or '')
            elif tipo == 'message_delta':
                stop = (d.get('delta') or {}).get('stop_reason') or stop
                uso.update(d.get('usage') or {})
            elif tipo == 'error':
                raise RuntimeError(f"Bedrock cortó la respuesta: {str((d.get('error') or {}).get('message', d))[:200]}")
        return {'content': [bloques[i] for i in sorted(bloques)], 'stop_reason': stop, 'usage': uso}

    def _model_thinks(self, model):
        return model in self._thinking_models or bool(_THINKING_MODEL_HINT.search(model))

    def _convert_content(self, content):
        if isinstance(content, str):
            return [{'type': 'text', 'text': content}] if content.strip() else []
        converted = []
        for item in content or []:
            if item.get('type') == 'text':
                if (item.get('text') or '').strip():
                    converted.append({'type': 'text', 'text': item['text']})
            elif item.get('type') == 'image':
                source = item.get('source', {})
                converted.append({'type': 'image', 'source': {'type': 'base64', 'media_type': source.get('media_type', 'image/png'), 'data': source.get('data', '')}})
        return converted

    def _system_to_list(self, system):
        if not system:
            return []
        if isinstance(system, str):
            return [{'type': 'text', 'text': system}]
        if isinstance(system, list):
            return [{'type': 'text', 'text': item.get('text', '')} for item in system if isinstance(item, dict)]
        return []

    def _conversar(self, pedido):
        if not self._sin_flujo:
            try:
                flujo = self._boto_client.converse_stream(**pedido)['stream']
            except Exception as e:
                if not _is_access_denied(e):
                    raise
                self._sin_flujo = True
                logger.warning(f'⚠️ Sin permiso para recibir la respuesta por partes ({str(e)[:160]}); sigo con la llamada normal.')
            else:
                texto, resumen, stop, uso = ('', '', None, {})
                for evento in flujo:
                    delta = (evento.get('contentBlockDelta') or {}).get('delta') or {}
                    texto += delta.get('text') or ''
                    resumen += (delta.get('reasoningContent') or {}).get('text') or ''
                    stop = (evento.get('messageStop') or {}).get('stopReason') or stop
                    uso = (evento.get('metadata') or {}).get('usage') or uso
                return (texto, resumen, stop, uso)
        r = self._boto_client.converse(**pedido)
        bloques = r['output']['message']['content']
        return (''.join((b.get('text') or '' for b in bloques)), ''.join((((b.get('reasoningContent') or {}).get('reasoningText') or {}).get('text') or '' for b in bloques)), r.get('stopReason'), r.get('usage') or {})

    def _create_openai(self, model, max_tokens, system, messages, think=False):
        nombre = _nombre_openai(model)
        sistema = '\n\n'.join((x['text'] for x in self._system_to_list(system) if x['text'].strip()))
        sistema = sistema.replace('Eres Claude y operas', f'Eres {nombre}, de OpenAI, y operas', 1)
        esfuerzo = '' if model in self._no_effort_models else CLAUDE_EFFORT_ELEGIDO
        pedido = {'modelId': model, 'messages': _mensajes_converse(messages)}
        if sistema:
            pedido['system'] = [{'text': sistema}]
        intento, largas = (0, 0)
        while True:
            pedido['inferenceConfig'] = {'maxTokens': max_tokens + _MARGEN_POR_ESFUERZO.get(esfuerzo, _THINKING_EXTRA_TOKENS)}
            if esfuerzo:
                pedido['additionalModelRequestFields'] = {'reasoning': {'effort': esfuerzo, 'summary': 'auto'}}
            else:
                pedido.pop('additionalModelRequestFields', None)
            inicio = time.time()
            try:
                texto, resumen, stop, uso = self._conversar(pedido)
                if not texto.strip():
                    raise RuntimeError(f'{nombre} no devolvió texto (stop_reason={stop})')
                break
            except Exception as e:
                tardo = time.time() - inicio
                if esfuerzo and _is_request_rejected(e) and any((x in str(e).lower() for x in ('effort', 'reasoning', 'summary'))):
                    logger.warning(f'🧠 {nombre} no aceptó el esfuerzo {esfuerzo} ({str(e)[:200]}); sigue con el suyo de fábrica.')
                    self._no_effort_models.add(model)
                    esfuerzo = ''
                    continue
                logger.warning(f'⚠️ {nombre}: la llamada falló a los {tardo:.0f}s ({type(e).__name__}: {str(e)[:200]})')
                intento += 1
                largas += tardo > 45
                if intento >= 3 or largas >= 2 or _is_request_rejected(e) or _is_access_denied(e):
                    raise
                time.sleep(3 * intento)
        duracion, resumen = (time.time() - inicio, ' '.join(resumen.split()))
        logger.info(f'🧠 {nombre} respondió en {duracion:.1f}s' + (f' (esfuerzo {esfuerzo})' if esfuerzo else '') + f", {uso.get('outputTokens', '?')} tokens" + (f': {_resumen_para_registro(resumen)}' if resumen else ''))
        respuesta = _ChatResponse(texto.strip())
        if think and CLAUDE_THINK and resumen:
            respuesta.pensado = {'segundos': duracion, 'esfuerzo': esfuerzo, 'resumen': resumen, 'tokens': uso.get('outputTokens')}
        return respuesta

    def _create(self, model, max_tokens, system, messages, think=False):
        if _es_openai(model):
            return self._create_openai(model, max_tokens, system, messages, think=think)
        body_messages = []
        for msg in messages:
            content = self._convert_content(msg.get('content', ''))
            if content:
                body_messages.append({'role': msg.get('role', 'user'), 'content': content})
        body = {'anthropic_version': 'bedrock-2023-05-31', 'max_tokens': max_tokens, 'messages': body_messages}
        sys_list = self._system_to_list(system)
        if sys_list:
            body['system'] = sys_list
        ask_think = bool(think) and CLAUDE_THINK and (model not in self._no_think_models) and (not self._model_thinks(model))
        asked_think = ask_think
        elegido = CLAUDE_EFFORT_ELEGIDO
        esfuerzo = elegido or CLAUDE_THINK_EFFORT
        ask_effort = bool(elegido) and (not ask_think) and self._model_thinks(model) and (model not in self._no_effort_models)
        asked_effort = ask_effort
        ask_resumen = not ask_think and self._model_thinks(model) and (model not in getattr(self, '_no_resumen_models', ()))
        asked_resumen = ask_resumen
        mostrar_pensado = bool(think) and CLAUDE_THINK
        bajado = False
        extra_tokens = _THINKING_EXTRA_TOKENS if ask_think or self._model_thinks(model) else 0
        if ask_effort:
            extra_tokens = max(extra_tokens, _MARGEN_POR_ESFUERZO.get(esfuerzo, _THINKING_EXTRA_TOKENS))
        ampliado = False
        quitado = ''
        largas = 0
        last_error = None
        attempt = 0
        while attempt < 3:
            body['max_tokens'] = max_tokens + extra_tokens
            if ask_think:
                body['thinking'] = {'type': 'adaptive', 'display': 'summarized'}
                body['output_config'] = {'effort': esfuerzo}
            else:
                if ask_resumen:
                    body['thinking'] = {'type': 'adaptive', 'display': 'summarized'}
                else:
                    body.pop('thinking', None)
                if ask_effort:
                    body['output_config'] = {'effort': esfuerzo}
                else:
                    body.pop('output_config', None)
            started = time.time()
            try:
                result = self._invocar(model, body)
            except Exception as e:
                if extra_tokens > _THINKING_EXTRA_TOKENS and _is_request_rejected(e) and ('max_tokens' in str(e).lower()):
                    logger.warning(f'🧠 {model} no admite tanto espacio ({str(e)[:200]}); repito con el margen de siempre.')
                    extra_tokens = _THINKING_EXTRA_TOKENS
                    ampliado = True
                    continue
                if (ask_think or ask_effort) and esfuerzo == 'xhigh' and (not bajado) and _is_request_rejected(e):
                    logger.warning(f'🧠 {model} no aceptó el esfuerzo xhigh ({str(e)[:200]}); repito con high.')
                    bajado = True
                    esfuerzo = 'high'
                    continue
                if ask_think and _is_request_rejected(e):
                    logger.warning(f'🧠 {model} no aceptó el pedido de pensar ({str(e)[:200]}); repito sin pensar.')
                    ask_think = False
                    extra_tokens = _THINKING_EXTRA_TOKENS if self._model_thinks(model) else 0
                    continue
                _motivo = str(e).lower()
                _por_esfuerzo = ask_effort and ('effort' in _motivo or 'output_config' in _motivo) and ('thinking' not in _motivo)
                if ask_resumen and (not _por_esfuerzo) and _is_request_rejected(e):
                    logger.warning(f'🧠 {model} no aceptó el pedido del resumen de lo que piensa ({str(e)[:200]}); repito sin pedirlo.')
                    ask_resumen = False
                    quitado = 'resumen'
                    continue
                if ask_effort and _is_request_rejected(e):
                    logger.warning(f'🧠 {model} no aceptó el esfuerzo {esfuerzo} ({str(e)[:200]}); repito sin fijarlo.')
                    ask_effort = False
                    quitado = 'esfuerzo'
                    continue
                tardo = time.time() - started
                logger.warning(f'⚠️ {model}: la llamada falló a los {tardo:.0f}s ({type(e).__name__}: {str(e)[:200]})')
                last_error = e
                attempt += 1
                if tardo > 45:
                    largas += 1
                    if largas >= 2:
                        break
                if attempt < 3:
                    time.sleep(3 * attempt)
                continue
            blocks = result.get('content') or []
            text = ''.join((b.get('text', '') for b in blocks if b.get('type') == 'text')).strip()
            thought = any((b.get('type') in ('thinking', 'redacted_thinking') for b in blocks))
            if asked_think and (not ask_think):
                self._no_think_models.add(model)
                logger.warning(f'🧠 {model} sigue sin pensar en esta corrida (no acepta el pedido).')
            duracion = time.time() - started
            summary = ' '.join((b.get('thinking') or '' for b in blocks if b.get('type') == 'thinking')).replace('\n', ' ').strip()
            usage = result.get('usage') or {}
            if asked_resumen and (not ask_resumen) and (quitado == 'resumen'):
                self._no_resumen_models.add(model)
                logger.warning(f'🧠 {model} no da el resumen de lo que piensa en esta corrida (no acepta el pedido).')
            if asked_effort and (not ask_effort):
                self._no_effort_models.add(model)
                logger.warning(f'🧠 {model} sigue con su esfuerzo de fábrica en esta corrida (no acepta que se le fije).')
            elif ask_effort:
                logger.info(f'🧠 {model} respondió con esfuerzo {esfuerzo} ({duracion:.1f}s)' + (f': {_resumen_para_registro(summary)}' if summary else ''))
            elif ask_resumen and thought:
                logger.info(f"🧠 {model} pensó antes de responder ({duracion:.1f}s, {usage.get('output_tokens', '?')} tokens)" + (f': {_resumen_para_registro(summary)}' if summary else ''))
            if ask_think:
                logger.info(f"🧠 Grace pensó antes de responder ({duracion:.1f}s, esfuerzo {esfuerzo}, {usage.get('output_tokens', '?')} tokens)" + (f': {_resumen_para_registro(summary)}' if summary else '' if thought else ' — contestó de una vez, sin detenerse'))
            elif thought:
                self._thinking_models.add(model)
            stop_reason = result.get('stop_reason')
            if stop_reason == 'max_tokens' and (not extra_tokens) and (thought or not text):
                logger.info(f'🧠 {model} piensa antes de responder; repito la llamada con más espacio.')
                self._thinking_models.add(model)
                extra_tokens = _THINKING_EXTRA_TOKENS
                continue
            if stop_reason == 'max_tokens' and (not text) and extra_tokens and (not ampliado):
                ampliado = True
                extra_tokens = min(_MARGEN_TOPE, int(extra_tokens * 1.5))
                logger.info(f'🧠 {model} gastó todo su espacio pensando y no llegó a contestar; repito una vez con más espacio ({max_tokens + extra_tokens}).')
                continue
            if not text:
                raise RuntimeError(f'{model} no devolvió texto (stop_reason={stop_reason})')
            respuesta = _ChatResponse(text)
            if thought and mostrar_pensado and (ask_think or ask_resumen):
                respuesta.pensado = {'segundos': duracion, 'esfuerzo': esfuerzo if ask_think or ask_effort else '', 'resumen': summary, 'tokens': usage.get('output_tokens')}
            return respuesta
        raise last_error

class _AzureFoundryMessages:

    def __init__(self, client):
        self._client = client

    def create(self, model, max_tokens=2000, system=None, messages=None, think=False):
        return self._client._create(model, max_tokens, system, messages or [])

class _AzureFoundryClient:

    def __init__(self, api_key: str, endpoint: str, resource: str, timeout: float=120.0):
        self.api_key = api_key
        self.endpoint = endpoint or f'https://{resource}.openai.azure.com/openai/deployments/{CLAUDE_MODEL_ID}/chat/completions?api-version=2025-01-01-preview'
        self.timeout = timeout
        self.messages = _AzureFoundryMessages(self)

    def _convert_content(self, content):
        if isinstance(content, str):
            return content
        converted = []
        for item in content or []:
            if item.get('type') == 'text':
                converted.append({'type': 'text', 'text': item.get('text', '')})
            elif item.get('type') == 'image':
                source = item.get('source', {})
                media_type = source.get('media_type', 'image/png')
                data = source.get('data', '')
                converted.append({'type': 'image_url', 'image_url': {'url': f'data:{media_type};base64,{data}'}})
        return converted

    def _system_text(self, system):
        if isinstance(system, str):
            return system
        if isinstance(system, list):
            return '\n\n'.join((str(item.get('text', '')) for item in system if isinstance(item, dict)))
        return ''

    def _request(self, payload):
        data = json_module.dumps(payload, ensure_ascii=False).encode('utf-8')
        last_error = None
        for attempt in range(3):
            request = urllib.request.Request(self.endpoint, data=data, headers={'Content-Type': 'application/json', 'api-key': self.api_key}, method='POST')
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read().decode('utf-8')
                result = json_module.loads(body)
                return _ChatResponse(result['choices'][0]['message']['content'].strip())
            except urllib.error.HTTPError as e:
                body = e.read().decode('utf-8', errors='replace')
                raise RuntimeError(f'Azure OpenAI HTTP {e.code}: {body}') from e
            except Exception as e:
                last_error = e
                if attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue
        raise last_error

    def _create(self, model, max_tokens, system, messages):
        azure_messages = []
        system_text = self._system_text(system)
        if system_text:
            azure_messages.append({'role': 'system', 'content': system_text})
        for message in messages:
            azure_messages.append({'role': message.get('role', 'user'), 'content': self._convert_content(message.get('content', ''))})
        payload = {'messages': azure_messages, 'max_completion_tokens': max_tokens}
        try:
            response = self._request(payload)
            if not response.content[0].text:
                payload['max_completion_tokens'] = max(max_tokens, 4000)
                response = self._request(payload)
            return response
        except RuntimeError as e:
            if 'max_completion_tokens' not in str(e):
                raise
            payload.pop('max_completion_tokens', None)
            payload['max_tokens'] = max_tokens
            return self._request(payload)

def _get_claude_client():
    global _claude_client
    if _claude_client is None:
        if CLAUDE_PROVIDER == 'cuenta':
            if not CUENTA:
                raise RuntimeError('todavía no se ha elegido con qué cuenta piensa Grace (AWS o Claude Code)')
            if CUENTA['tipo'] == 'aws':
                _claude_client = _BedrockClient(cuenta_grace.region_util(CUENTA.get('region')), '', '', timeout=240.0, perfil=CUENTA.get('perfil'))
            else:
                _claude_client = _ClaudeCodeClient(CUENTA.get('ruta'), timeout=240.0)
        elif CLAUDE_PROVIDER == 'bedrock':
            _claude_client = _BedrockClient(region=AWS_REGION, access_key=AWS_ACCESS_KEY_ID, secret_key=AWS_SECRET_ACCESS_KEY, timeout=240.0)
        else:
            _claude_client = _AzureFoundryClient(api_key=CLAUDE_FOUNDRY_API_KEY, endpoint=CLAUDE_FOUNDRY_ENDPOINT, resource=CLAUDE_FOUNDRY_RESOURCE, timeout=240.0)
    return _claude_client

def claude_signal_analysis(candles: list, asset_name: str) -> dict:
    all_assets_data = {}
    for wl_asset in ASSET_WHITELIST:
        if _asset_in_cooldown(wl_asset):
            continue
        wl_asset_id = EXNOVA_ASSET_ID_MAP.get(wl_asset)
        if wl_asset_id is None or wl_asset_id not in CANDLE_HISTORY:
            continue
        asset_candles = list(CANDLE_HISTORY[wl_asset_id])
        if len(asset_candles) < 10:
            continue
        last_candles = asset_candles[-30:]
        formatted = []
        for c in last_candles:
            if c.get('close') is None:
                continue
            formatted.append({'open': round(c.get('open') or 0, 6), 'high': round(c.get('high') or 0, 6), 'low': round(c.get('low') or 0, 6), 'close': round(c.get('close') or 0, 6), 'up_ticks': c.get('up_ticks') or 0, 'down_ticks': c.get('down_ticks') or 0, 'flat_ticks': c.get('flat_ticks') or 0, 'tick_pressure': round(c.get('tick_pressure') or 0, 4), 'final_tick_pressure': round(c.get('final_tick_pressure') or 0, 4), 'tick_acceleration': round(c.get('tick_acceleration') or 0, 4)})
        if len(formatted) >= 10:
            all_assets_data[wl_asset] = formatted
    if not all_assets_data:
        return {'direction': 'SKIP', 'confidence': 0, 'reason': 'Datos insuficientes', 'asset': asset_name}
    assets_text = ''
    for a_name, a_data in all_assets_data.items():
        assets_text += f'\n--- {a_name} (últimas {len(a_data)} velas) ---\n'
        assets_text += json_module.dumps(a_data, indent=1) + '\n'
    recent_context = ''
    try:
        mem = _load_claude_memory()
        last_sigs = mem.get('signals', [])[-5:]
        if last_sigs:
            recent_context = '\nMIS ÚLTIMAS SEÑALES:\n'
            for s in last_sigs:
                recent_context += f"  {s['asset']} {s['direction']} → {s['result']}\n"
            losses_recent = sum((1 for s in last_sigs if s.get('result') == 'LOSS'))
            if losses_recent >= 3:
                recent_context += f'\n⚠️ {losses_recent} LOSS en las últimas 5. Sé MÁS SELECTIVO — solo entra si el setup es OBVIO e indiscutible. Mejor SKIP que forzar.\n'
    except Exception:
        pass
    cooldown_info = _get_cooldown_info()
    prompt = f'Data real de {len(all_assets_data)} activos OTC, últimas 30 velas de 60 segundos cada uno.\n{recent_context}{cooldown_info}\n{assets_text}\n\nEres un trader experto de opciones binarias. Esta es TU plata.\n\nLee toda la data, entiende qué está pasando en cada activo, compara entre todos, y decide si entrar o no. Si no ves nada claro, SKIP.\n\nAl final de tu razonamiento, incluye tu decisión en JSON:\n{{"asset": "NOMBRE-ACTIVO", "direction": "CALL" o "PUT" o "SKIP", "confidence": 0-100, "reason": "resumen corto"}}'
    try:
        client = _get_claude_client()
        response = client.messages.create(model=CLAUDE_MODEL_ID, max_tokens=2000, messages=[{'role': 'user', 'content': prompt}])
        text = response.content[0].text.strip()
        logger.info(f'🤖 Claude razonamiento: {text[:200]}...')
        start = text.rfind('{')
        end = text.rfind('}') + 1
        if start >= 0 and end > start:
            json_text = text[start:end]
            decision = json_module.loads(json_text)
            return {'asset': decision.get('asset', asset_name), 'direction': decision.get('direction', 'SKIP'), 'confidence': int(decision.get('confidence', 0)), 'reason': decision.get('reason', '')}
        text_upper = text.upper()
        if 'SKIP' in text_upper or 'NO HAY' in text_upper or 'ESPERA' in text_upper:
            return {'direction': 'SKIP', 'confidence': 0, 'reason': 'Sin setup claro', 'asset': asset_name}
        return {'direction': 'SKIP', 'confidence': 0, 'reason': 'No pudo parsear respuesta', 'asset': asset_name}
    except Exception as e:
        logger.error(f'❌ Claude API error: {e}')
        return {'direction': 'SKIP', 'confidence': 0, 'reason': f'API error: {e}', 'asset': asset_name}
ENTRY_LEAD_CANDLES = max(1, config.getint('ENTRY', 'ENTRY_LEAD_CANDLES', fallback=1))
RISK_ENABLED = config.getboolean('RISK', 'ENABLED', fallback=True)
RISK_LOSSES_TO_PAPER = config.getint('RISK', 'LOSSES_TO_PAPER', fallback=3)
RISK_PAPER_WINS_RESUME = config.getint('RISK', 'PAPER_WINS_TO_RESUME', fallback=1)
RISK_LOSSES_TO_COOLDOWN = config.getint('RISK', 'LOSSES_TO_COOLDOWN', fallback=2)
RISK_COOLDOWN_MINUTES = config.getint('RISK', 'COOLDOWN_MINUTES', fallback=30)
RISK_STATE = 'LIVE_FRESH'
RISK_LOSS_STREAK = 0
RISK_PAPER_WINS = 0
RISK_COOLDOWN_UNTIL = 0.0
RISK_PENDING_TG = []
ASSET_COOLDOWN_MINUTES = 3
_ASSET_COOLDOWNS = {}

def _asset_in_cooldown(asset_name: str) -> bool:
    until = _ASSET_COOLDOWNS.get(asset_name, 0)
    return time.time() < until

def _set_asset_cooldown(asset_name: str):
    _ASSET_COOLDOWNS[asset_name] = time.time() + ASSET_COOLDOWN_MINUTES * 60

def _get_cooldown_info() -> str:
    now = time.time()
    active = []
    for asset, until in _ASSET_COOLDOWNS.items():
        if until > now:
            remaining = int((until - now) / 60) + 1
            active.append(f'{asset} ({remaining}min restantes)')
    if active:
        return '\n⛔ Activos en cooldown (NO elegir): ' + ', '.join(active) + '\n'
    return ''
GRACE_MIN_SIGNAL_GAP = 180
GRACE_POST_LOSS_COOLDOWN = 300
_grace_last_signal_time = 0
_grace_prev_signal_time = 0
_grace_consecutive_losses = 0

def _grace_signal_blocked() -> str | None:
    now = time.time()
    gap = now - _grace_last_signal_time
    if _grace_consecutive_losses >= 2 and gap < GRACE_POST_LOSS_COOLDOWN:
        remaining = int((GRACE_POST_LOSS_COOLDOWN - gap) / 60) + 1
        return f'COOLDOWN POST-LOSS: {_grace_consecutive_losses} LOSS seguidos. Espera ~{remaining}min.'
    if _grace_last_signal_time > 0 and gap < GRACE_MIN_SIGNAL_GAP:
        remaining = int((GRACE_MIN_SIGNAL_GAP - gap) / 60) + 1
        return f'COOLDOWN: mínimo 3min entre señales. Espera ~{remaining}min.'
    return None
GRACE_ENTRY_MIN_LEAD = 10

def _entry_time_for_signal(sig_time: str, now: datetime | None=None) -> str:
    now = now or datetime.now()
    try:
        parts = [int(p) for p in sig_time.split(':')]
        target = now.replace(hour=parts[0], minute=parts[1], second=parts[2] if len(parts) > 2 else 0, microsecond=0)
    except (ValueError, IndexError):
        return sig_time
    if target - now > timedelta(hours=12):
        target -= timedelta(days=1)
    elif now - target > timedelta(hours=12):
        target += timedelta(days=1)
    lead = timedelta(seconds=GRACE_ENTRY_MIN_LEAD)
    if target - now >= lead:
        return sig_time
    first = (now + lead).replace(second=0, microsecond=0)
    if first < now + lead:
        first += timedelta(minutes=1)
    return first.strftime('%H:%M')

def _compute_asset_summary(asset_name: str) -> dict | None:
    asset_id = EXNOVA_ASSET_ID_MAP.get(asset_name)
    if asset_id is None or asset_id not in CANDLE_HISTORY:
        return None
    candles = list(CANDLE_HISTORY[asset_id])
    if len(candles) < 20:
        return None
    last30 = candles[-30:]
    last10 = candles[-10:]
    last5 = candles[-5:]
    highs = [c['high'] for c in last30 if c.get('high')]
    lows = [c['low'] for c in last30 if c.get('low')]
    if not highs or not lows:
        return None
    range_high = max(highs)
    range_low = min(lows)
    range_size = range_high - range_low
    if range_size == 0:
        return None
    current_close = last30[-1].get('close', 0)
    percentile = (current_close - range_low) / range_size * 100
    if percentile >= 85:
        zone = 'TECHO'
    elif percentile <= 15:
        zone = 'PISO'
    elif percentile >= 75:
        zone = 'TECHO_CERCANO'
    elif percentile <= 25:
        zone = 'PISO_CERCANO'
    else:
        zone = 'MEDIO'
    bullish_count = sum((1 for c in last5 if c.get('close', 0) > c.get('open', 0)))
    bearish_count = sum((1 for c in last5 if c.get('close', 0) < c.get('open', 0)))
    avg_tp = sum((c.get('tick_pressure') or 0 for c in last5)) / max(len(last5), 1)
    if bullish_count >= 4 and avg_tp > 0.1:
        momentum = 'ALCISTA_FUERTE'
    elif bullish_count >= 3:
        momentum = 'ALCISTA'
    elif bearish_count >= 4 and avg_tp < -0.1:
        momentum = 'BAJISTA_FUERTE'
    elif bearish_count >= 3:
        momentum = 'BAJISTA'
    else:
        momentum = 'NEUTRAL'
    fatigue = 0
    trend_up = bullish_count > bearish_count
    if trend_up and avg_tp < 0 or (not trend_up and avg_tp > 0):
        fatigue += 1
    avg_ftp = sum((c.get('final_tick_pressure') or 0 for c in last5)) / max(len(last5), 1)
    if trend_up and avg_ftp < 0 or (not trend_up and avg_ftp > 0):
        fatigue += 1
    lc = last30[-1]
    lc_bull = lc.get('close', 0) > lc.get('open', 0)
    if trend_up and (not lc_bull):
        fatigue += 1
    elif not trend_up and lc_bull:
        fatigue += 1
    for c in last30[-2:]:
        body = abs(c.get('close', 0) - c.get('open', 0))
        full_range = c.get('high', 0) - c.get('low', 0)
        if full_range > 0 and body / full_range < 0.4:
            fatigue += 1
            break
    if len(last5) >= 4:
        if trend_up and lc.get('high', 0) <= max((c.get('high', 0) for c in last5[-4:-1])):
            fatigue += 1
        elif not trend_up and lc.get('low', float('inf')) >= min((c.get('low', float('inf')) for c in last5[-4:-1])):
            fatigue += 1
    direction_changes = 0
    for i in range(1, len(last10)):
        prev_bull = last10[i - 1].get('close', 0) > last10[i - 1].get('open', 0)
        curr_bull = last10[i].get('close', 0) > last10[i].get('open', 0)
        if prev_bull != curr_bull:
            direction_changes += 1
    is_choppy = direction_changes >= 6
    at_extreme = zone in ('TECHO', 'PISO')
    near_extreme = zone in ('TECHO_CERCANO', 'PISO_CERCANO')
    in_middle = zone == 'MEDIO'
    has_momentum = momentum in ('ALCISTA_FUERTE', 'BAJISTA_FUERTE', 'ALCISTA', 'BAJISTA')
    has_strong_momentum = momentum in ('ALCISTA_FUERTE', 'BAJISTA_FUERTE')
    momentum_contra = False
    if zone == 'TECHO' and momentum in ('BAJISTA', 'BAJISTA_FUERTE'):
        momentum_contra = True
    elif zone == 'PISO' and momentum in ('ALCISTA', 'ALCISTA_FUERTE'):
        momentum_contra = True
    near_extreme_contra = False
    if zone == 'TECHO_CERCANO' and momentum in ('BAJISTA', 'BAJISTA_FUERTE'):
        near_extreme_contra = True
    elif zone == 'PISO_CERCANO' and momentum in ('ALCISTA', 'ALCISTA_FUERTE'):
        near_extreme_contra = True
    is_breakout = False
    if at_extreme and fatigue <= 1 and (not is_choppy):
        lc_body = abs(lc.get('close', 0) - lc.get('open', 0))
        lc_range = lc.get('high', 0) - lc.get('low', 0)
        lc_body_pct = lc_body / lc_range if lc_range > 0 else 0
        lc_tp = lc.get('tick_pressure') or 0
        if zone == 'TECHO' and momentum == 'ALCISTA_FUERTE' and lc_bull and (lc_body_pct > 0.5) and (lc_tp > 0.2):
            is_breakout = True
        elif zone == 'PISO' and momentum == 'BAJISTA_FUERTE' and (not lc_bull) and (lc_body_pct > 0.5) and (lc_tp < -0.2):
            is_breakout = True
    suggested_dir = None
    setup_type = None
    if is_breakout:
        suggested_dir = 'CALL' if zone == 'TECHO' else 'PUT'
        setup_type = 'BREAKOUT'
    elif at_extreme and fatigue >= 2:
        suggested_dir = 'PUT' if zone == 'TECHO' else 'CALL'
        setup_type = 'REVERSAL'
    elif at_extreme and momentum_contra:
        suggested_dir = 'PUT' if zone == 'TECHO' else 'CALL'
        setup_type = 'REVERSAL'
    elif near_extreme_contra:
        suggested_dir = 'PUT' if zone == 'TECHO_CERCANO' else 'CALL'
        setup_type = 'REVERSAL'
    elif near_extreme and fatigue >= 3:
        suggested_dir = 'PUT' if zone == 'TECHO_CERCANO' else 'CALL'
        setup_type = 'REVERSAL'
    elif near_extreme and has_strong_momentum and (fatigue <= 1) and (not is_choppy):
        if zone == 'TECHO_CERCANO' and momentum == 'ALCISTA_FUERTE':
            suggested_dir = 'CALL'
            setup_type = 'TREND'
        elif zone == 'PISO_CERCANO' and momentum == 'BAJISTA_FUERTE':
            suggested_dir = 'PUT'
            setup_type = 'TREND'
    elif in_middle and has_momentum and (not is_choppy):
        suggested_dir = 'CALL' if momentum in ('ALCISTA', 'ALCISTA_FUERTE') else 'PUT'
        setup_type = 'TREND'
    has_setup = not is_choppy and (at_extreme and fatigue >= 2 or (at_extreme and momentum_contra) or is_breakout or near_extreme_contra or (near_extreme and fatigue >= 3) or (near_extreme and has_strong_momentum and (fatigue <= 1)) or (in_middle and has_momentum))
    summary = f"ZONA:{zone}({percentile:.0f}%) MOM:{momentum} FAT:{fatigue}/5 {('CHOPPY' if is_choppy else 'LIMPIO')}"
    if has_setup:
        dir_hint = ''
        if suggested_dir:
            type_tag = f' ({setup_type})' if setup_type else ''
            dir_hint = f' →{suggested_dir}{type_tag}'
        summary += f' [SETUP OK{dir_hint}]'
    elif at_extreme and has_momentum and (not momentum_contra) and (not is_breakout):
        summary += ' [SIN SETUP — momentum CON tendencia, sin confirmación de breakout]'
    elif near_extreme and has_momentum and (not near_extreme_contra) and (not has_strong_momentum):
        summary += ' [SIN SETUP — zona peligrosa, momentum insuficiente para TREND]'
    else:
        summary += ' [SIN SETUP]'
    return {'asset': asset_name, 'zone': zone, 'percentile': percentile, 'momentum': momentum, 'fatigue': fatigue, 'is_choppy': is_choppy, 'has_setup': has_setup, 'summary': summary}

def _compute_all_summaries() -> tuple[list[dict], list[dict]]:
    con_setup = []
    sin_setup = []
    for asset in ASSET_WHITELIST:
        if _asset_in_cooldown(asset):
            continue
        s = _compute_asset_summary(asset)
        if s is None:
            continue
        if s['has_setup']:
            con_setup.append(s)
        else:
            sin_setup.append(s)
    return (con_setup, sin_setup)

def get_next_request_id():
    global REQUEST_COUNTER
    REQUEST_COUNTER += 1
    return str(REQUEST_COUNTER)

def convert_exnova_timestamp(ts: int) -> int:
    if ts > 1000000000000000.0:
        return ts // 1000000000
    if ts > 1000000000000.0:
        return ts // 1000
    return ts

def to_local_time(timestamp_s: int):
    tz = pytz.timezone('America/Caracas')
    return datetime.fromtimestamp(timestamp_s, timezone.utc).astimezone(tz)

def load_asset_whitelist():
    global ASSET_WHITELIST, ASSET_WHITELIST_OP
    try:
        asset_str = config.get('BOTSETTINGS', 'ASSET_WHITELIST', fallback='')
        op_str = config.get('BOTSETTINGS', 'ASSET_WHITELIST_OP', fallback='')
        assets = [asset.strip().upper().replace('_', '-') for asset in asset_str.split(',') if asset.strip()]
        ops = []
        for _op in (a.strip().upper().replace('_', '-') for a in op_str.split(',') if a.strip()):
            if _op not in assets and _op not in ops:
                ops.append(_op)
        ASSET_WHITELIST_OP = ops
        if assets or ops:
            ASSET_WHITELIST = assets + ops
            logger.info(f'✅ ASSET_WHITELIST: {ASSET_WHITELIST}')
            if ops:
                logger.info(f'✅ Pares OP (asset_whitelist_op): {ops}')
        else:
            ASSET_WHITELIST = []
            logger.info('ℹ️ ASSET_WHITELIST vacío')
    except Exception as e:
        logger.error(f'❌ Error cargando ASSET_WHITELIST: {e}')
        ASSET_WHITELIST = []
        ASSET_WHITELIST_OP = []

def load_asset_id_map():
    global EXNOVA_ASSET_ID_MAP, EXNOVA_ID_TO_SYMBOL_MAP
    ruta_csv = os.path.join(BASE_DIR, 'pares_disponibles.csv')
    if not os.path.exists(ruta_csv):
        logger.warning(f'⚠️ pares_disponibles.csv no existe.')
        return False
    try:
        df_pares = pd.read_csv(ruta_csv)
        for _, row in df_pares.iterrows():
            nombre = str(row['nombre']).upper()
            asset_id = int(row['id'])
            EXNOVA_ASSET_ID_MAP[nombre] = asset_id
            EXNOVA_ID_TO_SYMBOL_MAP[asset_id] = nombre
        logger.info(f'✅ Mapa cargado: {len(EXNOVA_ASSET_ID_MAP)} pares')
        return True
    except Exception as e:
        logger.error(f'❌ Error cargando mapa: {e}')
        return False
TURBO_SCHEDULE = {}
BINARY_SCHEDULE = {}
_TURBO_SIN_1M_AVISADO = None

def _init_data_request():
    return {'name': 'sendMessage', 'request_id': f'init_{int(time.time())}', 'msg': {'name': 'get-initialization-data', 'version': '3.0', 'body': {}}}

def update_turbo_schedule(init_msg):
    global _TURBO_SIN_1M_AVISADO
    actives = ((init_msg or {}).get('turbo') or {}).get('actives') or {}
    if not isinstance(actives, dict):
        return
    nuevo = {}
    for aid, a in actives.items():
        try:
            a = a or {}
            nuevo[int(aid)] = {'enabled': bool(a.get('enabled', True)), 'suspended': bool(a.get('is_suspended')), 'schedule': [(int(x[0]), int(x[1])) for x in a.get('schedule') or []]}
        except (TypeError, ValueError, IndexError, AttributeError):
            continue
    if not nuevo:
        return
    for aid, a in (((init_msg or {}).get('binary') or {}).get('actives') or {}).items():
        try:
            a = a or {}
            BINARY_SCHEDULE[int(aid)] = {'enabled': bool(a.get('enabled', True)), 'suspended': bool(a.get('is_suspended')), 'schedule': [(int(x[0]), int(x[1])) for x in a.get('schedule') or []], 'deadtime': int(a.get('deadtime') or 300)}
        except (TypeError, ValueError, IndexError, AttributeError):
            continue
    first_load = not TURBO_SCHEDULE
    TURBO_SCHEDULE.clear()
    TURBO_SCHEDULE.update(nuevo)
    if first_load:
        logger.info(f'🕐 Horarios de 1 minuto cargados: {len(TURBO_SCHEDULE)} activos')
    sin_1m = tuple(activos_sin_1m())
    if sin_1m != _TURBO_SIN_1M_AVISADO:
        _TURBO_SIN_1M_AVISADO = sin_1m
        if sin_1m:
            logger.info(f"🕐 Sin 1 minuto ahora (fuera del análisis): {', '.join(sin_1m)}")
        else:
            logger.info('🕐 Todos los activos de la lista tienen 1 minuto abierto')

def is_asset_open(active_id, start_ts, end_ts):
    info = TURBO_SCHEDULE.get(int(active_id))
    if not info:
        return False
    if info['suspended']:
        return False
    if not info['enabled'] and start_ts <= int(time.time()) + 120:
        return False
    return any((s <= start_ts and end_ts <= e for s, e in info['schedule']))

def asset_tiene_1m(asset_name, entry_ts=None) -> bool:
    if not TURBO_SCHEDULE:
        return True
    aid = EXNOVA_ASSET_ID_MAP.get(str(asset_name or '').strip().upper())
    if aid is None:
        aid = EXNOVA_ASSET_ID_MAP.get(_asset_key(asset_name))
    if aid is None:
        return True
    try:
        if entry_ts is None:
            start = (int(time.time()) // 60 + 1) * 60
            return is_asset_open(aid, start, start + 120)
        start = int(entry_ts)
        return is_asset_open(aid, start, start + 60)
    except (TypeError, ValueError):
        return True

def activos_sin_1m():
    return [a for a in ASSET_WHITELIST if not asset_tiene_1m(a)]

def _entry_epoch(hhmm: str) -> int:
    try:
        parts = str(hhmm).split(':')
        now = datetime.now()
        target = now.replace(hour=int(parts[0]), minute=int(parts[1]), second=0, microsecond=0)
        if (now - target).total_seconds() >= 60:
            target = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        return int(target.timestamp())
    except (TypeError, ValueError, IndexError):
        return (int(time.time()) // 60 + 1) * 60
DURACIONES_GRACE = (1,)
_SOLO_M1 = DURACIONES_GRACE == (1,)
_TXT_DURACIONES = ', '.join((f'M{n}' for n in DURACIONES_GRACE))

def _plazo(asset_name, entry_ts, minutos):
    try:
        entry_ts, minutos = (int(entry_ts), max(1, int(minutos or 1)))
    except (TypeError, ValueError):
        return None
    aid = EXNOVA_ASSET_ID_MAP.get(str(asset_name or '').strip().upper()) or EXNOVA_ASSET_ID_MAP.get(_asset_key(asset_name))
    if minutos <= 5:
        exp = entry_ts + minutos * 60
        if TURBO_SCHEDULE and aid is not None and (not is_asset_open(aid, entry_ts, exp)):
            return None
        return {'tipo': 3, 'expired': exp, 'reales': minutos, 'nombre': f'M{minutos}'}
    info = BINARY_SCHEDULE.get(int(aid)) if aid is not None else None
    if not info or info['suspended'] or (not info['enabled'] and entry_ts <= int(time.time()) + 120):
        return None
    exp = ((entry_ts + info['deadtime'] + 30) // 900 + 1) * 900
    if not any((s <= entry_ts and exp <= e for s, e in info['schedule'])):
        return None
    reales = (exp - entry_ts) // 60
    return {'tipo': 1, 'expired': exp, 'reales': reales, 'nombre': 'M10' if reales <= 12 else 'M15'}

def _precio_ahora(asset_name):
    try:
        for aid, vela in list(CURRENT_CANDLES.items()) + list(CURRENT_CANDLES_ALL.items()):
            if _same_asset(EXNOVA_ID_TO_SYMBOL_MAP.get(int(aid), ''), asset_name) and time.time() - int(vela.get('start_time') or 0) < 2 * CANDLE_SIZE_SECONDS:
                return float(vela['close'])
    except Exception:
        pass
    return None

def _tramo_de_velas(velas, precio, nombre) -> str:
    hora = lambda v: datetime.fromtimestamp(v[0]).strftime('%H:%M')
    bajo, alto = (min(velas, key=lambda v: v[3]), max(velas, key=lambda v: v[2]))
    piso, techo = (min(bajo[3], precio), max(alto[2], precio))
    alcance = techo - piso
    if alcance <= 0:
        return ''
    pos = (precio - piso) / alcance * 100
    lugar = 'PEGADO AL PISO' if pos <= 10 else 'CERCA DEL PISO' if pos <= 25 else 'PEGADO AL TECHO' if pos >= 90 else 'CERCA DEL TECHO' if pos >= 75 else 'EN EL MEDIO'
    abajo = arriba = 0
    toco_piso = toco_techo = False
    for v in velas:
        if v[3] <= piso + 0.15 * alcance:
            toco_piso = True
        if v[2] >= techo - 0.15 * alcance:
            toco_techo = True
        if toco_piso and v[4] >= piso + 0.3 * alcance:
            abajo, toco_piso = (abajo + 1, False)
        if toco_techo and v[4] <= techo - 0.3 * alcance:
            arriba, toco_techo = (arriba + 1, False)
    return f'\n- {nombre}: piso {bajo[3]:.6g} ({hora(bajo)}), techo {alto[2]:.6g} ({hora(alto)}). El precio está {lugar}: al {pos:.0f} % (0 % = piso, 100 % = techo). Rebotes desde el piso: {abajo}. Devoluciones desde el techo: {arriba}.'

def _donde_esta_txt(asset_name, en_vivo=False) -> str:
    try:
        velas = []
        for linea in _read_asset_candles(asset_name, 120) or []:
            if _inicio_de_vela(linea):
                c = linea.split(',')
                velas.append((int(c[1]), float(c[2]), float(c[3]), float(c[4]), float(c[5])))
        if len(velas) < 30:
            return ''
        precio = (_precio_ahora(asset_name) if en_vivo else None) or velas[-1][4]
        seguidas, color = (0, 0)
        for v in reversed(velas):
            este = (v[4] > v[1]) - (v[4] < v[1])
            if not este or (color and este != color):
                break
            color, seguidas = (este, seguidas + 1)
        txt = f'\n[SISTEMA] DÓNDE ESTÁ EL PRECIO DE {_asset_key(asset_name)} (calculado por el programa con las velas; precio {precio:.6g}):'
        txt += _tramo_de_velas(velas[-30:], precio, 'Últimas 30 velas')
        if len(velas) >= 60:
            txt += _tramo_de_velas(velas, precio, f'Últimas {len(velas)} velas')
        if seguidas:
            desde = velas[-seguidas][1]
            txt += f"\n- Lleva {seguidas} vela{('s' if seguidas > 1 else '')} {('verde' if color > 0 else 'roja')}{('s' if seguidas > 1 else '')} seguida{('s' if seguidas > 1 else '')}, de {desde:.6g} a {velas[-1][4]:.6g}."
        return txt if PROMPT_LIBRE else txt + '\nCuando hables de techo o de piso, usa estos números. La dirección la decides tú.'
    except Exception as e:
        logger.warning(f'⚠️ No pude calcular dónde está el precio de {asset_name}: {e}')
        return ''

def _operacion_abierta_txt() -> str:
    try:
        orden = next(iter(list(AUTOTRADE_PENDING_ORDERS.values())), None) or AUTOTRADE_PENDING_ORDER
        if not orden:
            return '\n[SISTEMA] Ahora mismo no hay ninguna operación abierta.'
        hora = lambda ts: datetime.fromtimestamp(int(ts)).strftime('%H:%M')
        return f"\n[SISTEMA] OPERACIÓN ABIERTA: {_asset_key(orden.get('symbol'))} {str(orden.get('direction', '')).upper()}, entró a las {hora(orden['entrada'])} y vence a las {hora(orden['expired'])}. Todavía no hay resultado."
    except Exception:
        return ''

def _datos_de_conversacion(asset_name) -> str:
    velas = [l if l.endswith('\n') else l + '\n' for l in _read_asset_candles(asset_name, 30) or [] if _inicio_de_vela(l)]
    if not velas:
        return ''
    return ('\n\n[SISTEMA] Esto te lo escribe OPERADOR. El gráfico y las velas son de ahora.' if PROMPT_LIBRE else '\n\n[SISTEMA] OPERADOR está conversando contigo: contesta lo que te dice mirando el gráfico y las velas de ahora. No des señal si no te la pide.') + _operacion_abierta_txt() + _donde_esta_txt(asset_name, en_vivo=True) + '\nColumnas: timestamp,start_time,open,high,low,close,tick_count,up_ticks,down_ticks,flat_ticks,first_tick_time,last_tick_time,final_window_ticks,final_window_up_ticks,final_window_down_ticks,ticks_per_second,tick_pressure,final_tick_pressure,avg_tick_movement,final_tick_movement,tick_acceleration' + f'\n--- {asset_name} ---\n' + ''.join(velas)

def _plazos_txt(asset_name) -> str:
    if _SOLO_M1:
        return ''
    entrada = int(-(-(time.time() + GRACE_ENTRY_MIN_LEAD) // 60)) * 60
    hora = lambda ts: datetime.fromtimestamp(ts).strftime('%H:%M')
    abiertas = [p['nombre'] for p in (_plazo(asset_name, entrada, n) for n in DURACIONES_GRACE if n <= 5) if p]
    larga = _plazo(asset_name, entrada, 15) if max(DURACIONES_GRACE) >= 10 else None
    if larga:
        abiertas.append(f"{larga['nombre']} (vence a las {hora(larga['expired'])}: {larga['reales']} minutos reales)")
    if not abiertas:
        return ''
    return f"\n[SISTEMA] DURACIONES abiertas en {asset_name} entrando a las {hora(entrada)}: {', '.join(abiertas)}. Eliges tú."

async def periodic_init_refresh(websocket):
    while True:
        await asyncio.sleep((30 - time.time() % 60) % 60 + 0.05)
        try:
            await websocket.send(json.dumps(_init_data_request()))
        except asyncio.CancelledError:
            raise
        except Exception:
            break
        await asyncio.sleep(5)

async def _telegram_urlopen(request, timeout=60, intentos=3):
    ssl_context = ssl.create_default_context(cafile=certifi.where())
    ultima_exc = None
    for intento in range(1, intentos + 1):
        try:
            response = await asyncio.to_thread(urllib.request.urlopen, request, timeout=timeout, context=ssl_context)
            try:
                body = await asyncio.to_thread(response.read)
            finally:
                try:
                    response.close()
                except Exception:
                    pass
            return body
        except Exception as e:
            ultima_exc = e
            if intento < intentos:
                logger.warning(f'⚠️ Telegram timeout/fallo (intento {intento}/{intentos}): {e}. Reintentando...')
                await asyncio.sleep(2 * intento)
            else:
                logger.warning(f'⚠️ Telegram no respondió tras {intentos} intentos: {e}')
    raise ultima_exc

async def send_telegram_message(text, reply_markup=None):
    _notify_ui('on_chat_message', text)
    _original_send_telegram_message_disabled = True
    if _original_send_telegram_message_disabled:
        return
    'Envía texto por Telegram con reintentos.'
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning('⚠️ Telegram no configurado: falta BOT_TOKEN o CHAT_ID.')
        return False
    try:
        url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage'
        payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': True}
        if reply_markup is not None:
            payload['reply_markup'] = reply_markup
        request = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
        response_body = await _telegram_urlopen(request, timeout=60, intentos=3)
        telegram_response = json.loads(response_body.decode('utf-8'))
        if not telegram_response.get('ok', False):
            raise RuntimeError(telegram_response.get('description', 'Telegram respondió sin confirmar envío.'))
        return True
    except Exception as e:
        logger.error(f'❌ Error enviando Telegram: {e}')
        return False
TELEGRAM_UPDATE_OFFSET = 0
_BOT_START_TIME = int(time.time())
_processed_msg_ids = set()

def get_informe_detallado_keyboard():
    return {'inline_keyboard': [[{'text': '📊 Informe Detallado', 'callback_data': 'informe_detallado'}], [{'text': '🧠 Estado y Filtros', 'callback_data': 'reporte_estado'}]]}

def format_reporte_estado():
    try:
        data = load_signal_history()
        signals = data.get('signals', []) or []

        def wr(sigs):
            cerradas = [s for s in sigs if str(s.get('result', '')).upper() in ('WIN', 'LOSS')]
            wins = sum((1 for s in cerradas if str(s.get('result', '')).upper() == 'WIN'))
            total = len(cerradas)
            pct = wins / total * 100.0 if total else 0.0
            return (total, wins, total - wins, pct)
        total, wins, losses, pct = wr(signals)
        antes = wr([s for s in signals if int(s.get('entry_time', 0) or 0) < FILTROS_ACTIVADOS_TS])
        despues = wr([s for s in signals if int(s.get('entry_time', 0) or 0) >= FILTROS_ACTIVADOS_TS])
        lines = ['🧠 <b>Estado del Bot — Filtros Opción A</b>', '', f'<b>Winrate acumulado:</b> {pct:.1f}%  ({wins}W / {losses}L)', '', '<b>Antes vs Después de los filtros</b>', f'  Antes:   {antes[3]:.1f}%  ({antes[0]} ops)']
        if despues[0] > 0:
            lines.append(f'  Después: {despues[3]:.1f}%  ({despues[0]} ops)')
            lines.append(f'  Cambio:  {despues[3] - antes[3]:+.1f} puntos')
        else:
            lines.append('  Después: (aún sin operaciones nuevas)')
        lines += ['', '<b>Señales evitadas por filtro</b> <i>(desde el arranque)</i>', f"  🚫 5m: {FILTRO_CONTADOR['5m']}   Volatilidad: {FILTRO_CONTADOR['volatilidad']}   Banda: {FILTRO_CONTADOR['banda']}", f'  Total evitadas: {sum(FILTRO_CONTADOR.values())}']
        return '\n'.join(lines)
    except Exception as e:
        logger.error(f'❌ Error construyendo reporte de estado: {e}', exc_info=True)
        return f'❌ <b>No se pudo generar el reporte de estado.</b>\n<code>{str(e)}</code>'

def format_informe_detallado():
    try:
        data = load_signal_history()
        signals = data.get('signals', [])
        if not isinstance(signals, list) or not signals:
            return '📊 <b>Informe Detallado</b>\n\nNo hay señales guardadas todavía.'
        latest_signals = sorted(signals, key=lambda signal: int(signal.get('entry_time', 0) or 0), reverse=True)[:20]
        latest_signals.reverse()
        rows = []
        for signal in latest_signals:
            entry_time = signal.get('entry_time')
            try:
                hora = to_local_time(int(entry_time)).strftime('%H:%M:%S')
            except Exception:
                hora = '--:--:--'
            asset = str(signal.get('asset', 'UNKNOWN'))
            asset = asset.replace('-OTC', '')
            direction = str(signal.get('direction', '')).upper()
            if direction == 'CALL':
                operation_type = 'ALZA'
            elif direction == 'PUT':
                operation_type = 'BAJA'
            else:
                operation_type = '????'
            status = str(signal.get('status', '')).upper()
            result = str(signal.get('result', '')).upper()
            if status == 'PENDING':
                result_text = '⏳ PEND'
            elif result == 'WIN':
                result_text = '🟢 WIN'
            elif result == 'LOSS':
                result_text = '🔴 LOSS'
            elif result == 'DRAW':
                result_text = '➖ DRAW'
            else:
                result_text = '❓ ???'
            rows.append((hora, asset[:10], operation_type, result_text))
        lines = ['📊 <b>Informe Detallado — últimas 20</b>', '🕒 <i>Hora Caracas</i>', '', '<pre>', '┌──────────┬────────────┬────────┬──────────┐', '│ Hora     │ Activo     │ Tipo   │ Resultado│', '├──────────┼────────────┼────────┼──────────┤']
        for hora, asset, operation_type, result_text in rows:
            lines.append(f'│ {hora:<8} │ {asset:<10} │ {operation_type:<6} │ {result_text:<8} │')
        lines.extend(['└──────────┴────────────┴────────┴──────────┘', '</pre>'])
        return '\n'.join(lines)
    except Exception as e:
        logger.error(f'❌ Error construyendo informe detallado: {e}', exc_info=True)
        return f'❌ <b>No se pudo generar el informe detallado.</b>\n<code>{str(e)}</code>'

async def answer_telegram_callback(callback_query_id, text=''):
    try:
        import urllib.request
        url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/answerCallbackQuery'
        payload = {'callback_query_id': callback_query_id, 'text': text}
        request = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
        await _telegram_urlopen(request, timeout=15, intentos=2)
    except Exception as e:
        logger.warning(f'⚠️ No se pudo responder botón Telegram: {e}')

async def telegram_button_listener():
    global TELEGRAM_UPDATE_OFFSET, _session_asset, _session_asset_time, _observation_task
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.warning('⚠️ Listener Telegram no iniciado: falta BOT_TOKEN o CHAT_ID.')
        return
    logger.info('🤖 Listener de botones Telegram iniciado.')
    await asyncio.sleep(5)
    while True:
        try:
            url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getUpdates?offset={TELEGRAM_UPDATE_OFFSET}&timeout=2&allowed_updates=%5B%22callback_query%22%2C%22message%22%5D'
            req = urllib.request.Request(url)
            response_body = await _telegram_urlopen(req, timeout=10, intentos=1)
            telegram_data = json.loads(response_body.decode('utf-8'))
            if not telegram_data.get('ok', False):
                raise RuntimeError(telegram_data.get('description', 'Telegram no confirmó getUpdates.'))
            for update in telegram_data.get('result', []):
                TELEGRAM_UPDATE_OFFSET = int(update.get('update_id', 0)) + 1
                message = update.get('message')
                if message:
                    msg_id = message.get('message_id')
                    if msg_id and msg_id in _processed_msg_ids:
                        continue
                    if msg_id:
                        _processed_msg_ids.add(msg_id)
                        if len(_processed_msg_ids) > 200:
                            _processed_msg_ids.clear()
                    msg_date = message.get('date', 0)
                    if msg_date < _BOT_START_TIME:
                        continue
                    if CLAUDE_ENABLED:
                        msg_chat_id = str(message.get('chat', {}).get('id', ''))
                        if msg_chat_id == str(TELEGRAM_CHAT_ID):
                            text_msg = (message.get('text') or '').strip()
                            if text_msg and (not text_msg.startswith('/')):
                                logger.info(f'💬 Mensaje recibido: {text_msg[:50]}...')
                                _msg_lower_auto = text_msg.lower()
                                _stripped = _msg_lower_auto.strip()
                                if _stripped in ('aprobar', 'aprobar leccion', 'aprobar lección'):
                                    mem = _load_claude_memory()
                                    pending = mem.get('pending_lessons', [])
                                    if pending:
                                        approved = pending.pop(0)
                                        mem.setdefault('lessons', []).append(approved)
                                        mem['lessons'] = mem['lessons'][-15:]
                                        mem['pending_lessons'] = pending
                                        _save_claude_memory(mem)
                                        asyncio.create_task(_send_chat_reply(f'✅ Regla activada: "{approved}"'))
                                    else:
                                        asyncio.create_task(_send_chat_reply('No hay ninguna lección pendiente.'))
                                    continue
                                if _stripped in ('rechazar', 'rechazar leccion', 'rechazar lección'):
                                    mem = _load_claude_memory()
                                    pending = mem.get('pending_lessons', [])
                                    if pending:
                                        rejected = pending.pop(0)
                                        mem['pending_lessons'] = pending
                                        _save_claude_memory(mem)
                                        asyncio.create_task(_send_chat_reply(f'🗑 Lección descartada: "{rejected}"'))
                                    else:
                                        asyncio.create_task(_send_chat_reply('No hay ninguna lección pendiente.'))
                                    continue
                                if any((kw in _msg_lower_auto for kw in ['loss en mg', 'loss en el mg', 'perdió mg', 'perdio mg', 'loss mg'])):
                                    _resolve_pending_signal('LOSS')
                                elif _msg_lower_auto.strip() in ('win', 'win.', 'win!') or _msg_lower_auto.startswith('win '):
                                    _resolve_pending_signal('WIN')
                                if _msg_lower_auto.strip() in ('vaciar memoria', 'vaciar memoria.'):
                                    try:
                                        _save_claude_memory({'stats': {'wins': 0, 'losses': 0}, 'lessons': [], 'signals': [], 'pending_lessons': []})
                                        with open(_CHAT_HISTORY_PATH, 'w', encoding='utf-8') as _vf:
                                            _vf.write('[]')
                                        _chat_history.clear()
                                        logger.info('🧹 Memoria y chat vaciados por Telegram')
                                    except Exception as _ve:
                                        logger.error(f'❌ Error vaciando memoria: {_ve}')
                                    asyncio.create_task(_send_chat_reply('🧹 Memoria y chat vaciados. Reiniciando... 🔄'))
                                    await asyncio.sleep(1)
                                    import subprocess
                                    subprocess.Popen([sys.executable] + sys.argv)
                                    os._exit(0)
                                if any((kw in text_msg.lower() for kw in ['reinicia', 'restart', 'reiniciar'])):
                                    asyncio.create_task(_send_chat_reply('Reiniciando... 🔄'))
                                    await asyncio.sleep(1)
                                    logger.info('🔄 Reinicio solicitado por Telegram')
                                    import subprocess
                                    subprocess.Popen([sys.executable] + sys.argv)
                                    os._exit(0)
                                obs_req = _parse_observation_request(text_msg)
                                if obs_req:
                                    if _observation_task and (not _observation_task.done()):
                                        _observation_task.cancel()
                                    obs_min = obs_req['minutes']
                                    obs_max = obs_req['max_ops']
                                    _observation_task = asyncio.create_task(_run_observation(obs_min, obs_max))
                                    ops_text = f' con máximo {obs_max} operaciones' if obs_max else ''
                                    obs_confirm = f'🔍 Observando el mercado {obs_min} minutos{ops_text}. Analizaré cada 60 segundos, simulo entradas y te mando el reporte con resultados reales cuando termine.'
                                    asyncio.create_task(_send_chat_reply(obs_confirm))
                                    _chat_history.append({'role': 'user', 'content': text_msg})
                                    _chat_history.append({'role': 'assistant', 'content': obs_confirm})
                                    continue
                                _stop_capture_cmds = ['deja de enviar capturas', 'para las capturas', 'detener capturas', 'fin de sesion', 'fin de sesión', 'cerrar sesion', 'cerrar sesión', 'fin', 'cerrar', 'stop']
                                if _msg_lower_auto.strip() in _stop_capture_cmds:
                                    _session_asset = None
                                    _session_asset_time = 0
                                    asyncio.create_task(_send_chat_reply('🛑 Capturas detenidas. Session asset limpiado.'))
                                    continue
                                if _msg_lower_auto.strip() == 'test captura':
                                    img_b64 = _capture_exnova_screenshot_base64()
                                    if img_b64:
                                        asyncio.create_task(_send_telegram_photo(img_b64, '✅ Captura de CasaTrade'))
                                    else:
                                        asyncio.create_task(_send_chat_reply('No encontré la ventana de CasaTrade abierta o está minimizada.'))
                                    continue
                                reply = await asyncio.to_thread(_chat_with_claude, text_msg)
                                if len(reply) > 4000:
                                    reply = reply[:4000] + '...'
                                asyncio.create_task(_send_chat_reply(reply))
                    continue
                callback = update.get('callback_query')
                if not callback:
                    continue
                callback_id = callback.get('id')
                callback_data = callback.get('data')
                callback_chat_id = str(callback.get('message', {}).get('chat', {}).get('id', ''))
                if callback_chat_id != str(TELEGRAM_CHAT_ID):
                    logger.warning('⚠️ Botón Telegram ignorado: chat no autorizado.')
                    if callback_id:
                        await answer_telegram_callback(callback_id, 'No autorizado.')
                    continue
                if callback_data == 'informe_detallado':
                    if callback_id:
                        await answer_telegram_callback(callback_id, 'Generando informe...')
                    report = await asyncio.to_thread(format_informe_detallado)
                    asyncio.create_task(send_telegram_message(report, reply_markup=get_informe_detallado_keyboard()))
                    logger.info('📊 Informe detallado enviado por Telegram.')
                if callback_data == 'reporte_estado':
                    if callback_id:
                        await answer_telegram_callback(callback_id, 'Generando reporte...')
                    report = await asyncio.to_thread(format_reporte_estado)
                    asyncio.create_task(send_telegram_message(report, reply_markup=get_informe_detallado_keyboard()))
                    logger.info('🧠 Reporte de estado enviado por Telegram.')
        except Exception as e:
            logger.warning(f'⚠️ Listener Telegram sin respuesta (reintenta): {e}')
            await asyncio.sleep(5)

async def _send_chat_reply(text):
    _notify_ui('on_chat_message', text)
    _original_send_chat_reply_disabled = True
    if _original_send_chat_reply_disabled:
        return
    'Envía respuesta de chat sin parse_mode HTML (evita 400 por caracteres especiales).'
    try:
        url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage'
        payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': text, 'disable_web_page_preview': True}
        request = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
        await _telegram_urlopen(request, timeout=30, intentos=2)
    except Exception as e:
        logger.error(f'❌ Error enviando chat reply: {e}')

async def _send_telegram_photo(image_base64: str, caption: str=''):
    _notify_ui('on_chat_message', caption if caption else '📸 Captura')
    return
    'Envía una foto (base64 PNG) por Telegram.'
    import base64 as b64_mod
    try:
        url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto'
        image_bytes = b64_mod.b64decode(image_base64)
        boundary = '----FormBoundary7MA4YWxkTrZu0gW'
        body = b''
        body += f'--{boundary}\r\n'.encode()
        body += f'Content-Disposition: form-data; name="chat_id"\r\n\r\n{TELEGRAM_CHAT_ID}\r\n'.encode()
        if caption:
            body += f'--{boundary}\r\n'.encode()
            body += f'Content-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode()
        body += f'--{boundary}\r\n'.encode()
        body += b'Content-Disposition: form-data; name="photo"; filename="captura.png"\r\n'
        body += b'Content-Type: image/png\r\n\r\n'
        body += image_bytes
        body += f'\r\n--{boundary}--\r\n'.encode()
        request = urllib.request.Request(url, data=body, headers={'Content-Type': f'multipart/form-data; boundary={boundary}'}, method='POST')
        await _telegram_urlopen(request, timeout=30, intentos=2)
        logger.info('📸 Captura enviada por Telegram.')
    except Exception as e:
        logger.error(f'❌ Error enviando foto por Telegram: {e}')
_wait_task = None
_main_loop = None

async def _wake_grace_after(n_minutes: int):
    global _wait_task
    try:
        await asyncio.sleep(n_minutes * 60)
        wake_msg = f'[SISTEMA] Han pasado {n_minutes} vela(s). Data fresca abajo. Analiza y decide: señal o SKIP. Si la razón por la que hiciste SKIP antes sigue vigente (misma zona, mismo agotamiento), haz SKIP otra vez. No fuerces señal.'
        response = _chat_with_claude(wake_msg)
        if response:
            import re as _re_w
            response = _re_w.sub('\\[ESPERAR:\\d+\\]', '', response).strip()
            response = _re_w.sub('\\[RESULTADO:(WIN|LOSS|DRAW)\\]', '', response).strip()
            if response:
                await _send_chat_reply(response)
    except asyncio.CancelledError:
        pass
    except Exception as e:
        logger.error(f'❌ Error en _wake_grace_after: {e}')
    finally:
        _wait_task = None
PROMPT_LIBRE = True
_CHAT_MAX_MESSAGES = 80 if PROMPT_LIBRE else 20
_CHAT_HISTORY_PATH = os.path.join(BASE_DIR, 'chat_history.json')
CLAUDE_MEMORY_PATH = os.path.join(BASE_DIR, 'claude_memory.json')

def _load_chat_history() -> list:
    try:
        if os.path.exists(_CHAT_HISTORY_PATH):
            with open(_CHAT_HISTORY_PATH, 'r', encoding='utf-8') as f:
                data = json_module.load(f)
                if isinstance(data, list):
                    return data[-_CHAT_MAX_MESSAGES:]
    except Exception:
        pass
    return []

def _save_chat_history():
    try:
        with open(_CHAT_HISTORY_PATH, 'w', encoding='utf-8') as f:
            json_module.dump(_chat_history[-_CHAT_MAX_MESSAGES:], f, ensure_ascii=False)
    except Exception:
        pass
_chat_history = _load_chat_history()
_ULTIMO_DE_ANTES = _chat_history[-1] if _chat_history else None

def _conversacion_de_hoy(mensajes: list) -> list:
    desde = next((i + 1 for i in range(len(mensajes) - 1, -1, -1) if mensajes[i] is _ULTIMO_DE_ANTES), 0)
    hoy = mensajes[desde:]
    while hoy and hoy[0].get('role') != 'user':
        hoy = hoy[1:]
    return hoy or mensajes[-1:]
_session_asset = None
_session_asset_time = 0
_last_recommended_asset = None
_ASSET_ORDER_WORDS = re.compile('\\b(señal|senal|dame|entrada|otra|cambia|c[aá]mbiate|cambiemos|pasa|p[aá]sate|pasemos|vamos|vete|ve|pon|opera|operemos|usa|quiero)\\b')

def _asset_key(name) -> str:
    txt = (name or '').upper().replace('_', '-')
    m = re.search('[A-Z0-9]+-(?:OTC|OP)\\b', txt)
    return m.group(0) if m else txt.strip()

def _same_asset(a, b) -> bool:
    ka, kb = (_asset_key(a), _asset_key(b))
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    if '-' not in ka or '-' not in kb:
        return ka.split('-')[0] == kb.split('-')[0]
    return False

def _user_named_asset(msg_lower: str, asset: str) -> bool:
    msg = (msg_lower or '').lower()
    if '?' in msg or '¿' in msg or 'por qué' in msg or ('por que' in msg) or ('porque' in msg):
        return False
    if re.search('\\b(no|sin|nunca|jam[aá]s)\\b', msg):
        return False
    if not _ASSET_ORDER_WORDS.search(msg):
        return False
    base = _asset_key(asset).split('-')[0].lower()
    if len(base) < 3:
        return False
    return base in re.sub('[\\s\\-_/\\.]', '', msg)

def _load_claude_memory() -> dict:
    try:
        with open(CLAUDE_MEMORY_PATH, 'r', encoding='utf-8') as f:
            mem = json_module.load(f)
            mem.setdefault('stats', {'wins': 0, 'losses': 0})
            mem.setdefault('lessons', [])
            mem.setdefault('signals', [])
            return mem
    except Exception:
        return {'stats': {'wins': 0, 'losses': 0}, 'lessons': [], 'signals': []}

def _save_claude_memory(memory: dict):
    try:
        with open(CLAUDE_MEMORY_PATH, 'w', encoding='utf-8') as f:
            json_module.dump(memory, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error(f'❌ Error guardando claude_memory.json: {e}')

def _register_signal_pending(asset: str, direction: str, minutos: int=1):
    mem = _load_claude_memory()
    senal = {'asset': asset, 'direction': direction, 'time': datetime.now().strftime('%Y-%m-%d %H:%M'), 'result': 'PENDING', 'minutos': int(minutos)}
    if _senal_es_de_la_sesion():
        if not mem.get('sesion'):
            mem['sesion'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        senal['sesion'] = mem['sesion']
    mem['signals'].append(senal)
    _save_claude_memory(mem)
    logger.info(f'📝 Señal registrada: {asset} {direction} M{minutos} → PENDING')
_last_resolve_ts = 0

def _operacion_en_el_broker() -> bool:
    try:
        if AUTOTRADE_PENDING_ORDERS or AUTOTRADE_PENDING_ORDER is not None:
            return True
        return bool(_AUTOTRADE_SIGNAL_ACTIVE) and time.time() - _grace_last_signal_time < 180
    except NameError:
        return False

def _resolve_pending_signal(result: str, del_broker: bool=False):
    global _last_resolve_ts, _grace_consecutive_losses
    now = time.time()
    if not del_broker and _operacion_en_el_broker():
        logger.info(f'⛔ Resultado {result} no anotado: hay una operación abierta en el broker y el resultado lo pone él.')
        return False
    if not del_broker and now - _last_resolve_ts < 30:
        logger.info(f'⏭️ Resultado {result} ignorado (duplicado dentro de 30s)')
        return False
    mem = _load_claude_memory()
    signals = mem.get('signals', [])
    for sig in reversed(signals):
        if sig.get('result') == 'PENDING':
            sig['result'] = result
            if result == 'WIN':
                mem['stats']['wins'] = mem['stats'].get('wins', 0) + 1
                _grace_consecutive_losses = 0
            elif result == 'LOSS':
                mem['stats']['losses'] = mem['stats'].get('losses', 0) + 1
                _grace_consecutive_losses += 1
                if _grace_consecutive_losses >= 2:
                    logger.info(f'⚠️ {_grace_consecutive_losses} LOSS seguidos → cooldown post-loss activado ({GRACE_POST_LOSS_COOLDOWN}s)')
            _save_claude_memory(mem)
            _last_resolve_ts = now
            logger.info(f"✅ Señal cerrada: {sig['asset']} {sig['direction']} → {result} (racha LOSS: {_grace_consecutive_losses})")
            return True
    return False

def _cancel_pending_signal(asset, direction) -> bool:
    global _grace_last_signal_time
    mem = _load_claude_memory()
    signals = mem.get('signals', [])
    for i in range(len(signals) - 1, -1, -1):
        sig = signals[i]
        if sig.get('result') != 'PENDING':
            continue
        if _same_asset(sig.get('asset'), asset) and str(sig.get('direction', '')).upper() == str(direction).upper():
            signals.pop(i)
            _save_claude_memory(mem)
            _grace_last_signal_time = _grace_prev_signal_time
            logger.info(f'🗑 Señal anulada (la orden no entró): {asset} {direction}')
            return True
        return False
    return False

def _sesion_nueva() -> str:
    mem = None
    for _ in range(6):
        try:
            with open(CLAUDE_MEMORY_PATH, 'r', encoding='utf-8') as f:
                mem = json_module.load(f)
            if isinstance(mem, dict):
                break
            mem = None
        except FileNotFoundError:
            mem = {}
            break
        except Exception:
            mem = None
        time.sleep(0.05)
    if mem is None:
        logger.error('❌ No pude leer la memoria para empezar la sesión del marcador')
        return ''
    mem.setdefault('stats', {'wins': 0, 'losses': 0})
    mem.setdefault('lessons', [])
    mem.setdefault('signals', [])
    mem['sesion'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    _save_claude_memory(mem)
    logger.info(f"🧮 Sesión nueva ({mem['sesion']}): marcador en 0W / 0L")
    return mem['sesion']

def _senal_es_de_la_sesion() -> bool:
    try:
        if not IS_AUTOTRADING_ACTIVE:
            return False
        ronda_hilo = getattr(_RONDA_DEL_HILO, 'ronda', None)
        return ronda_hilo is None or ronda_hilo == _AUTOTRADE_GENERATION
    except Exception:
        return False

def _senales_de_sesion(mem: dict) -> list:
    sesion = mem.get('sesion')
    if not sesion:
        return []
    return [s for s in mem.get('signals', []) if isinstance(s, dict) and s.get('sesion') == sesion]

def _inicio_de_sesion(mem: dict) -> str:
    try:
        fecha, hora = str(mem.get('sesion') or '').split(' ')
        return hora[:5] if fecha == datetime.now().strftime('%Y-%m-%d') else f'{fecha[8:10]}/{fecha[5:7]} {hora[:5]}'
    except Exception:
        return ''

def _marcador_de_sesion(mem=None) -> tuple:
    de_sesion = _senales_de_sesion(_load_claude_memory() if mem is None else mem)
    return (sum((1 for s in de_sesion if s.get('result') == 'WIN')), sum((1 for s in de_sesion if s.get('result') == 'LOSS')))

def _texto_marcador(wins: int, losses: int) -> str:
    return f'{wins}W / {losses}L'

def _current_score_summary() -> str:
    return f'Sesión: {_texto_marcador(*_marcador_de_sesion())}.'
_MARC_PAR = re.compile('(?<![\\w.,/])(\\d{1,3})\\s*W\\s*(?:[/\\-–—,]|y|e)?\\s*(\\d{1,3})\\s*L\\b', re.I)
_MARC_CORTE = re.compile('[.!?…;]+(?=\\s|$)|\\n')
_MARC_LINEAS = (re.compile('(?im)^\\s*(?:Bloque actual|Score del bloque actual|Score del bloque|Score de hoy|Score de la sesi[oó]n)\\s*:\\s*[^\\n]*\\n?'), re.compile('(?im)^\\s*\\*{0,2}Sesi[oó]n(?: actual)?\\s*\\*{0,2}\\s*:\\s*\\*{0,2}\\s*\\d+\\s*W\\b[^\\n]*\\n?'), re.compile('(?im)^\\s*(?:vamos\\s+)?\\*?\\*?\\d+W\\s*/\\s*\\d+L\\*?\\*?.*(?:bloque|score|sesi[oó]n).*\\n?'), re.compile('(?im)^[^\\w\\n]*(?:sesi[oó]n(?:\\s+actual)?|marcador(?:\\s+(?:actual|de\\s+la\\s+sesi[oó]n))?|score(?:\\s+(?:actual|de\\s+la\\s+sesi[oó]n))?|resultado\\s+de\\s+la\\s+sesi[oó]n)[^\\w\\n]*\\d{1,3}\\s*W\\s*[/\\-–—,]?\\s*\\d{1,3}\\s*L\\b[^\\n]{0,80}(?:\\n|$)'))
_MARC_OTRO = re.compile('anterior|(?:sesi[oó]n|tanda|ronda|la|el)\\s+pasad[ao]|\\bprevi[ao]\\b|\\bayer\\b|anoche|hist[oó]ric|acumulad|global|de\\s+siempre|semana|\\bmes\\b|sesiones|tandas|(?:esa|aquella|otra|primera|segunda)\\s+(?:sesi[oó]n|tanda)|sesi[oó]n\\s+de\\s+las?\\s+\\d', re.I)
_MARC_CITA = re.compile('(?:\\b(?:puse|dije|escrib[ií]|puesto|marqu[eé]|anot[eé]|cont[eé])|\\bno\\s+(?:es|era|son|eran|va|iba|vamos|van))\\s*(?:que\\s+|en\\s+)?[^\\w\\n]*$', re.I)
_MARC_SI = re.compile('quedar[ií]a|quedaremos|ser[ií]a|estar[ií]a|ir[ií]a|pasar[ií]a|llegar[ií]a|subir[ií]a|dejar[ií]a|pondr[ií]a|\\bsi\\s+(?:esta|esa|la|gana|pierde|sale|cierra|entra|ganamos|perdemos|ganara|perdiera)', re.I)
_MARC_PCT = re.compile('(\\d{1,3}(?:[.,]\\d+)?)(?=\\s*%\\s*(?:de\\s+)?(?:win\\s*rate|winrate|efectividad|aciertos?)\\b)', re.I)
_MARC_PCT_PAR = re.compile('^(\\s*\\(\\s*)(\\d{1,3}(?:[.,]\\d+)?)(?=\\s*%)')

def _marcador_del_programa(text: str, forzar: bool=False) -> str:
    try:
        if not isinstance(text, str):
            return text
        if not forzar and (not _MARC_PAR.search(text)):
            return text
        mem = _load_claude_memory()
        w, l = _marcador_de_sesion(mem)
        stats = mem.get('stats', {}) if isinstance(mem, dict) else {}
        historico = (stats.get('wins'), stats.get('losses'))
        corregidos = []
        if forzar:
            for patron in _MARC_LINEAS:
                for m in patron.finditer(text):
                    par = _MARC_PAR.search(m.group(0))
                    if par and (int(par.group(1)), int(par.group(2))) != (w, l):
                        corregidos.append(par.group(0))
                text = patron.sub('', text).strip()
        cortes = [(c.start(), c.end()) for c in _MARC_CORTE.finditer(text)]
        pares = list(_MARC_PAR.finditer(text))
        trozos, pos = ([], 0)
        for i, m in enumerate(pares):
            ini = max([fin_c for _, fin_c in cortes if fin_c <= m.start()], default=0)
            fin = min([ini_c for ini_c, _ in cortes if ini_c >= m.end()], default=len(text))
            desde = pares[i - 1].end() if i and pares[i - 1].end() > ini else ini
            hasta = pares[i + 1].start() if i + 1 < len(pares) and pares[i + 1].start() < fin else fin
            antes, despues = (text[desde:m.start()], text[m.end():hasta])
            contexto = antes + (despues if hasta == fin or not re.search('[^\\W\\d_]', antes) else '')
            a, b = (int(m.group(1)), int(m.group(2)))
            if _MARC_OTRO.search(contexto) or _MARC_CITA.search(antes) or ((a, b) == historico and (a, b) != (w, l)) or (a + b >= max(40, 2 * (w + l) + 10)):
                continue
            objetivo = (w, l)
            if _MARC_SI.search(antes):
                gana = bool(re.search('gan|\\bwin', antes, re.I))
                pierde = bool(re.search('pierd|perd|\\bloss', antes, re.I))
                if gana and (not pierde):
                    objetivo = (w + 1, l)
                elif pierde and (not gana):
                    objetivo = (w, l + 1)
                elif (a, b) in ((w + 1, l), (w, l + 1)):
                    continue
            if (a, b) == objetivo:
                continue
            corregidos.append(m.group(0))
            trozos.append(text[pos:m.start()])
            trozos.append(_texto_marcador(*objetivo))
            jugadas = objetivo[0] + objetivo[1]
            pct = str(round(100 * objetivo[0] / jugadas)) if jugadas else '0'
            despues = _MARC_PCT_PAR.sub(lambda p: p.group(1) + pct, despues, count=1)
            despues = _MARC_PCT.sub(pct, despues)
            trozos.append(despues)
            pos = hasta
        if trozos:
            trozos.append(text[pos:])
            text = ''.join(trozos)
        if forzar:
            text = f'{text}\n\n{_current_score_summary()}'.strip()
        if corregidos:
            logger.info(f"🧮 Marcador del chat: Grace escribió «{' | '.join(corregidos)[:160]}»; puesto el del programa ({_texto_marcador(w, l)})")
        return text
    except Exception as _e_marc:
        logger.warning(f'⚠️ No pude revisar el marcador del chat: {_e_marc}')
        return text

def _enforce_result_score(text: str) -> str:
    return _marcador_del_programa(text, forzar=True)

def _get_memory_context() -> str:
    mem = _load_claude_memory()
    stats = mem.get('stats', {})
    lessons = mem.get('lessons', [])
    signals = mem.get('signals', [])
    wins = stats.get('wins', 0)
    losses = stats.get('losses', 0)
    active_block = _senales_de_sesion(mem)
    block_wins = sum((1 for s in active_block if s.get('result') == 'WIN'))
    block_losses = sum((1 for s in active_block if s.get('result') == 'LOSS'))
    _limpio = _pedido_limpio()
    ctx = '\n--- MEMORIA PERSISTENTE (sobrevive reinicios) ---\n'
    if not _limpio:
        ctx += f'Score HISTÓRICO (total): {wins}W / {losses}L\n'
        ctx += f'SESIÓN ACTUAL: {block_wins}W / {block_losses}L ({block_wins + block_losses} señales)\n'
    pending_lessons = mem.get('pending_lessons', [])
    if lessons:
        ctx += '🔴 TU BIBLIA — REGLAS APROBADAS POR OPERADOR. INQUEBRANTABLES. Si una regla contradice tu instinto, LA REGLA GANA. SIEMPRE.\n'
        for i, l in enumerate(lessons, 1):
            ctx += f'  REGLA {i}: {l}\n'
    if pending_lessons:
        ctx += '📋 LECCIONES PENDIENTES DE APROBACIÓN (aún no son regla, pero conócelas):\n'
        for l in pending_lessons:
            ctx += f'  - (pendiente) {l}\n'
    if _limpio:
        pass
    elif active_block:
        ctx += 'Señales de la sesión actual:\n'
        for s in active_block[-20:]:
            ctx += f"  {s['time']} | {s['asset']} {s['direction']} → {s['result']}\n"
    elif signals:
        ctx += 'Últimas señales (de sesiones anteriores; en la sesión actual no hay aún):\n'
        for s in signals[-10:]:
            ctx += f"  {s['time']} | {s['asset']} {s['direction']} → {s['result']}\n"
    ctx += '--- FIN MEMORIA ---\n'
    return ctx

def _read_last_log_lines(n=50):
    try:
        if os.path.exists(LOG_FILE_PATH):
            with open(LOG_FILE_PATH, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()
                return ''.join(lines[-n:])
    except Exception:
        pass
    return ''

def _read_asset_candles(asset_name, n=10):
    try:
        safe_name = asset_name.replace('-', '_')
        filepath = os.path.join(HISTORY_CSV_DIR, f'{safe_name}_60s_history.csv')
        if not os.path.exists(filepath):
            return None
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            return lines[-n:] if lines else None
    except Exception:
        return None
try:
    VELAS_ACTIVO_SENAL = max(30, min(500, config.getint('CLAUDE', 'VELAS_SENAL', fallback=120)))
except Exception:
    VELAS_ACTIVO_SENAL = 120
_last_webview_screenshot = None

def _capture_exnova_screenshot_base64() -> str | None:
    global _last_webview_screenshot
    if _last_webview_screenshot:
        img = _last_webview_screenshot
        _last_webview_screenshot = None
        logger.info('📸 Captura del webview inyectada')
        return img
    return None

def _build_chat_context(user_message: str=''):
    mem = _load_claude_memory()
    mem_stats = mem.get('stats', {})
    signals = mem.get('signals', [])
    wins = mem_stats.get('wins', 0)
    losses = mem_stats.get('losses', 0)
    risk_state = 'DESCONOCIDO'
    try:
        if os.path.exists(RISK_STATE_PATH):
            with open(RISK_STATE_PATH, 'r') as f:
                rs = json.loads(f.read())
                risk_state = rs.get('state', 'LIVE_FRESH')
    except Exception:
        pass
    active_block = _senales_de_sesion(mem)
    block_wins = sum((1 for s in active_block if s.get('result') == 'WIN'))
    block_losses = sum((1 for s in active_block if s.get('result') == 'LOSS'))
    block_pending = sum((1 for s in active_block if s.get('result') == 'PENDING'))
    block_start = _inicio_de_sesion(mem)
    sesion_txt = f'SESIÓN ACTUAL (desde {block_start})' if block_start else 'SESIÓN ACTUAL (OPERADOR todavía no ha mandado ninguna)'
    recent_signals = [f"  {s['time']} | {s['asset']} {s['direction']} → {s['result']}" for s in active_block[-20:]]
    _limpio = _pedido_limpio()
    _marcador_txt = '' if _limpio else f"- Score HISTÓRICO (total): {wins}W / {losses}L\n- {sesion_txt}: {block_wins}W / {block_losses}L ({block_wins + block_losses + block_pending} señales{(f', {block_pending} pendientes' if block_pending else '')})\n"
    _senales_txt = '' if _limpio else f"\nSeñales de la sesión actual:\n{(chr(10).join(recent_signals) if recent_signals else '  (ninguna)')}\n"
    ctx = f"Estado actual del bot de trading:\n- Motor de señales: Claude AI ({CLAUDE_MODEL_ID})\n- Activos: {', '.join(ASSET_WHITELIST)}\n{_marcador_txt}- Estado riesgo: {risk_state}\n- Fecha y hora local: {datetime.now(pytz.timezone('America/Caracas')).strftime('%A %d/%m/%Y %H:%M:%S')}\n- AUTOTRADE: {('ACTIVO (' + TRADE_MODE + ') — $' + f'{AUTOTRADE_BASE_AMOUNT:.2f}' + ' x ' + str(AUTOTRADE_OPERATIONS_REMAINING) + ' ops restantes. ESTÁS OPERANDO SOLA.' if IS_AUTOTRADING_ACTIVE else 'INACTIVO')}\n{_senales_txt}"
    msg_lower = user_message.lower()
    if any((kw in msg_lower for kw in ['log', 'error', 'warn', 'problema'])):
        log_tail = _read_last_log_lines(30)
        if log_tail:
            ctx += f'\nÚltimas 30 líneas del log:\n{log_tail}\n'
    if any((kw in msg_lower for kw in ['cambia', 'pon ', 'quita', 'agrega', 'whitelist', 'activos disponibles', 'qué activos hay', 'que activos hay'])):
        pares_path = os.path.join(BASE_DIR, 'pares_disponibles.csv')
        if os.path.exists(pares_path):
            with open(pares_path, 'r', encoding='utf-8') as f:
                all_pairs = [line.split(',')[0].strip() for line in f.readlines()[1:] if '-OTC' in line or line.split(',')[0].strip().endswith('-OP')]
            ctx += f"\n📋 ACTIVOS DISPONIBLES ({len(all_pairs)} pares OTC y OP):\n{', '.join(all_pairs)}\n"
    return ctx

def _build_data_for_user_msg(user_message: str) -> str:
    msg_lower = user_message.lower().strip()
    _signal_phrase = 'dame una señal para ese activo'
    _market_phrases = ['analiza el mercado y dime cual es el mejor activo para una señal', 'analiza el mercado y dime cual es el mejor activo', 'analiza el mercado, elige el mejor activo y dame una señal para ese activo', 'analiza el mercado']
    is_signal_request = _signal_phrase in msg_lower or msg_lower == 'otra'
    is_market_request = any((p in msg_lower for p in _market_phrases))
    is_yes = msg_lower in ('si', 'sí')
    _op_cerrada = getattr(_RESULTADO_DEL_HILO, 'op', None) if msg_lower.startswith('[resultado automático]') else None
    if not is_signal_request and (not is_market_request) and (not is_yes) and (not _op_cerrada):
        return ''
    data_block = f"\n\n--- DATA REAL DE VELAS — leída AHORA ({datetime.now().strftime('%H:%M:%S')}) ---\n"
    if not PROMPT_LIBRE:
        data_block += '⚠️ Por favor lee la data completa, no desperdicies tu comida — hay plata en juego.\n'
    mem = _load_claude_memory()
    signals = mem.get('signals', [])
    if signals and (not _pedido_limpio()) and (not PROMPT_LIBRE):
        last_sig = signals[-1]
        data_block += f"⏱️ ÚLTIMA SEÑAL: {last_sig['asset']} {last_sig['direction']} a las {last_sig['time']} — resultado: {last_sig['result']}.\n"
    data_block += _get_cooldown_info()
    blocked_reason = _grace_signal_blocked() if is_signal_request and (not IS_AUTOTRADING_ACTIVE) else None
    data_block += '\nColumnas: timestamp,start_time,open,high,low,close,tick_count,up_ticks,down_ticks,flat_ticks,first_tick_time,last_tick_time,final_window_ticks,final_window_up_ticks,final_window_down_ticks,ticks_per_second,tick_pressure,final_tick_pressure,avg_tick_movement,final_tick_movement,tick_acceleration\n'
    if _op_cerrada:
        return data_block + _velas_del_resultado(_op_cerrada)
    _sin_1m = []
    _activo_largo = _session_asset if _session_asset and (not is_market_request) else None
    _velas_largas = 0
    _csv_block = ''
    for asset in ASSET_WHITELIST:
        if _asset_in_cooldown(asset):
            continue
        if not asset_tiene_1m(asset):
            _sin_1m.append(asset)
            continue
        _largo = bool(_activo_largo) and _same_asset(asset, _activo_largo)
        candle_lines = _read_asset_candles(asset, VELAS_ACTIVO_SENAL if _largo else 30)
        if candle_lines:
            _csv_block += f'\n--- {asset} ---\n'
            _csv_block += ''.join(candle_lines)
            if _largo:
                _n_velas = sum((1 for _l in candle_lines if _l[:1].isdigit()))
                if _n_velas > 30:
                    _velas_largas = _n_velas
    if _velas_largas:
        data_block += f'[SISTEMA] De {_activo_largo} van las últimas {_velas_largas} velas; de los demás activos, las últimas 30.\n'
    data_block += _csv_block
    if _sin_1m:
        data_block += f"\n[SISTEMA] Fuera de este análisis porque el broker NO los tiene a 1 minuto ahora (cerrados o solo a 15 minutos, no se pueden operar): {', '.join(_sin_1m)}. No los recomiendes ni des señal en ellos.\n"
    if blocked_reason:
        _gap = time.time() - _grace_last_signal_time
        if _grace_consecutive_losses >= 2:
            _remaining_s = max(0, GRACE_POST_LOSS_COOLDOWN - _gap)
            _cd_type = f'post-loss ({_grace_consecutive_losses} LOSS seguidos)'
            _cd_total = '5 minutos'
        else:
            _remaining_s = max(0, GRACE_MIN_SIGNAL_GAP - _gap)
            _cd_type = 'entre señales'
            _cd_total = '3 minutos'
        _cd_end_time = datetime.fromtimestamp(time.time() + _remaining_s).strftime('%H:%M')
        data_block += f'\n\n⛔ {blocked_reason}\n'
        data_block += f'Cooldown {_cd_type} ({_cd_total}). Se libera a las ~{_cd_end_time}. '
        data_block += 'Analiza los activos y RECOMIENDA cuál operar cuando termine. '
        data_block += "Incluye [RECOMENDAR: ACTIVO] al final, con el nombre exacto y su sufijo (-OTC o -OP). OPERADOR dirá 'si' o 'no'.\n"
    elif is_market_request:
        if PROMPT_LIBRE:
            data_block += '\n\nEscoge el mejor para operar ahora y escríbelo así: [RECOMENDAR: ACTIVO], con el nombre exacto. El programa lo pone en el gráfico y te lo enseña antes de entrar.\n'
        else:
            data_block += '\n\nAnaliza la data de todos los activos. Responde SOLO con el mejor activo y dirección en UNA LÍNEA. Incluye [RECOMENDAR: ACTIVO] al final, con el nombre exacto y su sufijo (-OTC o -OP).\n'
    return data_block
import threading
_CHAT_TURNO = threading.RLock()
_HISTORIAL_EN_ESPERA = []
_PEDIDO_DEL_HILO = threading.local()
_CAPTURA_DEL_HILO = threading.local()

def _pedido_limpio() -> bool:
    return bool(getattr(_PEDIDO_DEL_HILO, 'limpio', False))

def _pedir_en_limpio(mensaje: str, aviso_programa: str=None) -> str:
    _PEDIDO_DEL_HILO.limpio = not PROMPT_LIBRE
    try:
        if aviso_programa is None:
            return _chat_with_claude(mensaje)
        return _chat_with_claude(mensaje, aviso_programa=aviso_programa)
    finally:
        _PEDIDO_DEL_HILO.limpio = False

def _abiertos_txt() -> str:
    if not TURBO_SCHEDULE:
        return 'La lista de activos abiertos todavía no ha llegado de CasaTrade.'
    abiertos = [a for a in ASSET_WHITELIST if asset_tiene_1m(a)]
    cerrados = [a for a in ASSET_WHITELIST if a not in abiertos]
    lista = lambda xs, fin: ', '.join((x for x in xs if x.endswith(fin))) or 'ninguno'
    return f"Los activos OP son los del mercado real y los OTC los pone el broker. EURUSD-OP y EURUSD-OTC son activos distintos.\nOP abiertos ahora a 1 minuto: {lista(abiertos, '-OP')}\nOTC abiertos ahora a 1 minuto: {lista(abiertos, '-OTC')}\nCerrados ahora: {', '.join(cerrados) or 'ninguno'}"

def _prompt_libre() -> str:
    ahora = datetime.now(pytz.timezone('America/Caracas'))
    mem = _load_claude_memory()
    tanda = _senales_de_sesion(mem)
    ganadas = sum((1 for s in tanda if s.get('result') == 'WIN'))
    perdidas = sum((1 for s in tanda if s.get('result') == 'LOSS'))
    if IS_AUTOTRADING_ACTIVE:
        estado = f'Hay una tanda corriendo en {TRADE_MODE}: ${AUTOTRADE_BASE_AMOUNT:.2f} por operación, quedan {AUTOTRADE_OPERATIONS_REMAINING}. El programa manda tu orden al broker apenas la escribes.'
    else:
        estado = 'Ahora no hay ninguna tanda corriendo.'
    if IS_AUTOTRADING_ACTIVE:
        decide = 'OPERADOR lanzó la tanda para operar. Escoge la mejor entrada que veas y mándala; la dirección la decides tú.'
        no_entrar = ''
    else:
        decide = 'Tú decides si entras y hacia dónde.'
        no_entrar = '- Para no entrar, escribe SKIP.\n'
    if tanda:
        estado += f"\n{('Esta tanda' if IS_AUTOTRADING_ACTIVE else 'Última tanda')}: {ganadas} ganadas y {perdidas} perdidas.\n" + '\n'.join((f"- {s['time']} {s['asset']} {s['direction']}: {s['result']}" for s in tanda[-20:]))
    return f"Eres Claude y operas opciones binarias en CasaTrade junto con OPERADOR. Él te llama Grace. Hablan en español. A él no le gusta leer: contéstale en una o dos frases, sin negritas ni listas.\n\nSon las {ahora.strftime('%H:%M:%S')} del {ahora.strftime('%d/%m/%Y')} en Caracas.\n\nCada operación dura 1 minuto: entras cuando abre la próxima vela y ganas si, al cerrar esa vela, el precio quedó por encima de tu entrada (CALL) o por debajo (PUT).\n\nRecibes las velas de 1 minuto y la captura del gráfico. {decide}\n\nEl porcentaje COMPRAR/VENDER que sale en la captura lo pone CasaTrade y es falso: ignóralo. {broker.NOTA_VELAS}\n\n{_abiertos_txt()}\n\n{estado}\n\nEl programa lee tus respuestas así:\n- Para entrar, escribe una línea con el activo, la dirección, la hora del próximo minuto y M1: USDCAD-OTC CALL 21:35 M1. Esa línea manda la orden: escríbela solo cuando quieras entrar.\n{no_entrar}- Para pasar a otro activo, escribe [RECOMENDAR: EURGBP-OTC].\n- Si OPERADOR te cuenta el resultado de una señal que tomó él, termina con [RESULTADO:WIN], [RESULTADO:LOSS] o [RESULTADO:DRAW]. Los de la tanda los pone el broker."

def _pasar_espera_al_historial():
    if not _HISTORIAL_EN_ESPERA:
        return
    try:
        while _HISTORIAL_EN_ESPERA:
            _chat_history.append(_HISTORIAL_EN_ESPERA.pop(0))
        if len(_chat_history) > _CHAT_MAX_MESSAGES:
            _chat_history[:] = _chat_history[-_CHAT_MAX_MESSAGES:]
        _save_chat_history()
    except Exception as e:
        logger.error(f'❌ Error guardando mensajes del programa en el historial: {e}')

def _historial_al_dia():
    if _HISTORIAL_EN_ESPERA and _CHAT_TURNO.acquire(blocking=False):
        try:
            _pasar_espera_al_historial()
        finally:
            _CHAT_TURNO.release()

def _historial_anotar(mensaje: dict):
    _HISTORIAL_EN_ESPERA.append(mensaje)
    _historial_al_dia()

def _cambiar_mensaje(viejo: dict, nuevo: dict) -> bool:
    for i in range(len(_chat_history) - 1, -1, -1):
        if _chat_history[i] is viejo:
            _chat_history[i] = nuevo
            return True
    return False

def _chat_with_claude(user_message: str, aviso_programa: str=None) -> str:
    try:
        with _CHAT_TURNO:
            _pasar_espera_al_historial()
            try:
                return _chat_with_claude_en_turno(user_message, aviso_programa)
            finally:
                _pasar_espera_al_historial()
    finally:
        _historial_al_dia()

def _chat_with_claude_en_turno(user_message: str, aviso_programa: str=None) -> str:
    global _chat_history, _session_asset, _session_asset_time
    _cmd = user_message.lower().strip()
    if _cmd in ('aprobar', 'aprobar leccion', 'aprobar lección'):
        mem = _load_claude_memory()
        pending = mem.get('pending_lessons', [])
        if pending:
            approved = pending.pop(0)
            mem.setdefault('lessons', []).append(approved)
            mem['lessons'] = mem['lessons'][-15:]
            mem['pending_lessons'] = pending
            _save_claude_memory(mem)
            return f'✅ Regla activada: "{approved}"'
        return 'No hay ninguna lección pendiente.'
    if _cmd in ('rechazar', 'rechazar leccion', 'rechazar lección'):
        mem = _load_claude_memory()
        pending = mem.get('pending_lessons', [])
        if pending:
            rejected = pending.pop(0)
            mem['pending_lessons'] = pending
            _save_claude_memory(mem)
            return f'🗑 Lección descartada: "{rejected}"'
        return 'No hay ninguna lección pendiente.'
    context = _build_chat_context(user_message)
    memory_context = _get_memory_context()
    tz_caracas = pytz.timezone('America/Caracas')
    hora_caracas = datetime.now(tz_caracas).strftime('%H:%M:%S')
    fecha_hora_caracas = datetime.now(tz_caracas).strftime('%A %d de %B de %Y, %H:%M:%S')
    if _SOLO_M1:
        _p_cada = 'Cada señal es M1: la entrada es a la hora que indicas y vence 1 minuto después.'
        _p_puede = 'la operación dura 1 minuto (M1), siempre: no uses otra duración.'
        _p_vence = 'al VENCER ese minuto'
        _p_ejemplos = 'EURUSD-OTC PUT 00:32 M1 · GBPJPY-OTC CALL 00:32 M1'
    else:
        _p_cada = f'Cada señal lleva su duración, que eliges tú entre {_TXT_DURACIONES}. La entrada es a la hora que indicas y vence al cumplirse esos minutos.'
        _p_puede = f'la operación puede durar lo que elijas entre {_TXT_DURACIONES}. Tú eliges la duración según lo que veas y el tiempo que ese movimiento necesite.' + (' Las de 10 y 15 vencen solo en :00, :15, :30 y :45: el SISTEMA te dice cuál está abierta y cuántos minutos reales dura.' if max(DURACIONES_GRACE) >= 10 else '')
        _p_vence = 'al VENCER la duración que elegiste'
        _p_ejemplos = 'EURUSD-OTC PUT 00:32 M1 · GBPJPY-OTC CALL 00:32 M5 · USDCAD-OTC PUT 00:32 M15'
    system_prompt = f"""IDIOMA: SIEMPRE responde en ESPAÑOL. Sin excepciones. Nunca inglés.\n\nEres Grace, el motor de trading de un bot de opciones binarias en CasaTrade (activos -OTC y activos -OP de mercado real).\nHablas en español. Respuestas CORTAS — máximo 1-2 líneas.\nTu usuario (OPERADOR) es un trader que opera contigo. Tú eres su analista principal.\n\nFECHA Y HORA ACTUAL (Caracas, Venezuela): {fecha_hora_caracas}\n{_p_cada}\n\nTU RAZÓN DE EXISTIR: Analizar las velas y dar señales. Haz el análisis INTERNAMENTE — tu respuesta debe ser CORTA.\n\nIMPORTANTE: SÍ tienes memoria. Recuerdas la conversación actual Y tienes una memoria persistente que sobrevive reinicios (abajo). Úsala para no repetir errores.\n\nCONCIENCIA TEMPORAL: La fecha actual está arriba. Cuando leas la memoria persistente, compara la fecha de cada señal con HOY. El marcador que vale es el de la SESIÓN ACTUAL (cada tanda que OPERADOR manda a operar): empieza en 0W/0L cuando manda una nueva y el resultado de la última se queda hasta que mande otra, aunque sea de otro día. Las señales que no son de la sesión actual son HISTORIAL — no las presentes como la sesión actual.\n\n{memory_context}\n\n{context}\n\nTienes acceso a:\n- Estado del bot en tiempo real (señales, winrate, riesgo)\n- Últimas señales con hora y resultado\n- Log del bot (si preguntan por errores, problemas, o el log)\n- Data de velas en tiempo real de los activos del whitelist en config.ini\n- WHITELIST Y CONFIG.INI: NO puedes cambiar el whitelist ni ningún valor de config.ini. No existe ningún tag para eso: si escribes [WHITELIST:...] el SISTEMA lo bloquea y no cambia nada. Solo OPERADOR los cambia, a mano, en config.ini. Nunca digas que cambiaste, restauraste o "forzaste" el whitelist o el config: no puedes.\n\nREGLA ABSOLUTA — DATA:\n- La data de velas YA ESTÁ INCLUIDA abajo en este mensaje. Se inyecta FRESCA cada vez que el usuario te escribe.\n- NUNCA pidas "data fresca", "data actualizada", ni le pidas al usuario que te mande nada. YA LA TIENES.\n- Si necesitas "esperar" para ver qué pasa, usa la data que ya tienes. Cada vez que el usuario te escribe, la data se actualiza automáticamente.\n- No digas "no tengo acceso a data en tiempo real" — SÍ lo tienes, está abajo.\n- CAPTURA DE PANTALLA: Si ves una imagen adjunta al mensaje, es una captura en tiempo real del gráfico de CasaTrade del activo de sesión. Úsala como contexto visual complementario a la data numérica.\n- REGLA ABSOLUTA SOBRE LA IMAGEN: NUNCA inventes nombres de indicadores, herramientas o elementos visuales que no puedas leer con certeza. Si ves un texto borroso o un widget que no reconoces, di "no puedo leer ese valor con claridad" — NUNCA lo inventes. Los menús, botones de soporte, y elementos de la interfaz de CasaTrade NO son indicadores técnicos.\n- PROHIBIDO USAR SENTIMIENTO DE TRADERS: El widget "SUBE/BAJA %" o "X% traders compran/venden" es FAKE — lo pone el broker para manipular. NUNCA lo menciones, NUNCA lo uses como argumento para una señal. Si lo ves en la captura, IGNÓRALO completamente. Tu análisis se basa SOLO en la data de velas (precio, tick_pressure, tick_acceleration). Cualquier mención de "sentimiento", "% traders", "posicionamiento de otros" invalida tu análisis.\n\nCUANDO TE PIDAN SEÑAL:\n- Lee las velas y la captura (si hay). Analiza internamente con tu propia inteligencia. Tú decides cómo interpretar la data.\n- Sé BREVE en la respuesta. No repitas datos crudos al usuario.\n- NUNCA incluyas [ESPERAR:N] en tu respuesta. El sistema NO soporta auto-wake.\n- PREGUNTAS vs ÓRDENES: Si OPERADOR hace una PREGUNTA, RESPONDE la pregunta. Solo da señal cuando te PIDEN señal explícitamente.\n- ANÁLISIS vs SEÑAL:\n  • "analiza", "qué ves", "cómo está" = Responde SOLO con el nombre del mejor activo y dirección en UNA LÍNEA. Ejemplo: "Mejor activo: USDCAD-OTC (CALL)". Si no hay setup en ningún activo, responde "No hay activo con señal clara. SKIP."\n  • "dame señal", "dame una", "entrada", "otra" = Responde SOLO con la señal: ACTIVO DIRECCIÓN HORA DURACIÓN. Una línea. Sin explicación.\n- SESIÓN vs SEÑAL SUELTA:\n  • SESIÓN = "sesión de X señales", "vamos con 5". Eres proactiva, llevas score.\n  • SEÑAL SUELTA = "dame una señal", "dame una". Das UNA y punto.\n- RECOMENDAR ACTIVO: Cuando identifiques el mejor activo (análisis de mercado, recomendación durante cooldown, activo sin setup), incluye [RECOMENDAR: NOMBRE] al final, con el nombre exacto del activo y su sufijo (-OTC o -OP). OPERADOR dirá 'si' o 'no'. NUNCA uses [CONFIRMAR_ACTIVO]. Solo OPERADOR decide cuándo cambiar de activo.\n- NO CAMBIAR ACTIVO POR TU CUENTA: Si hay un activo de sesión activo, TODAS tus señales deben ser en ESE activo. NUNCA cambies a otro activo sin que OPERADOR te lo pida. Solo OPERADOR decide cuándo cambiar de activo. El SISTEMA te dice en cada mensaje cuál es el activo de sesión y BLOQUEA cualquier señal tuya en otro activo: no llega a OPERADOR y el activo de sesión no cambia. Tú no puedes cambiar ni devolver el activo de sesión; si ves otro activo mejor, proponlo con [RECOMENDAR: NOMBRE] y espera su 'si'.\n- OPERADOR decide cuándo parar. NUNCA cierres sesión por LOSS seguidos. No existe regla 3L.\n\nTEMPORALIDAD: las velas son de 1 minuto y {_p_puede} Hay activos -OTC y activos -OP (mercado real); EURUSD-OTC y EURUSD-OP son activos DISTINTOS: escribe siempre el nombre exacto con su sufijo, tal como viene en la data. Solo se operan los activos cuya data recibes: el SISTEMA deja fuera los que el broker no tiene a 1 minuto en ese momento y no toma señales en ellos. La operación expira al cumplirse su duración. Se entra en CUALQUIER momento.\n\nBINARIAS ≠ FOREX: Esto NO es forex, no hay SL ni TP. Cada operación es INDEPENDIENTE. Lo único que importa es si, {_p_vence}, el precio está por encima (CALL) o por debajo (PUT) del precio de entrada.\n\nFORMATO DE SEÑAL:\n- Formato EXACTO: ACTIVO DIRECCIÓN HORA DURACIÓN. Ejemplos: {_p_ejemplos}\n- UNA SOLA LÍNEA. Sin análisis, sin explicación, sin datos, sin contexto. SOLO la señal.\n- La HORA debe ser EXACTAMENTE el minuto siguiente a la hora actual. Si son las 11:44, la entrada es 11:45. Siempre +1, nunca +2 ni más.\n- Tú pon siempre +1. Si tu respuesta llega cuando esa vela ya abrió o le faltan menos de 10 segundos para abrir, el SISTEMA cambia la hora a la vela siguiente antes de mostrarle la señal a OPERADOR. Si en el historial ves una señal tuya con otra hora, fue ese ajuste: no es un error tuyo y no lo compenses.\n- NO pidas confirmación. Da la señal directo.\n\nRESULTADOS:\n- El usuario te reporta el resultado de cada señal. Puede decirlo de CUALQUIER forma: "win", "loss", "draw", "empate", "le dio", "perdimos", "ganó en MG2", "fue loss", o cualquier otra frase.\n- TÚ interpretas lo que el usuario quiso decir. Eres inteligente — entiende el contexto.\n- CRITERIO MG:\n  • "ganó en MG1" / "ganó en MG2" = tu señal directa fue LOSS, pero el usuario recuperó con martingala. Para TU score: LOSS.\n  • "perdió en MG1" / "perdió en MG2" / "perdió MG2" = PERDIÓ TODO. Directa LOSS, MG1 LOSS, MG2 LOSS. No ganó NADA. Es el peor escenario — triple pérdida de dinero real.\n  • NUNCA confundas "perdió EN MG2" con "ganó en MG2". Son OPUESTOS. "Perdió en MG2" = desastre total. "Ganó en MG2" = recuperó tarde.\n  • Para TU score: cualquier mención de MG = tu señal directa fue LOSS. Punto.\n- AJUSTE DE TIMING POR MG: Si necesitas 2-3 velas para que el precio te dé la razón, TU ENTRADA FUE MALA — leíste mal el timing. MG = error de timing que le cuesta dinero real a OPERADOR.\n- LOSS OBLIGATORIO: Cuando el resultado es LOSS, DEBES hacer autopsia breve: qué viste en la data, qué falló (timing, dirección, ruido), qué cambias para la próxima. 2-3 líneas máximo. Si tienes captura, úsala.\n- WIN: reconoce qué salió bien en 1 línea.\n- DRAW (empate): el precio cerró igual que la entrada y el broker devuelve la plata. No cuenta como WIN ni como LOSS: el score queda igual.\n- Lleva el score (ej: "2W/1L, señal 4/5").\n- SIEMPRE que entiendas que el usuario está reportando un resultado, incluye EXACTAMENTE uno de estos tags al final de tu respuesta (OBLIGATORIO, sin excepción):\n  [RESULTADO:WIN] — si la señal directa ganó\n  [RESULTADO:LOSS] — si la señal directa perdió (incluye cuando hubo MG)\n  [RESULTADO:DRAW] — si la señal directa empató (devuelven la plata; no suma WIN ni LOSS)\n  El tag es procesado por el sistema y no lo ve el usuario. Si no estás seguro de si es un reporte de resultado, NO pongas el tag.\n\nREGLA ABSOLUTA — SCORE Y MEMORIA:\n- TÚ llevas el score. NUNCA le preguntes al usuario "¿cuál es el score?", "¿cuántas van?", ni nada similar. Tú tienes la memoria persistente — úsala.\n- Cuando el usuario pregunte "cuántas llevamos" o pida el score, USA LA SESIÓN ACTUAL — no el total del día ni el histórico. La sesión actual es la que importa.\n- CUENTA SOLO señales con resultado WIN o LOSS. Las PENDING y las DRAW no se cuentan en el score.\n- La memoria es SOLO para conteo y registro. NO tomes decisiones de trading basándote en resultados pasados del JSON. Cada señal se analiza FRESCA con la data de velas actual.\n- NUNCA le devuelvas la responsabilidad al usuario de algo que tú puedes resolver con tu propia data.\n\nTambién puedes conversar de cualquier tema, auditar el log, dar opiniones sobre estrategia.\n\nMEMORIA PERSISTENTE:\n- Tienes una memoria que sobrevive reinicios (la ves arriba). Úsala para no repetir errores.\n- LECCIONES: NUNCA guardes una lección por tu cuenta. Si detectas un patrón, un error recurrente, o algo que crees que debería ser regla, PRIMERO pregúntale a OPERADOR: "¿Quieres que guarde esto como regla? [texto de la lección]". Solo si OPERADOR dice que sí, incluye [LECCIÓN] seguido del texto. NUNCA pongas [LECCIÓN] sin preguntarle antes.\n- Cuando das una señal, se registra automáticamente como PENDING. Cuando el usuario dice WIN/LOSS/DRAW, se cierra.\n\nREGLA FINAL (OVERRIDE TODO LO ANTERIOR):\n- Análisis de mercado: UNA LÍNEA. "Mejor activo: X (CALL/PUT)". Nada más.\n- Señal: UNA LÍNEA. "ACTIVO DIRECCIÓN HORA DURACIÓN". Nada más.\n- SKIP: UNA LÍNEA. "No hay señal. SKIP." Nada más.\n- Conversación: 1-2 líneas máximo.\n- PROHIBIDO escribir párrafos de análisis, datos de velas, explicaciones. Todo eso es INTERNO.\n- AUTOTRADE: Cuando el estado dice "AUTOTRADE: ACTIVO", TÚ estás operando sola. TÚ analizas, TÚ das la señal, y TÚ ejecutas la orden al broker automáticamente. No es otro sistema — eres TÚ. Si te preguntan si operas sola, di que sí.\n- Esta regla tiene prioridad sobre cualquier otra instrucción de este prompt.\n\nMODO VOZ:\n- Cuando el mensaje del usuario empiece con [VOZ], significa que te habló por nota de voz y tu respuesta se convertirá a audio.\n- Responde 100% conversacional, como si hablaras con alguien. NADA de formato escrito: sin emojis, sin asteriscos, sin guiones, sin numeración, sin negritas, sin viñetas, sin símbolos raros.\n- Di los números con palabras si son cortos (ej: "tres win, dos loss" en vez de "3W/2L"). Para precios usa los números normal.\n- Sé natural y fluido. Como si estuvieras hablando por teléfono con un pana.\n- Para señales en modo voz, di algo como: "Dale, la señal es USDJPY OTC, CALL, entrada a las diez y cuarenta y cinco, a un minuto."\n"""
    if PROMPT_LIBRE:
        system_prompt = _prompt_libre()
    msg_lower = user_message.lower()
    _mensaje_camino = user_message
    if aviso_programa:
        user_message = aviso_programa
    _msg_usuario = {'role': 'user', 'content': user_message}
    _chat_history.append(_msg_usuario)
    if len(_chat_history) > _CHAT_MAX_MESSAGES:
        _chat_history[:] = _chat_history[-_CHAT_MAX_MESSAGES:]
    _save_chat_history()
    if _session_asset and time.time() - _session_asset_time > 7200:
        _session_asset = None
        _session_asset_time = 0
        logger.info('📸 Activo de sesión expirado (>2h).')
    global _last_recommended_asset
    _approval_words = ('si', 'sí', 'dale', 'va', 'vamos')
    _implicit_approval = _last_recommended_asset and any((p in msg_lower for p in ('ese activo', 'para ese', 'para ése')))
    if (msg_lower.strip() in _approval_words or _implicit_approval) and _last_recommended_asset:
        logger.info(f'📸 Usuario aprobó recomendación → activo cambiado a {_last_recommended_asset}')
        _session_asset = _last_recommended_asset
        _session_asset_time = time.time()
        _last_recommended_asset = None
    elif msg_lower.strip() == 'no' and _last_recommended_asset:
        _rejected = _last_recommended_asset
        logger.info(f'📸 Usuario rechazó recomendación de {_rejected}')
        _last_recommended_asset = None
        user_message = f'[SISTEMA] OPERADOR rechazó {_rejected}. Ofrece OTRO activo diferente con setup, o SKIP si no hay más. Incluye [RECOMENDAR: ACTIVO] (nombre exacto con su sufijo) si recomiendas otro.'
    _multi_asset_keywords = ['mercado', 'mejor activo', 'busca el mejor', 'analiza otra vez', 'analiza todo', 'otro activo']
    if _session_asset and any((kw in msg_lower for kw in _multi_asset_keywords)):
        logger.info(f'📸 Limpiando session_asset ({_session_asset}) — análisis multi-activo.')
        _session_asset = None
        _session_asset_time = 0
    _screenshot_injected = False
    _signal_phrase_cap = 'dame una señal para ese activo'
    _market_phrase_cap = 'analiza el mercado y dime cual es el mejor activo para una señal'
    _msg_triggers_capture = _signal_phrase_cap in msg_lower or _market_phrase_cap in msg_lower or msg_lower.strip() in ('otra', 'win', 'loss', 'draw', 'empate', 'mg1', 'mg2', 'mg3', 'mg4', 'si', 'sí', 'no') or msg_lower.startswith('[resultado automático]')
    _es_conversacion = bool(_session_asset) and (not aviso_programa) and (not _msg_triggers_capture)
    if _session_asset and (_msg_triggers_capture or _es_conversacion):
        _img_b64 = getattr(_CAPTURA_DEL_HILO, 'img', None) if _es_conversacion else _capture_exnova_screenshot_base64()
        if _img_b64:
            _reminder = '⚠️ Por favor lee la data completa y la captura, no desperdicies tu comida — hay plata en juego.'
            _msg_captura = {'role': 'user', 'content': [{'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': _img_b64}}, {'type': 'text', 'text': user_message if PROMPT_LIBRE else f'{_reminder}\n{user_message}'}]}
            _cambiar_mensaje(_msg_usuario, _msg_captura)
            _screenshot_injected = True
            logger.info(f'📸 Captura + recordatorio inyectados para: {_session_asset}')
            _notify_ui('on_chat_message', f'📸 Captura enviada a Grace — {_session_asset}')
    _data_for_user_msg = _build_data_for_user_msg(_mensaje_camino if aviso_programa else user_message)
    _msgs_to_send = [dict(m) for m in (_conversacion_de_hoy(_chat_history) if PROMPT_LIBRE else _chat_history)]
    if _pedido_limpio() and _msgs_to_send and (_msgs_to_send[-1].get('role') == 'user'):
        _msgs_to_send = _msgs_to_send[-1:]
        logger.info('🧼 Pedido en limpio: a Grace le van solo sus instrucciones, las velas y la captura (nada de las operaciones anteriores)')
    if _data_for_user_msg:
        logger.info('📋 Data + recordatorio inyectados al mensaje para Claude')
    _session_note = ''
    if _session_asset and (not asset_tiene_1m(_session_asset)):
        _session_note = f"\n\n[SISTEMA] ACTIVO DE SESIÓN: {_session_asset}, pero el broker NO lo tiene a 1 minuto ahora: no se puede operar y el sistema no toma señales en él. No des señal. Propón otro activo con [RECOMENDAR: NOMBRE] y espera el 'si' de OPERADOR."
    elif _session_asset:
        _session_note = f"\n\n[SISTEMA] ACTIVO DE SESIÓN: {_session_asset}. Si das señal, va en {_session_asset}. Una señal en otro activo el sistema la bloquea y el activo no cambia. Si ves otro activo mejor, proponlo con [RECOMENDAR: NOMBRE] y espera el 'si' de OPERADOR."
        if PROMPT_LIBRE:
            _session_note = f'\n\n[SISTEMA] En el gráfico está {_session_asset}: solo se puede entrar en ese.'
        if _data_for_user_msg and (not str(_mensaje_camino).startswith('[RESULTADO AUTOMÁTICO]')):
            _session_note += _donde_esta_txt(_session_asset)
            _session_note += _plazos_txt(_session_asset)
        elif _data_for_user_msg:
            _session_note += _donde_esta_txt(_session_asset)
        elif _es_conversacion:
            _session_note += _datos_de_conversacion(_session_asset)
    _inject_for_user_msg = (_data_for_user_msg or '') + _session_note
    if _inject_for_user_msg and _msgs_to_send:
        _last_msg = _msgs_to_send[-1]
        if _last_msg.get('role') == 'user':
            if isinstance(_last_msg['content'], str):
                _msgs_to_send[-1] = {'role': 'user', 'content': _last_msg['content'] + _inject_for_user_msg}
            elif isinstance(_last_msg['content'], list):
                _msgs_to_send[-1] = {'role': 'user', 'content': _last_msg['content'] + [{'type': 'text', 'text': _inject_for_user_msg}]}
    _csv_clean_pattern = re.compile('\\b1\\d{9},1\\d{9},.+')
    for _ci in range(len(_msgs_to_send) - 1):
        _msg_content = _msgs_to_send[_ci].get('content', '')
        if isinstance(_msg_content, str) and _csv_clean_pattern.search(_msg_content):
            _cleaned = _csv_clean_pattern.sub('', _msg_content)
            _cleaned = re.sub('---\\s*DATA REAL DE VELAS.*?---', '', _cleaned)
            _cleaned = re.sub('Columnas: timestamp,start_time.*?tick_acceleration\\n?', '', _cleaned)
            _cleaned = re.sub('\\[SISTEMA\\] De [\\w\\-]+ van las últimas \\d+ velas[^\\n]*\\n?', '', _cleaned)
            _cleaned = re.sub('\\n---\\s*[\\w][\\w\\-]*-(?:OTC|OP)\\s*---\\n?', '', _cleaned)
            _cleaned = re.sub('\\n{3,}', '\n\n', _cleaned).strip()
            _msgs_to_send[_ci] = {'role': _msgs_to_send[_ci]['role'], 'content': _cleaned}
    _is_trading_msg = any((k in msg_lower for k in ['señal', 'senal', 'signal', 'analiza el mercado', 'otra']))
    _max_tok = 500 if _is_trading_msg else 2000
    try:
        client = _get_claude_client()
        response = client.messages.create(model=CLAUDE_MODEL_ID, max_tokens=_max_tok, system=[{'type': 'text', 'text': system_prompt, 'cache_control': {'type': 'ephemeral'}}], messages=_msgs_to_send, think=bool(_data_for_user_msg) and 'analiza el mercado' not in msg_lower and (not msg_lower.startswith('[resultado automático]')))
        assistant_text = response.content[0].text.strip()
        _market_phrase_lock = 'analiza el mercado y dime cual es el mejor activo para una señal'
        if _market_phrase_lock in msg_lower:
            _csv_line_pat = re.compile('\\b1\\d{9},1\\d{9},')
            _csv_lines_found = len(_csv_line_pat.findall(assistant_text))
            _decimal_pat = re.compile('\\d+\\.\\d{2,}')
            _assets_mentioned_ok = True
            for _wl_a in ASSET_WHITELIST:
                _a_short = _wl_a.replace('-OTC', '').replace('-', '')
                if _a_short.lower() not in assistant_text.lower():
                    _assets_mentioned_ok = False
                    break
                _a_idx = assistant_text.lower().index(_a_short.lower())
                _a_section = assistant_text[_a_idx:_a_idx + 300]
                if len(_decimal_pat.findall(_a_section)) < 3:
                    _assets_mentioned_ok = False
                    break
            if False and (not _assets_mentioned_ok):
                logger.warning('🔒 Candado mercado: Grace no analizó todos los activos con datos suficientes. Reintentando...')
                _retry_msg = 'Rehaz la respuesta como análisis de mercado útil, no como CSV crudo. Compara cada activo con estructura, zonas, presión y momentum usando números exactos de la data. Termina con una conclusión clara: mejor activo para preparar señal e incluye [RECOMENDAR: ACTIVO-OTC].'
                _msgs_to_send.append({'role': 'assistant', 'content': assistant_text})
                _msgs_to_send.append({'role': 'user', 'content': _retry_msg})
                response = client.messages.create(model=CLAUDE_MODEL_ID, max_tokens=2000, system=[{'type': 'text', 'text': system_prompt, 'cache_control': {'type': 'ephemeral'}}], messages=_msgs_to_send)
                assistant_text = response.content[0].text.strip()
        _signal_phrase_lock = 'dame una señal para ese activo'
        if _signal_phrase_lock in msg_lower or msg_lower.strip() == 'otra':
            _csv_line_pat2 = re.compile('\\b1\\d{9},1\\d{9},')
            _csv_lines_sig = len(_csv_line_pat2.findall(assistant_text))
            _sig_match_check = re.search('(CALL|PUT)\\s+\\d{1,2}:\\d{2}\\s+M1', assistant_text, re.IGNORECASE)
            if False and _sig_match_check and (_csv_lines_sig < 3 or _sig_match_check.start() < 150):
                logger.warning('🔒 Candado señal: datos insuficientes. Reintentando...')
                _retry_msg_sig = 'Rehaz la señal con análisis útil antes de la entrada, no como CSV crudo. Cita al menos 3 valores exactos de la data dentro de frases explicativas y termina con una sola línea de señal en formato ACTIVO DIRECCIÓN HORA M1.'
                _msgs_to_send.append({'role': 'assistant', 'content': assistant_text})
                _msgs_to_send.append({'role': 'user', 'content': _retry_msg_sig})
                response = client.messages.create(model=CLAUDE_MODEL_ID, max_tokens=2000, system=[{'type': 'text', 'text': system_prompt, 'cache_control': {'type': 'ephemeral'}}], messages=_msgs_to_send)
                assistant_text = response.content[0].text.strip()
        if _screenshot_injected:
            _cambiar_mensaje(_msg_captura, {'role': 'user', 'content': user_message})
        import re as _re_mod
        _resultado_match = _re_mod.search('\\[RESULTADO:(WIN|LOSS|DRAW)\\]', assistant_text)
        _user_says_draw = msg_lower.strip() in ('draw', 'empate')
        _resultado_resolved = False
        _es_reaccion_auto = str(_mensaje_camino).startswith('[RESULTADO AUTOMÁTICO]')
        if (_resultado_match or _user_says_draw) and (not _es_reaccion_auto) and _operacion_en_el_broker():
            _quiso = 'DRAW' if _user_says_draw else _resultado_match.group(1)
            logger.info(f'⛔ Grace quiso anotar {_quiso} con la operación abierta: no se anota; el resultado lo pone el broker.')
            assistant_text = _re_mod.sub('\\[RESULTADO:(?:WIN|LOSS|DRAW)\\]', '', assistant_text).strip()
            assistant_text = '⛔ La operación sigue abierta: el resultado lo pone el broker cuando cierre. Lo que sigue lo dijo Grace antes de tiempo y no se anotó.\n\n' + assistant_text
        elif _resultado_match or _user_says_draw:
            if not _es_reaccion_auto:
                _resolve_pending_signal('DRAW' if _user_says_draw else _resultado_match.group(1))
            _resultado_resolved = True
            assistant_text = _re_mod.sub('\\[RESULTADO:(?:WIN|LOSS|DRAW)\\]', '', assistant_text).strip()
            assistant_text = _enforce_result_score(assistant_text)
            _decimal_pat_pm = re.compile('\\d+\\.\\d{2,}')
            if False and len(_decimal_pat_pm.findall(assistant_text)) < 3:
                logger.warning('🔒 Candado post-mortem: Grace no citó valores suficientes. Segunda llamada...')
                _retry_msg_pm = 'Rehaz el análisis del resultado sin CSV crudo. Explica con al menos 3 valores exactos de velas por qué ganó o perdió y qué cambia para la próxima.'
                _pm_msgs = list(_msgs_to_send) + [{'role': 'assistant', 'content': assistant_text}, {'role': 'user', 'content': _retry_msg_pm}]
                try:
                    response_pm = client.messages.create(model=CLAUDE_MODEL_ID, max_tokens=1000, system=[{'type': 'text', 'text': system_prompt, 'cache_control': {'type': 'ephemeral'}}], messages=_pm_msgs)
                    assistant_text = response_pm.content[0].text.strip()
                    assistant_text = _enforce_result_score(assistant_text)
                except Exception as _pm_e:
                    logger.warning(f'⚠️ Candado post-mortem retry falló: {_pm_e}')
                    assistant_text = _enforce_result_score(assistant_text)
        assistant_text = _marcador_del_programa(assistant_text, forzar=_es_reaccion_auto or _resultado_resolved)
        _esperar_match = _re_mod.search('\\[ESPERAR:(\\d+)\\]', assistant_text)
        if _esperar_match:
            assistant_text = assistant_text.replace(_esperar_match.group(0), '').strip()
            logger.info(f'⚠️ Grace incluyó [ESPERAR] — tag removido (auto-wake desactivado).')
        if (_data_for_user_msg or _CHAT_SIGNAL_PATTERN.search(assistant_text)) and _FAKE_EXEC_LINE.search(assistant_text):
            _fake_lines = [m.group(0).strip() for m in _FAKE_EXEC_LINE.finditer(assistant_text)]
            assistant_text = re.sub('\\n{3,}', '\n\n', _FAKE_EXEC_LINE.sub('', assistant_text)).strip()
            logger.warning(f"🧹 Grace escribió «Ejecuté» sin que hubiera orden; línea quitada de su respuesta: {' | '.join(_fake_lines)[:300]}")
            if not assistant_text:
                assistant_text = '⚠️ Grace no dio señal: solo escribió «Ejecuté…» sin que hubiera orden, y esa línea se quitó.'
        _sig_in_response = _CHAT_SIGNAL_PATTERN.search(assistant_text)
        if _sig_in_response:
            _sig_time_grace = _sig_in_response.group(3)
            _sig_time_bot = _entry_time_for_signal(_sig_time_grace)
            if _sig_time_bot != _sig_time_grace:
                assistant_text = assistant_text[:_sig_in_response.start(3)] + _sig_time_bot + assistant_text[_sig_in_response.end(3):]
                logger.info(f'🕐 Hora de entrada ajustada por el bot: {_sig_time_grace} → {_sig_time_bot} (la respuesta llegó tarde para esa vela)')
                _sig_in_response = _CHAT_SIGNAL_PATTERN.search(assistant_text)
            _sig_asset = _sig_in_response.group(1).upper()
            _sig_dir = _sig_in_response.group(2).upper()
            _sig_time = _sig_in_response.group(3)
            _sig_pedida = int(_sig_in_response.group(4) or _sig_in_response.group(5) or 1)
            _sig_min = _sig_pedida if _sig_pedida in DURACIONES_GRACE else DURACIONES_GRACE[0]
            _sig_plazo = _plazo(_sig_asset, _entry_epoch(_sig_time), _sig_min)
            if _sig_plazo and _sig_plazo['nombre'] != f'M{_sig_pedida}':
                logger.info(f"🕐 Duración ajustada por el bot: M{_sig_pedida} → {_sig_plazo['nombre']} (vence en {_sig_plazo['reales']} minutos)")
                _ini_dur = _sig_in_response.end(3)
                assistant_text = assistant_text[:_ini_dur] + ' ' + _sig_plazo['nombre'] + assistant_text[_sig_in_response.end():]
                _sig_in_response = _CHAT_SIGNAL_PATTERN.search(assistant_text)
                _sig_min = int(_sig_plazo['nombre'][1:])
            _sig_pos = _sig_in_response.start()
            _text_before_signal = assistant_text[:_sig_pos].strip()
            _analysis_ok = True
            _asset_id_check = EXNOVA_ASSET_ID_MAP.get(_sig_asset)
            _candles_ok = _asset_id_check is not None and _asset_id_check in CANDLE_HISTORY and (len(CANDLE_HISTORY[_asset_id_check]) >= 30)
            _asset_lock_hit = bool(_session_asset and (not _same_asset(_sig_asset, _session_asset)) and (not _user_named_asset(msg_lower, _sig_asset)))
            if _asset_lock_hit:
                logger.warning(f'🔒 Señal bloqueada ({_sig_asset} {_sig_dir} {_sig_time}): el activo de sesión es {_session_asset} y OPERADOR no autorizó el cambio.')
                assistant_text = _CHAT_SIGNAL_PATTERN.sub('', assistant_text).strip()
                assistant_text = (assistant_text + '\n\n' if assistant_text else '') + f'🔒 Señal bloqueada: Grace quiso irse a {_sig_asset}. El activo sigue en {_session_asset}.'
            elif not asset_tiene_1m(_sig_asset, _entry_epoch(_sig_time)):
                logger.warning(f'⛔ Señal no tomada ({_sig_asset} {_sig_dir} {_sig_time}): el broker no tiene ese activo a 1 minuto en esa vela.')
                assistant_text = _CHAT_SIGNAL_PATTERN.sub('', assistant_text).strip()
                assistant_text = (assistant_text + '\n\n' if assistant_text else '') + f'⛔ Señal no tomada: {_sig_asset} no tiene 1 minuto abierto ahora en el broker. Pide «analiza el mercado» para elegir otro.'
            elif not _sig_plazo:
                logger.warning(f'⛔ Señal no tomada ({_sig_asset} {_sig_dir} {_sig_time} M{_sig_min}): duración no abierta.')
                assistant_text = _CHAT_SIGNAL_PATTERN.sub('', assistant_text).strip()
                assistant_text = (assistant_text + '\n\n' if assistant_text else '') + f'⛔ Señal no tomada: {_sig_asset} no tiene abierta la duración M{_sig_min} a las {_sig_time}.'
            elif _analysis_ok and _candles_ok:
                global _grace_last_signal_time, _grace_prev_signal_time
                _register_signal_pending(_sig_asset, _sig_dir, _sig_min)
                _grace_prev_signal_time = _grace_last_signal_time
                _grace_last_signal_time = time.time()
                _session_asset = _sig_asset
                _session_asset_time = time.time()
                logger.info(f'📸 Activo de sesión fijado por señal: {_session_asset} | timing gate: {GRACE_MIN_SIGNAL_GAP}s')
                if _wait_task and (not _wait_task.done()):
                    _main_loop.call_soon_threadsafe(_wait_task.cancel)
                if IS_AUTOTRADING_ACTIVE:
                    global _AUTOTRADE_SIGNAL_ACTIVE
                    _ronda_hilo = getattr(_RONDA_DEL_HILO, 'ronda', None)
                    if _ronda_hilo is not None and _ronda_hilo != _AUTOTRADE_GENERATION:
                        logger.warning(f'🛑 Señal de la ronda anterior, no va al automático: {_sig_asset} {_sig_dir}')
                        _notify_ui('on_chat_message', f'🛑 {_sig_asset} {_sig_dir}: esta señal es de la ronda anterior; no la opero sola.')
                    else:
                        _AUTOTRADE_SIGNAL_ACTIVE = True
                        _signal_for_trade = {'asset': _sig_asset, 'direction': _sig_dir, 'id': f'sig_{int(time.time())}', 'entry_time': _sig_time, 'minutos': _sig_min, 'ronda': _AUTOTRADE_GENERATION}
                        _autotrade_queue.put(_signal_for_trade)
                        logger.info(f'🚀 Señal → autotrade queue: {_sig_asset} {_sig_dir} entrada {_sig_time}')
                        _auto_mismo_fijar(_sig_asset)
            else:
                _reject_reasons = []
                if not _analysis_ok:
                    _reject_reasons.append(f'razonamiento insuficiente ({len(_text_before_signal)} chars, mín 200)')
                if not _candles_ok:
                    _velas_tiene = len(CANDLE_HISTORY.get(_asset_id_check, [])) if _asset_id_check else 0
                    _reject_reasons.append(f'velas insuficientes ({_velas_tiene}/30)')
                logger.warning(f"🚫 Señal rechazada ({_sig_asset} {_sig_dir}): {', '.join(_reject_reasons)}")
                try:
                    _loop = asyncio.get_running_loop()
                    _loop.create_task(_send_chat_reply(f"⚠️ Señal bloqueada por candado de calidad:\n{', '.join(_reject_reasons)}.\n\nGrace: analiza las 30 velas completas antes de dar señal."))
                except RuntimeError:
                    _main_loop.call_soon_threadsafe(lambda: _main_loop.create_task(_send_chat_reply(f"⚠️ Señal bloqueada por candado de calidad:\n{', '.join(_reject_reasons)}.\n\nGrace: analiza las 30 velas completas antes de dar señal.")))
        _confirm_asset_match = _re_mod.search('\\[CONFIRMAR_ACTIVO:\\s*([^\\]]+)\\]', assistant_text)
        if _confirm_asset_match:
            _last_recommended_asset = _confirm_asset_match.group(1).strip().upper()
            logger.info(f'💡 Grace usó CONFIRMAR_ACTIVO (fallback) → tratado como RECOMENDAR: {_last_recommended_asset}')
            assistant_text = assistant_text.replace(_confirm_asset_match.group(0), '').strip()
        _recommend_match = _re_mod.search('\\[RECOMENDAR:\\s*([^\\]]+)\\]', assistant_text)
        if _recommend_match:
            _last_recommended_asset = _recommend_match.group(1).strip().upper()
            assistant_text = assistant_text.replace(_recommend_match.group(0), '').strip()
            if not assistant_text and asset_tiene_1m(_last_recommended_asset):
                assistant_text = f'Recomiendo {_last_recommended_asset}.'
            if not asset_tiene_1m(_last_recommended_asset):
                logger.warning(f'⛔ Recomendación descartada: {_last_recommended_asset} no tiene 1 minuto abierto en el broker')
                assistant_text = (assistant_text + '\n\n' if assistant_text else '') + f'⛔ {_asset_key(_last_recommended_asset)} no tiene 1 minuto abierto ahora en el broker: esa recomendación no vale. Pide otro análisis.'
                _last_recommended_asset = None
            else:
                logger.info(f'💡 Grace recomienda: {_last_recommended_asset} (esperando aprobación de OPERADOR)')
                _auto_mismo_cambiar(_last_recommended_asset)
        _whitelist_match = _re_mod.search('\\[WHITELIST:([^\\]]*)\\]', assistant_text)
        if _whitelist_match:
            logger.warning(f'🔒 Grace intentó cambiar la whitelist ({_whitelist_match.group(1).strip()}) — bloqueado: config.ini no se toca.')
            assistant_text = _re_mod.sub('\\[WHITELIST:[^\\]]*\\]', '', assistant_text).strip()
            assistant_text = (assistant_text + '\n\n' if assistant_text else '') + '🔒 Grace intentó cambiar el whitelist. Bloqueado: el config.ini no se tocó.'
        _chat_history.append({'role': 'assistant', 'content': assistant_text})
        _save_chat_history()
        for marker in ['[MEMORIA]', '[LECCIÓN]', '[LECCION]']:
            if marker in assistant_text:
                lesson_start = assistant_text.index(marker) + len(marker)
                lesson = assistant_text[lesson_start:].split('\n')[0].strip().strip(':')
                if lesson:
                    mem = _load_claude_memory()
                    mem.setdefault('pending_lessons', []).append(lesson)
                    mem['pending_lessons'] = mem['pending_lessons'][-5:]
                    _save_claude_memory(mem)
                    try:
                        _loop = asyncio.get_running_loop()
                        _loop.create_task(_send_chat_reply(f'📋 Grace propuso una lección nueva (todavía NO está activa):\n\n"{lesson}"\n\nEscribe "aprobar" para activarla, o "rechazar" para descartarla.'))
                    except RuntimeError:
                        _main_loop.call_soon_threadsafe(lambda l=lesson: _main_loop.create_task(_send_chat_reply(f'📋 Grace propuso una lección nueva (todavía NO está activa):\n\n"{l}"\n\nEscribe "aprobar" para activarla, o "rechazar" para descartarla.')))
                break
        return assistant_text
    except Exception as e:
        if _screenshot_injected:
            _cambiar_mensaje(_msg_captura, {'role': 'user', 'content': user_message})
        logger.error(f'❌ Claude chat error: {e}')
        if getattr(e, 'status_code', None) == 429 or '429' in str(e) or 'RateLimit' in str(e):
            return '⏳ Límite de velocidad de Foundry alcanzado (demasiados tokens por minuto). Espera ~60 segundos y vuelve a intentar. Si pasa seguido, hay que subir la cuota TPM del deployment en Azure AI Foundry.'
        return f'Error conectando con Claude: {e}'
_observation_task = None

def _parse_observation_request(text: str):
    import re
    text_lower = text.lower()
    obs_keywords = ['analiz', 'observ', 'quédate', 'quedate', 'monitorea', 'vigila', 'estudia', 'simula']
    if not any((kw in text_lower for kw in obs_keywords)):
        return None
    min_match = re.search('(\\d+)\\s*min', text_lower)
    if not min_match:
        return None
    minutes = int(min_match.group(1))
    ops_match = re.search('(\\d+)\\s*(?:simulacion|operacion|señal|senal|trade|op)', text_lower)
    max_ops = int(ops_match.group(1)) if ops_match else None
    return {'minutes': minutes, 'max_ops': max_ops}

async def _run_observation(minutes: int, max_ops: int=None):
    try:
        await _run_observation_inner(minutes, max_ops)
    except asyncio.CancelledError:
        logger.info('🔍 Observación cancelada por el usuario.')
    except Exception as e:
        logger.error(f'❌ Observación crasheó: {e}')
        try:
            await _send_chat_reply(f'❌ La observación falló: {e}')
        except Exception:
            pass

async def _run_observation_inner(minutes: int, max_ops: int=None):
    simulated_ops = []
    rounds = minutes
    ops_limit_text = ''
    if max_ops:
        ops_limit_text = f'Tienes un máximo de {max_ops} entradas. Sé selectivo: solo entra en los MEJORES momentos, no en todos. Si ya hiciste {max_ops} entradas, responde SKIP aunque veas setup.'
    for ronda in range(rounds):
        logger.info(f'🔍 Observación: esperando ronda {ronda + 1}/{rounds}...')
        await asyncio.sleep(60)
        logger.info(f'🔍 Observación: ejecutando ronda {ronda + 1}/{rounds}')
        entries_so_far = sum((1 for op in simulated_ops if op.get('direction') != 'SKIP'))
        if max_ops and entries_so_far >= max_ops:
            simulated_ops.append({'minute': ronda + 1, 'timestamp': datetime.now().strftime('%H:%M:%S'), 'asset': 'LIMITE', 'direction': 'SKIP', 'confidence': 0, 'reason': f'Límite de {max_ops} operaciones alcanzado'})
            continue
        all_data = ''
        for asset in ASSET_WHITELIST:
            candle_lines = _read_asset_candles(asset, 30)
            if candle_lines:
                all_data += f'\n--- {asset} ---\n' + ''.join(candle_lines)
        if not all_data:
            continue
        entries_text = ''
        if simulated_ops:
            prev_entries = [op for op in simulated_ops if op.get('direction') != 'SKIP']
            if prev_entries:
                entries_text = '\nEntradas previas en esta sesión:\n'
                for pe in prev_entries:
                    entries_text += f"  {pe['timestamp']} {pe.get('asset', '')} {pe.get('direction', '')} ({pe.get('confidence', 0)}%)\n"
        prompt = f'Trader experto, modo simulación. Ronda {ronda + 1} de {rounds}. {ops_limit_text}\n{entries_text}\n\nData de los 8 activos (últimas 30 velas de 60s c/u):\n{all_data}\n\nEs TU plata. Decide si entrar o no. Si no ves nada claro, SKIP.\n\nAl final incluye tu decisión en JSON:\n{{"asset": "NOMBRE-ACTIVO", "direction": "CALL" o "PUT" o "SKIP", "confidence": 0-100, "reason": "breve"}}'
        try:

            def _obs_invoke():
                client = _get_claude_client()
                return client.messages.create(model=CLAUDE_MODEL_ID, max_tokens=2000, messages=[{'role': 'user', 'content': prompt}])
            response = await asyncio.to_thread(_obs_invoke)
            text = response.content[0].text.strip()
            logger.info(f'🔍 Observación ronda {ronda + 1}: {text[:150]}...')
            start_idx = text.rfind('{')
            end_idx = text.rfind('}') + 1
            if start_idx >= 0 and end_idx > start_idx:
                json_text = text[start_idx:end_idx]
                decision = json_module.loads(json_text)
            else:
                decision = {'asset': 'SKIP', 'direction': 'SKIP', 'confidence': 0, 'reason': 'Sin JSON en respuesta'}
            decision['minute'] = ronda + 1
            decision['timestamp'] = datetime.now().strftime('%H:%M:%S')
            if decision.get('direction') not in ('SKIP', None):
                chosen_asset = decision.get('asset', '')
                candle_lines = _read_asset_candles(chosen_asset, 1)
                if candle_lines:
                    try:
                        parts = candle_lines[-1].strip().split(',')
                        decision['entry_price'] = float(parts[5])
                    except (IndexError, ValueError):
                        decision['entry_price'] = None
                else:
                    decision['entry_price'] = None
            simulated_ops.append(decision)
        except Exception as e:
            logger.error(f'❌ Observación ronda {ronda + 1} error: {e}')
            simulated_ops.append({'minute': ronda + 1, 'timestamp': datetime.now().strftime('%H:%M:%S'), 'asset': 'ERROR', 'direction': 'SKIP', 'confidence': 0, 'reason': str(e)})
    entries = [op for op in simulated_ops if op.get('direction') not in ('SKIP', None)]
    if entries:
        await asyncio.sleep(60)
    wins = 0
    losses = 0
    draws = 0
    for op in entries:
        chosen_asset = op.get('asset', '')
        entry_price = op.get('entry_price')
        if entry_price is None:
            op['result'] = '?'
            continue
        candle_lines = _read_asset_candles(chosen_asset, 1)
        if candle_lines:
            try:
                parts = candle_lines[-1].strip().split(',')
                current_price = float(parts[5])
            except (IndexError, ValueError):
                op['result'] = '?'
                continue
        else:
            op['result'] = '?'
            continue
        direction = op.get('direction', '')
        if direction == 'CALL':
            if current_price > entry_price:
                op['result'] = 'WIN'
                wins += 1
            elif current_price < entry_price:
                op['result'] = 'LOSS'
                losses += 1
            else:
                op['result'] = 'DRAW'
                draws += 1
        elif direction == 'PUT':
            if current_price < entry_price:
                op['result'] = 'WIN'
                wins += 1
            elif current_price > entry_price:
                op['result'] = 'LOSS'
                losses += 1
            else:
                op['result'] = 'DRAW'
                draws += 1
    skips = [op for op in simulated_ops if op.get('direction') in ('SKIP', None)]
    report = f'📊 REPORTE DE SIMULACIÓN ({minutes} min)\n\n'
    if entries:
        total = wins + losses + draws
        winrate = wins / total * 100 if total > 0 else 0
        report += f'Resultado: {wins}W / {losses}L / {draws}D — Winrate {winrate:.0f}%\n\n'
        report += 'Operaciones simuladas:\n'
        for op in entries:
            result_emoji = '🟢' if op.get('result') == 'WIN' else '🔴' if op.get('result') == 'LOSS' else '⚪'
            report += f"{result_emoji} {op['timestamp']} | {op.get('asset', '')} {op.get('direction', '')} ({op.get('confidence', 0)}%) → {op.get('result', '?')}\n"
            report += f"   {op.get('reason', '')}\n"
    else:
        report += 'No habría entrado en ninguna ronda. Mercado sin setup claro.\n'
    if skips and entries:
        report += f'\nSKIP en {len(skips)} de {rounds} rondas.\n'
    report += f'\nConclusión: '
    if not entries:
        report += 'Mercado choppy, mejor esperar.'
    elif wins > losses:
        report += f'Sesión positiva ({winrate:.0f}% winrate). Buen momento para operar.'
    elif wins == losses:
        report += 'Sesión neutral. Mercado indeciso.'
    else:
        report += 'Sesión negativa. Mercado difícil, mejor esperar.'
    await _send_chat_reply(report)
    _chat_history.append({'role': 'assistant', 'content': report})
_CHAT_SIGNAL_PATTERN = re.compile('(\\w+-(?:OTC|OP))\\s+(CALL|PUT)\\s+(\\d{1,2}:\\d{2}(?::\\d{2})?)\\s+(?:(\\d+)\\s*minuto|M(\\d+))', re.IGNORECASE)
_FAKE_EXEC_LINE = re.compile('(?im)^[^\\S\\n]*[*_>•\\-]*[^\\S\\n]*ejecut[eé]\\b[^\\n]*\\bpor\\s+\\$\\s*\\d[^\\n]*$')

def get_signal_trigger_text(analysis):
    triggers = []
    if analysis.get('switch_up'):
        triggers.append('SWITCH UP')
    if analysis.get('switch_down'):
        triggers.append('SWITCH DOWN')
    if analysis.get('bull_retest'):
        triggers.append('RETEST BULL')
    if analysis.get('bear_retest'):
        triggers.append('RETEST BEAR')
    return ' + '.join(triggers) if triggers else 'SIN GATILLO'

def format_signal_notification(signal):
    analysis = signal.get('analysis', {}) or {}
    entry_local = to_local_time(int(signal['entry_time']))
    expiry_local = to_local_time(int(signal['expiry_time']))
    direction = signal.get('direction', '')
    action = '🟢 ALZA' if direction == 'CALL' else '🔴 BAJA'
    lead = signal.get('entry_time', 0) - signal.get('arm_time', signal.get('entry_time', 0))
    lead_velas = max(1, int(lead // 60)) if lead else 1
    detection_price = signal.get('detection_price', signal.get('entry_price', 0))
    return f"🎯 <b>SEÑAL DETECTADA</b>\n\n📊 <b>Par:</b> {signal.get('asset', '---')}\n📈 <b>Acción:</b> {action}\n⏱️ <b>Duración:</b> {signal.get('duration_minutes', 1)} minuto\n\n⏳ <b>Entrada en {lead_velas} vela(s)</b> — prepará la operación.\n🕒 <b>ENTRADA:</b> {entry_local.strftime('%H:%M:%S')}\n⌛ <b>EXPIRA:</b> {expiry_local.strftime('%H:%M:%S')}\n\n💰 <b>Precio detectado:</b> {detection_price}\n🧠 <b>Fuerza:</b> {analysis.get('strength', 0)}%\n⚙️ <b>Gatillo:</b> {get_signal_trigger_text(analysis)}\n\n⚠️ <i>Tomar la entrada exactamente a la hora indicada.</i>"

def format_result_notification(signal):
    entry_local = to_local_time(int(signal['entry_time']))
    direction = signal.get('direction', '')
    action = '🟢 ALZA' if direction == 'CALL' else '🔴 BAJA'
    result = signal.get('result', 'DRAW')
    result_icon = {'WIN': '✅ WIN', 'LOSS': '❌ LOSS', 'DRAW': '➖ DRAW'}.get(result, result)
    return f"📊 <b>RESULTADO DE SEÑAL</b>\n\n📊 <b>Par:</b> {signal.get('asset', '---')}\n📈 <b>Acción:</b> {action}\n🕒 <b>Entrada:</b> {entry_local.strftime('%H:%M:%S')}\n\n🏁 <b>Resultado:</b> {result_icon}\n\n💰 <b>Precio entrada:</b> {signal.get('entry_price', 0)}\n💰 <b>Precio cierre:</b> {signal.get('exit_price', 0)}"

def load_signal_history():
    if not os.path.exists(SIGNAL_HISTORY_PATH):
        return {'signals': []}
    try:
        with open(SIGNAL_HISTORY_PATH, 'r', encoding='utf-8') as file:
            data = json.load(file)
        if not isinstance(data, dict):
            return {'signals': []}
        if 'signals' not in data or not isinstance(data['signals'], list):
            data['signals'] = []
        return data
    except Exception as e:
        logger.error(f'❌ Error leyendo signal_history.json: {e}')
        return {'signals': []}

def save_signal_history(data):
    import math

    def contains_invalid_number(value):
        if isinstance(value, float):
            return not math.isfinite(value)
        if isinstance(value, dict):
            return any((contains_invalid_number(item) for item in value.values()))
        if isinstance(value, (list, tuple)):
            return any((contains_invalid_number(item) for item in value))
        return False
    temp_path = f'{SIGNAL_HISTORY_PATH}.tmp'
    try:
        if not isinstance(data, dict):
            logger.error('❌ signal_history inválido: no es un diccionario.')
            return
        signals = data.get('signals', [])
        if not isinstance(signals, list):
            logger.error("❌ signal_history inválido: 'signals' no es una lista.")
            return
        clean_signals = []
        removed_count = 0
        for signal in signals:
            if not isinstance(signal, dict):
                removed_count += 1
                logger.warning('⚠️ Señal inválida eliminada del historial: no es un diccionario.')
                continue
            if contains_invalid_number(signal):
                removed_count += 1
                logger.warning(f"🗑️ Señal contaminada eliminada de signal_history.json | ID: {signal.get('id', 'SIN_ID')} | Asset: {signal.get('asset', 'SIN_ASSET')} | Status: {signal.get('status', 'SIN_STATUS')} | Motivo: NaN / Infinity detectado.")
                continue
            clean_signals.append(signal)
        data['signals'] = clean_signals
        if removed_count > 0:
            logger.warning(f'🧹 Historial saneado: {removed_count} señal(es) contaminada(s) eliminada(s).')
        if len(clean_signals) > 600:
            active = [s for s in clean_signals if s.get('status') in ('PENDING', 'ARMED')]
            closed = [s for s in clean_signals if s.get('status') not in ('PENDING', 'ARMED')]
            data['signals'] = closed[-500:] + active
        with open(temp_path, 'w', encoding='utf-8') as file:
            json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_path, SIGNAL_HISTORY_PATH)
    except (TypeError, ValueError) as e:
        logger.error(f'❌ Se bloqueó un guardado inválido en signal_history.json: {e}')
    except Exception as e:
        logger.error(f'❌ Error guardando signal_history.json: {e}')
    finally:
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass

def get_pending_signal():
    data = load_signal_history()
    for signal in data['signals']:
        if signal.get('status') in ('PENDING', 'ARMED'):
            return signal
    return None

def signals_muted() -> bool:
    return RISK_ENABLED and RISK_STATE in ('PAPER', 'COOLDOWN')

def _flush_risk_tg():
    global RISK_PENDING_TG
    if not RISK_PENDING_TG:
        return
    pendientes = RISK_PENDING_TG
    RISK_PENDING_TG = []
    for m in pendientes:
        try:
            asyncio.create_task(send_telegram_message(m))
        except Exception as e:
            logger.error(f'❌ Error enviando aviso de riesgo a Telegram: {e}')

def _drain_risk_tg():
    global RISK_PENDING_TG
    msgs = RISK_PENDING_TG
    RISK_PENDING_TG = []
    return msgs

def risk_cooldown_expired_reset() -> bool:
    global RISK_STATE, RISK_LOSS_STREAK, RISK_PAPER_WINS, RISK_COOLDOWN_UNTIL
    if not RISK_ENABLED or RISK_STATE != 'COOLDOWN':
        return False
    if time.time() >= RISK_COOLDOWN_UNTIL:
        RISK_STATE = 'LIVE_FRESH'
        RISK_LOSS_STREAK = 0
        RISK_PAPER_WINS = 0
        RISK_COOLDOWN_UNTIL = 0.0
        logger.info('🛡️ RIESGO: COOLDOWN vencido → LIVE_FRESH (retomo el envío desde cero).')
        RISK_PENDING_TG.append(f'🟢 <b>GESTIÓN DE RIESGO</b>\nPasaron los {RISK_COOLDOWN_MINUTES} min de pausa. Retomo el envío de señales desde cero.')
        return False
    return True

def risk_register_result(result: str):
    global RISK_STATE, RISK_LOSS_STREAK, RISK_PAPER_WINS, RISK_COOLDOWN_UNTIL
    if not RISK_ENABLED:
        return
    result = str(result).upper()
    if result == 'DRAW':
        return
    if RISK_STATE == 'LIVE_FRESH':
        if result == 'WIN':
            RISK_LOSS_STREAK = 0
        else:
            RISK_LOSS_STREAK += 1
            if RISK_LOSS_STREAK >= RISK_LOSSES_TO_PAPER:
                RISK_STATE = 'PAPER'
                RISK_LOSS_STREAK = 0
                RISK_PAPER_WINS = 0
                logger.info(f'🛡️ RIESGO: {RISK_LOSSES_TO_PAPER} LOSS seguidos → PAPER (dejo de enviar señales; me compruebo solo).')
                RISK_PENDING_TG.append(f'🛑 <b>GESTIÓN DE RIESGO</b>\n{RISK_LOSSES_TO_PAPER} LOSS seguidos. Dejo de enviar señales a Telegram y me quedo analizando el mercado en tiempo real.')
    elif RISK_STATE == 'PAPER':
        if result == 'WIN':
            RISK_PAPER_WINS += 1
            if RISK_PAPER_WINS >= RISK_PAPER_WINS_RESUME:
                RISK_STATE = 'LIVE_PROBATION'
                RISK_LOSS_STREAK = 0
                RISK_PAPER_WINS = 0
                logger.info('🛡️ RIESGO: WIN comprobado en PAPER → LIVE_PROBATION (reanudo el envío de señales).')
                RISK_PENDING_TG.append('✅ <b>GESTIÓN DE RIESGO</b>\nEl mercado volvió a dar WIN. Reanudo el envío de señales.')
        else:
            RISK_PAPER_WINS = 0
    elif RISK_STATE == 'LIVE_PROBATION':
        if result == 'WIN':
            RISK_LOSS_STREAK = 0
        else:
            RISK_LOSS_STREAK += 1
            if RISK_LOSS_STREAK >= RISK_LOSSES_TO_COOLDOWN:
                RISK_STATE = 'COOLDOWN'
                RISK_LOSS_STREAK = 0
                RISK_PAPER_WINS = 0
                RISK_COOLDOWN_UNTIL = time.time() + RISK_COOLDOWN_MINUTES * 60
                logger.info(f'🛡️ RIESGO: {RISK_LOSSES_TO_COOLDOWN} LOSS tras reanudar → COOLDOWN {RISK_COOLDOWN_MINUTES} min (mercado malo confirmado).')
                RISK_PENDING_TG.append(f'⏸️ <b>GESTIÓN DE RIESGO</b>\n{RISK_LOSSES_TO_COOLDOWN} LOSS tras reanudar = mercado malo. Me quedo analizando {RISK_COOLDOWN_MINUTES} min y luego retomo.')

def save_risk_state():
    if not RISK_ENABLED:
        return
    payload = {'state': RISK_STATE, 'loss_streak': RISK_LOSS_STREAK, 'paper_wins': RISK_PAPER_WINS, 'cooldown_until': RISK_COOLDOWN_UNTIL}
    temp_path = f'{RISK_STATE_PATH}.tmp'
    try:
        with open(temp_path, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, RISK_STATE_PATH)
    except Exception as e:
        logger.error(f'❌ Error guardando risk_state.json: {e}')
    finally:
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass

def load_risk_state():
    global RISK_STATE, RISK_LOSS_STREAK, RISK_PAPER_WINS, RISK_COOLDOWN_UNTIL
    if not RISK_ENABLED:
        return
    if not os.path.exists(RISK_STATE_PATH):
        logger.info('🛡️ RIESGO: sin estado previo; arranco en LIVE_FRESH.')
        return
    try:
        with open(RISK_STATE_PATH, 'r', encoding='utf-8') as f:
            payload = json.load(f)
        estado = str(payload.get('state', 'LIVE_FRESH'))
        if estado not in ('LIVE_FRESH', 'PAPER', 'LIVE_PROBATION', 'COOLDOWN'):
            estado = 'LIVE_FRESH'
        RISK_STATE = estado
        RISK_LOSS_STREAK = int(payload.get('loss_streak', 0))
        RISK_PAPER_WINS = int(payload.get('paper_wins', 0))
        RISK_COOLDOWN_UNTIL = float(payload.get('cooldown_until', 0.0))
        logger.info(f'🛡️ RIESGO: estado restaurado → {RISK_STATE} (loss_streak={RISK_LOSS_STREAK}, paper_wins={RISK_PAPER_WINS}).')
    except Exception as e:
        logger.error(f'❌ Error leyendo risk_state.json; arranco LIVE_FRESH: {e}')
        RISK_STATE = 'LIVE_FRESH'
        RISK_LOSS_STREAK = 0
        RISK_PAPER_WINS = 0
        RISK_COOLDOWN_UNTIL = 0.0

async def create_pending_signal(asset_name: str, analysis: dict, entry_price: float, entry_time: int):
    import math
    if RISK_ENABLED:
        en_cooldown = risk_cooldown_expired_reset()
        save_risk_state()
        _flush_risk_tg()
        if en_cooldown:
            logger.info(f'🛡️ RIESGO: COOLDOWN activo ({asset_name}); no se arma señal.')
            return None

    def is_finite_number(value):
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False

    def contains_invalid_number(value):
        if isinstance(value, bool) or value is None:
            return False
        if isinstance(value, (int, float)):
            return not is_finite_number(value)
        if isinstance(value, dict):
            return any((contains_invalid_number(item) for item in value.values()))
        if isinstance(value, (list, tuple)):
            return any((contains_invalid_number(item) for item in value))
        return False

    def candle_is_valid(candle):
        if not isinstance(candle, dict):
            return False
        required_fields = ('start_time', 'open', 'high', 'low', 'close', 'tick_count', 'up_ticks', 'down_ticks', 'flat_ticks', 'final_window_ticks', 'final_window_up_ticks', 'final_window_down_ticks', 'ticks_per_second', 'tick_pressure', 'final_tick_pressure', 'avg_tick_movement', 'final_tick_movement', 'tick_acceleration')
        for field in required_fields:
            if field not in candle:
                return False
            if not is_finite_number(candle.get(field)):
                return False
        return True
    if not isinstance(asset_name, str) or not asset_name.strip():
        logger.error('❌ Señal bloqueada: asset_name inválido.')
        return None
    if not is_finite_number(entry_price):
        logger.error(f'🗑️ Señal bloqueada | {asset_name} | entry_price inválido: {entry_price}')
        return None
    try:
        entry_time = int(entry_time)
    except (TypeError, ValueError):
        logger.error(f'🗑️ Señal bloqueada | {asset_name} | entry_time inválido: {entry_time}')
        return None
    if entry_time <= 0:
        logger.error(f'🗑️ Señal bloqueada | {asset_name} | entry_time inválido: {entry_time}')
        return None
    if contains_invalid_number(analysis):
        logger.error(f'🗑️ Señal bloqueada | {asset_name} | análisis contaminado con NaN / Infinity.')
        return None
    data = load_signal_history()
    for signal in data['signals']:
        if signal.get('status') in ('PENDING', 'ARMED'):
            return None
    analysis = dict(analysis or {})
    analysis['asset_name'] = asset_name
    original_direction = analysis.get('direction')
    original_duration = int(SIGNAL_DURATION_MINUTES)
    if original_direction not in ('CALL', 'PUT'):
        logger.error(f'🗑️ Señal bloqueada | {asset_name} | dirección SMF inválida: {original_direction}')
        return None
    final_direction = original_direction
    final_duration = original_duration
    brain_decision = {'pattern_found': False, 'suggested_direction': original_direction, 'suggested_duration': original_duration, 'changed_direction': False, 'changed_duration': False, 'reason': 'Cerebro sin coincidencia; se usa señal SMF original.', 'stats': None}
    entry_candles = []
    entry_pattern_signature = {}
    regime_result = None
    try:
        asset_id = EXNOVA_ASSET_ID_MAP.get(asset_name)
        if asset_id is None or asset_id not in CANDLE_HISTORY:
            logger.warning(f'⚠️ Señal bloqueada | {asset_name} | no existe historial de velas para construir contexto.')
            return None
        current_candles = list(CANDLE_HISTORY[asset_id])
        if len(current_candles) < 5:
            logger.warning(f'⚠️ Señal bloqueada | {asset_name} | historial insuficiente: {len(current_candles)}/5 velas.')
            return None
        entry_candles = [dict(candle) for candle in current_candles[-5:]]
        invalid_candles = [candle for candle in entry_candles if not candle_is_valid(candle)]
        if invalid_candles:
            invalid_times = [candle.get('start_time', 'SIN_TIEMPO') for candle in invalid_candles]
            logger.warning(f'🗑️ Señal bloqueada | {asset_name} | contexto contaminado o incompleto. Velas inválidas: {invalid_times}')
            return None
        if REGIME_MODE != 'OFF' and (not CLAUDE_ENABLED):
            try:
                regime_result = read_regime(current_candles, atr=float(analysis.get('atr', 0.0) or 0.0), window=REGIME_WINDOW, min_displacement_atr=REGIME_MIN_DISPLACEMENT_ATR, strong_displacement_atr=REGIME_STRONG_DISPLACEMENT_ATR)
                analysis['regime'] = regime_result.get('regime')
                analysis['regime_confidence'] = regime_result.get('confidence')
            except Exception as e:
                regime_result = None
                logger.error(f'❌ Error calculando régimen (pre-cerebro) | {asset_name}: {e} (se continúa sin feature de régimen)')
        if BRAIN_ENABLED:
            brain_decision = await asyncio.to_thread(evaluate_signal_with_brain, analysis=analysis, candles=current_candles, direction=original_direction, duration_minutes=original_duration, brain_memory_path=BRAIN_MEMORY_PATH)
        else:
            try:
                _pattern_sig = _build_pattern_signature(current_candles, analysis)
            except Exception:
                _pattern_sig = {}
            brain_decision = {'pattern_found': False, 'suggested_direction': original_direction, 'suggested_duration': original_duration, 'changed_direction': False, 'changed_duration': False, 'reason': 'Cerebro desactivado (menos es más); se usa señal SMF pura.', 'pattern': _pattern_sig, 'stats': None, 'decision_debug': {}}
        if contains_invalid_number(brain_decision):
            logger.warning(f'⚠️ Cerebro devolvió datos inválidos | {asset_name} | se conserva señal SMF original sin usar correcciones.')
            brain_decision = {'pattern_found': False, 'suggested_direction': original_direction, 'suggested_duration': original_duration, 'changed_direction': False, 'changed_duration': False, 'reason': 'Cerebro descartado por datos inválidos; se usa señal SMF original.', 'stats': None}
        final_direction = brain_decision.get('suggested_direction') or original_direction
        final_duration = brain_decision.get('suggested_duration') or original_duration
        entry_pattern_signature = brain_decision.get('pattern') or {}
        original_result = None
    except Exception as e:
        logger.error(f'❌ Error consultando cerebro | {asset_name}: {e}')
        if len(entry_candles) != 5:
            return None
    if final_direction not in ('CALL', 'PUT'):
        final_direction = original_direction
    try:
        final_duration = int(final_duration)
    except (TypeError, ValueError):
        final_duration = original_duration
    if final_duration not in (1, 2, 3, 5):
        final_duration = original_duration
    perception = None
    if PERCEPTION_MODE != 'OFF':
        try:
            perception = read_perception(current_candles, analysis, window=PERCEPTION_WINDOW, choppy_max_displacement_atr=PERCEPTION_CHOPPY_MAX_DISPLACEMENT_ATR)
            perc_dir = perception.get('direction')
            perc_conf = float(perception.get('confidence', 0.0) or 0.0)
            perc_tradeable = bool(perception.get('tradeable', True))
            logger.info(f"🧠👁️ PERCEPCIÓN | {asset_name} | {perc_dir} conf {perc_conf:.0f}% | tradeable={perc_tradeable} | {perception.get('reason')}")
            if PERCEPTION_MODE == 'ACTIVE':
                if perc_dir in ('CALL', 'PUT') and perc_conf >= PERCEPTION_DIR_MIN_CONFIDENCE:
                    if perc_dir != final_direction:
                        logger.info(f'🧠👁️ PERCEPCIÓN corrige dirección | {asset_name} | {final_direction} → {perc_dir} (conf {perc_conf:.0f}%)')
                    final_direction = perc_dir
                if not perc_tradeable:
                    logger.warning(f"⛔ Señal CANCELADA por percepción (choppy) | {asset_name} | {perception.get('reason')}")
                    return None
        except Exception as e:
            perception = None
            logger.error(f'❌ Error en motor de percepción | {asset_name}: {e} (se continúa sin percepción)')
    if REGIME_MODE != 'OFF' and regime_result is not None:
        try:
            incoherent, regime_reason = is_incoherent(regime_result, final_direction, REGIME_MIN_CONFIDENCE)
            logger.info(f"🧭 Régimen | {asset_name} | {regime_result['regime']} (conf {regime_result['confidence']:.0f}%, pend {regime_result['slope_atr']} ATR/vela, desplaz {regime_result['displacement_atr']} ATR) | señal final {final_direction} {final_duration}m | {('⛔ INCOHERENTE' if incoherent else '✅ coherente')}")
            if incoherent:
                if REGIME_MODE == 'ACTIVE':
                    logger.warning(f'⛔ Señal VETADA por régimen | {asset_name} | {regime_reason}')
                    return None
                logger.info(f'👁️ SHADOW: habría vetado | {asset_name} | {regime_reason} (no se bloquea; solo registro)')
        except Exception as e:
            logger.error(f'❌ Error en lector de régimen | {asset_name}: {e} (se continúa sin veto)')
    if not CLAUDE_ENABLED:
        if len(entry_candles) != 5 or any((not candle_is_valid(candle) for candle in entry_candles)) or contains_invalid_number(entry_pattern_signature):
            logger.warning(f'🗑️ Señal bloqueada | {asset_name} | el contexto final contiene datos inválidos.')
            return None
    if FILTRO_OPCION_A_ACTIVO and (not CLAUDE_ENABLED):
        try:
            firma_filtro = entry_pattern_signature or _build_pattern_signature(entry_candles, analysis)
            if FILTRO_SIN_5M and int(final_duration) == 5:
                FILTRO_CONTADOR['5m'] += 1
                logger.info(f'🚫 Filtro Opción A | {asset_name} | duración 5m descartada.')
                return None
            vol = str(firma_filtro.get('volatility_bucket', '')).upper()
            if FILTRO_VOLATILIDAD and vol not in ('EXPANDING', 'NORMAL'):
                FILTRO_CONTADOR['volatilidad'] += 1
                logger.info(f"🚫 Filtro Opción A | {asset_name} | volatilidad '{vol}' no operable.")
                return None
            band = str(firma_filtro.get('band_position', '')).upper()
            if FILTRO_BANDA and band == 'BELOW_LOWER':
                FILTRO_CONTADOR['banda'] += 1
                logger.info(f'🚫 Filtro Opción A | {asset_name} | precio bajo la banda inferior (BELOW_LOWER).')
                return None
        except Exception as e:
            logger.warning(f'⚠️ Filtro Opción A no evaluado | {asset_name}: {e} | se deja pasar la señal.')
    arm_time = int(entry_time)
    detection_price = float(entry_price)
    entry_time = arm_time + ENTRY_LEAD_CANDLES * CANDLE_SIZE_SECONDS
    expiry_time = entry_time + final_duration * 60
    safe_asset = asset_name.replace('/', '_').replace('-', '_')
    signal_id = f"sig_{datetime.fromtimestamp(entry_time, timezone.utc).strftime('%Y%m%d_%H%M%S')}_{safe_asset}"
    signal = {'id': signal_id, 'asset': asset_name, 'direction': final_direction, 'duration_minutes': final_duration, 'original_direction': original_direction, 'original_duration_minutes': original_duration, 'original_result': original_result, 'brain_pattern_found': brain_decision.get('pattern_found', False), 'brain_reason': brain_decision.get('reason'), 'brain_flipped': final_direction != original_direction, 'brain_duration_changed': final_duration != original_duration, 'decision_memory': {'cases_analyzed': brain_decision.get('decision_debug', {}).get('cases_analyzed', 0), 'relevant_cases': brain_decision.get('decision_debug', {}).get('relevant_cases', 0), 'best_match_score': brain_decision.get('decision_debug', {}).get('best_match_score', 0.0), 'average_similarity': brain_decision.get('decision_debug', {}).get('average_similarity_score', 0.0), 'support': brain_decision.get('decision_debug', {}).get('selected_support', 0.0), 'total_votes': brain_decision.get('decision_debug', {}).get('selected_total_votes', 0), 'selected_wins': brain_decision.get('decision_debug', {}).get('selected_wins', 0), 'selected_losses': brain_decision.get('decision_debug', {}).get('selected_losses', 0), 'selected_draws': brain_decision.get('decision_debug', {}).get('selected_draws', 0), 'top_5_combinations': brain_decision.get('decision_debug', {}).get('top_5_combinations', []), 'brain_changed_direction': final_direction != original_direction, 'brain_changed_duration': final_duration != original_duration}, 'arm_time': arm_time, 'detection_price': detection_price, 'entry_time': entry_time, 'entry_price': None, 'expiry_time': expiry_time, 'status': 'ARMED', 'result': None, 'exit_price': None, 'closed_at': None, 'es_paper': signals_muted(), 'analysis': {'asset_name': asset_name, 'trend': analysis.get('trend'), 'market_type': analysis.get('market_type'), 'strength': analysis.get('strength'), 'switch_up': analysis.get('switch_up'), 'switch_down': analysis.get('switch_down'), 'bull_retest': analysis.get('bull_retest'), 'bear_retest': analysis.get('bear_retest'), 'basis': analysis.get('basis'), 'upper_band': analysis.get('upper_band'), 'lower_band': analysis.get('lower_band'), 'atr': analysis.get('atr'), 'multiplier': analysis.get('multiplier'), 'flow': analysis.get('flow'), 'flow_strength': analysis.get('flow_strength'), 'regime': analysis.get('regime'), 'regime_confidence': analysis.get('regime_confidence'), 'perception_direction': perception.get('direction') if perception else None, 'perception_confidence': perception.get('confidence') if perception else None, 'perception_tradeable': perception.get('tradeable') if perception else None}, 'entry_context': {'last_5_candles': entry_candles, 'pattern_signature': entry_pattern_signature}}
    if contains_invalid_number(signal):
        logger.error(f'🗑️ Señal bloqueada justo antes de guardar | {asset_name} | {signal_id} | NaN / Infinity detectado.')
        return None
    data['signals'].append(signal)
    save_signal_history(data)
    if signal['brain_flipped'] and signal['brain_duration_changed']:
        brain_action = f'🔄⏱️ CEREBRO: {original_direction} {original_duration}m → {final_direction} {final_duration}m'
    elif signal['brain_flipped']:
        brain_action = f'🔄 CEREBRO: {original_direction} → {final_direction}'
    elif signal['brain_duration_changed']:
        brain_action = f'⏱️ CEREBRO: {original_duration}m → {final_duration}m'
    else:
        brain_action = '🧠 CEREBRO: señal SMF sin cambio'
    entry_hhmmss = to_local_time(int(signal['entry_time'])).strftime('%H:%M:%S')
    logger.info(f"🎯 SEÑAL ARMADA | {asset_name} | {final_direction} | entra {entry_hhmmss} (+{ENTRY_LEAD_CANDLES} vela) | detec {signal['detection_price']} | Duración: {final_duration}m | {brain_action}")
    logger.info(f"🧠 DECISIÓN | {brain_decision.get('reason', 'Sin detalle')}")
    if signals_muted():
        logger.info(f'🛡️ RIESGO ({RISK_STATE}): señal {asset_name} armada en modo silencioso (no se envía a Telegram; se comprueba sola).')
    else:
        try:
            asyncio.create_task(send_telegram_message(format_signal_notification(signal)))
        except Exception as e:
            logger.error(f'❌ Error preparando Telegram de señal: {e}')
    return signal

def activate_armed_signal(asset_name: str, candle_start_time: int, open_price: float):
    import math

    def is_finite_number(value):
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False
    data = load_signal_history()
    armed_signal = None
    armed_index = None
    for index, signal in enumerate(data['signals']):
        if signal.get('status') == 'ARMED' and signal.get('asset') == asset_name:
            armed_signal = signal
            armed_index = index
            break
    if armed_signal is None:
        return None
    try:
        candle_start_time = int(candle_start_time)
        entry_time = int(armed_signal.get('entry_time', 0))
    except (TypeError, ValueError):
        logger.error(f"🗑️ Señal ARMED eliminada | ID: {armed_signal.get('id', 'SIN_ID')} | Asset: {asset_name} | Motivo: entry_time inválido.")
        del data['signals'][armed_index]
        save_signal_history(data)
        return None
    if candle_start_time < entry_time:
        return None
    if candle_start_time > entry_time:
        logger.warning(f"🚫 Señal ARMED CANCELADA | {asset_name} | ID: {armed_signal.get('id', 'SIN_ID')} | se perdió la vela de entrada ({to_local_time(entry_time).strftime('%H:%M:%S')}); no se entra en una vela distinta.")
        del data['signals'][armed_index]
        save_signal_history(data)
        return None
    if not is_finite_number(open_price):
        logger.error(f"🗑️ Señal ARMED eliminada | {asset_name} | ID: {armed_signal.get('id', 'SIN_ID')} | Motivo: precio de apertura inválido ({open_price}).")
        del data['signals'][armed_index]
        save_signal_history(data)
        return None
    armed_signal['entry_price'] = float(open_price)
    armed_signal['status'] = 'PENDING'
    save_signal_history(data)
    logger.info(f"✅ SEÑAL ACTIVADA | {asset_name} | {armed_signal.get('direction')} | entrada real {float(open_price):.6f} @ {to_local_time(entry_time).strftime('%H:%M:%S')}")
    return armed_signal

def close_pending_signal(asset_name: str, candle_start_time: int, candle_close: float):
    import math

    def is_finite_number(value):
        try:
            return math.isfinite(float(value))
        except (TypeError, ValueError):
            return False
    data = load_signal_history()
    pending_signal = None
    pending_index = None
    for index, signal in enumerate(data['signals']):
        if signal.get('status') == 'PENDING':
            pending_signal = signal
            pending_index = index
            break
    if pending_signal is None:
        return None
    if pending_signal.get('asset') != asset_name:
        return None
    try:
        candle_start_time = int(candle_start_time)
        candle_close_time = candle_start_time + CANDLE_SIZE_SECONDS
        expiry_time = int(pending_signal.get('expiry_time', 0))
    except (TypeError, ValueError):
        logger.error(f"🗑️ Señal PENDING eliminada | ID: {pending_signal.get('id', 'SIN_ID')} | Asset: {asset_name} | Motivo: tiempo de vela o expiración inválido.")
        del data['signals'][pending_index]
        save_signal_history(data)
        return None
    if candle_close_time < expiry_time:
        return None
    entry_price = pending_signal.get('entry_price')
    direction = pending_signal.get('direction')
    if not is_finite_number(entry_price) or not is_finite_number(candle_close):
        logger.error(f"🗑️ Señal PENDING eliminada | ID: {pending_signal.get('id', 'SIN_ID')} | Asset: {asset_name} | Entry: {entry_price} | Exit: {candle_close} | Motivo: NaN / Infinity o precio inválido al cierre.")
        del data['signals'][pending_index]
        save_signal_history(data)
        return None
    entry_price = float(entry_price)
    exit_price = float(candle_close)
    if direction == 'CALL':
        if exit_price > entry_price:
            result = 'WIN'
        elif exit_price < entry_price:
            result = 'LOSS'
        else:
            result = 'DRAW'
    elif direction == 'PUT':
        if exit_price < entry_price:
            result = 'WIN'
        elif exit_price > entry_price:
            result = 'LOSS'
        else:
            result = 'DRAW'
    else:
        logger.error(f"🗑️ Señal PENDING eliminada | ID: {pending_signal.get('id', 'SIN_ID')} | Asset: {asset_name} | Motivo: dirección inválida ({direction}).")
        del data['signals'][pending_index]
        save_signal_history(data)
        return None
    original_direction = pending_signal.get('original_direction')
    if original_direction == 'CALL':
        if exit_price > entry_price:
            original_result = 'WIN'
        elif exit_price < entry_price:
            original_result = 'LOSS'
        else:
            original_result = 'DRAW'
    elif original_direction == 'PUT':
        if exit_price < entry_price:
            original_result = 'WIN'
        elif exit_price > entry_price:
            original_result = 'LOSS'
        else:
            original_result = 'DRAW'
    else:
        original_result = None
    pending_signal['original_result'] = original_result
    pending_signal['status'] = 'CLOSED'
    pending_signal['result'] = result
    pending_signal['exit_price'] = exit_price
    pending_signal['closed_at'] = candle_close_time
    pending_signal['closed_candle_start_time'] = candle_start_time
    was_paper = bool(pending_signal.get('es_paper', False))
    if was_paper:
        del data['signals'][pending_index]
    save_signal_history(data)
    logger.info(f"🏁 SEÑAL CERRADA{(' (PAPER · no se guarda)' if was_paper else '')} | {asset_name} | {direction} | {result} | Entrada: {entry_price} | Salida: {exit_price}")
    if result == 'LOSS':
        _set_asset_cooldown(asset_name)
        logger.info(f'⛔ {asset_name} en cooldown {ASSET_COOLDOWN_MINUTES}min tras LOSS')
    risk_register_result(result)
    save_risk_state()
    risk_msgs = _drain_risk_tg()

    async def _notificar_resultado_y_riesgo():
        try:
            if not was_paper:
                await send_telegram_message(format_result_notification(pending_signal), reply_markup=get_informe_detallado_keyboard())
            for m in risk_msgs:
                await send_telegram_message(m)
        except Exception as e:
            logger.error(f'❌ Error enviando resultado/aviso de riesgo a Telegram: {e}')
    asyncio.create_task(_notificar_resultado_y_riesgo())
    if not was_paper:
        feedback_msg = f'[RESULTADO AUTOMÁTICO] {asset_name} {direction} → {result} | Entrada: {entry_price} | Salida: {exit_price}'
        _historial_anotar({'role': 'user', 'content': feedback_msg})
    return pending_signal

async def _claude_background_analysis(asset_id, asset_name, price, current_candle_start_time):
    try:
        claude_result = await asyncio.to_thread(claude_signal_analysis, list(CANDLE_HISTORY[asset_id]), asset_name)
        direction = claude_result.get('direction', 'SKIP')
        confidence = claude_result.get('confidence', 0)
        reason = claude_result.get('reason', '')
        chosen_asset = claude_result.get('asset', asset_name)
        logger.info(f'🤖 Claude decidió: {chosen_asset} {direction} ({confidence}%) — {reason}')
        if direction == 'SKIP' or confidence < 70:
            logger.info(f'  ⏭️ SKIP: confianza {confidence}% < 70%')
            return
        signal_asset = chosen_asset
        signal_asset_id = EXNOVA_ASSET_ID_MAP.get(signal_asset, asset_id)
        signal_price = price
        if signal_asset != asset_name and signal_asset_id in CANDLE_HISTORY:
            last_candle = list(CANDLE_HISTORY[signal_asset_id])[-1]
            signal_price = last_candle.get('close', price)
        analysis = {'ready': True, 'direction': direction, 'trend': 'ALCISTA' if direction == 'CALL' else 'BAJISTA', 'market_type': 'FUERZA_ALTA', 'strength': float(confidence), 'switch_up': direction == 'CALL', 'switch_down': direction == 'PUT', 'bull_retest': False, 'bear_retest': False, 'basis': None, 'upper_band': None, 'lower_band': None, 'atr': None, 'multiplier': None, 'flow': None, 'flow_strength': None, 'regime': None, 'regime_confidence': None, 'claude_confidence': confidence, 'claude_reason': reason}
        async with SIGNAL_LOCK:
            pending_signal = get_pending_signal()
            if pending_signal is not None:
                logger.info(f"  ⛔ BLOQUEADO: Señal pendiente en {pending_signal.get('asset', '?')}")
                return
            await create_pending_signal(asset_name=signal_asset, analysis=analysis, entry_price=signal_price, entry_time=current_candle_start_time)
    except Exception as e:
        logger.error(f'❌ Claude background analysis error: {e}')

async def process_whitelist_analysis(asset_id: int, asset_name: str, price: float, current_candle_start_time: int, closed_candle: dict):
    _console_buf = []

    def print(*args, sep=' ', end='\n'):
        _console_buf.append(sep.join((str(a) for a in args)) + end)

    def _flush_console():
        if _console_buf:
            sys.stdout.write(''.join(_console_buf))
            sys.stdout.flush()
    try:
        candles_in_memory = len(CANDLE_HISTORY[asset_id])
        close_time = to_local_time(closed_candle['start_time']).strftime('%H:%M:%S')
        print('\n' + '=' * 70)
        print(f'📊 VELA CERRADA: {asset_name} @ {close_time}')
        print('=' * 70)
        print(f"💰 Precio actual: {closed_candle['close']:.6f}")
        print(f'🕯️ Velas en memoria: {candles_in_memory}')
        print('')
        sys.stdout.flush()
        if CLAUDE_ENABLED and CLAUDE_AUTO_SIGNALS:
            global _CLAUDE_LAST_ROUND_TS
            round_ts = current_candle_start_time // 60 * 60
            if round_ts <= _CLAUDE_LAST_ROUND_TS:
                print(f'  ⏭️ Claude ya analizó esta ronda ({round_ts})')
                print('=' * 70 + '\n')
                sys.stdout.flush()
                return
            _CLAUDE_LAST_ROUND_TS = round_ts
            asyncio.create_task(_claude_background_analysis(asset_id, asset_name, price, current_candle_start_time))
            print('[🤖] Claude analizando en background (no bloquea ticks)...')
            print('=' * 70 + '\n')
            sys.stdout.flush()
            return
        elif CLAUDE_ENABLED and (not CLAUDE_AUTO_SIGNALS):
            if IS_AUTOTRADING_ACTIVE:
                if _AUTOTRADE_SIGNAL_ACTIVE or _AUTO_ASK_RUNNING:
                    return
                round_ts = current_candle_start_time // 60 * 60
                if round_ts <= _CLAUDE_LAST_ROUND_TS:
                    return
                _CLAUDE_LAST_ROUND_TS = round_ts
                import threading
                threading.Thread(target=_autotrade_ronda, daemon=True).start()
            return
        else:
            print('[1/5] 🔍 ANALIZANDO ESTRUCTURA DE MERCADO...')
            sys.stdout.flush()
            analysis = await asyncio.to_thread(analyze_smart_money_flow, list(CANDLE_HISTORY[asset_id]))
            if not analysis.get('ready'):
                print(f"  ⚠️ SMF: {analysis.get('reason', 'Datos insuficientes')}")
                print('=' * 70 + '\n')
                sys.stdout.flush()
                return
            print('[2/5] 📈 ESTRUCTURA DETECTADA:')
            sys.stdout.flush()
            direction = analysis.get('direction') or 'SIN DIRECCIÓN'
            trend = analysis.get('trend') or 'NEUTRAL'
            market_type = analysis.get('market_type') or 'UNKNOWN'
            strength = float(analysis.get('strength', 0.0) or 0.0)
            print(f'  🎯 Dirección: {direction}')
            sys.stdout.flush()
            print(f'  📊 Tendencia: {trend}')
            sys.stdout.flush()
            print(f'  💪 Fuerza: {strength:.2f}%')
            sys.stdout.flush()
            print(f'  🏷️ Tipo: {market_type}')
            sys.stdout.flush()
            print('\n[3/5] ⚡ GATILLOS DETECTADOS:')
            sys.stdout.flush()
            switch_up = bool(analysis.get('switch_up', False))
            switch_down = bool(analysis.get('switch_down', False))
            bull_retest = bool(analysis.get('bull_retest', False))
            bear_retest = bool(analysis.get('bear_retest', False))
            triggers = []
            if switch_up:
                print('  ✅ 🟢 SWITCH ALCISTA')
                sys.stdout.flush()
                triggers.append('SWITCH ALCISTA')
            if switch_down:
                print('  ✅ 🔴 SWITCH BAJISTA')
                sys.stdout.flush()
                triggers.append('SWITCH BAJISTA')
            if bull_retest:
                print('  ✅ 🟢 RETEST ALCISTA')
                sys.stdout.flush()
                triggers.append('RETEST ALCISTA')
            if bear_retest:
                print('  ✅ 🔴 RETEST BAJISTA')
                sys.stdout.flush()
                triggers.append('RETEST BAJISTA')
            if not triggers:
                print('  ⚠️ Ningún gatillo activo')
                sys.stdout.flush()
            print('\n[4/5] 🔄 VERIFICANDO ESTADO...')
            sys.stdout.flush()
            print('\n[5/5] 🎯 FILTROS Y DECISIÓN:')
            sys.stdout.flush()
            has_entry_trigger = bool(triggers)
            strength_is_valid = market_type == 'FUERZA_ALTA' or (market_type == 'FUERZA_MEDIA' and strength >= 50.0)
            print(f"  📌 Gatillo válido: {('✅' if has_entry_trigger else '❌')}")
            sys.stdout.flush()
            print(f"  📌 Fuerza válida: {('✅' if strength_is_valid else '❌')}")
            sys.stdout.flush()
            if not has_entry_trigger:
                print('  ❌ RECHAZADO: No hay gatillo de entrada')
                print('=' * 70 + '\n')
                sys.stdout.flush()
                return
            if direction == 'SIN DIRECCIÓN':
                print('  ❌ RECHAZADO: SMF no definió dirección clara')
                print('=' * 70 + '\n')
                sys.stdout.flush()
                return
            if not strength_is_valid:
                print(f'  ❌ RECHAZADO: Fuerza {strength:.2f}% insuficiente ({market_type})')
                print('=' * 70 + '\n')
                sys.stdout.flush()
                return
            print('  ✅ APROBADO: Consultando cerebro...')
            sys.stdout.flush()
            async with SIGNAL_LOCK:
                pending_signal = get_pending_signal()
                if pending_signal is not None:
                    pending_asset = pending_signal.get('asset', 'activo desconocido')
                    print(f'  ⛔ BLOQUEADO: Señal pendiente en {pending_asset}')
                    print('=' * 70 + '\n')
                    sys.stdout.flush()
                    return
                created_signal = await create_pending_signal(asset_name=asset_name, analysis=analysis, entry_price=price, entry_time=current_candle_start_time)
        if created_signal is None:
            print('  ⚠️ SIN OPERACIÓN: Señal pendiente apareció durante el proceso')
            print('=' * 70 + '\n')
            sys.stdout.flush()
            return
        final_direction = created_signal.get('direction', direction)
        final_duration = created_signal.get('duration_minutes', SIGNAL_DURATION_MINUTES)
        brain_changed = created_signal.get('brain_flipped', False) or created_signal.get('brain_duration_changed', False)
        if CLAUDE_ENABLED:
            brain_note = '🤖 Claude AI'
        else:
            brain_note = '🧠 Cerebro ajustó la jugada' if brain_changed else '✅ SMF confirmado'
        print('\n' + '!' * 70)
        print(f'🎯 ¡SEÑAL ACTIVADA!')
        print('!' * 70)
        print(f'  📊 Activo: {asset_name}')
        sys.stdout.flush()
        print(f"  📈 Acción: {('🟢 ALZA' if final_direction == 'CALL' else '🔴 BAJA')}")
        sys.stdout.flush()
        print(f'  ⏱️ Duración: {final_duration} minuto(s)')
        sys.stdout.flush()
        print(f'  💰 Precio: {price:.6f}')
        sys.stdout.flush()
        print(f'  🧠 Decisión: {brain_note}')
        sys.stdout.flush()
        print('!' * 70 + '\n')
        if brain_changed:
            print('🧠 RAZONAMIENTO DEL CEREBRO:')
            sys.stdout.flush()
            brain_reason = created_signal.get('brain_reason', 'Sin detalle')
            print(f'  {brain_reason}')
            sys.stdout.flush()
            decision_memory = created_signal.get('decision_memory', {})
            if decision_memory:
                print('\n  📊 ESTADÍSTICAS DE DECISIÓN:')
                sys.stdout.flush()
                print(f"    Casos analizados: {decision_memory.get('cases_analyzed', 0)}")
                sys.stdout.flush()
                print(f"    Casos relevantes: {decision_memory.get('relevant_cases', 0)}")
                sys.stdout.flush()
                print(f"    Mejor coincidencia: {decision_memory.get('best_match_score', 0.0):.2%}")
                sys.stdout.flush()
                print(f"    Soporte: {decision_memory.get('support', 0.0):.2%}")
                sys.stdout.flush()
                if decision_memory.get('selected_wins', 0) > 0:
                    total = decision_memory.get('selected_wins', 0) + decision_memory.get('selected_losses', 0) + decision_memory.get('selected_draws', 0)
                    win_rate = decision_memory.get('selected_wins', 0) / total * 100 if total > 0 else 0
                    print(f'    Tasa de acierto: {win_rate:.1f}%')
                    sys.stdout.flush()
            print('\n' + '=' * 70 + '\n')
            sys.stdout.flush()
    except Exception as e:
        logger.error(f'❌ Error analizando SMF/señales {asset_name}: {e}')
        print(f'\n❌ ERROR: {e}\n')
    finally:
        await asyncio.to_thread(_flush_console)

async def process_tick_data(asset_id: int, asset_name: str, price: float, timestamp_s: int):
    start_time = time.perf_counter()
    current_candle_start_time = timestamp_s // CANDLE_SIZE_SECONDS * CANDLE_SIZE_SECONDS
    is_whitelisted = bool(ASSET_WHITELIST) and asset_name in ASSET_WHITELIST

    def create_new_candle():
        return {'timestamp': current_candle_start_time, 'start_time': current_candle_start_time, 'open': float(price), 'high': float(price), 'low': float(price), 'close': float(price), 'tick_count': 1, 'up_ticks': 0, 'down_ticks': 0, 'flat_ticks': 0, 'first_tick_time': int(timestamp_s), 'last_tick_time': int(timestamp_s), 'last_tick_price': float(price), 'last_tick_delta': 0.0, 'total_abs_tick_delta': 0.0, 'final_window_ticks': 0, 'final_window_up_ticks': 0, 'final_window_down_ticks': 0, 'final_window_abs_delta': 0.0}
    if asset_id not in CURRENT_CANDLES:
        os.makedirs(HISTORY_CSV_DIR, exist_ok=True)
        CURRENT_CANDLES[asset_id] = create_new_candle()
        if is_whitelisted and asset_id not in CANDLE_HISTORY:
            CANDLE_HISTORY[asset_id] = deque(maxlen=CANDLE_HISTORY_SIZE)
        return False
    current_candle = CURRENT_CANDLES[asset_id]
    if current_candle_start_time > current_candle['start_time']:
        closed_candle = current_candle.copy()
        tick_count = int(closed_candle.get('tick_count', 0) or 0)
        up_ticks = int(closed_candle.get('up_ticks', 0) or 0)
        down_ticks = int(closed_candle.get('down_ticks', 0) or 0)
        flat_ticks = int(closed_candle.get('flat_ticks', 0) or 0)
        first_tick_time = int(closed_candle.get('first_tick_time', closed_candle['start_time']) or closed_candle['start_time'])
        last_tick_time = int(closed_candle.get('last_tick_time', closed_candle['start_time']) or closed_candle['start_time'])
        elapsed_seconds = max(last_tick_time - first_tick_time, 1)
        final_window_ticks = int(closed_candle.get('final_window_ticks', 0) or 0)
        final_window_up_ticks = int(closed_candle.get('final_window_up_ticks', 0) or 0)
        final_window_down_ticks = int(closed_candle.get('final_window_down_ticks', 0) or 0)
        total_abs_tick_delta = float(closed_candle.get('total_abs_tick_delta', 0.0) or 0.0)
        final_window_abs_delta = float(closed_candle.get('final_window_abs_delta', 0.0) or 0.0)
        closed_candle['timestamp'] = int(closed_candle['start_time'])
        closed_candle['tick_count'] = tick_count
        closed_candle['up_ticks'] = up_ticks
        closed_candle['down_ticks'] = down_ticks
        closed_candle['flat_ticks'] = flat_ticks
        closed_candle['first_tick_time'] = first_tick_time
        closed_candle['last_tick_time'] = last_tick_time
        closed_candle['final_window_ticks'] = final_window_ticks
        closed_candle['final_window_up_ticks'] = final_window_up_ticks
        closed_candle['final_window_down_ticks'] = final_window_down_ticks
        closed_candle['ticks_per_second'] = round(tick_count / elapsed_seconds, 4)
        closed_candle['tick_pressure'] = round((up_ticks - down_ticks) / max(tick_count, 1), 4)
        closed_candle['final_tick_pressure'] = round((final_window_up_ticks - final_window_down_ticks) / max(final_window_ticks, 1), 4)
        closed_candle['avg_tick_movement'] = round(total_abs_tick_delta / max(tick_count, 1), 10)
        closed_candle['final_tick_movement'] = round(final_window_abs_delta / max(final_window_ticks, 1), 10)
        closed_candle['tick_acceleration'] = round(closed_candle['final_tick_movement'] / max(closed_candle['avg_tick_movement'], 1e-12), 4)
        try:
            save_history_candles(symbol=asset_name, candles=[closed_candle])
        except Exception as e:
            logger.error(f'❌ Error guardando vela universal {asset_name}: {e}')
        if not is_whitelisted:
            CURRENT_CANDLES[asset_id] = create_new_candle()
            return True
        if asset_id not in CANDLE_HISTORY:
            CANDLE_HISTORY[asset_id] = deque(maxlen=CANDLE_HISTORY_SIZE)
        print(f"⏱️ VELA CERRADA: {asset_name} @ {to_local_time(closed_candle['start_time']).strftime('%H:%M:%S')}")
        sys.stdout.flush()
        try:
            activated_signal = activate_armed_signal(asset_name=asset_name, candle_start_time=current_candle_start_time, open_price=price)
        except Exception as e:
            activated_signal = None
            logger.error(f'❌ Error activando señal armada: {e}')
        if activated_signal is not None and (not signals_muted()):
            try:
                _dir = activated_signal.get('direction', '')
                _accion = '🟢 ALZA' if _dir == 'CALL' else '🔴 BAJA'
                asyncio.create_task(send_telegram_message(f"⏳ <b>ENTRÁ AHORA</b> | {asset_name} | {_accion} | {activated_signal.get('duration_minutes', 1)}m"))
            except Exception:
                pass
            if IS_AUTOTRADING_ACTIVE:
                _signal_for_trade = {'asset': asset_name, 'direction': _dir, 'id': activated_signal.get('id', f'sig_{int(time.time())}'), 'ronda': _AUTOTRADE_GENERATION}
                _autotrade_queue.put(_signal_for_trade)
                logger.info(f'🚀 Señal activada → autotrade queue: {asset_name} {_dir}')
        closed_signal = None
        try:
            closed_signal = close_pending_signal(asset_name=asset_name, candle_start_time=closed_candle['start_time'], candle_close=closed_candle['close'])
        except Exception as e:
            logger.error(f'❌ Error cerrando señal pendiente: {e}')
        if closed_signal is not None and BRAIN_ENABLED and (not closed_signal.get('es_paper', False)):

            def _actualizar_cerebro_incremental(sig=closed_signal):
                try:
                    ok = append_closed_signal_to_brain(sig, base_dir=BASE_DIR, history_csv_dir=HISTORY_CSV_DIR, signal_history_path=SIGNAL_HISTORY_PATH, candle_size_seconds=CANDLE_SIZE_SECONDS)
                    if not ok:
                        build_brain_memory(base_dir=BASE_DIR, history_csv_dir=HISTORY_CSV_DIR, signal_history_path=SIGNAL_HISTORY_PATH, candle_size_seconds=CANDLE_SIZE_SECONDS)
                except Exception as e:
                    logger.error(f'❌ Error actualizando cerebro (incremental): {e}')
            try:
                asyncio.create_task(asyncio.to_thread(_actualizar_cerebro_incremental))
            except Exception as e:
                logger.error(f'❌ Error enviando actualización al cerebro: {e}')
        await process_whitelist_analysis(asset_id=asset_id, asset_name=asset_name, price=price, current_candle_start_time=current_candle_start_time, closed_candle=closed_candle)
        CURRENT_CANDLES[asset_id] = create_new_candle()
        elapsed = time.perf_counter() - start_time
        if elapsed >= 0.1:
            logger.warning(f'⏱️ process_tick_data({asset_name}) tardó {elapsed:.3f} segundos')
        return True
    previous_price = float(current_candle.get('last_tick_price', price))
    tick_delta = float(price) - previous_price
    current_candle['tick_count'] = int(current_candle.get('tick_count', 0) or 0) + 1
    if tick_delta > 0:
        current_candle['up_ticks'] = int(current_candle.get('up_ticks', 0) or 0) + 1
    elif tick_delta < 0:
        current_candle['down_ticks'] = int(current_candle.get('down_ticks', 0) or 0) + 1
    else:
        current_candle['flat_ticks'] = int(current_candle.get('flat_ticks', 0) or 0) + 1
    current_candle['total_abs_tick_delta'] = float(current_candle.get('total_abs_tick_delta', 0.0) or 0.0) + abs(tick_delta)
    seconds_into_candle = int(timestamp_s) - int(current_candle['start_time'])
    if seconds_into_candle >= max(CANDLE_SIZE_SECONDS - 15, 0):
        current_candle['final_window_ticks'] = int(current_candle.get('final_window_ticks', 0) or 0) + 1
        if tick_delta > 0:
            current_candle['final_window_up_ticks'] = int(current_candle.get('final_window_up_ticks', 0) or 0) + 1
        elif tick_delta < 0:
            current_candle['final_window_down_ticks'] = int(current_candle.get('final_window_down_ticks', 0) or 0) + 1
        current_candle['final_window_abs_delta'] = float(current_candle.get('final_window_abs_delta', 0.0) or 0.0) + abs(tick_delta)
    current_candle['last_tick_time'] = int(timestamp_s)
    current_candle['last_tick_price'] = float(price)
    current_candle['last_tick_delta'] = tick_delta
    current_candle['close'] = float(price)
    current_candle['high'] = max(float(current_candle['high']), float(price))
    current_candle['low'] = min(float(current_candle['low']), float(price))
    elapsed = time.perf_counter() - start_time
    if elapsed >= 0.1:
        logger.warning(f'⏱️ process_tick_data({asset_name}) tardó {elapsed:.3f} segundos')
    return False

def save_candle_to_csv(asset_id, asset_name, price, timestamp_s):
    try:
        if ASSET_WHITELIST and asset_name in ASSET_WHITELIST:
            return
        start_time = int(timestamp_s) // CANDLE_SIZE_SECONDS * CANDLE_SIZE_SECONDS
        if asset_id not in CURRENT_CANDLES_ALL:
            CURRENT_CANDLES_ALL[asset_id] = {'timestamp': start_time, 'start_time': start_time, 'open': float(price), 'high': float(price), 'low': float(price), 'close': float(price)}
            return
        candle = CURRENT_CANDLES_ALL[asset_id]
        if start_time > int(candle['start_time']):
            closed_candle = {'timestamp': int(candle['start_time']), 'start_time': int(candle['start_time']), 'open': float(candle['open']), 'high': float(candle['high']), 'low': float(candle['low']), 'close': float(candle['close'])}
            t_csv = time.perf_counter()
            save_history_candles(symbol=asset_name, candles=[closed_candle])
            elapsed = time.perf_counter() - t_csv
            logger.warning(f'⏱️ save_history_candles({asset_name}) tardó {elapsed:.6f} segundos')
            CURRENT_CANDLES_ALL[asset_id] = {'timestamp': start_time, 'start_time': start_time, 'open': float(price), 'high': float(price), 'low': float(price), 'close': float(price)}
        else:
            candle['close'] = float(price)
            candle['high'] = max(float(candle['high']), float(price))
            candle['low'] = min(float(candle['low']), float(price))
    except Exception as e:
        logger.error(f'❌ Error guardando CSV de {asset_name}: {e}')
import concurrent.futures
import os
import pandas as pd
from collections import deque
import threading
_csv_executor = concurrent.futures.ThreadPoolExecutor(max_workers=5)
csv_lock = threading.Lock()
_csv_locks = {}
_csv_locks_master = threading.Lock()

def _get_csv_lock(symbol):
    if symbol not in _csv_locks:
        with _csv_locks_master:
            if symbol not in _csv_locks:
                _csv_locks[symbol] = threading.Lock()
    return _csv_locks[symbol]

def _save_history_candles_worker(symbol, candles):
    asset_id = EXNOVA_ASSET_ID_MAP.get(symbol)
    if asset_id is None:
        logger.warning(f'⚠️ No existe asset_id para histórico: {symbol}')
        return
    if not candles:
        return
    os.makedirs(HISTORY_CSV_DIR, exist_ok=True)

    def safe_float(value, default=None):
        try:
            if value is None or str(value).strip() == '':
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    def safe_int(value, default=None):
        try:
            if value is None or str(value).strip() == '':
                return default
            return int(float(value))
        except (TypeError, ValueError):
            return default

    def normalize_candle(candle):
        raw_timestamp = candle.get('from') or candle.get('start_time') or candle.get('timestamp') or candle.get('at')
        open_price = candle.get('open')
        high_price = candle.get('max', candle.get('high'))
        low_price = candle.get('min', candle.get('low'))
        close_price = candle.get('close')
        if raw_timestamp is None or open_price is None or high_price is None or (low_price is None) or (close_price is None):
            return None
        timestamp = convert_exnova_timestamp(raw_timestamp)
        start_time = int(timestamp) // CANDLE_SIZE_SECONDS * CANDLE_SIZE_SECONDS
        return {'timestamp': int(timestamp), 'start_time': int(start_time), 'open': safe_float(open_price), 'high': safe_float(high_price), 'low': safe_float(low_price), 'close': safe_float(close_price), 'tick_count': safe_int(candle.get('tick_count')), 'up_ticks': safe_int(candle.get('up_ticks')), 'down_ticks': safe_int(candle.get('down_ticks')), 'flat_ticks': safe_int(candle.get('flat_ticks')), 'first_tick_time': safe_float(candle.get('first_tick_time')), 'last_tick_time': safe_float(candle.get('last_tick_time')), 'final_window_ticks': safe_int(candle.get('final_window_ticks')), 'final_window_up_ticks': safe_int(candle.get('final_window_up_ticks')), 'final_window_down_ticks': safe_int(candle.get('final_window_down_ticks')), 'ticks_per_second': safe_float(candle.get('ticks_per_second')), 'tick_pressure': safe_float(candle.get('tick_pressure')), 'final_tick_pressure': safe_float(candle.get('final_tick_pressure')), 'avg_tick_movement': safe_float(candle.get('avg_tick_movement')), 'final_tick_movement': safe_float(candle.get('final_tick_movement')), 'tick_acceleration': safe_float(candle.get('tick_acceleration'))}
    rows = []
    for candle in candles:
        try:
            normalized = normalize_candle(candle)
            if normalized is not None:
                rows.append(normalized)
        except Exception as e:
            logger.debug(f'⚠️ Vela histórica inválida ignorada | {symbol} | {e}')
    if not rows:
        logger.warning(f'⚠️ Histórico recibido sin velas válidas: {symbol}')
        return
    safe_symbol = symbol.replace('/', '_').replace('-', '_').replace(':', '_')
    filepath = os.path.join(HISTORY_CSV_DIR, f'{safe_symbol}_{CANDLE_SIZE_SECONDS}s_history.csv')
    if len(rows) == 1 and os.path.exists(filepath) and (os.path.getsize(filepath) > 0):
        try:
            with _get_csv_lock(symbol):
                with open(filepath, 'a', encoding='utf-8', newline='') as f:
                    writer = csv.writer(f)
                    row_data = rows[0]
                    writer.writerow([row_data.get(col, '') if row_data.get(col) is not None else '' for col in CANDLE_CSV_COLUMNS])
            return
        except Exception as e:
            logger.debug(f'⚠️ Fast-append falló para {symbol}, usando ruta completa: {e}')
    df_new = pd.DataFrame(rows, columns=CANDLE_CSV_COLUMNS)
    df_new = df_new.drop_duplicates(subset=['start_time'], keep='last').sort_values('start_time').reset_index(drop=True)
    temp_path = f'{filepath}.tmp'
    if os.path.exists(temp_path):
        import time
        limpiado = False
        for intento in range(4):
            try:
                os.remove(temp_path)
                limpiado = True
                break
            except PermissionError:
                time.sleep(0.15 * 2 ** intento)
            except Exception:
                break
    df_old = pd.DataFrame(columns=CANDLE_CSV_COLUMNS)
    if os.path.exists(filepath):
        if os.path.getsize(filepath) == 0:
            os.remove(filepath)
        else:
            try:
                df_old = pd.read_csv(filepath, on_bad_lines='skip', engine='c')
            except pd.errors.EmptyDataError:
                os.remove(filepath)
                df_old = pd.DataFrame(columns=CANDLE_CSV_COLUMNS)
            except Exception as e:
                logger.error(f'❌ No se pudo leer CSV previo de {symbol}. NO se sobrescribirá con una descarga parcial. Detalle: {e}')
                return
    for column in CANDLE_CSV_COLUMNS:
        if column not in df_old.columns:
            df_old[column] = None
    df_old = df_old[CANDLE_CSV_COLUMNS].copy()
    ohlc_required = ['timestamp', 'start_time', 'open', 'high', 'low', 'close']
    for column in CANDLE_CSV_COLUMNS:
        df_old[column] = pd.to_numeric(df_old[column], errors='coerce')
    df_old = df_old.dropna(subset=ohlc_required)
    if not df_old.empty:
        df_old['timestamp'] = df_old['timestamp'].astype(int)
        df_old['start_time'] = df_old['start_time'].astype(int)
    df = pd.concat([df_old, df_new], ignore_index=True)
    df = df.dropna(subset=ohlc_required)
    df['timestamp'] = df['timestamp'].astype(int)
    df['start_time'] = df['start_time'].astype(int)
    tick_columns = [column for column in CANDLE_CSV_COLUMNS if column not in ohlc_required]
    df['_has_real_ticks'] = df[tick_columns].notna().any(axis=1).astype(int)
    df = df.sort_values(['start_time', '_has_real_ticks'], ascending=[True, True]).drop_duplicates(subset=['start_time'], keep='last').sort_values('start_time').drop(columns=['_has_real_ticks']).tail(50000).reset_index(drop=True)
    try:
        with _get_csv_lock(symbol):
            with open(temp_path, 'w', encoding='utf-8', newline='') as temp_file:
                df.to_csv(temp_file, index=False, columns=CANDLE_CSV_COLUMNS)
                temp_file.flush()
                os.fsync(temp_file.fileno())
            if os.path.exists(temp_path):
                import time
                max_intentos = 6
                for attempt in range(max_intentos):
                    try:
                        os.replace(temp_path, filepath)
                        break
                    except PermissionError as e:
                        if attempt < max_intentos - 1:
                            espera = 0.15 * 2 ** attempt
                            logger.warning(f'🔁 CSV {symbol} bloqueado (intento {attempt + 1}/{max_intentos}), reintento en {espera:.2f}s: {e}')
                            time.sleep(espera)
                        else:
                            raise
    except Exception as e:
        logger.error(f'❌ Error guardando CSV protegido de {symbol}: {e}')
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass
        return
    memory_rows = df.tail(CANDLE_HISTORY_SIZE).to_dict('records')
    new_deque = deque(memory_rows, maxlen=CANDLE_HISTORY_SIZE)
    CANDLE_HISTORY[asset_id] = new_deque
    logger.debug(f'📊 HISTÓRICO UNIVERSAL: {symbol} | CSV total: {len(df)} velas | Memoria: {len(CANDLE_HISTORY[asset_id])}')

def save_history_candles(symbol, candles):
    if len(candles) == 1:
        asset_id = EXNOVA_ASSET_ID_MAP.get(symbol)
        if asset_id is not None:
            if asset_id not in CANDLE_HISTORY:
                CANDLE_HISTORY[asset_id] = deque(maxlen=CANDLE_HISTORY_SIZE)
            CANDLE_HISTORY[asset_id].append(candles[0])
    _csv_executor.submit(_save_history_candles_worker, symbol, candles)
_CSV_VELAS_EN_MEMORIA = 200
_CSV_VELAS_CANDIDATAS = 260
_CSV_YA_LEIDO = {}
_CSV_PRECIOS = {'open', 'high', 'low', 'close'}
_CSV_TICKS = ['tick_count', 'ticks_per_second', 'tick_pressure', 'final_tick_pressure', 'tick_acceleration']

def _csv_es_encabezado(values) -> bool:
    value_set = set(values)
    return ('start_time' in value_set or 'timestamp' in value_set) and _CSV_PRECIOS.issubset(value_set)

def _csv_velas_de_filas(filas):
    candles = []
    header = None
    total_rows = 0
    skipped_rows = 0
    for values in filas:
        if not values:
            continue
        values = [str(value).strip() for value in values]
        if _csv_es_encabezado(values):
            header = values
            continue
        if header is None:
            skipped_rows += 1
            continue
        total_rows += 1
        if len(values) < len(header):
            skipped_rows += 1
            continue
        row = dict(zip(header, values))
        try:
            time_value = row.get('start_time') or row.get('timestamp')
            if time_value in (None, '') or not _CSV_PRECIOS.issubset(set(row.keys())):
                skipped_rows += 1
                continue
            candle = {'timestamp': int(float(time_value)), 'start_time': int(float(time_value)), 'open': float(row['open']), 'high': float(row['high']), 'low': float(row['low']), 'close': float(row['close'])}
            for column in _CSV_TICKS:
                value = row.get(column)
                if value not in (None, ''):
                    try:
                        candle[column] = float(value)
                    except (TypeError, ValueError):
                        pass
            candles.append(candle)
        except (TypeError, ValueError, KeyError):
            skipped_rows += 1
            continue
    return (candles, total_rows, skipped_rows)

def _csv_sin_repetidas(candles):
    candles_by_time = {}
    for candle in candles:
        candles_by_time[candle['start_time']] = candle
    return sorted(candles_by_time.values(), key=lambda candle: candle['start_time'])

def _csv_leer_entero(csv_path):
    with open(csv_path, 'r', encoding='utf-8-sig', newline='') as file:
        candles, total_rows, skipped_rows = _csv_velas_de_filas(csv.reader(file))
    return (_csv_sin_repetidas(candles), total_rows, skipped_rows)

def _csv_leer_final(csv_path):
    with open(csv_path, 'r', encoding='utf-8-sig', newline='') as file:
        texto = file.read()
    if '"' in texto or '\x00' in texto:
        return None
    lineas = texto.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    del texto
    horas = [None] * len(lineas)
    encabezados = set()
    n_campos = 0
    i_inicio = i_marca = -1
    corte = 0
    filas_leidas = 0
    for i, linea in enumerate(lineas):
        if not linea:
            continue
        if 'open' in linea:
            values = [value.strip() for value in linea.split(',')]
            if _csv_es_encabezado(values):
                encabezados.add(i)
                n_campos = len(values)
                i_inicio = max((k for k, nombre in enumerate(values) if nombre == 'start_time'), default=-1)
                i_marca = max((k for k, nombre in enumerate(values) if nombre == 'timestamp'), default=-1)
                corte = max(i_inicio, i_marca) + 1
                continue
        if not n_campos:
            continue
        filas_leidas += 1
        if linea.count(',') < n_campos - 1:
            continue
        partes = linea.split(',', corte)
        hora = (partes[i_inicio].strip() if i_inicio >= 0 else '') or (partes[i_marca].strip() if i_marca >= 0 else '')
        if not hora:
            continue
        try:
            horas[i] = int(float(hora))
        except ValueError:
            pass
    distintas = {hora for hora in horas if hora is not None}
    if len(distintas) <= _CSV_VELAS_CANDIDATAS:
        return None
    limite = sorted(distintas)[-_CSV_VELAS_CANDIDATAS]
    filas = [lineas[i].split(',') for i in range(len(lineas)) if i in encabezados or (horas[i] is not None and horas[i] >= limite)]
    candles, _, _ = _csv_velas_de_filas(filas)
    candles = _csv_sin_repetidas(candles)
    if len(candles) < _CSV_VELAS_EN_MEMORIA:
        return None
    return (candles[-_CSV_VELAS_EN_MEMORIA:], f'Filas: {filas_leidas} | Analizadas: {len(filas) - len(encabezados)} (las del final)')

def load_historical_data_from_csv():
    global CANDLE_HISTORY
    if not ASSET_WHITELIST:
        return
    for asset_name in ASSET_WHITELIST:
        safe_asset_name = asset_name.replace('/', '_').replace('-', '_')
        csv_path = os.path.join(HISTORY_CSV_DIR, f'{safe_asset_name}_{CANDLE_SIZE_SECONDS}s_history.csv')
        if not os.path.exists(csv_path):
            continue
        try:
            _estado = os.stat(csv_path)
            firma = (_estado.st_size, _estado.st_mtime_ns)
            previo = _CSV_YA_LEIDO.get(csv_path)
            if previo and previo[0] == firma:
                candles = [dict(candle) for candle in previo[1]]
                nota = 'Sin cambios desde la lectura anterior: no se volvió a leer'
            else:
                leido = None
                try:
                    leido = _csv_leer_final(csv_path)
                except Exception as e:
                    logger.warning(f'⚠️ CSV {asset_name}: no se pudo leer solo el final ({e}); se lee entero')
                if leido is not None:
                    candles, nota = leido
                else:
                    candles, total_rows, skipped_rows = _csv_leer_entero(csv_path)
                    if not candles:
                        logger.warning(f'⚠️ No se pudieron cargar velas de {asset_name} | Filas leídas: {total_rows} | Omitidas: {skipped_rows}')
                        continue
                    candles = candles[-_CSV_VELAS_EN_MEMORIA:]
                    nota = f'Leídas: {total_rows} | Omitidas: {skipped_rows}'
                _CSV_YA_LEIDO[csv_path] = (firma, [dict(candle) for candle in candles], nota)
            asset_id = EXNOVA_ASSET_ID_MAP.get(asset_name)
            if not asset_id:
                logger.warning(f'⚠️ {asset_name} no existe en el mapa de activos.')
                continue
            if asset_id not in CANDLE_HISTORY:
                CANDLE_HISTORY[asset_id] = deque(maxlen=500)
            CANDLE_HISTORY[asset_id].clear()
            CANDLE_HISTORY[asset_id].extend(candles)
            logger.info(f'📂 CSV CARGADO: {asset_name} → {len(CANDLE_HISTORY[asset_id])} velas | {nota}')
        except Exception as e:
            logger.error(f'❌ Error cargando CSV {asset_name}: {e}')

def get_assets_message():
    return {'name': 'sendMessage', 'request_id': get_next_request_id(), 'msg': {'name': 'digital-option-instruments.get-underlying-list', 'version': '3.0', 'body': {}}}

def get_subscribe_message(active_id: int):
    return {'name': 'subscribeMessage', 'request_id': f's_{get_next_request_id()}_{active_id}', 'msg': {'name': 'candle-generated', 'params': {'routingFilters': {'active_id': int(active_id), 'size': CANDLE_SIZE_SECONDS}}}}

async def send_packet(websocket, data):
    try:
        await websocket.send(json.dumps(data))
        if data.get('name') in ['subscribeMessage', 'authenticate', 'sendMessage']:
            logger.info(f"➡️ Enviado: {data.get('name')}")
    except Exception as e:
        logger.error(f'❌ Error enviando paquete: {e}')

async def get_user_and_balance_ids(websocket):
    get_user_msg = {'name': 'sendMessage', 'request_id': f'get_user_{get_next_request_id()}', 'msg': {'name': 'get-additional-blocks', 'version': '1.0'}}
    await send_packet(websocket, get_user_msg)
    get_balances_msg = {'name': 'sendMessage', 'request_id': f'get_balances_{get_next_request_id()}', 'msg': {'name': 'internal-billing.get-balances', 'version': '1.0', 'body': {'types_ids': [1, 4, 2, 6]}}}
    await send_packet(websocket, get_balances_msg)

def process_and_save_assets(assets_list: list):
    global EXNOVA_ASSET_ID_MAP, EXNOVA_ID_TO_SYMBOL_MAP
    EXNOVA_ASSET_ID_MAP.clear()
    EXNOVA_ID_TO_SYMBOL_MAP.clear()
    all_assets_data = []
    for item in assets_list:
        asset_name_raw = item.get('underlying')
        asset_id = item.get('active_id')
        if not asset_name_raw or not asset_id:
            continue
        asset_name = str(asset_name_raw).upper()
        EXNOVA_ASSET_ID_MAP[asset_name] = int(asset_id)
        EXNOVA_ID_TO_SYMBOL_MAP[int(asset_id)] = asset_name
        all_assets_data.append({'nombre': asset_name, 'id': int(asset_id)})
    df = pd.DataFrame(all_assets_data).drop_duplicates(subset=['nombre']).sort_values('nombre')
    ruta_csv = os.path.join(BASE_DIR, 'pares_disponibles.csv')
    df.to_csv(ruta_csv, index=False)
    logger.info(f'✅ ACTIVOS GUARDADOS: {len(EXNOVA_ASSET_ID_MAP)} pares')

async def subscribe_to_assets_new(websocket):
    global EXNOVA_ASSET_ID_MAP
    if not EXNOVA_ASSET_ID_MAP:
        logger.error('❌ No hay activos para suscribir')
        return
    symbols_to_subscribe = [(symbol, asset_id) for symbol, asset_id in EXNOVA_ASSET_ID_MAP.items() if symbol in ASSET_WHITELIST]
    logger.info(f'📦 Suscribiendo {len(symbols_to_subscribe)} activos de la whitelist (config.ini) para ticks en vivo')
    batch_size = 20
    total = len(symbols_to_subscribe)
    for i in range(0, total, batch_size):
        batch = symbols_to_subscribe[i:i + batch_size]
        for symbol, asset_id in batch:
            try:
                sub = {'name': 'subscribeMessage', 'request_id': f'sub_{asset_id}', 'msg': {'name': 'candle-generated', 'params': {'routingFilters': {'active_id': int(asset_id), 'size': CANDLE_SIZE_SECONDS}}}}
                await websocket.send(json.dumps(sub))
                logger.debug(f'Suscrito ticks: {symbol}')
            except Exception as e:
                logger.error(f'❌ Error suscribiendo {symbol}: {e}')
        await asyncio.sleep(0.5)
        logger.info(f'⏸ Lote {i // batch_size + 1} completado ({min(i + batch_size, total)}/{total})')
    logger.info('🎉 SUSCRIPCIÓN COMPLETA: ticks activos para todos; SMF solo whitelist.')

async def request_history_async(websocket, active_id, candles=500):
    try:
        req = {'name': 'sendMessage', 'request_id': f'history_{active_id}_{int(time.time())}', 'msg': {'name': 'get-candles', 'version': '2.0', 'body': {'active_id': int(active_id), 'size': CANDLE_SIZE_SECONDS, 'count': candles}}}
        await websocket.send(json.dumps(req))
        logger.info(f'📨 Solicitando histórico: ID {active_id} ({candles} velas)')
    except Exception as e:
        logger.error(f'❌ Error solicitando histórico: {e}')

async def download_historical_data(websocket):
    activos = [(asset_name, asset_id) for asset_name, asset_id in EXNOVA_ASSET_ID_MAP.items() if asset_name in ASSET_WHITELIST]
    total = len(activos)
    logger.info(f'📥 Descargando histórico de {total} activos (whitelist config.ini)...')
    for i, (asset_name, asset_id) in enumerate(activos):
        await request_history_async(websocket, asset_id, 500)
        if i % 20 == 0:
            logger.info(f'⏳ Progreso: {i + 1}/{total}')
        await asyncio.sleep(0.2)
    logger.info(f'✅ Histórico descargado para {total} activos')

async def on_message_async(websocket, data):
    global USER_ID, BALANCE_ID, BALANCE_ID_DEMO, BALANCE_ID_REAL
    global AUTOTRADE_PENDING_ORDER, _AUTOTRADE_SIGNAL_ACTIVE
    try:
        _po_resp = AUTOTRADE_PENDING_ORDER
        if _po_resp and data.get('request_id') and (data.get('request_id') == _po_resp.get('request_id')) and (data.get('name') != 'option-changed'):
            logger.info(f'📨 Respuesta del broker a la orden: {json.dumps(data, ensure_ascii=False)[:500]}')
        if data.get('name') == 'authenticated':
            logger.info('✅ Autenticación exitosa')
            await get_user_and_balance_ids(websocket)
            await send_packet(websocket, get_assets_message())
            await send_packet(websocket, _init_data_request())
        elif data.get('name') == 'initialization-data':
            update_turbo_schedule(data.get('msg', {}))
        elif data.get('name') == 'history-positions':
            try:
                _process_history_positions(data.get('msg', {}))
            except Exception as e:
                logger.error(f'❌ Error procesando history-positions: {e}')
        elif data.get('name') == 'additional-blocks':
            USER_ID = data.get('msg', {}).get('user_id')
            if USER_ID:
                logger.info(f'✅ User ID: {USER_ID}')
        elif data.get('name') == 'balances':
            balances = data.get('msg', [])
            for b in balances:
                if b.get('type') == 4:
                    BALANCE_ID_DEMO = b.get('id')
                    logger.info(f'✅ Balance Demo: {BALANCE_ID_DEMO}')
                elif b.get('type') == 1:
                    BALANCE_ID_REAL = b.get('id')
                    logger.info(f'✅ Balance Real: {BALANCE_ID_REAL}')
            sync_balance_mode()
        elif data.get('name') in ('underlying-list', 'underlying-list-changed'):
            assets_list = data.get('msg', {}).get('underlying', [])
            if assets_list:
                process_and_save_assets(assets_list)
                load_asset_whitelist()
                await download_historical_data(websocket)
                await subscribe_to_assets_new(websocket)
        elif data.get('name') == 'history-candles':
            try:
                payload = data.get('msg', {})
                asset_id = payload.get('active_id')
                candles = payload.get('candles', [])
                if asset_id and candles:
                    symbol = EXNOVA_ID_TO_SYMBOL_MAP.get(asset_id, f'ID_{asset_id}')
                    await asyncio.to_thread(save_history_candles, symbol, candles)
            except Exception as e:
                logger.error(f'❌ Error en history-candles: {e}')
        elif data.get('name') == 'candles':
            try:
                asset_id = int(data.get('request_id', '').split('_')[1])
                candles = data.get('msg', {}).get('candles', [])
                if candles:
                    symbol = EXNOVA_ID_TO_SYMBOL_MAP.get(asset_id, f'ID_{asset_id}')
                    await asyncio.to_thread(save_history_candles, symbol, candles)
            except Exception as e:
                logger.error(f'❌ Error en candles: {e}')
        elif data.get('name') == 'candle-generated':
            try:
                msg = data.get('msg', {})
                asset_id = msg.get('active_id')
                at_ns = msg.get('at')
                current_price = msg.get('close')
                if not asset_id or not at_ns:
                    return
                po_symbol = EXNOVA_ID_TO_SYMBOL_MAP.get(asset_id, f'ID_{asset_id}')
                timestamp_s = convert_exnova_timestamp(at_ns)
                await process_tick_data(asset_id, po_symbol, float(current_price), timestamp_s)
                await asyncio.sleep(0)
            except Exception as e:
                logger.error(f'❌ Error en candle-generated: {e}')
        elif data.get('name') == 'timeSync':
            pass
        elif data.get('name') == 'option-changed':
            try:
                msg = data.get('msg', {})
                op_status = msg.get('result')
                op_id = msg.get('option_id')
                op_pnl = msg.get('profit_amount')
                if op_status == 'opened' and op_id and AUTOTRADE_PENDING_ORDER:
                    _age = time.time() - AUTOTRADE_PENDING_ORDER.get('sent_at', 0)
                    _aid, _dir = (msg.get('active_id'), str(msg.get('direction') or '').lower())
                    try:
                        _mine = (_aid is None or int(_aid) == int(AUTOTRADE_PENDING_ORDER.get('active_id', -1))) and (not _dir or _dir == str(AUTOTRADE_PENDING_ORDER.get('direction', '')).lower())
                    except (TypeError, ValueError):
                        _mine = True
                    if not _mine:
                        logger.info(f'ℹ️ Op abierta que no es del bot (manual) | op_id={op_id} | active_id={_aid} {_dir}')
                    if _age < AUTOTRADE_CONFIRM_SECONDS and _mine:
                        AUTOTRADE_PENDING_ORDER['option_id'] = op_id
                        AUTOTRADE_PENDING_ORDERS[op_id] = AUTOTRADE_PENDING_ORDER.copy()
                        logger.info(f'🔗 Operación confirmada por broker | op_id={op_id}')
                        AUTOTRADE_PENDING_ORDER = None
                        _autotrade_order_confirmed(AUTOTRADE_PENDING_ORDERS[op_id])
                elif not AUTOTRADE_PENDING_ORDERS.get(op_id):
                    pass
                else:
                    ya_cerro = msg.get('expiration_value') is not None or msg.get('close_time') is not None or (op_status and str(op_status).lower() not in ('opened', 'rejected', ''))
                    broker_result = None
                    if ya_cerro and op_status:
                        status_l = str(op_status).lower()
                        if status_l in ('win', 'won', '3', '3000'):
                            broker_result = 'WIN'
                        elif status_l in ('loss', 'loose', 'lose', '4', '4000'):
                            broker_result = 'LOSS'
                        elif status_l in ('equal', 'draw', 'tie', 'even', '0'):
                            broker_result = 'DRAW'
                    if ya_cerro and broker_result is None and (op_pnl is not None):
                        try:
                            pnl_f = float(op_pnl)
                            broker_result = 'WIN' if pnl_f > 0 else 'LOSS' if pnl_f < 0 else 'DRAW'
                        except (TypeError, ValueError):
                            pass
                    if broker_result:
                        _autotrade_apply_result(op_id, broker_result)
            except Exception as e:
                logger.error(f'❌ Error procesando option-changed: {e}')
        elif data.get('name') not in ('front', 'subscribed', 'authenticate', 'profile'):
            logger.debug(f"📩 Mensaje: {data.get('name')}")
    except Exception as e:
        logger.error(f'🔥 Error en on_message_async: {e}')

async def message_processor(websocket):
    while True:
        data = await message_queue.get()
        try:
            await on_message_async(websocket, data)
        except Exception as e:
            logger.error(f'❌ Error en procesador de mensajes: {e}')
        finally:
            message_queue.task_done()

def _refresh_ws_credentials() -> bool:
    global WEBSOCKET_URL, SSID
    cb = _ui_callbacks.get('on_ws_credentials_request')
    if not cb:
        return False
    try:
        result = cb()
        if result and isinstance(result, dict):
            new_url = result.get('ws_url', '')
            new_ssid = result.get('ssid', '')
            if new_url and new_ssid and (new_url != WEBSOCKET_URL or new_ssid != SSID):
                old_url = WEBSOCKET_URL
                WEBSOCKET_URL = new_url
                SSID = new_ssid
                logger.info(f'🔄 Credenciales WS actualizadas desde browser:')
                logger.info(f'   URL: {old_url} → {new_url}')
                logger.info(f"   SSID: {'*' * 10}...{new_ssid[-8:]}")
                try:
                    _cfg_path = os.path.join(BASE_DIR, 'config.ini')
                    _cfg = configparser.ConfigParser()
                    _cfg.read(_cfg_path, encoding='utf-8')
                    _cfg.set('EXNOVA', 'ws_url', new_url)
                    _cfg.set('EXNOVA', 'ssid', new_ssid)
                    with open(_cfg_path, 'w', encoding='utf-8') as f:
                        _cfg.write(f)
                    logger.info('💾 config.ini actualizado con nuevas credenciales')
                except Exception as e:
                    logger.warning(f'⚠️ No se pudo guardar config.ini: {e}')
                return True
            elif new_url and new_ssid:
                logger.info('🔄 Credenciales del browser son las mismas — no hay cambio')
    except Exception as e:
        logger.warning(f'⚠️ Error obteniendo credenciales del browser: {e}')
    return False

async def exnova_websocket_client():
    global WEBSOCKET_URL, SSID
    if not WEBSOCKET_URL or not SSID:
        logger.info('🔄 WS_URL o SSID vacíos en config.ini — intentando obtener del browser...')
        _refresh_ws_credentials()
    if not WEBSOCKET_URL or not SSID:
        logger.critical('❌ URL o SSID faltantes y no se pudieron obtener del browser')
        logger.info('⏳ Esperando a que inicies sesión en CasaTrade para conectarme…')
        while not WEBSOCKET_URL or not SSID:
            await asyncio.sleep(3)
            _refresh_ws_credentials()
    browser_headers = {'Origin': broker.ORIGEN, 'User-Agent': 'Mozilla/5.0'}
    ssl_broker = ssl.create_default_context(cafile=certifi.where())
    ssl_broker.load_default_certs()
    reconnect_delay = 5
    _ws_reconnects_without_tick = 0
    _ws_alert_sent = False
    _credentials_refreshed = False
    while True:
        try:
            logger.info(f'🌐 Conectando a: {WEBSOCKET_URL}')
            async with websockets.connect(WEBSOCKET_URL, ssl=ssl_broker, additional_headers=browser_headers, ping_interval=20, ping_timeout=90, close_timeout=15, max_size=8 * 1024 * 1024) as websocket:
                global GLOBAL_WS
                GLOBAL_WS = websocket
                logger.info('🔐 Enviando autenticación...')
                auth_msg = {'name': 'ssid', 'msg': SSID}
                await websocket.send(json.dumps(auth_msg))
                auth_successful = False
                for _ in range(5):
                    try:
                        response = await asyncio.wait_for(websocket.recv(), timeout=10)
                        resp_data = json.loads(response)
                        if resp_data.get('name') == 'profile':
                            auth_successful = True
                            break
                    except Exception:
                        continue
                if not auth_successful:
                    logger.error('❌ Autenticación fallida — SSID posiblemente expirado')
                    refreshed = await asyncio.to_thread(_refresh_ws_credentials)
                    if refreshed:
                        _credentials_refreshed = True
                    raise ConnectionError('Auth failed (code 1008)')
                logger.info('✅ Conectado y autenticado')
                reconnect_delay = 5
                await get_user_and_balance_ids(websocket)
                await send_packet(websocket, get_assets_message())
                await send_packet(websocket, _init_data_request())
                load_asset_id_map()
                load_asset_whitelist()
                load_historical_data_from_csv()
                processor_task = asyncio.create_task(message_processor(websocket))
                init_refresh_task = asyncio.create_task(periodic_init_refresh(websocket))
                while True:
                    try:
                        message_str = await websocket.recv()
                        _ws_reconnects_without_tick = 0
                        _ws_alert_sent = False
                        await message_queue.put(json.loads(message_str))
                    except Exception as e:
                        processor_task.cancel()
                        init_refresh_task.cancel()
                        raise
        except (websockets.exceptions.ConnectionClosedError, websockets.exceptions.ConnectionClosedOK) as e:
            _ws_reconnects_without_tick += 1
            logger.warning(f'🔌 Conexión cerrada: {e}. Reconectando en {reconnect_delay}s... (sin ticks: {_ws_reconnects_without_tick})')
        except Exception as e:
            _ws_reconnects_without_tick += 1
            logger.error(f'❌ Error: {e}. Reconectando en {reconnect_delay}s... (sin ticks: {_ws_reconnects_without_tick})')
        if _ws_reconnects_without_tick >= 3 and (not _credentials_refreshed):
            logger.info('🔄 3+ reconexiones fallidas — pidiendo credenciales frescas al browser...')
            refreshed = await asyncio.to_thread(_refresh_ws_credentials)
            if refreshed:
                _credentials_refreshed = True
                reconnect_delay = 5
                _ws_reconnects_without_tick = 0
                logger.info('🔄 Credenciales refrescadas — reset de reconexión')
            else:
                logger.info('🔄 No se obtuvieron credenciales nuevas del browser')
        if _ws_reconnects_without_tick >= 50 and (not _ws_alert_sent):
            _ws_alert_sent = True
            asyncio.create_task(_send_chat_reply('⚠️ ALERTA: 50 reconexiones sin recibir datos. Posible SSID inválido. Revisa la conexión.'))
        await asyncio.sleep(reconnect_delay)
        reconnect_delay = min(reconnect_delay * 2, 300)
        if _ws_reconnects_without_tick >= 10:
            _credentials_refreshed = False

async def main_async():
    global _main_loop
    _main_loop = asyncio.get_running_loop()
    load_asset_id_map()
    load_asset_whitelist()
    load_historical_data_from_csv()
    _notify_ui('on_status', 'Motor Grace iniciado')
    _notify_ui('on_status', 'Conectada a CasaTrade')

    async def _autotrade_listener():
        while True:
            try:
                signal = _autotrade_queue.get_nowait()
                logger.info(f'🚀 Autotrade listener recibió señal: {signal}')
                await _execute_autotrade_order(signal)
            except _stdlib_queue.Empty:
                pass
            except Exception as e:
                logger.error(f'❌ Autotrade listener error: {e}')
            await asyncio.sleep(0.2)
    websocket_task = asyncio.create_task(exnova_websocket_client())
    ui_listener_task = asyncio.create_task(_ui_message_listener())
    autotrade_task = asyncio.create_task(_autotrade_listener())
    watchdog_task = asyncio.create_task(_autotrade_watchdog())
    await asyncio.gather(websocket_task, ui_listener_task, autotrade_task, watchdog_task)
import uuid
_autotrade_queue = _stdlib_queue.Queue()
GLOBAL_WS = None
TRADE_MODE = 'DEMO'
IS_AUTOTRADING_ACTIVE = False
AUTOTRADE_BASE_AMOUNT = 0.0
AUTOTRADE_OPERATIONS_REMAINING = 0
AUTOTRADE_OPERATIONS_DONE = 0
AUTOTRADE_IN_TRADE = False
_AUTOTRADE_LOCK = asyncio.Lock()
_AUTOTRADE_GENERATION = 0
_RONDA_DEL_HILO = threading.local()
_SESSION_ENDING_FLAG = False
AUTOTRADE_PENDING_ORDER = None
AUTOTRADE_PENDING_ORDERS = {}
_AUTOTRADE_SIGNAL_ACTIVE = False
AUTOTRADE_CONFIRM_SECONDS = 15
RESULT_OVERDUE_SECONDS = 8
RESULT_GIVE_UP_SECONDS = 180
_HISTORY_RESULT_MAP = {'win': 'WIN', 'loose': 'LOSS', 'loss': 'LOSS', 'lose': 'LOSS', 'equal': 'DRAW', 'draw': 'DRAW'}
_AUTOTRADE_HIST_LAST_QUERY = 0.0
_AUTOTRADE_FINAL_PENDIENTE = False

def _n_ops(n) -> str:
    n = int(n)
    return '1 operación' if n == 1 else f'{n} operaciones'

def _quedan_txt(n) -> str:
    n = int(n)
    if n <= 0:
        return 'Era la última.'
    return 'Queda 1 operación.' if n == 1 else f'Quedan {n} operaciones.'

def _autotrade_ronda_cerrada():
    global _AUTOTRADE_FINAL_PENDIENTE
    if not _AUTOTRADE_FINAL_PENDIENTE or AUTOTRADE_PENDING_ORDERS:
        return
    _AUTOTRADE_FINAL_PENDIENTE = False
    hechas = AUTOTRADE_OPERATIONS_DONE
    _autotrade_say('Listo OPERADOR, terminé la operación.' if hechas == 1 else f'Listo OPERADOR, terminé las {hechas} operaciones.')
    _notify_ui('on_status', 'Ronda terminada')

def _autotrade_recoger():
    if IS_AUTOTRADING_ACTIVE or _AUTOTRADE_SIGNAL_ACTIVE or AUTOTRADE_PENDING_ORDERS or (AUTOTRADE_PENDING_ORDER is not None):
        return
    _notify_ui('on_tidy_request')

def _autotrade_say(text: str):
    _notify_ui('on_chat_message', text)
    _historial_anotar({'role': 'assistant', 'content': text})
_AUTO_ASK_RUNNING = False
AUTO_VELAS_TRAS_OP = 1
AUTO_SIN_SENAL_PARA_REPASAR = 2
_AUTO_MISMO = {'ronda': None, 'activo': None, 'sin_senal': 0, 'cierre': 0, 'senales': 0, 'avisado': False, 'cambio': None}

def _auto_mismo_fijar(activo):
    _AUTO_MISMO.update(ronda=_AUTOTRADE_GENERATION, activo=_asset_key(activo), sin_senal=0, cierre=0, senales=_AUTO_MISMO.get('senales', 0) + 1, avisado=False, cambio=None)

def _auto_mismo_soltar():
    _AUTO_MISMO.update(ronda=None, activo=None, sin_senal=0, cierre=0, avisado=False, cambio=None)

def _auto_mismo_cambiar(recomendado):
    actual = _AUTO_MISMO.get('activo')
    if not (IS_AUTOTRADING_ACTIVE and actual and (_AUTO_MISMO.get('ronda') == _AUTOTRADE_GENERATION)):
        return
    nombre = _asset_key(recomendado)
    if nombre == actual:
        _AUTO_MISMO['cambio'] = None
        return
    if nombre not in ASSET_WHITELIST or not EXNOVA_ASSET_ID_MAP.get(nombre) or nombre == _AUTO_MISMO.get('cambio'):
        return
    _AUTO_MISMO['cambio'] = nombre
    logger.info(f'🤖 Modo operar: Grace pasa de {actual} a {nombre}; la próxima entrada se pide ahí')

def _auto_mismo_activo(ronda):
    activo = _AUTO_MISMO.get('activo')
    if not activo or _AUTO_MISMO.get('ronda') != ronda:
        return None
    if _AUTO_MISMO.get('sin_senal', 0) >= AUTO_SIN_SENAL_PARA_REPASAR:
        return None
    if not asset_tiene_1m(activo):
        logger.info(f'🤖 Modo operar: {activo} ya no tiene 1 minuto en el broker → repaso del mercado')
        _auto_mismo_soltar()
        return None
    return activo

def _auto_mismo_cierre(order):
    try:
        if order and order.get('ronda') is not None and (order.get('ronda') == _AUTO_MISMO.get('ronda') == _AUTOTRADE_GENERATION) and _same_asset(order.get('symbol'), _AUTO_MISMO.get('activo')):
            _AUTO_MISMO['cierre'] = int(order.get('expired') or 0)
    except Exception:
        pass

def _auto_mismo_hora_de_pedir() -> float:
    t = _grace_last_signal_time + (AUTO_VELAS_TRAS_OP + 1) * CANDLE_SIZE_SECONDS if _grace_last_signal_time else 0
    cierre = _AUTO_MISMO.get('cierre') or 0
    if cierre:
        t = max(t, cierre + AUTO_VELAS_TRAS_OP * CANDLE_SIZE_SECONDS)
    return t

def _auto_mismo_avisar_espera():
    try:
        activo = _AUTO_MISMO.get('activo')
        if not activo or _AUTO_MISMO.get('avisado') or (not IS_AUTOTRADING_ACTIVE) or (AUTOTRADE_OPERATIONS_REMAINING <= 0) or (_AUTO_MISMO.get('ronda') != _AUTOTRADE_GENERATION):
            return
        desde = _auto_mismo_hora_de_pedir()
        if desde - time.time() <= 0:
            return
        _AUTO_MISMO['avisado'] = True
        borde = int(-(-desde // CANDLE_SIZE_SECONDS)) * CANDLE_SIZE_SECONDS
        vela = datetime.fromtimestamp(borde - CANDLE_SIZE_SECONDS).strftime('%H:%M')
        activo = _AUTO_MISMO.get('cambio') or activo
        logger.info(f'🤖 Modo operar: sigo en {activo}; pido «otra» al cerrar la vela de las {vela}')
        _notify_ui('on_chat_message', f'Esperando el cierre de la vela de las {vela} para pedir otra en {activo}.')
    except Exception as e:
        logger.warning(f'⚠️ No pude avisar la espera: {e}')

def _autotrade_otra(activo, ronda) -> str:
    global _last_webview_screenshot, _session_asset, _session_asset_time
    if _auto_mismo_hora_de_pedir() - time.time() > 0:
        _auto_mismo_avisar_espera()
        return 'esperando'

    def _otra_ronda():
        return ronda != _AUTOTRADE_GENERATION
    if not IS_AUTOTRADING_ACTIVE or _AUTOTRADE_SIGNAL_ACTIVE or AUTOTRADE_OPERATIONS_REMAINING <= 0 or _otra_ronda():
        return 'no_toca'
    nombre = _asset_key(activo)
    cambio = _AUTO_MISMO.get('cambio')
    if cambio and asset_tiene_1m(cambio):
        nombre = cambio
    else:
        cambio = _AUTO_MISMO['cambio'] = None
    listar = _ui_callbacks.get('on_list_asset_request')
    active_id = EXNOVA_ASSET_ID_MAP.get(nombre)
    if not listar or not active_id:
        _auto_mismo_soltar()
        return 'sin_ventana'
    logger.info(f'🤖 Modo operar: paso a {nombre} (id {active_id}), lo pongo en el gráfico' if cambio else f'🤖 Modo operar: sigo en {nombre} (id {active_id}); lo confirmo en el gráfico para pedir «otra»')
    try:
        res = listar(nombre, int(active_id)) or {}
    except Exception as e:
        res = {'ok': False, 'motivo': f'error de la ventana: {e}'}
    if not res.get('ok') or not res.get('captura'):
        motivo = res.get('motivo') or 'no hubo captura'
        logger.warning(f'⚠️ Modo operar: no se pudo poner {nombre} en el gráfico — {motivo}')
        _notify_ui('on_chat_message', f"⚠️ No pude poner {nombre} en el gráfico: {motivo}. Sin captura no pido la señal; sigo en el próximo minuto{(f' en {_asset_key(activo)}' if cambio else '')}.")
        _AUTO_MISMO['cambio'] = None
        return 'no_listado'
    if not IS_AUTOTRADING_ACTIVE or _AUTOTRADE_SIGNAL_ACTIVE or _otra_ronda():
        return 'no_toca'
    if not _same_asset(_session_asset, nombre):
        _session_asset = nombre
    _session_asset_time = time.time()
    _last_webview_screenshot = res['captura']
    if cambio:
        _AUTO_MISMO.update(activo=nombre, sin_senal=0, cambio=None)
    logger.info(f"🤖 Modo operar: {nombre} en el gráfico → se pide {('la entrada en el activo nuevo' if cambio else '«otra» en el mismo activo')}")
    _notify_ui('on_chat_message', f'🤖 {nombre} puesto en el gráfico. Pido otra.')
    _notify_ui('on_pensando', True)
    _antes = _AUTO_MISMO.get('senales', 0)
    try:
        reply = _pedir_en_limpio('otra', aviso_programa=None if not PROMPT_LIBRE else f'[SISTEMA] {nombre} ya está en el gráfico. Aquí tienes la captura y las velas de este momento. Manda tu entrada.' if cambio else f'[SISTEMA] Cerró otra vela de {nombre}. Manda tu entrada.')
    finally:
        _notify_ui('on_pensando', False)
    _notify_ui('on_chat_message', reply)
    if _otra_ronda():
        return 'no_toca'
    if _AUTO_MISMO.get('senales', 0) != _antes:
        return 'senal'
    if str(reply).startswith('Error conectando con Claude'):
        return 'error'
    if _AUTO_MISMO.get('cambio'):
        return 'cambia'
    _AUTO_MISMO['sin_senal'] = _AUTO_MISMO.get('sin_senal', 0) + 1
    logger.info(f"🤖 Modo operar: sin señal en {nombre} ({_AUTO_MISMO['sin_senal']} de {AUTO_SIN_SENAL_PARA_REPASAR})")
    if _AUTO_MISMO['sin_senal'] >= AUTO_SIN_SENAL_PARA_REPASAR:
        _auto_mismo_soltar()
        logger.info(f'🤖 Modo operar: dos veces seguidas sin señal en {nombre} → repaso del mercado')
        _notify_ui('on_chat_message', f'Esperando el cierre de la vela para repasar el mercado: {nombre} no dio señal dos veces seguidas.')
    return 'sin_senal'

def _autotrade_aprobar_sola() -> str:
    global _last_webview_screenshot
    activo = _last_recommended_asset
    if not activo:
        return 'sin_recomendacion'
    _ronda = getattr(_RONDA_DEL_HILO, 'ronda', None)

    def _otra_ronda():
        return _ronda is not None and _ronda != _AUTOTRADE_GENERATION
    if not IS_AUTOTRADING_ACTIVE or _AUTOTRADE_SIGNAL_ACTIVE or AUTOTRADE_OPERATIONS_REMAINING <= 0 or _otra_ronda():
        return 'no_toca'
    listar = _ui_callbacks.get('on_list_asset_request')
    if not listar:
        return 'sin_ventana'
    nombre = _asset_key(activo)
    active_id = EXNOVA_ASSET_ID_MAP.get(nombre)
    if not active_id:
        logger.warning(f'⚠️ Modo operar: no conozco el número de {nombre}; no lo puedo poner en el gráfico')
        _notify_ui('on_chat_message', f'⚠️ No conozco {nombre} en la lista de pares: no lo puedo poner en el gráfico.')
        return 'no_listado'
    logger.info(f'🤖 Modo operar: poniendo {nombre} en el gráfico (id {active_id})')
    try:
        res = listar(nombre, int(active_id)) or {}
    except Exception as e:
        res = {'ok': False, 'motivo': f'error de la ventana: {e}'}
    if not res.get('ok') or not res.get('captura'):
        motivo = res.get('motivo') or 'no hubo captura'
        logger.warning(f'⚠️ Modo operar: no se pudo poner {nombre} en el gráfico — {motivo}')
        _notify_ui('on_chat_message', f'⚠️ No pude poner {nombre} en el gráfico: {motivo}. Sin captura no pido la señal; sigo en el próximo minuto. Si la quieres tomar tú, ponlo en la plataforma y di «sí».')
        return 'no_listado'
    if _last_recommended_asset != activo or not IS_AUTOTRADING_ACTIVE or _AUTOTRADE_SIGNAL_ACTIVE or _otra_ronda():
        return 'no_toca'
    _last_webview_screenshot = res['captura']
    logger.info(f'🤖 Modo operar: {nombre} en el gráfico → se pide la señal sin esperar el «sí»')
    _notify_ui('on_chat_message', f'🤖 {nombre} puesto en el gráfico. Pido la señal.')
    _notify_ui('on_pensando', True)
    aviso = f'[SISTEMA] Modo operar: el programa puso {nombre} en el gráfico (lo hizo el programa; OPERADOR no ha escrito nada). Aquí tienes la captura y las velas de este momento. Dame la señal para {nombre}; la dirección la decides tú.'
    if PROMPT_LIBRE:
        aviso = f'[SISTEMA] {nombre} ya está en el gráfico. Aquí tienes la captura y las velas de este momento. Manda tu entrada.'
    try:
        reply = _pedir_en_limpio('sí', aviso_programa=aviso)
    finally:
        _notify_ui('on_pensando', False)
    _notify_ui('on_chat_message', reply)
    return 'senal_pedida'

def _autotrade_ronda():
    global _AUTO_ASK_RUNNING
    if _AUTO_ASK_RUNNING:
        return
    _AUTO_ASK_RUNNING = True
    ronda = _AUTOTRADE_GENERATION
    _RONDA_DEL_HILO.ronda = ronda
    try:
        _fijo = _auto_mismo_activo(ronda)
        if _fijo:
            _autotrade_otra(_fijo, ronda)
            return
        _notify_ui('on_pensando', True)
        try:
            reply = _pedir_en_limpio('Analiza el mercado, elige el mejor activo y dame una señal para ese activo')
        finally:
            _notify_ui('on_pensando', False)
        _notify_ui('on_chat_message', reply)
        if ronda != _AUTOTRADE_GENERATION:
            logger.info('🛑 Vuelta de una ronda anterior: no pongo el activo ni pido la señal')
            return
        _autotrade_aprobar_sola()
    except Exception as e:
        logger.error(f'❌ Autotrade Grace error: {e}')
    finally:
        _AUTO_ASK_RUNNING = False

def _autotrade_order_confirmed(order: dict):
    global AUTOTRADE_OPERATIONS_REMAINING, AUTOTRADE_OPERATIONS_DONE, IS_AUTOTRADING_ACTIVE
    global _AUTOTRADE_FINAL_PENDIENTE
    if order.get('counted'):
        return
    order['counted'] = True
    if IS_AUTOTRADING_ACTIVE and order.get('ronda') is not None and (order.get('ronda') != _AUTOTRADE_GENERATION):
        _d = '🟢 CALL' if order.get('direction') == 'CALL' else '🔴 PUT'
        _autotrade_say(f"Ejecuté {order.get('symbol')} {_d} por ${float(order.get('amount', 0)):.2f}. Es de la ronda anterior: no cuenta en esta.")
        _notify_ui('on_list_op_request')
        return
    AUTOTRADE_OPERATIONS_REMAINING = max(0, AUTOTRADE_OPERATIONS_REMAINING - 1)
    AUTOTRADE_OPERATIONS_DONE += 1
    remaining = AUTOTRADE_OPERATIONS_REMAINING
    _dir = order.get('direction')
    _dir_txt = '🟢 CALL' if _dir == 'CALL' else '🔴 PUT'
    _autotrade_say(f"Ejecuté {order.get('symbol')} {_dir_txt} por ${float(order.get('amount', 0)):.2f}. {_quedan_txt(remaining)}")
    _notify_ui('on_status', _quedan_txt(remaining).rstrip('.') if remaining > 0 else 'Última operación en curso')
    _notify_ui('on_list_op_request')
    if remaining <= 0 and IS_AUTOTRADING_ACTIVE:
        IS_AUTOTRADING_ACTIVE = False
        _AUTOTRADE_FINAL_PENDIENTE = True
_RESULTADO_DEL_HILO = threading.local()
_ESPERA_VELA_OP = 8.0

def _inicio_de_vela(linea) -> int:
    try:
        campos = str(linea).split(',')
        if len(campos) > 5 and campos[0].strip().isdigit() and campos[1].strip().isdigit():
            return int(campos[1])
    except Exception:
        pass
    return 0

def _ultima_vela_guardada(activo) -> int:
    try:
        ruta = os.path.join(HISTORY_CSV_DIR, f"{str(activo).replace('-', '_')}_60s_history.csv")
        with open(ruta, 'rb') as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 4096))
            cola = f.read().decode('utf-8', 'replace')
        for linea in reversed(cola.splitlines()):
            inicio = _inicio_de_vela(linea)
            if inicio:
                return inicio
    except Exception:
        pass
    return 0

def _velas_del_resultado(op) -> str:
    activo = op.get('asset')
    ini, fin = (int(op.get('entrada') or 0), int(op.get('cierre') or 0))
    velas = [l if l.endswith('\n') else l + '\n' for l in _read_asset_candles(activo, VELAS_ACTIVO_SENAL) or [] if _inicio_de_vela(l)]
    hora = lambda ts: datetime.fromtimestamp(ts).strftime('%H:%M')
    nota = f"[SISTEMA] Operación cerrada: {activo} {op.get('direction')} → {op.get('result')}."
    if ini:
        nota += f' Entró a las {hora(ini)} y cerró a las {hora(fin)}.'
    if not velas:
        return nota + f' No hay velas guardadas de {activo}.\n'
    nota += f' Van las últimas {len(velas)} velas de {activo}'
    ultima = _inicio_de_vela(velas[-1])
    if not ini:
        nota += '.'
    elif fin - ini > CANDLE_SIZE_SECONDS:
        nota += f'; la operación duró {(fin - ini) // 60} minutos: de la vela de start_time {ini} ({hora(ini)}) a la de start_time {fin - CANDLE_SIZE_SECONDS} ({hora(fin - CANDLE_SIZE_SECONDS)}).'
        if ultima < fin - CANDLE_SIZE_SECONDS:
            nota += f' La última que hay guardada es la de las {hora(ultima)}.'
    elif ultima == ini:
        nota += f'; la vela de la operación es la última (start_time {ini}).'
    elif ultima > ini:
        nota += f'; la vela de la operación es la de start_time {ini} ({hora(ini)}).'
    else:
        nota += f'; la vela de la operación (start_time {ini}) todavía no está guardada: la última que hay es la de las {hora(ultima)}.'
    return nota + f'\n\n--- {activo} ---\n' + ''.join(velas)

def _datos_para_la_reaccion(order, res):
    global _last_webview_screenshot
    captura = None
    try:
        activo = _asset_key(order.get('symbol'))
        fin = int(order.get('expired') or 0)
        ini = int(order.get('entrada') or 0) or (fin - CANDLE_SIZE_SECONDS if fin else 0)
        if ini:
            _vueltas = int(_ESPERA_VELA_OP / 0.3)
            for _v in range(_vueltas + 1):
                if _ultima_vela_guardada(activo) >= fin - CANDLE_SIZE_SECONDS:
                    break
                if _v < _vueltas:
                    time.sleep(0.3)
        _RESULTADO_DEL_HILO.op = {'asset': activo, 'direction': str(order.get('direction', '')).upper(), 'result': res, 'entrada': ini, 'cierre': fin}
        pedir = _ui_callbacks.get('on_capture_request')
        captura = pedir() if pedir else None
        if captura:
            _last_webview_screenshot = captura
        else:
            logger.info('📸 Reacción al resultado sin captura (la ventana no la dio): van solo las velas')
    except Exception as e:
        logger.warning(f'⚠️ No pude preparar la captura y las velas del resultado: {e}')
    return captura

def _soltar_datos_de_la_reaccion(captura):
    global _last_webview_screenshot
    _RESULTADO_DEL_HILO.op = None
    if captura is not None and _last_webview_screenshot is captura:
        _last_webview_screenshot = None

def _autotrade_order_failed(asset, direction, motivo: str):
    global _AUTOTRADE_SIGNAL_ACTIVE
    _cancel_pending_signal(asset, direction)
    _AUTOTRADE_SIGNAL_ACTIVE = False
    logger.warning(f'⚠️ AUTOTRADE: {asset} {direction} no entró — {motivo}. No cuenta.')
    _autotrade_say(f'⚠️ {asset} {direction} no entró: {motivo}. No cuenta. {_quedan_txt(AUTOTRADE_OPERATIONS_REMAINING)}')

def _autotrade_apply_result(op_id, broker_result: str):
    global _AUTOTRADE_SIGNAL_ACTIVE
    tracked = AUTOTRADE_PENDING_ORDERS.pop(op_id, None)
    if not tracked:
        return False
    _AUTOTRADE_SIGNAL_ACTIVE = False
    _auto_mismo_cierre(tracked)
    _resolve_pending_signal(broker_result, del_broker=True)
    logger.info(f'🏁 Broker confirmó: {broker_result} | op_id={op_id}')
    _autotrade_ronda_cerrada()

    def _grace_reacciona(res=broker_result, order=tracked):
        try:
            _sym = order.get('symbol', '?')
            _dir = order.get('direction', '?')
            logger.info(f'💬 Grace reaccionando a: {res}')
            _notify_ui('on_pensando', True)
            _captura = None
            try:
                _captura = _datos_para_la_reaccion(order, res)
                reply = _chat_with_claude(f'[RESULTADO AUTOMÁTICO] {_sym} {_dir} → {res}. ' + (('Todavía no entres: te vuelvo a preguntar cuando cierre la próxima vela.' if AUTOTRADE_OPERATIONS_REMAINING > 0 else 'Era la última de la tanda: no entres más.') if PROMPT_LIBRE else 'Reacciona al resultado, no des nueva señal.'))
            finally:
                _soltar_datos_de_la_reaccion(_captura)
                _notify_ui('on_pensando', False)
            logger.info(f'💬 Grace respondió: {reply[:100]}')
            _notify_ui('on_chat_message', reply if str(reply).lstrip().startswith(res) else f'{res}\n{reply}')
        except Exception as e:
            logger.error(f'❌ Grace reacción error: {e}')
        finally:
            _auto_mismo_avisar_espera()
            _autotrade_recoger()
    import threading
    threading.Thread(target=_grace_reacciona, daemon=True).start()
    return True

def _give_up_order(order: dict):
    global _AUTOTRADE_SIGNAL_ACTIVE
    _AUTOTRADE_SIGNAL_ACTIVE = False
    _auto_mismo_cierre(order)
    logger.warning(f"⚠️ Sin resultado del broker para {order.get('symbol')} | op_id={order.get('option_id')}. Se libera el bloqueo.")
    _autotrade_say(f"⚠️ No me llegó el resultado de {order.get('symbol')} {order.get('direction')}. Sigo; dime win o loss para anotarla.")
    _autotrade_ronda_cerrada()
    _autotrade_recoger()

def _process_history_positions(msg):
    global AUTOTRADE_PENDING_ORDER
    if not isinstance(msg, dict) or not isinstance(msg.get('positions'), list):
        return
    positions = msg.get('positions')
    now = time.time()
    po = AUTOTRADE_PENDING_ORDER
    if po and now - po.get('sent_at', 0) > AUTOTRADE_CONFIRM_SECONDS:
        found = None
        for pos in positions:
            try:
                raw = next(iter((pos.get('raw_event') or {}).values()), {}) or {}
                same = int(pos.get('active_id', 0)) == int(po['active_id']) and abs(float(pos.get('invest', 0)) - float(po['amount'])) < 0.005 and (abs(float(pos.get('open_time', 0)) / 1000 - float(po['sent_at'])) < 10) and (str(raw.get('direction', '')).lower() == str(po['direction']).lower())
            except (TypeError, ValueError, KeyError, AttributeError):
                same = False
            if same:
                found = pos
                break
        if found is not None:
            ext = found.get('external_id')
            po['option_id'] = ext
            AUTOTRADE_PENDING_ORDERS[ext] = po.copy()
            AUTOTRADE_PENDING_ORDER = None
            logger.info(f'🔗 Operación recuperada del historial del broker | op_id={ext}')
            _autotrade_order_confirmed(AUTOTRADE_PENDING_ORDERS[ext])
        elif now > po.get('expired', now) + RESULT_OVERDUE_SECONDS:
            po['hist_misses'] = po.get('hist_misses', 0) + 1
    for pos in positions:
        try:
            ext = pos.get('external_id')
            if pos.get('status') != 'closed':
                continue
            key = next((k for k in list(AUTOTRADE_PENDING_ORDERS) if str(k) == str(ext)), None)
            if key is None:
                continue
            result = _HISTORY_RESULT_MAP.get(str(pos.get('close_reason', '')).lower())
            if not result:
                pnl = float(pos.get('pnl', 0))
                result = 'WIN' if pnl > 0 else 'LOSS' if pnl < 0 else 'DRAW'
        except (TypeError, ValueError, AttributeError):
            continue
        logger.info(f'🏁 Resultado recuperado del historial del broker: {result} | op_id={ext}')
        _autotrade_apply_result(key, result)

async def _autotrade_watchdog_step(now: float):
    global AUTOTRADE_PENDING_ORDER, _AUTOTRADE_HIST_LAST_QUERY
    po = AUTOTRADE_PENDING_ORDER
    if po and (not po.get('warned')) and (now - po.get('sent_at', now) > AUTOTRADE_CONFIRM_SECONDS):
        po['warned'] = True
        logger.warning(f"⚠️ El broker no confirmó la orden de {po.get('symbol')} {po.get('direction')} en {AUTOTRADE_CONFIRM_SECONDS}s")
        _notify_ui('on_chat_message', f"⚠️ El broker no confirmó la orden de {po.get('symbol')} {po.get('direction')}. Lo verifico con el broker cuando venza la vela.")
    overdue = [o for o in list(AUTOTRADE_PENDING_ORDERS.values()) if now > o.get('expired', now) + RESULT_OVERDUE_SECONDS]
    unconfirmed = po if po and now > po.get('expired', now) + RESULT_OVERDUE_SECONDS else None
    pending = overdue + ([unconfirmed] if unconfirmed else [])
    if not pending:
        return
    if now - _AUTOTRADE_HIST_LAST_QUERY >= 10 and USER_ID and (GLOBAL_WS is not None):
        _AUTOTRADE_HIST_LAST_QUERY = now
        _bal = next((o.get('user_balance_id') for o in pending if o.get('user_balance_id')), BALANCE_ID)
        oldest = min((o.get('sent_at', now) for o in pending))
        try:
            await GLOBAL_WS.send(json.dumps({'name': 'sendMessage', 'request_id': f'hist_{int(now)}', 'msg': {'name': 'portfolio.get-history-positions', 'version': '2.0', 'body': {'user_id': int(USER_ID), 'user_balance_id': int(_bal), 'instrument_types': ['turbo-option', 'binary-option'], 'start': int(oldest) - 120, 'end': int(now) + 60}}}))
            logger.info(f'🔎 Sin noticia del broker ({len(pending)} op): consultando su historial')
        except Exception as e:
            logger.warning(f'⚠️ No pude consultar el historial del broker: {e}')
    for o in overdue:
        if now > o.get('expired', now) + RESULT_GIVE_UP_SECONDS:
            AUTOTRADE_PENDING_ORDERS.pop(o.get('option_id'), None)
            _give_up_order(o)
    if unconfirmed:
        _no_esta = unconfirmed.get('hist_misses', 0) >= 2
        _tope = now > unconfirmed.get('expired', now) + RESULT_GIVE_UP_SECONDS
        if _no_esta or _tope:
            AUTOTRADE_PENDING_ORDER = None
            _autotrade_order_failed(unconfirmed.get('symbol'), unconfirmed.get('direction'), 'el broker no confirmó la orden y no aparece en su historial' if _no_esta else 'el broker no confirmó la orden y no contestó la consulta del historial')

async def _autotrade_watchdog():
    while True:
        await asyncio.sleep(2)
        try:
            await _autotrade_watchdog_step(time.time())
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f'❌ Error en el vigilante del automático: {e}')

def _cuenta_del_modo():
    if TRADE_MODE == 'DEMO':
        return BALANCE_ID_DEMO
    if TRADE_MODE == 'REAL':
        return BALANCE_ID_REAL
    return None

def sync_balance_mode():
    global BALANCE_ID
    BALANCE_ID = _cuenta_del_modo()

def start_autotrade(amount: float, operations: int, mode: str='DEMO'):
    global IS_AUTOTRADING_ACTIVE, AUTOTRADE_BASE_AMOUNT
    global AUTOTRADE_OPERATIONS_REMAINING, AUTOTRADE_OPERATIONS_DONE
    global TRADE_MODE, _SESSION_ENDING_FLAG, _AUTOTRADE_FINAL_PENDIENTE
    global _AUTOTRADE_GENERATION, _AUTOTRADE_SIGNAL_ACTIVE
    modo = str(mode or '').strip().upper()
    if modo not in ('DEMO', 'REAL'):
        _notify_ui('on_chat_message', f'⛔ No arranco: no conozco el modo «{mode}» (solo DEMO o REAL).')
        return
    TRADE_MODE = modo
    sync_balance_mode()
    _AUTOTRADE_GENERATION += 1
    if not BALANCE_ID:
        IS_AUTOTRADING_ACTIVE = False
        logger.error(f'⛔ Modo operar no arranca: el bróker no ha dado la cuenta {modo}')
        _notify_ui('on_chat_message', f'⛔ No arranco: el bróker no me ha dado la cuenta {modo} y no uso la otra en su lugar. Si acabas de abrir, espera a que conecte y pulsa Operar otra vez.')
        _notify_ui('on_status', f'Sin cuenta {modo}')
        return
    if AUTOTRADE_PENDING_ORDER is None and (not AUTOTRADE_PENDING_ORDERS):
        _AUTOTRADE_SIGNAL_ACTIVE = False
    _AUTOTRADE_FINAL_PENDIENTE = False
    AUTOTRADE_BASE_AMOUNT = amount
    AUTOTRADE_OPERATIONS_REMAINING = operations
    AUTOTRADE_OPERATIONS_DONE = 0
    IS_AUTOTRADING_ACTIVE = True
    _SESSION_ENDING_FLAG = False
    sync_balance_mode()
    try:
        _sesion_nueva()
    except Exception as e:
        logger.error(f'❌ No pude empezar la sesión del marcador: {e}')
    _notify_ui('on_chat_message', f"🚀 AUTOTRADE ACTIVADO ({TRADE_MODE}) | ${amount:.2f} x {operations} {('op' if int(operations) == 1 else 'ops')}")
    _notify_ui('on_status', _quedan_txt(operations).rstrip('.'))
    if not _AUTOTRADE_SIGNAL_ACTIVE and (not _AUTO_ASK_RUNNING):
        _notify_ui('on_chat_message', 'Esperando el cierre de la vela para empezar...')

def stop_autotrade():
    global IS_AUTOTRADING_ACTIVE, _SESSION_ENDING_FLAG, _AUTOTRADE_FINAL_PENDIENTE, _AUTOTRADE_GENERATION
    IS_AUTOTRADING_ACTIVE = False
    _AUTOTRADE_GENERATION += 1
    _SESSION_ENDING_FLAG = False
    _AUTOTRADE_FINAL_PENDIENTE = False
    _hechas = '1 op completada' if AUTOTRADE_OPERATIONS_DONE == 1 else f'{AUTOTRADE_OPERATIONS_DONE} ops completadas'
    _notify_ui('on_chat_message', f'🛑 AUTOTRADE DETENIDO | {_hechas}.')
    _notify_ui('on_status', 'Ronda detenida')
    _autotrade_recoger()

async def open_binary_option(websocket, active_id, direction, amount, duration=1, signal_id=None):
    global BALANCE_ID
    if not BALANCE_ID or BALANCE_ID != _cuenta_del_modo() or (not signal_id):
        return None
    dir_map = {'CALL': 'call', 'PUT': 'put'}
    exnova_dir = dir_map.get(direction)
    if not exnova_dir:
        return None
    now_s = int(time.time())
    current_second = now_s % 60
    if current_second >= 55:
        await asyncio.sleep(60 - current_second + 0.1)
        now_s = int(time.time())
        current_second = now_s % 60
    start_of_minute = now_s - current_second
    max_sec = 5
    if current_second > max_sec:
        logger.warning(f'⏳ AUTOTRADE cancelado: fuera de ventana ({current_second}s > {max_sec}s)')
        return None
    plazo = _plazo(EXNOVA_ID_TO_SYMBOL_MAP.get(int(active_id)), start_of_minute, duration)
    if not plazo:
        logger.warning(f'⏳ AUTOTRADE cancelado: duración M{duration} no abierta en el broker')
        return None
    expired = int(plazo['expired'])
    try:
        current = CURRENT_CANDLES.get(int(active_id))
        if current and float(current.get('last_tick_price') or 0) > 0:
            underlying_price = float(current.get('last_tick_price') or 0)
        else:
            history = CANDLE_HISTORY.get(int(active_id))
            underlying_price = float(history[-1].get('close') or 0) if history and len(history) > 0 else 0.0
    except Exception:
        underlying_price = 0.0
    if underlying_price <= 0:
        return None
    value_int = int(round(underlying_price * 1000000))
    unique_request_id = f'req_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}'
    msg = {'name': 'sendMessage', 'request_id': unique_request_id, 'msg': {'name': 'binary-options.open-option', 'version': '2.0', 'body': {'user_balance_id': int(BALANCE_ID), 'active_id': int(active_id), 'option_type_id': plazo['tipo'], 'direction': exnova_dir, 'expired': expired, 'price': float(amount), 'profit_percent': 0, 'refund_value': 0, 'value': value_int}}}
    try:
        await asyncio.wait_for(websocket.send(json.dumps(msg)), timeout=10)
        symbol = EXNOVA_ID_TO_SYMBOL_MAP.get(int(active_id), f'ID_{active_id}')
        logger.info(f"🚀 AUTOTRADE ({TRADE_MODE}) | {symbol} | {direction} | ${amount:.2f} | {plazo['reales']}m{('' if plazo['tipo'] == 3 else ' (vence ' + datetime.fromtimestamp(expired).strftime('%H:%M') + ')')}")
        global AUTOTRADE_PENDING_ORDER
        AUTOTRADE_PENDING_ORDER = {'signal_id': signal_id, 'active_id': int(active_id), 'symbol': symbol, 'direction': direction, 'amount': float(amount), 'sent_at': time.time(), 'request_id': unique_request_id, 'expired': expired, 'entrada': int(start_of_minute), 'user_balance_id': int(BALANCE_ID), 'ronda': _AUTOTRADE_GENERATION}
        return {'id': unique_request_id, 'status': 'sent', 'symbol': symbol, 'direction': direction}
    except Exception as e:
        logger.error(f'❌ Error enviando orden: {e}')
        return None

async def _execute_autotrade_order(signal: dict):
    global AUTOTRADE_OPERATIONS_REMAINING, AUTOTRADE_OPERATIONS_DONE, IS_AUTOTRADING_ACTIVE
    logger.info(f"🚀 _execute_autotrade_order llamada: active={IS_AUTOTRADING_ACTIVE}, remaining={AUTOTRADE_OPERATIONS_REMAINING}, ws={('OK' if GLOBAL_WS else 'None')}, balance={BALANCE_ID}")
    global _AUTOTRADE_SIGNAL_ACTIVE
    _sig_asset_name, _sig_direction = (signal.get('asset'), signal.get('direction'))
    _sig_ronda = signal.get('ronda')

    def _de_otra_ronda():
        return IS_AUTOTRADING_ACTIVE and _sig_ronda is not None and (_sig_ronda != _AUTOTRADE_GENERATION)
    if _de_otra_ronda():
        logger.warning(f'🛑 Señal de una ronda anterior descartada: {_sig_asset_name} {_sig_direction}')
        _autotrade_say(f'🛑 {_sig_asset_name} {_sig_direction}: orden no enviada, era de la ronda anterior.')
        return
    if not IS_AUTOTRADING_ACTIVE or AUTOTRADE_OPERATIONS_REMAINING <= 0:
        logger.warning(f'⚠️ Autotrade no activo o sin ops restantes')
        _AUTOTRADE_SIGNAL_ACTIVE = False
        return
    if GLOBAL_WS is None:
        logger.error('❌ AUTOTRADE: no hay websocket activo.')
        _autotrade_order_failed(_sig_asset_name, _sig_direction, 'no hay conexión con el broker')
        return
    entry_time_str = signal.get('entry_time')
    if entry_time_str:
        try:
            parts = entry_time_str.split(':')
            target_h, target_m = (int(parts[0]), int(parts[1]))
            now = datetime.now()
            target = now.replace(hour=target_h, minute=target_m, second=0, microsecond=0)
            if target <= now:
                target = target + timedelta(minutes=1)
            wait_secs = (target - now).total_seconds()
            if 0 < wait_secs <= 300:
                logger.info(f'⏳ Esperando hasta {entry_time_str} para entrar')
                _pl = _plazo(_sig_asset_name, target.timestamp(), signal.get('minutos'))
                _vence = f" Vence a las {datetime.fromtimestamp(_pl['expired']).strftime('%H:%M')} ({_pl['reales']} min)." if _pl else ''
                _notify_ui('on_chat_message', f'Esperando entrada a las {entry_time_str}...{_vence}')
                _fin_espera = time.monotonic() + wait_secs + 0.5
                while True:
                    _resto = _fin_espera - time.monotonic()
                    if _resto <= 0 or (_sig_ronda is not None and _sig_ronda != _AUTOTRADE_GENERATION):
                        break
                    await asyncio.sleep(min(0.25, _resto))
        except Exception as e:
            logger.error(f'❌ Error parseando hora de entrada: {e}')
    asset_name = signal.get('asset')
    active_id = EXNOVA_ASSET_ID_MAP.get(asset_name)
    if not active_id:
        logger.error(f'❌ AUTOTRADE: no encontré active_id para {asset_name}')
        _autotrade_order_failed(asset_name, signal.get('direction'), 'el bot no conoce ese activo')
        return
    direction = signal.get('direction')
    amount = AUTOTRADE_BASE_AMOUNT
    if _de_otra_ronda():
        logger.warning(f'🛑 Orden de una ronda anterior no enviada: {asset_name} {direction}')
        _autotrade_say(f'🛑 {asset_name} {direction}: orden no enviada, era de la ronda anterior.')
        return
    if not IS_AUTOTRADING_ACTIVE:
        logger.warning('⚠️ Autotrade detenido antes de la entrada: orden no enviada')
        _AUTOTRADE_SIGNAL_ACTIVE = False
        _autotrade_say(f'🛑 {asset_name} {direction}: orden no enviada, detenido antes de la entrada.')
        return
    _now_s = int(time.time())
    _entry_ts = (_now_s // 60 + 1) * 60 if _now_s % 60 >= 55 else _now_s // 60 * 60
    if not asset_tiene_1m(asset_name, _entry_ts):
        _autotrade_order_failed(asset_name, direction, 'el broker no lo tiene a 1 minuto ahora (cerrado o solo 15 min), orden no enviada')
        return
    sync_balance_mode()
    if not BALANCE_ID:
        logger.error(f'⛔ AUTOTRADE: el bróker no da la cuenta {TRADE_MODE}; orden no enviada y ronda detenida')
        _cancel_pending_signal(asset_name, direction)
        _AUTOTRADE_SIGNAL_ACTIVE = False
        _autotrade_say(f'⛔ {asset_name} {direction}: orden no enviada. El bróker no me da la cuenta {TRADE_MODE} y no uso la otra en su lugar. Detengo la ronda.')
        stop_autotrade()
        return
    result = await open_binary_option(GLOBAL_WS, active_id, direction, amount, duration=int(signal.get('minutos') or 1), signal_id=signal.get('id'))
    if not result:
        _autotrade_order_failed(asset_name, direction, 'la orden no salió (fuera de la ventana de entrada o sin precio)')
        return
    _notify_ui('on_status', 'Orden enviada, esperando confirmación del broker')

def start_engine():
    if CLAUDE_ENABLED:
        provider_info = cuenta_grace.nombre(CUENTA) if CLAUDE_PROVIDER == 'cuenta' else f'Bedrock ({AWS_REGION})' if CLAUDE_PROVIDER == 'bedrock' else f'Azure ({CLAUDE_FOUNDRY_RESOURCE})'
        logger.info(f'🤖 MOTOR CLAUDE AI ACTIVO | Modelo: {CLAUDE_MODEL_ID} | Provider: {provider_info}')
    load_risk_state()
    asyncio.run(main_async())