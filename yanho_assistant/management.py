import hashlib
import ipaddress
import json
import os
import re
import ssl
import socket
import time
import subprocess
import threading
from http.client import HTTPSConnection
from pathlib import Path

DATA = Path('/data')
LOCK = threading.RLock()
FIELDS = {'wakeword', 'sound', 'ai_profile'}
ROUTES = {'grant', 'person', 'health', 'chatgpt', 'chatgpt/start', 'chatgpt/complete', 'chatgpt/logout',
          'chatgpt/models', 'chatgpt/model', 'config', 'apply'}


def identity():
    cert, key = DATA/'client.pem', DATA/'key.pem'
    with LOCK:
        if not cert.exists():
            subprocess.run(['openssl','req','-x509','-newkey','ec','-pkeyopt',
                            'ec_paramgen_curve:prime256v1','-nodes','-days','1825',
                            '-subj','/CN=YanhoAssistant','-keyout',str(key),'-out',str(cert)],
                           check=True, stderr=subprocess.DEVNULL)
        return cert, key


def fingerprint():
    cert, _ = identity()
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()


def read():
    f = DATA/'profiles.json'
    return json.loads(f.read_text()) if f.exists() else {'devices': {}, 'defaults': {}}


def save(state):
    tmp = DATA/'profiles.tmp'
    tmp.write_text(json.dumps(state, ensure_ascii=False))
    tmp.replace(DATA/'profiles.json')


HINTS = {}


def remember_hint(data, ip):
    if not re.fullmatch(b'[0-9a-f]{64}', data):
        return
    with LOCK:
        if len(HINTS) >= 128:
            HINTS.pop(next(iter(HINTS)))
        HINTS[data.decode()] = (time.monotonic(), ip)


def listen():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(('', 12705))
        while True:
            data, addr = sock.recvfrom(65)
            remember_hint(data, addr[0])


def refresh(entity, peer):
    token = hashlib.sha256(f"yanho1:{peer['pin']}:{fingerprint()}".encode()).hexdigest()
    with LOCK:
        hint = HINTS.get(token)
    if not hint or time.monotonic()-hint[0] > 65 or hint[1] == peer['ip']:
        return
    candidate = dict(peer, ip=hint[1])
    try:
        # A hint alone cannot change a binding or replay a write.
        remote(candidate, 'health')
    except (ValueError, OSError):
        return
    with LOCK:
        state = read()
        entry = state['devices'].get(entity, {})
        if entry.get('peer') == peer:
            entry['peer'] = candidate
            save(state)
            peer.update(candidate)


def remote(peer, path, body=None):
    if path not in ROUTES:
        raise ValueError('Неизвестная команда')
    ip = ipaddress.IPv4Address(peer['ip'])
    if not any(ip in ipaddress.ip_network(n) for n in ('10.0.0.0/8','192.168.0.0/16','172.16.0.0/12')):
        raise ValueError('Нужен локальный адрес')
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname = False
    # The installer supplies the peer certificate digest through a separate trusted channel.
    ctx.verify_mode = ssl.CERT_NONE
    ctx.load_cert_chain(*identity())
    conn = HTTPSConnection(str(ip),12704,context=ctx,timeout=50)
    try:
        conn.connect()
        if hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest() != peer['pin']:
            raise ValueError('Сертификат колонки изменился. Проверьте привязку.')
        conn.request('GET' if body is None else 'POST','/'+path,
                     None if body is None else json.dumps(body),{'Content-Type':'application/json'})
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError('Bridge отклонил запрос. Проверьте вход и настройки.')
        return json.loads(r.read(2**20))
    finally:
        conn.close()


def handle(data):
    entity, action = data['entity'], data['action']
    if not re.fullmatch(r'media_player\.[a-z0-9_]+',entity) and entity != 'defaults':
        raise ValueError('Неизвестная колонка')
    if action in ('grant','permissions','access','confirm_event','reject_event'):
        import family
        return family.panel(entity,action,data.get('value',{}))
    with LOCK:
        state = read()
        entry = state['devices'].setdefault(entity,{}) if entity != 'defaults' else state
        if action == 'people':
            return {'people':state.get('people',{})}
        if action in ('save_person','delete_person') and entity=='defaults':
            person = data['value']
            name = person['name'].strip()
            if not re.fullmatch('[А-Яа-яЁёA-Za-z][А-Яа-яЁёA-Za-z -]{0,39}',name):
                raise ValueError('Укажите имя до 40 букв, можно использовать пробел и дефис')
            people = state.setdefault('people',{})
            if action=='delete_person':
                people.pop(name,None)
            else:
                if person['style'] not in ('normal','short','detail','simple'):
                    raise ValueError('Неизвестный стиль')
                people[name]=person['style']
            save(state)
            return {'people':people}
        if action == 'profile':
            profile = data['value']
            if not isinstance(profile,dict) or not all(k in FIELDS and isinstance(v,str) and len(v)<=80 for k,v in profile.items()):
                raise ValueError('Проверьте поля профиля')
            entry['defaults' if entity=='defaults' else 'profile'] = {k:v.strip() for k,v in profile.items() if v.strip()}
            save(state)
            return {'ok':True}
        if entity == 'defaults':
            raise ValueError('Выберите колонку')
        if action == 'pair':
            ip, pin = data['code'].strip().split('/',1)
            if not re.fullmatch('[a-f0-9]{64}',pin):
                raise ValueError('Неверный код привязки')
            peer = {'ip':ip,'pin':pin}
            remote(peer,'chatgpt')
            if any(k!=entity and v.get('peer',{}).get('pin')==pin for k,v in state['devices'].items()):
                raise ValueError('Эта Станция уже привязана к другой карточке')
            entry.pop('grant',None)
            entry['peer'] = peer
            save(state)
            return {'ok': True}
        peer = entry.get('peer')
        if not peer:
            raise ValueError('Сначала привяжите Bridge')
    refresh(entity, peer)
    if action=='person':
        name = data['value']['name']
        if name and name not in state.get('people',{}):
            raise ValueError('Профиль удалён')
        return remote(peer,'person',{'name':name,'style':state.get('people',{}).get(name,'normal')})
    if action=='health':
        return remote(peer,'health')
    if action=='info':
        return {'account':remote(peer,'chatgpt'),'config':remote(peer,'config')}
    if action in ('chatgpt/start','chatgpt/logout','chatgpt/models','chatgpt/model','chatgpt/complete','config','apply'):
        return remote(peer,action,data.get('value',{}))
    raise ValueError('Неизвестная команда')
