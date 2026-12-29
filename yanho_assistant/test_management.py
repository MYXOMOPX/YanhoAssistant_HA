import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import management as m


class Management(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = patch.object(m, 'DATA', Path(tmp.name))
        data.start()
        self.addCleanup(data.stop)

    def test_isolation(self):
        m.handle(dict(entity='defaults',action='profile',value={'ai_profile':'Demo'}))
        m.handle(dict(entity='media_player.demo',action='profile',value={'wakeword':'Example'}))
        self.assertEqual(m.read()['defaults'],{'ai_profile':'Demo'})
        self.assertEqual(m.read()['devices']['media_player.demo']['profile'],{'wakeword':'Example'})

    def test_reject_address_and_route(self):
        with self.assertRaises(ValueError):
            m.remote({'ip':'127.0.0.1'},'config')
        with self.assertRaises(ValueError):
            m.remote({},'../admin')

    @patch('management.remote')
    def test_duplicate_pair(self, remote):
        code='10.1.1.1/'+'a'*64
        m.handle(dict(entity='media_player.demo', action='pair', code=code))
        with self.assertRaises(ValueError):
            m.handle(dict(entity='media_player.other', action='pair', code=code))

    @patch('management.identity',return_value=('cert','key'))
    @patch('management.ssl.SSLContext')
    @patch('management.HTTPSConnection')
    def test_bad_pin_blocks_post(self, connection, context, identity):
        connection.return_value.sock.getpeercert.return_value=b'wrong'
        with self.assertRaises(ValueError):
            m.remote({'ip':'10.1.1.1','pin':'0'*64},'chatgpt/logout',{})
        connection.return_value.request.assert_not_called()

    @patch('management.fingerprint',return_value='b'*64)
    @patch('management.remote')
    def test_hint_requires_verified_peer(self, remote, fingerprint):
        peer = dict(ip='10.1.1.1', pin='a'*64)
        entity = 'media_player.demo'
        m.save({'devices':{entity:{'peer':peer}}})
        token = m.hashlib.sha256(('yanho1:'+'a'*64+':'+'b'*64).encode()).hexdigest().encode()
        m.remember_hint(token, '10.1.1.2')
        remote.side_effect = ValueError('bad pin')
        m.refresh(entity, peer)
        self.assertEqual(m.read()['devices'][entity]['peer']['ip'],'10.1.1.1')
        remote.side_effect = None
        m.refresh(entity, peer)
        self.assertEqual(m.read()['devices'][entity]['peer']['ip'],'10.1.1.2')
        self.assertEqual(remote.call_args.args[1], 'health')

    @patch('management.refresh')
    @patch('management.remote')
    def test_manual_person(self, remote, refresh):
        entity = 'media_player.demo'
        peer = {'ip':'10.1.1.1','pin':'a'*64}
        m.save({'devices':{entity:{'peer':peer}},'defaults':{}})
        value = {'name':'Тест','style':'short'}
        m.handle(dict(entity='defaults',action='save_person',value=value))
        m.handle(dict(entity=entity,action='person',value={'name':'Тест','style':'detail'}))
        remote.assert_called_once_with(peer,'person',value)
        m.handle(dict(entity='defaults',action='delete_person',value=value))
        with self.assertRaises(ValueError):
            m.handle(dict(entity=entity,action='person',value=value))
        m.handle(dict(entity=entity,action='person',value={'name':''}))
        self.assertEqual(remote.call_args.args[2]['name'],'')

    def test_invalid_person(self):
        for name in ('','<script>','x'*41):
            with self.assertRaises(ValueError):
                m.handle(dict(entity='defaults',action='save_person',value={'name':name,'style':'short'}))
