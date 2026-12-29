import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import family as f
import management as m


class Family(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        loc=patch.object(m,'DATA',Path(tmp.name))
        loc.start()
        self.addCleanup(loc.stop)
        self.entity='media_player.demo'
        self.access=dict(todo='todo.demo',calendar='calendar.demo',ops=list(f.OPS))
        m.save({'access':self.access,'devices':{self.entity:{'grant':'example'}}})
        f.DRAFTS.clear()
        f.AUDIT.clear()

    def call(self,op,**args):
        return f.rpc('Bearer example',dict(method='tools/call',params=dict(name=op,arguments=args)))

    @patch('family.service')
    def test_denied(self,service):
        with self.assertRaises(PermissionError):
            f.rpc('',{})
        self.assertTrue(self.call('confirm_event')['isError'])
        self.assertTrue(self.call('shopping_add',entity_id='todo.other',item='Test')['isError'])
        f.panel(self.entity,'permissions',dict(ops=[]))
        self.assertTrue(self.call('shopping_list')['isError'])
        service.assert_not_called()

    @patch('family.service')
    def test_shopping(self,service):
        service.return_value={'items':[{'summary':'Tea','uid':'uid'}]}
        self.call('shopping_add',item=' tea ')
        self.assertEqual(service.call_count,1)
        self.call('shopping_done',item='Tea')
        service.assert_called_with('todo/update_item','todo.demo',item='uid',status='completed')
        self.call('shopping_add',item='Milk')
        service.assert_called_with('todo/add_item','todo.demo',item='Milk')

    @patch('family.now',return_value=dt.datetime(2030,1,1,tzinfo=dt.timezone.utc))
    @patch('family.service')
    def test_calendar(self,service,now):
        service.return_value={'events':[dict(summary='Test',description='private')]}
        self.assertNotIn('private',str(self.call('calendar_read')))
        self.assertTrue(self.call('calendar_read',start='2030-01-01',end='2030-02-01')['isError'])
        self.call('calendar_draft',title='Test',start='2099-01-01T10:00',end='2099-01-01T11:00')
        self.assertEqual(service.call_count,1)
        d=f.DRAFTS[self.entity]
        with self.assertRaises(ValueError):
            f.panel(self.entity,'confirm_event',dict(id='other'))
        f.panel(self.entity,'confirm_event',d)
        with self.assertRaises(ValueError):
            f.panel(self.entity,'confirm_event',d)
        self.assertEqual(service.call_count,2)
        self.assertEqual(service.call_args.args,('calendar/create_event','calendar.demo'))
