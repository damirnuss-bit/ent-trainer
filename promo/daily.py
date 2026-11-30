#!/usr/bin/env python3
"""Каждое утро: собрать 1 выпуск «Готов к ЕНТ? 5 вопросов» (RU и KK) и прислать Дамиру в тг вместе с постами Threads на день.

Запуск: LaunchAgent kz.enttrainer.daily (07:00 и при входе в систему). Если сегодня уже отправлено, ничего не делает.
  python3.12 promo/daily.py            обычный запуск
  python3.12 promo/daily.py --force    отправить ещё раз за сегодня (повторно соберёт следующий выпуск)
  python3.12 promo/daily.py --chat     узнать chat_id: сначала нажми «Старт» у своего бота
Секреты вне репозитория: ~/Movies/ent-quiz/.tg-token (токен бота, chmod 600), ~/Movies/ent-quiz/.tg-chat (chat_id).
Состояние: ~/Movies/ent-quiz/daily_state.json (какой выпуск следующий, какие дни отправлены).
"""
import datetime as dt
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

HOME = Path.home() / 'Movies/ent-quiz'
PROMO = Path(__file__).resolve().parent
QUIZ = PROMO / 'quiz'
THREADS = PROMO / 'threads'
STATE = HOME / 'daily_state.json'
PY = sys.executable
VOICE = {'ru': 'ru_RU-dmitri-medium', 'kk': 'kk_KZ-issai-high:0'}
FIRST_EP = 7  # индекс в episodes.json: выпуск 8 первый по новой схеме (обязательные, потом профильная пара)
LOW_DAYS = 3  # напомнить, когда постов Threads осталось меньше чем на столько дней


def token():
    return (HOME / '.tg-token').read_text().strip()


def tg(method, fields=None, files=None):
    """Bot API через curl: --form-string для текста, -F только для файлов"""
    cmd = ['curl', '-sS', '--max-time', '300', f'https://api.telegram.org/bot{token()}/{method}']
    for k, v in (fields or {}).items():
        cmd += ['--form-string', f'{k}={v}']
    for k, v in (files or {}).items():
        cmd += ['-F', f'{k}=@{v}']
    r = json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout or '{}')
    if not r.get('ok'):
        raise RuntimeError(f'{method}: {r.get("description")}')
    return r['result']


def chat():
    return (HOME / '.tg-chat').read_text().strip()


def send(text):
    tg('sendMessage', {'chat_id': chat(), 'text': text})


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {'next_ep': FIRST_EP, 'sent': {}}


def build(i):
    eps = json.load(open(QUIZ / 'episodes.json', encoding='utf-8'))
    if i >= len(eps):  # выпуски кончились: добираем на неделю вперёд
        subprocess.run([PY, 'pick.py', '--auto', '7'], cwd=QUIZ, check=True)
    for lang in ('ru', 'kk'):
        subprocess.run([PY, 'build.py', str(i), lang, '--piper', VOICE[lang]], cwd=QUIZ, check=True)
    return [QUIZ / 'out' / f'ep{i + 1:02d}_{lang}' for lang in ('ru', 'kk')]


def threads_for(day):
    q = json.load(open(THREADS / 'queue.json', encoding='utf-8'))
    today = [p for p in q if p['at'][:10] == day.isoformat()]
    last = max((p['at'][:10] for p in q), default=day.isoformat())
    return today, dt.date.fromisoformat(last)


def main():
    if '--chat' in sys.argv:
        ups = tg('getUpdates')
        ids = {u['message']['chat']['id']: u['message']['chat'].get('first_name', '') for u in ups if 'message' in u}
        if not ids:
            sys.exit('сообщений нет: открой своего бота в тг и нажми «Старт», потом запусти ещё раз')
        cid = list(ids)[-1]
        (HOME / '.tg-chat').write_text(str(cid))
        (HOME / '.tg-chat').chmod(0o600)
        print('chat_id сохранён для', ids[cid])
        return
    day = dt.date.today()
    st = load_state()
    if st['sent'].get(day.isoformat()) and '--force' not in sys.argv:
        print(day, 'уже отправлено')
        return
    i = st['next_ep']
    try:
        files = build(i)
    except Exception as e:  # noqa: BLE001 — любое падение сборки сообщаем в тг
        send(f'⚠️ ролик на {day:%d.%m} не собрался: {e}\nлог: ~/Movies/ent-quiz/daily.log')
        raise
    send(f'🎬 {day:%d.%m}, выпуск {i + 1}. русский и казахский, подписи к постам под видео')
    for f in files:
        cap = f.with_suffix('.txt').read_text(encoding='utf-8').split('\n\nОтветы')[0]
        tg('sendVideo', {'chat_id': chat(), 'caption': cap[:1024], 'supports_streaming': 'true'}, {'video': f.with_suffix('.mp4')})
    posts, last = threads_for(day)
    for lang, name in (('ru', 'русский'), ('kk', 'казахский')):
        mine = [p for p in posts if p['lang'] == lang]
        if mine:
            send(f'🧵 Threads, {name}: {len(mine)} поста на {day:%d.%m}, каждый отдельным сообщением')
            for p in mine:
                send(f'{p["at"][11:16]}\n\n{p["text"]}')
    left = (last - day).days
    if left < LOW_DAYS:
        send(f'📝 посты Threads есть до {last:%d.%m}. напиши Claude: «сделай посты Threads на неделю»')
    st['next_ep'] = i + 1
    st['sent'][day.isoformat()] = i + 1
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    print(day, 'отправлено: выпуск', i + 1, ', постов', len(posts))


main()
