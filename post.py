#!/usr/bin/env python3
"""Ассистент канала «Мини игры»: сам постит советы, викторины, новые игры и ведёт каталог.
Запуск: python post.py auto | tip | quiz | game | poll | catalog   (DRY_RUN=1 — только показать)"""
import json, os, sys, random, datetime, urllib.request, urllib.parse, uuid

ROOT = os.path.dirname(os.path.abspath(__file__))
D = lambda n: os.path.join(ROOT, 'data', n)
TZ = datetime.timezone(datetime.timedelta(hours=5))  # Душанбе
GARAGE = 'https://t.me/shukur_garage_game_bot/Garage'
CHANNEL_LINK = 'https://t.me/games_2026_new'


def load(n):
    with open(D(n), encoding='utf8') as f:
        return json.load(f)


def save(n, obj):
    with open(D(n), 'w', encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


class Tg:
    def __init__(self, token, chat, dry):
        self.token, self.chat, self.dry = token, chat, dry

    def call(self, method, params=None, files=None):
        if self.dry:
            print('[DRY]', method, json.dumps(params, ensure_ascii=False)[:600], 'files=%s' % list(files or {}))
            return {'ok': True, 'result': {'message_id': 0}}
        url = 'https://api.telegram.org/bot%s/%s' % (self.token, method)
        if files:
            b = uuid.uuid4().hex
            body = b''
            for k, v in (params or {}).items():
                body += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode('utf8')
            for k, path in files.items():
                with open(path, 'rb') as f:
                    data = f.read()
                body += ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\nContent-Type: image/png\r\n\r\n' % (b, k, os.path.basename(path))).encode() + data + b'\r\n'
            body += ('--%s--\r\n' % b).encode()
            req = urllib.request.Request(url, body, {'Content-Type': 'multipart/form-data; boundary=' + b})
        else:
            req = urllib.request.Request(url, json.dumps(params, ensure_ascii=False).encode('utf8'), {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read().decode('utf8'))
        if not res.get('ok'):
            raise RuntimeError(res)
        return res


def pick_unseen(items, seen):
    left = [i for i in range(len(items)) if i not in seen]
    if not left:
        seen.clear()
        left = list(range(len(items)))
    i = random.choice(left)
    seen.append(i)
    return i


def fit(s, n):
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


def post_tip(tg, st):
    tips = load('tips.json')
    t = tips[pick_unseen(tips, st['sent_tips'])]
    text = '🔧 Совет Мухи\n\n%s %s\n%s\n\n🎮 Ещё 300 советов и викторина в «Автомастерской»:\n%s\n\n#советы #водителю' % (t['emoji'], t['title'], t['text'], GARAGE)
    tg.call('sendMessage', {'chat_id': tg.chat, 'text': text})
    return 'tip'


def post_quiz(tg, st):
    qs = load('quiz.json')
    for _ in range(50):
        q = qs[pick_unseen(qs, st['sent_quiz'])]
        if len(q['q']) <= 300 and all(len(o) <= 100 for o in q['options']):
            break
    opts = q['options']
    tg.call('sendPoll', {
        'chat_id': tg.chat, 'question': fit(q['q'], 300), 'options': [fit(o, 100) for o in opts],
        'type': 'quiz', 'correct_option_id': q['correct'], 'is_anonymous': True,
        'explanation': fit(q['explanation'], 200)})
    tg.call('sendMessage', {'chat_id': tg.chat, 'text': '🎓 Ещё вопросы — в викторине «Автомастерской»: %s' % GARAGE})
    return 'quiz'


def due_game(st, today):
    q = load('queue.json')
    for it in q['items']:
        if it['id'] not in st['posted_games'] and it['after'] <= today:
            return it
    return None


def post_game(tg, st, item=None):
    today = datetime.datetime.now(TZ).strftime('%Y-%m-%d')
    item = item or due_game(st, today)
    if not item:
        return None
    games = load('games.json')
    g = next((x for x in games if x['id'] == item['id']), None)
    if not g or not g.get('url'):
        print('Нет ссылки у игры', item['id'], '— пропускаю (заполни url в data/games.json)')
        return None
    text = '%s\n%s\n\n#игры #новинка' % (item['text'], g['url'])
    photo = os.path.join(ROOT, item['photo']) if item.get('photo') else ''
    if photo and os.path.exists(photo):
        tg.call('sendPhoto', {'chat_id': tg.chat, 'caption': fit(text, 1024)}, {'photo': photo})
    else:
        tg.call('sendMessage', {'chat_id': tg.chat, 'text': text})
    g['status'] = 'live'
    save('games.json', games)
    st['posted_games'].append(item['id'])
    sync_catalog(tg, st, pin=False)
    return 'game:' + item['id']


def catalog_text():
    games = load('games.json')
    out = ['🎮 ВСЕ ИГРЫ КАНАЛА. Нажми на ссылку и играй!', '']
    secs = []
    for g in games:
        if g['status'] == 'live' and g['section'] not in secs:
            secs.append(g['section'])
    for s in secs:
        out.append(s)
        for g in games:
            if g['status'] == 'live' and g['section'] == s:
                out.append('%s %s: %s: %s' % (g['emoji'], g['name'], g['desc'], g['url']))
        out.append('')
    soon = [g['name'] for g in games if g['status'] == 'soon']
    out += ['🏆 В каждой игре общий рейтинг и ежедневные задания.', '📢 Новая игра выходит каждую пятницу. Включи уведомления!']
    if soon:
        out.append('Скоро: ' + ', '.join(soon))
    return '\n'.join(out)


def sync_catalog(tg, st, pin=True):
    text = catalog_text()
    mid = st.get('catalog_message_id')
    if mid:
        try:
            tg.call('editMessageText', {'chat_id': tg.chat, 'message_id': mid, 'text': text, 'disable_web_page_preview': True})
            return 'catalog-edited'
        except Exception as e:
            print('Не удалось отредактировать каталог, создаю новый:', e)
    r = tg.call('sendMessage', {'chat_id': tg.chat, 'text': text, 'disable_web_page_preview': True})
    st['catalog_message_id'] = r['result']['message_id']
    if pin:
        tg.call('pinChatMessage', {'chat_id': tg.chat, 'message_id': st['catalog_message_id'], 'disable_notification': True})
    return 'catalog-new'


def post_poll(tg, st):
    tg.call('sendPoll', {'chat_id': tg.chat, 'question': 'Какую игру выпустить следующей?',
                         'options': ['Необычный тетрис', 'Шахматы для детей', 'Слова-слияние', 'Своя идея (в комментариях)'],
                         'is_anonymous': True})
    return 'poll'


def auto(tg, st, now=None):
    now = now or datetime.datetime.now(TZ)
    today = now.strftime('%Y-%m-%d')
    if st['last_auto'] == today:
        print('Сегодня уже постили')
        return None
    wd, done = now.weekday(), None
    if now.day == 1 and st['last_month_poll'] != now.strftime('%Y-%m'):
        done = post_poll(tg, st)
        st['last_month_poll'] = now.strftime('%Y-%m')
    elif wd == 4:   # пятница
        done = post_game(tg, st) or post_tip(tg, st)
    elif wd == 2:   # среда
        done = post_quiz(tg, st)
    elif wd == 0:   # понедельник
        done = post_tip(tg, st)
    if done:
        st['last_auto'] = today
    return done


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'auto'
    token, chat = os.environ.get('BOT_TOKEN', ''), os.environ.get('CHANNEL', '@games_2026_new')
    dry = os.environ.get('DRY_RUN') == '1' or not token
    if dry:
        print('Режим пробы (токена нет или DRY_RUN=1): ничего не отправляю')
    tg, st = Tg(token, chat, dry), load('state.json')
    fn = {'tip': post_tip, 'quiz': post_quiz, 'game': post_game, 'poll': post_poll, 'catalog': sync_catalog, 'auto': auto}[cmd]
    print('Сделано:', fn(tg, st))
    if not dry:
        save('state.json', st)


if __name__ == '__main__':
    main()
