import json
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


def render(stations, defaults):
    page = """<!doctype html><html lang="ru"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>YanhoAssistant</title><style>
    body{background:#101820;color:#eef6fa;font:17px/1.5 system-ui;margin:5vh auto;padding:0 5%;max-width:820px}
    section{background:#1b2b37;border-radius:20px;padding:24px;margin:18px 0}
    h2{margin:0}p{color:#bbceda}a,button{display:inline-block;background:#93ecd6;color:#102927;
    padding:10px 16px;border:0;border-radius:12px;margin:5px;font:inherit;cursor:pointer;text-decoration:none}
    </style><h1>YanhoAssistant</h1><p>Профили задаются в настройках аддона. Изменения на колонке выполняются в её панели.</p>"""
    page += f'<article><h2>Общие настройки</h2><p>{settings(defaults)}</p></article>'
    page += '<p>Показан план. Профиль ИИ — название без авторизации.</p>'
    for s in stations:
        bridge = s.get('bridge')
        links = link(bridge, 'ChatGPT', '#account') + link(bridge, 'Правила', '#routing')
        if not native(defaults, s):
            links += link(s.get('trainer'), 'Обучение слова')
        page += f"""<section><h2>{escape(s['name'])}</h2>
        <p>{settings(defaults, s)}</p>
        {links or 'Укажите адреса панелей в настройках аддона.'}</section>"""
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
    def do_GET(self):
        if self.client_address[0] != '172.30.32.2':
            return self.send_error(403)
        options = json.loads(Path('/data/options.json').read_text(encoding='utf8'))
        body = render(options['stations'], options['defaults']).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == '__main__':
    ThreadingHTTPServer(('', 8099), Panel).serve_forever()
