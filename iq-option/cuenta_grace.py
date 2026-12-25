import configparser
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
ARCHIVO = 'cuenta.json'
MODELOS_PRUEBA = ('us.anthropic.claude-haiku-4-5-20251001-v1:0', 'us.anthropic.claude-sonnet-5-6', 'us.anthropic.claude-opus-4-8')
SIN_VENTANA = 134217728
_ENTORNO_AJENO = re.compile('^(CLAUDECODE|CLAUDE_CODE_(ENTRYPOINT|SESSION|SSE|CHILD|EXECPATH).*|CLAUDE_AGENT_SDK.*)$')
_PIENSA_SOLO = re.compile('fable|mythos|(opus|sonnet|haiku)-5', re.IGNORECASE)

class ErrorCuenta(RuntimeError):
    pass

def leer(carpeta):
    try:
        with open(os.path.join(carpeta, ARCHIVO), 'r', encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get('tipo') in ('aws', 'claude_code') else None
    except Exception:
        return None

def nombre(cuenta):
    if not cuenta:
        return 'sin cuenta elegida'
    return f"AWS (perfil {cuenta.get('perfil')})" if cuenta.get('tipo') == 'aws' else 'Claude Code'

def _carpeta_aws():
    return os.path.join(os.path.expanduser('~'), '.aws')

def perfiles_aws():
    vistos = {}
    for archivo, variable, prefijo in (('credentials', 'AWS_SHARED_CREDENTIALS_FILE', ''), ('config', 'AWS_CONFIG_FILE', 'profile ')):
        c = configparser.RawConfigParser(strict=False)
        try:
            c.read(os.environ.get(variable) or os.path.join(_carpeta_aws(), archivo), encoding='utf-8')
        except Exception:
            continue
        for s in c.sections():
            n = s[len(prefijo):].strip() if prefijo and s.startswith(prefijo) else s
            if s.startswith(('sso-session', 'services')) or (archivo == 'config' and prefijo and (s != 'default') and (not s.startswith(prefijo))):
                continue
            p = vistos.setdefault(n, {'perfil': n, 'region': '', 'entra': False})
            claves = {k.lower() for k in c.options(s)}
            if claves & {'aws_access_key_id', 'sso_session', 'sso_start_url', 'credential_process', 'role_arn', 'login_session'}:
                p['entra'] = True
            if c.has_option(s, 'region'):
                p['region'] = c.get(s, 'region').strip()
    return [{'perfil': p['perfil'], 'region': region_util(p['region'])} for p in vistos.values() if p['entra']]

def region_util(region):
    return region if str(region or '').startswith('us-') and 'gov' not in region else 'us-east-1'

def cliente_aws(cuenta, config=None):
    import boto3
    sesion = boto3.Session(profile_name=cuenta.get('perfil') or None)
    return sesion.client('bedrock-runtime', region_name=region_util(cuenta.get('region')), config=config)

def _probar_aws(cuenta, modelo):
    from botocore.config import Config
    c = cliente_aws(cuenta, Config(read_timeout=40, connect_timeout=10, retries={'total_max_attempts': 1}))
    r = c.invoke_model(modelId=modelo, contentType='application/json', accept='application/json', body=json.dumps({'anthropic_version': 'bedrock-2023-05-31', 'max_tokens': 16, 'messages': [{'role': 'user', 'content': 'Contesta solo: OK'}]}))
    json.loads(r['body'].read())

def _exe_de(ruta):
    if ruta.lower().endswith('.exe'):
        return ruta
    exe = os.path.join(os.path.dirname(ruta), 'node_modules', '@anthropic-ai', 'claude-code', 'bin', 'claude.exe')
    return exe if os.path.isfile(exe) else ''

def buscar_claude():
    casa = os.path.expanduser('~')
    candidatos = [os.path.join(casa, '.local', 'bin', 'claude.exe'), shutil.which('claude.exe'), shutil.which('claude.cmd'), os.path.join(os.environ.get('APPDATA', ''), 'npm', 'claude.cmd'), os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet', 'Links', 'claude.exe')]
    for patron in (os.path.join(os.environ.get('APPDATA', ''), 'Claude', 'claude-code', '*', 'claude.exe'), os.path.join(casa, '.vscode', 'extensions', 'anthropic.claude-code-*', 'resources', 'native-binary', 'claude.exe')):
        candidatos += sorted(glob.glob(patron), key=os.path.getmtime, reverse=True)
    for c in candidatos:
        if c and os.path.isfile(c):
            e = _exe_de(c)
            if e:
                return os.path.abspath(e)
    return ''
_OTRO_PROVEEDOR = re.compile('^(CLAUDE_CODE_USE_|ANTHROPIC_|AWS_|CLAUDE_CODE_PROVIDER_|CLAUDE_CODE_SIMPLE)')

def _entorno(solo_claude=False):
    env = {k: v for k, v in os.environ.items() if not _ENTORNO_AJENO.match(k.upper())}
    env['CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC'] = '1'
    env['DISABLE_AUTOUPDATER'] = '1'
    if solo_claude:
        return {k: v for k, v in env.items() if not _OTRO_PROVEEDOR.match(k.upper())}
    try:
        for k, v in (_ajustes_claude(env).get('env') or {}).items():
            if re.match('^(CLAUDE_CODE_USE_|CLAUDE_CODE_SKIP_|CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_|AWS_|CLOUD_ML_|VERTEX_)', k):
                env[k] = str(v)
    except Exception:
        pass
    return env

def _ajustes_claude(env):
    base = env.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude')
    try:
        with open(os.path.join(base, 'settings.json'), 'r', encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def _ajustes_de_cuenta(env, solo_claude):
    d = {'showThinkingSummaries': True}
    if not solo_claude:
        d.update({k: v for k, v in _ajustes_claude(env).items() if k in ('apiKeyHelper', 'awsAuthRefresh', 'awsCredentialExport') and v})
    return json.dumps(d)

def estado_claude(ruta):
    con_plan = _estado(ruta, True)
    return con_plan if con_plan['iniciada'] and con_plan['por'] == 'claude.ai' else _estado(ruta, False)

def _estado(ruta, solo_claude):
    try:
        r = subprocess.run([ruta, 'auth', 'status', '--json'], capture_output=True, timeout=40, env=_entorno(solo_claude), creationflags=SIN_VENTANA, stdin=subprocess.DEVNULL)
        d = json.loads(r.stdout.decode('utf-8', 'replace'))
    except Exception as e:
        return {'iniciada': False, 'por': '', 'plan': '', 'solo_claude': solo_claude, 'error': f'{type(e).__name__}: {str(e)[:120]}'}
    tercero = d.get('authMethod') == 'third_party'
    return {'iniciada': bool(d.get('loggedIn')), 'por': str(d.get('apiProvider') or '') if tercero else str(d.get('authMethod') or ''), 'plan': str(d.get('subscriptionType') or ''), 'solo_claude': solo_claude}

def modelo_claude_code(modelo, por_bedrock):
    if por_bedrock:
        return modelo
    return re.sub('-v\\d+(:\\d+)?$', '', re.sub('^([a-z]+\\.)?anthropic\\.', '', modelo))

def _matar(p):
    try:
        subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True, creationflags=SIN_VENTANA, timeout=15)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass

def _motivo(texto):
    t = str(texto or '').strip()
    b = t.lower()
    if 'hit your' in b or 'usage limit' in b or 'limit reached' in b:
        return (f'tu plan de Claude llegó a su límite de uso ({t[:140]})', False)
    if '/login' in b or 'not logged in' in b or 'authenticat' in b or ('login expired' in b) or ('oauth' in b):
        return ('Claude Code no tiene la sesión iniciada: ábrelo e inicia sesión', False)
    if 'credit balance' in b or 'billing' in b:
        return (f'la cuenta de Claude no tiene saldo ({t[:140]})', False)
    if 'model' in b and ('not exist' in b or 'not have access' in b or 'not found' in b or ('not available' in b)):
        return (f'esa cuenta no tiene ese modelo ({t[:140]})', False)
    return (t[:240] or 'Claude Code no contestó', True)

class ClienteClaudeCode:

    def __init__(self, ruta, registro=None, espera=240.0):
        self.ruta = ruta if ruta and os.path.isfile(ruta) else buscar_claude()
        self.registro, self.espera = (registro, espera)
        self._estado = None
        self._candado = threading.Lock()

    def _nota(self, texto):
        if self.registro:
            self.registro(texto)

    def estado(self):
        with self._candado:
            if self._estado is None:
                e = estado_claude(self.ruta)
                if not e['iniciada']:
                    raise ErrorCuenta('Claude Code no tiene la sesión iniciada: ábrelo e inicia sesión')
                self._estado = e
        return self._estado

    @staticmethod
    def _contenido(mensajes):

        def partes(c):
            return [{'type': 'text', 'text': c}] if isinstance(c, str) else [x for x in c or [] if isinstance(x, dict)]
        mensajes = [m for m in mensajes if partes(m.get('content'))]
        if not mensajes:
            return []
        previos = []
        for m in mensajes[:-1]:
            t = '\n'.join((x.get('text', '') for x in partes(m.get('content')) if x.get('type') == 'text')).strip()
            if t:
                previos.append(('TÚ (Grace): ' if m.get('role') == 'assistant' else 'USUARIO: ') + t)
        sale = []
        if previos:
            sale.append({'type': 'text', 'text': '[CONVERSACIÓN HASTA AHORA]\n' + '\n\n'.join(previos) + '\n\n[MENSAJE DE AHORA: contesta a esto]'})
        for x in partes(mensajes[-1].get('content')):
            if x.get('type') == 'text' and (x.get('text') or '').strip():
                sale.append({'type': 'text', 'text': x['text']})
            elif x.get('type') == 'image':
                s = x.get('source') or {}
                sale.append({'type': 'image', 'source': {'type': 'base64', 'media_type': s.get('media_type', 'image/png'), 'data': s.get('data', '')}})
        return sale

    def preguntar(self, modelo, sistema, mensajes, esfuerzo='', pensar=True):
        if not self.ruta:
            raise ErrorCuenta('no encuentro Claude Code en esta PC')
        estado = self.estado()
        contenido = self._contenido(mensajes)
        carpeta = tempfile.mkdtemp(prefix='grace_cc_')
        try:
            guia = os.path.join(carpeta, 'guia.txt')
            with open(guia, 'w', encoding='utf-8') as f:
                f.write(sistema or 'Contesta en español.')
            orden = [self.ruta, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--model', modelo_claude_code(modelo, estado['por'] == 'bedrock'), '--system-prompt-file', guia, '--tools', '', '--setting-sources', '', '--settings', _ajustes_de_cuenta(_entorno(estado['solo_claude']), estado['solo_claude']), '--strict-mcp-config', '--no-session-persistence']
            if esfuerzo:
                orden += ['--effort', esfuerzo]
            env = _entorno(estado['solo_claude'])
            if not pensar:
                env['MAX_THINKING_TOKENS'] = '0'
            return self._correr(orden, env, carpeta, contenido)
        finally:
            shutil.rmtree(carpeta, ignore_errors=True)

    def _correr(self, orden, env, carpeta, contenido):
        t0 = time.time()
        p = subprocess.Popen(orden, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=carpeta, env=env, creationflags=SIN_VENTANA)
        errores, vencida = ([], [])
        lector = threading.Thread(target=lambda: errores.append(p.stderr.read()), daemon=True)
        lector.start()

        def vence():
            vencida.append(True)
            _matar(p)
        reloj = threading.Timer(self.espera, vence)
        reloj.daemon = True
        reloj.start()
        final, pensado = (None, [])
        try:
            try:
                p.stdin.write((json.dumps({'type': 'user', 'message': {'role': 'user', 'content': contenido}}) + '\n').encode('utf-8'))
                p.stdin.close()
            except OSError:
                pass
            for linea in p.stdout:
                try:
                    d = json.loads(linea.decode('utf-8', 'replace'))
                except ValueError:
                    continue
                if d.get('type') == 'assistant':
                    for b in (d.get('message') or {}).get('content') or []:
                        if b.get('type') == 'thinking' and b.get('thinking'):
                            pensado.append(b['thinking'])
                elif d.get('type') == 'result':
                    final = d
            p.wait(20)
        finally:
            reloj.cancel()
            if p.poll() is None:
                _matar(p)
        lector.join(3)
        if vencida:
            raise RuntimeError(f'Claude Code no contestó en {self.espera:.0f} segundos')
        texto = str((final or {}).get('result') or '').strip()
        if final is None or final.get('is_error') or (not texto):
            crudo = texto or ' '.join((str(x) for x in (final or {}).get('errors') or [])) or b''.join(errores).decode('utf-8', 'replace')
            mensaje, repetir = _motivo(crudo)
            raise (RuntimeError if repetir else ErrorCuenta)(mensaje)
        return {'texto': texto, 'pensado': ' '.join(' '.join(pensado).split()), 'segundos': time.time() - t0, 'tokens': (final.get('usage') or {}).get('output_tokens')}

    def crear(self, modelo, sistema, mensajes, think, pensar_activo, elegido, de_fabrica):
        solo = bool(_PIENSA_SOLO.search(modelo))
        pide = bool(think) and pensar_activo and (not solo)
        esfuerzo = elegido or de_fabrica if pide else elegido if solo else ''
        fallo = None
        for intento in (1, 2):
            try:
                r = self.preguntar(modelo, sistema, mensajes, esfuerzo, pensar=pide or solo)
                self._nota(f"🧠 {modelo} por Claude Code respondió en {r['segundos']:.1f}s" + (f' (esfuerzo {esfuerzo})' if esfuerzo else '') + f", {r['tokens']} tokens")
                return (r, esfuerzo)
            except ErrorCuenta as e:
                self._estado = None
                self._nota(f'⚠️ Claude Code: {e}')
                raise
            except Exception as e:
                fallo = e
                self._nota(f'⚠️ Claude Code, intento {intento}: {type(e).__name__}: {str(e)[:200]}')
                if 'no contestó en' in str(e):
                    break
                time.sleep(2)
        raise fallo

def listar():
    ruta = buscar_claude()
    return {'aws': perfiles_aws(), 'claude': dict(estado_claude(ruta), ruta=ruta) if ruta else None}

def _motivo_aws(e):
    codigo = ((getattr(e, 'response', None) or {}).get('Error') or {}).get('Code', '')
    n, t = (type(e).__name__, str(e))
    if codigo in ('UnrecognizedClientException', 'InvalidSignatureException', 'InvalidClientTokenId', 'ExpiredTokenException') or 'Token' in n or 'SSO' in n:
        return 'AWS no aceptó ese perfil: las claves no valen o la sesión venció.'
    if codigo in ('AccessDeniedException', 'AccessDenied'):
        return 'Ese perfil entra a AWS, pero no tiene permiso para usar Claude (Bedrock).'
    if codigo in ('ThrottlingException', 'ServiceQuotaExceededException'):
        return 'Esa cuenta de AWS no tiene cupo para Claude en este momento.'
    if codigo in ('ResourceNotFoundException', 'ValidationException'):
        return 'Esa cuenta de AWS no tiene activados los modelos de Claude.'
    if 'Credentials' in n or 'Profile' in n:
        return 'No pude leer las claves de ese perfil de AWS.'
    if 'Connect' in n or 'Timeout' in n:
        return 'No hay conexión con AWS. Revisa el internet.'
    return f'AWS contestó con un error: {t[:120]}'

def _sin_ese_modelo(e):
    codigo = ((getattr(e, 'response', None) or {}).get('Error') or {}).get('Code', '')
    return codigo in ('AccessDeniedException', 'ResourceNotFoundException', 'ValidationException') or 'no tiene ese modelo' in str(e)

def probar(cuenta):
    t0, m = (time.time(), '')
    for modelo in MODELOS_PRUEBA:
        try:
            if cuenta.get('tipo') == 'aws':
                _probar_aws(cuenta, modelo)
            else:
                ClienteClaudeCode(cuenta.get('ruta'), espera=70).preguntar(modelo, 'Contesta en español.', [{'role': 'user', 'content': 'Contesta solo: OK'}], pensar=False)
            return {'ok': True, 'motivo': '', 'segundos': round(time.time() - t0, 1)}
        except Exception as e:
            m = m or (str(e) if isinstance(e, ErrorCuenta) or cuenta.get('tipo') != 'aws' else _motivo_aws(e))
            if not _sin_ese_modelo(e) or time.time() - t0 > 60:
                break
    m = m[:1].upper() + m[1:]
    return {'ok': False, 'motivo': m if m.endswith(('.', ')')) else m + '.', 'segundos': round(time.time() - t0, 1)}

def _escribir(ruta, dato):
    with open(ruta + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(dato, f, ensure_ascii=False)
    os.replace(ruta + '.tmp', ruta)

def atender(argumentos):
    try:
        if len(argumentos) >= 2 and argumentos[0] == '--cuentas':
            _escribir(argumentos[1], listar())
            return True
        if len(argumentos) >= 3 and argumentos[0] == '--probar-cuenta':
            with open(argumentos[1], 'r', encoding='utf-8-sig') as f:
                cuenta = json.load(f)
            _escribir(argumentos[2], probar(cuenta))
            return True
    except Exception as e:
        try:
            _escribir(argumentos[-1], {'ok': False, 'motivo': f'{type(e).__name__}: {str(e)[:160]}'})
        except Exception:
            pass
        return True
    return False
if __name__ == '__main__':
    if not atender(sys.argv[1:]):
        print(json.dumps(listar(), ensure_ascii=False, indent=1))