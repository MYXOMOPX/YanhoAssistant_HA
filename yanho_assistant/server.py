import json
import management
import os
from http.client import HTTPConnection, HTTPException
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


def link(url, label, fragment=''):
    try:
        u = urlsplit(url or '')
        if (u.scheme not in ('http', 'https') or not u.hostname or
                u.username is not None or u.query or u.fragment or
                '\\' in url or u.port == 0):
            return ''
    except ValueError:
        return ''
    return f'<a target="_blank" rel="noopener noreferrer" href="{escape(url + fragment)}">{label} ↗</a>'


def native(defaults, station=None):
    word = ((station or {}).get('wakeword') or '').strip() or defaults['wakeword']
    return word.strip().casefold() == 'алиса'


def settings(defaults, station=None):
    rows = []
    for key, label in [('wakeword','Обращение'), ('ai_profile','Профиль ИИ'), ('sound','Сигнал')]:
        if key == 'sound' and native(defaults, station):
            continue
        value = ((station or {}).get(key) or '').strip()
        origin = '' if station is None else ('своё' if value else 'общее')
        rows.append(f'{label} · <strong>{escape(value or defaults[key])}</strong> <small>{origin}</small>')
    return '<br>'.join(rows)


def discover():
    token = os.environ.get('SUPERVISOR_TOKEN')
    if not token:
        return None
    conn = HTTPConnection('supervisor', timeout=5)
    try:
        conn.request('GET', '/core/api/states', headers={'Authorization': 'Bearer ' + token})
        response = conn.getresponse()
        if response.status != 200:
            return None
        states = json.load(response)
        if not isinstance(states, list):
            return None
        return {e['entity_id']: (e['attributes'].get('friendly_name') or e['entity_id'], e['state'])
                for e in states if e['entity_id'].startswith('media_player.')}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None
    finally:
        conn.close()


def profiles(stations, live):
    result = []
    used = set()
    for profile in stations:
        entity = profile.get('entity_id')
        if not entity:
            matches = [eid for eid, (name, _) in live.items()
                       if eid.startswith('media_player.yandex_station') and name == profile['name']]
            entity = matches[0] if len(matches) == 1 else None
        used.add(entity)
        result.append(dict(profile, entity_id=entity, state=live.get(entity, (None, None))[1]))
    for eid, (name, state) in sorted(live.items()):
        if eid not in used and eid.startswith('media_player.yandex_station'):
            result.append(dict(name=name, entity_id=eid, state=state))
    return result


STATES = {'playing': 'Играет', 'paused': 'Пауза', 'idle': 'Ожидание',
          'off': 'Выключена', 'unavailable': 'Недоступна', 'unknown': 'Неизвестно'}


def controls(entity, profile, paired=False):
    if not entity:
        return ''
    fields = {k:profile.get(k,'') for k in ('wakeword','ai_profile')}
    label = 'Общие настройки' if entity=='defaults' else 'Настроить профиль'
    bridge = '<button data-action="people">Пользователи</button>' if entity=='defaults' else ('<button data-action="info">Управление Bridge</button>' if paired else '') + '<button data-action="pair">Привязка</button>'
    if entity=='defaults' or paired:
        bridge += '<button data-action="access">Возможности ИИ</button>'
    return f"""<div class="controls" data-id="{escape(entity)}" data-profile="{escape(json.dumps(fields))}">
    {bridge}<button data-action="profile">{label}</button><div class="editor"></div></div>"""


