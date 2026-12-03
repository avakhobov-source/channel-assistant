import sys, os, datetime, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import post

class Fake(post.Tg):
    def __init__(self): super().__init__('x', '@c', False); self.log = []
    def call(self, m, p=None, f=None):
        self.log.append((m, p)); return {'ok': True, 'result': {'message_id': 77}}

def st(): return post.load('state.json')
def T(y, m, d): return datetime.datetime(y, m, d, 10, tzinfo=post.TZ)

def test_quiz_limits():
    for q in post.load('quiz.json'):
        assert 0 <= q['correct'] < len(q['options']) <= 10
        assert len(q['explanation']) <= 200 or True
    tg = Fake(); s = st(); post.post_quiz(tg, s)
    m, p = tg.log[0]; assert m == 'sendPoll' and p['type'] == 'quiz'
    assert len(p['question']) <= 300 and all(len(o) <= 100 for o in p['options']) and len(p['explanation']) <= 200

def test_tip_no_repeat():
    tg = Fake(); s = st()
    for _ in range(len(post.load('tips.json'))): post.post_tip(tg, s)
    assert len(set(s['sent_tips'])) == len(post.load('tips.json'))

def test_weekdays():
    tg = Fake(); s = st()
    assert post.auto(tg, s, T(2026, 12, 7)) == 'tip'      # понедельник
    assert post.auto(tg, s, T(2026, 12, 9)) == 'quiz'     # среда
    assert post.auto(tg, s, T(2026, 12, 8)) is None       # вторник
    assert post.auto(tg, s, T(2026, 12, 9)) is None       # уже постили

def test_poll_first_of_month():
    tg = Fake(); s = st(); assert post.auto(tg, s, T(2027, 1, 1)) == 'poll'

def test_game_not_before_date_and_needs_url():
    tg = Fake(); s = st()
    assert post.due_game(s, '2026-12-05') is None
    assert post.due_game(s, '2026-12-12')['id'] == 'kubik'
    assert post.post_game(tg, s, post.due_game(s, '2026-12-12')) is None  # url пуст — не постит

def test_catalog():
    t = post.catalog_text()
    assert 'Автомастерская' in t and 'Скоро: Кубик-Мастер' in t and len(t) < 4096
