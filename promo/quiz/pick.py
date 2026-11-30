"""Собирает выпуски «Готов к ЕНТ? 5 вопросов» из банка вопросов приложения.

python3 pick.py                 # первый запуск: выпуски из списка CURATED (руками отобранные)
python3 pick.py --auto 10       # дописать +10 выпусков: история Казахстана, мат. грамотность, затем профильная пара
                                # (пары по кругу, см. PAIRS); только короткие, без формул и без повторов (used.json)
Результат: episodes.json (выпуск N = строка N-1, уже готовые не меняются)
"""
import json, random, re, sys
from pathlib import Path

BANK = Path(__file__).resolve().parents[2] / 'ent-trainer' / 'data' / 'bank'
HERE = Path(__file__).resolve().parent
SUBJ = {'history': ('История Казахстана', 'Қазақстан тарихы'),
        'math': ('Математика', 'Математика'),
        'mathlit': ('Мат. грамотность', 'Мат. сауаттылық'),
        'biology': ('Биология', 'Биология'),
        'chemistry': ('Химия', 'Химия'),
        'physics': ('Физика', 'Физика'),
        'geography': ('География', 'География'),
        'worldhist': ('Всемирная история', 'Дүниежүзі тарихы'),
        'informatics': ('Информатика', 'Информатика'),
        'english': ('Английский язык', 'Ағылшын тілі'),
        'law': ('Основы права', 'Құқық негіздері')}
# Как на ЕНТ: сначала обязательные (история Казахстана, мат. грамотность; грамотность чтения не берём:
# там текст на 350+ знаков, в ролик не влезает), потом профильная пара. Пары идут по кругу.
# Пары «Русский язык + литература» и «Казахский язык + литература» пока не берём: вопрос про русскую грамматику
# в казахском ролике (и наоборот) выглядит странно.
MANDATORY = ['history', 'mathlit']
PAIRS = [['math', 'physics'], ['chemistry', 'biology'], ['math', 'informatics'], ['math', 'geography'],
         ['biology', 'geography'], ['chemistry', 'physics'], ['geography', 'worldhist'], ['geography', 'english'],
         ['worldhist', 'english'], ['worldhist', 'law']]
NEW_FROM = 7  # выпуски 1–7 собраны по старой схеме; с 8-го пары идут с начала списка
# порядок в ролике: от лёгкого к «ну это все знают» в конце не нужен, просто чередуем предметы
CURATED = [
    ['bio-cell-0030', 'ml-percent-0001', 'chem-general-0025', 'hist-khanate-0001', 'phys-mkt-0003'],
    ['hist-saki-0003', 'math-trig-0007', 'bio-human-0021', 'chem-organic-0034', 'phys-mech-0001'],
    ['hist-xx-0011', 'ml-units-0002', 'bio-gen-0015', 'chem-calc-0009', 'phys-optics-0012'],
    ['hist-khanate-0016', 'math-comb-0006', 'bio-human-0015', 'chem-inorg-0038', 'phys-elec-0017'],
    ['hist-colony-0008', 'math-logs-0005', 'bio-human-0005', 'chem-organic-0010', 'phys-optics-0006'],
    ['hist-indep-0002', 'ml-tariff-0001', 'bio-ecology-0010', 'chem-atom-0001', 'phys-wave-0001'],
]
GROUPS = [['history'], ['math', 'mathlit'], ['biology'], ['chemistry'], ['physics']]


def load():
    qs = {}
    for f in BANK.glob('*.json'):
        for q in json.load(open(f, encoding='utf-8')):
            qs[q['id']] = q
    return qs


def short_easy(q, maxd=1):
    if q.get('difficulty', 9) > maxd or q['type'] != 'single' or not q.get('kk') or len(q['answer']) != 1:
        return False
    r, k = q['ru'], q['kk']
    if len(r['text']) > 95 or len(k['text']) > 110:
        return False
    if max(len(o) for o in r['options'] + k['options']) > 32:
        return False
    return not re.search(r'[$\\_{}<]', r['text'] + k['text'] + ''.join(r['options'] + k['options']))


def has_formula(q):
    """формулы (H₂SO₄, log₂, 3·10⁸, √) голос читает плохо: в автоподбор не берём, только руками через say.json"""
    t = ' '.join([q['ru']['text'], q['kk']['text']] + q['ru']['options'] + q['kk']['options'])
    return bool(re.search(r'[₀-₉⁰-⁹²³¹·√]|\d[a-zA-Z]\b|\b[A-Z][a-z]?[A-Z0-9]|\b(sin|cos|log)\b', t))


def item(q, rng):
    order = list(range(len(q['options'] if 'options' in q else q['ru']['options'])))
    rng.shuffle(order)
    out = {'id': q['id'], 'subject': SUBJ[q['subject']], 'correct': order.index(q['answer'][0])}
    for lang in ('ru', 'kk'):
        out[lang] = {'text': q[lang]['text'], 'options': [q[lang]['options'][i] for i in order],
                     'explanation': q[lang].get('explanation', '')}
    return out


def main():
    qs = load()
    rng = random.Random(2027)
    used_f = HERE / 'used.json'
    used = set(json.load(open(used_f))) if used_f.exists() else set()
    ep_f = HERE / 'episodes.json'
    eps = json.load(open(ep_f, encoding='utf-8')) if ep_f.exists() else []
    if not eps:  # первый запуск: выпуски, отобранные руками
        for ids in CURATED:
            eps.append([item(qs[i], rng) for i in ids]); used.update(ids)
    rng = random.Random(len(eps) * 7919 + len(used))
    if '--auto' in sys.argv:
        n = int(sys.argv[sys.argv.index('--auto') + 1])
        # выпуск: 1 история Казахстана, 2 мат. грамотность, 3 и 4 профильная пара, 5 ещё один вопрос из пары (сложнее)
        # одна тема = один вопрос, тема не чаще раза в 3 выпуска; сначала лёгкие, потом короткие средние
        def pool(subj, d):
            return [q for q in qs.values() if q['subject'] == subj and short_easy(q, d) and not has_formula(q)]
        recent = []
        for _ in range(n):
            k = len(eps) - NEW_FROM; pair = PAIRS[k % len(PAIRS)]
            slots = [(MANDATORY[0], 1), (MANDATORY[1], 1), (pair[0], 1), (pair[1], 1), (pair[k // len(PAIRS) % 2], 2)]
            ep = []
            for subj, d in slots:
                ok = lambda q: q['id'] not in used and (q['subject'], q['topic']) not in recent[-15:]
                cand = [q for q in pool(subj, d) if ok(q) and q['difficulty'] == d] or [q for q in pool(subj, 2) if ok(q)]
                if not cand:
                    print('простые вопросы закончились:', subj); break
                q = rng.choice(cand); used.add(q['id']); recent.append((q['subject'], q['topic'])); ep.append(item(q, rng))
            if len(ep) == 5:
                eps.append(ep)
    json.dump(eps, open(HERE / 'episodes.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(sorted(used), open(used_f, 'w'), indent=0)
    print(len(eps), 'выпусков')


main()
