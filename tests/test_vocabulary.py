from datetime import datetime
import json
import threading
from unittest import TestCase
from unittest.mock import Mock

from feedback import Problem
import north
from progress_sync import project
from vocabulary import practice

WORDS = 'abundance capital capable capacity edition date data baggage economy abuse'.split()


def result(**fields):
    return {'message':{'content':json.dumps(fields)}}


class TestVocabulary(TestCase):
    def setUp(self):
        self.lock = threading.Lock()
        self.call = Mock()
        self.tags = {'models':[{'name':'qwen3:8b'}]}

    def request(self, **kwargs):
        obj = dict(words=WORDS, mode='start', engine='offline', level='independent', topic='Auto')
        obj.update(kwargs)
        return practice(obj, self.call, self.lock)

    def test_offline_groups_and_prompt_sequence(self):
        one = self.request()
        self.assertEqual(set(one['words']),set('capital capacity date baggage economy'.split()))
        two = self.request(words=[w for w in WORDS if w not in one['words']])
        self.assertEqual(two['topic'],'Technology')
        self.assertEqual(len(two['words']),5)
        line = dict(question=one['question'],answer='Stockholm.')
        for count in range(1,8):
            r = self.request(**one,mode='next',dialogue=[line]*count)
            self.assertEqual(r['question'].count('?'),1)
        self.call.assert_not_called()

    def test_only_learners_exact_words_count(self):
        rows = self.request(words=['date','data','abuse','capacity'],scene='test',mode='review',
                            dialogue=[dict(question='What date and capacity?',answer='December 24th. DATA misuse.'),
                                      dict(question='More?',answer='At full capacity. Databases!')])['rows']
        self.assertEqual([r['status'] for r in rows],['missed','used','missed','used'])
        self.assertTrue(rows[3]['prompted'])
        self.assertFalse(rows[1]['prompted'])

    def test_ai_selects_unique_words_and_gives_hints(self):
        self.call.side_effect = [self.tags, result(scene='At work',question='What do you do? And why?',
            **{f'word{i}':'data' for i in range(5)}),result(**{f'hint{i}':'提示' for i in range(5)})]
        r = self.request(level='guided',engine='auto')
        self.assertEqual(r['question'],'What do you do?')
        self.assertEqual(len(set(r['words'])),5)
        self.assertEqual(len(r['hints']),5)
        self.assertEqual(r['engine'],'qwen3:8b')

    def test_context_and_grades(self):
        context = dict(words=['data','date'],scene='Discussion',engine='auto',
                       dialogue=[dict(question='Why?',answer='Data matters.')])
        self.call.side_effect = [self.tags,result(question='What about tomorrow?'),
                                 self.tags,result(grade0='natural',note0='natural',feedback='Keep going.')]
        self.request(mode='next',**context)
        payload = self.call.call_args.args[1]
        self.assertFalse(payload['think'])
        self.assertEqual(json.loads(payload['messages'][-1]['content'])['unused'],['date'])
        report = self.request(mode='review',**context)
        self.assertEqual([r['status'] for r in report['rows']],['natural','missed'])

    def test_invalid_input_model_and_recovery(self):
        for args in [dict(words=[]),dict(words=['<a>']),dict(words=['hi']*31),
                     dict(engine='other'),dict(level='guided')]:
            with self.assertRaises(Problem):
                self.request(**args)
        self.call.side_effect = [self.tags,result(question='missing scene'),dict(models=[])]
        for _ in range(2):
            with self.assertRaises(Problem):
                self.request(engine='auto')
            self.assertFalse(self.lock.locked())
        with self.lock:
            with self.assertRaises(Problem):
                self.request(engine='auto')
            self.request()

    def test_private_conversations_not_shared(self):
        data = dict(vocabulary=dict(input='SECRET',round=dict(draft='SECRET')))
        self.assertFalse(project(data))
        self.assertNotIn('SECRET',north.summary(data,datetime.now()))