def render(stations, defaults, live=None, saved=None):
    saved = saved or {'devices':{}, 'defaults':{}}
    defaults = {**defaults, **saved['defaults']}
    page = """<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>YanhoAssistant</title><style>
    body{background:#101820;color:#eef6fa;font:17px/1.5 system-ui;margin:5vh auto;padding:0 5%;max-width:820px}
    section{background:#1b2b37;border-radius:20px;padding:24px;margin:18px 0}
    h2{margin:0}p{color:#bbceda}a,button{display:inline-block;background:#93ecd6;color:#102927;
    padding:10px 16px;border:0;border-radius:12px;margin:5px;font:inherit;cursor:pointer;text-decoration:none}
    </style><h1>YanhoAssistant</h1><p>Выберите колонку, чтобы управлять ChatGPT и настройками Bridge.</p>"""
    page += f'<article><h2>Общие настройки</h2><p>{settings(defaults)}</p></article>'
    page += controls('defaults', defaults)
    page += '<script defer src="./panel.js"></script><style>button{cursor:pointer} button:disabled{opacity:.55}label{display:block;margin:12px 0}input,select{box-sizing:border-box;width:100%;font:inherit;color:inherit;background:#101820;border:1px solid #59978c;padding:10px;border-radius:8px}small{color:#93ecd6}.editor{overflow-wrap:anywhere}</style>'
    if live is None:
        page += '<p>Статусы Home Assistant недоступны. Показаны сохранённые профили.</p>'
    stations = profiles(stations, live or {})
    if not stations:
        page += '<p>Колонки пока не найдены. Проверьте интеграцию Яндекса или добавьте профиль вручную.</p>'
    page += '<p><a href="./">Обновить состояния</a></p>'
    for s in stations:
        entry = saved['devices'].get(s.get('entity_id'), {})
        s.update(entry.get('profile', {}))
        bridge = s.get('bridge')
        links = link(bridge, 'ChatGPT', '#account') + link(bridge, 'Правила', '#routing')
        if not native(defaults, s):
            links += link(s.get('trainer'), 'Обучение слова')
        page += f"""<section><h2>{escape(s['name'])}</h2>
        <p>Home Assistant · {escape(STATES.get(s['state'], s['state'] or 'Нет данных'))}</p>
        <p>{settings(defaults, s)}</p>
        {links}{controls(s.get('entity_id'), s, 'peer' in entry)}</section>"""
    if all(native(defaults, s) for s in stations):
        return page + '</html>'
    return page + """<button id="play">Послушать Classic</button>
    <p>Предпросмотр в браузере. На колонку звук пока не передаётся.</p>
    <script>
    let ctx;
    document.getElementById('play').onclick=async()=>{
      ctx ??= new AudioContext();
      await ctx.resume();
      for(const [delay,hz] of [[0,620],[0.085,930]]){
        const t=ctx.currentTime+delay, osc=ctx.createOscillator(), gain=ctx.createGain();
        osc.frequency.value=hz;
        gain.gain.setValueAtTime(0,t);
        gain.gain.linearRampToValueAtTime(0.13,t+0.009);
        gain.gain.exponentialRampToValueAtTime(0.0001,t+0.18);
        osc.connect(gain).connect(ctx.destination);
        osc.start(t);osc.stop(t+0.19);
      }
    };
    </script></html>"""


class Panel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, value, status=200, mime='application/json'):
        body = value if isinstance(value,bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if (self.client_address[0] != '172.30.32.2' or self.path != '/manage'
                or self.headers.get('X-Yanho') != 'panel'
                or self.headers.get_content_type() != 'application/json'):
            return self.send_error(403)
        try:
            n = int(self.headers['Content-Length'])
            if not 0 < n <= 16384:
                return self.send_error(413)
            result = management.handle(json.loads(self.rfile.read(n)))
        except ValueError as exc:
            message = str(exc)
            return self.send_data({'error':message if message[:1] and 'А' <= message[0] <= 'Я' else 'Проверьте введённые данные'},400)
        except Exception:
            return self.send_data({'error':'Нет связи с модулем колонки. Проверьте подключение.'},502)
        self.send_data(result)

    def do_GET(self):
        if self.client_address[0] != '172.30.32.2':
            return self.send_error(403)
        if self.path == '/panel.js':
            return self.send_data(Path(__file__).with_name('panel.js').read_bytes(),mime='text/javascript; charset=utf-8')
        if self.path == '/identity':
            return self.send_data({'fingerprint':management.fingerprint()})
        options = json.loads(Path('/data/options.json').read_text(encoding='utf8'))
        body = render(options['stations'], options['defaults'], discover(), management.read()).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    import threading
    import family
    os.umask(0o077)
    threading.Thread(target=family.serve, daemon=True).start()
    threading.Thread(target=management.listen, daemon=True).start()
    ThreadingHTTPServer(('', 8099), Panel).serve_forever()
