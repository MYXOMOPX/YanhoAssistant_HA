import hashlib
import ipaddress
import json
import os
import re
import ssl
import subprocess
import threading
from http.client import HTTPSConnection
from pathlib import Path

DATA = Path('/data')
LOCK = threading.RLock()
FIELDS = {'wakeword', 'sound', 'ai_profile'}
ROUTES = {'chatgpt', 'chatgpt/start', 'chatgpt/complete', 'chatgpt/logout',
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
    with LOCK:
        state = read()
        entry = state['devices'].setdefault(entity,{}) if entity != 'defaults' else state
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
            entry['peer'] = peer
            save(state)
            return {'ok': True}
        peer = entry.get('peer')
        if not peer:
            raise ValueError('Сначала привяжите Bridge')
    if action=='info':
        return {'account':remote(peer,'chatgpt'),'config':remote(peer,'config')}
    if action in ('chatgpt/start','chatgpt/logout','chatgpt/models','chatgpt/model','chatgpt/complete','config','apply'):
        return remote(peer,action,data.get('value',{}))
    raise ValueError('Неизвестная команда')
