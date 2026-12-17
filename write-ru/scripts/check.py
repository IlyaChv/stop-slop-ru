#!/usr/bin/env python3
"""Считает лексические маркеры в русском тексте по каталогу скилла.

Скрипт делает ту часть работы, которую модель делает плохо: считает.
Он находит фразы из каталога, считает плотность на тысячу знаков,
смотрит распределение по абзацам и контрпризнаки. Он не видит
нанизывание падежей, спрятанного деятеля, ложную субъектность и ритм
смысла: это остаётся модели. Код, ссылки, цитаты Markdown и пути по
интерфейсу в подсчёт не входят: это не текст автора.

Использование:
    python check.py текст.md
    python check.py текст.md --domain legal
    python check.py текст.md --json
    python check.py правка.md --diff исходник.md
    cat текст.md | python check.py -

Каталог берётся из ../references/markers.md (ревьюер) или
../references/stop-words.md (писатель), смотря какой лежит рядом.
Только стандартная библиотека.
"""

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

WEIGHTS = ("Высокий", "Средний", "Низкий")

# Секции, где первая колонка таблицы это фраза, а не описание.
TABLE_PHRASE_SECTIONS = {
    "Канцелярит",
    "Пассив и безличные обороты",
    "Ложная субъектность",
    "Translationese",
    "Бизнес-жаргон",
    "Канцелярит инструкций",
}

# Секции с перечнем слов через запятую.
COMMA_LIST_SECTIONS = {
    "Отглагольные существительные",
    "Оценочные слова без факта",
    "Усилители и наречия",
    "Усилители",
    "Ложная субъектность",
    "Мёртвые метафоры",
}

# Секции, где пункты в кавычках это примеры конструкции, а не фразы для поиска:
# дословно они в чужом тексте не встретятся. Эти секции досчитывает модель.
EXAMPLE_SECTIONS = {
    "Нанизывание родительных падежей",
    "Нагромождение причастий и деепричастий",
    "Драматическая рубка",
    "Грамотность",
    "Модальные оговорки",
}

# Вес секций для каталога без заголовков веса (stop-words.md писателя).
WRITER_SECTION_WEIGHTS = {
    "Артефакты диалога": "Высокий",
    "Типографика": "Высокий",
    "Заполнители": "Высокий",
    "Значимость без содержания": "Высокий",
    "Меризм": "Высокий",
    "Мета-комментарии": "Средний",
}

# Что отключает профиль домена. Ключи это названия секций каталога.
DOMAIN_DISABLE = {
    "full": set(),
    "post": set(),
    "tech": {"Ритм", "Правило трёх", "Композиция", "Лексика в заголовках"},
    "science": {
        "Канцелярит инструкций",
        "Модальные оговорки",
        "Пассив и безличные обороты",
        "Отглагольные существительные",
        "Обтекаемые атрибуции",
        "Рассказчик со стороны",
        "Ритм",
        "Композиция",
    },
    # В договоре определённые термины пишут с прописной: «Описание Услуг», «Соглашение».
    "legal": {"Канцелярит инструкций", "Модальные оговорки", "Пассив и безличные обороты", "Ритм", "Правило трёх", "Композиция", "Заголовки С Больших Букв"},
}

# Ритм живых текстов по жанру, медианы корпуса 2026-12-17 (37 живых и 59 машинных текстов).
# Общей нормы нет: в лендинге живые фразы так же коротки, как у машины, а в письме
# вдвое длиннее. Выборки по 5–16 текстов на жанр, у юридических два текста:
# это ориентир, а не порог. Таблица та же, что в write-ru/references/technique.md.
RHYTHM_NORMS = {
    "post": "у живых авторов в статьях и постах 13–16 слов, абзацев из одной фразы до 15%",
    "full": "у живых авторов в лендинге и «О компании» 7–11 слов, в письме 16–27, в новости 12–16; абзацы из одной фразы в лендинге норма",
    "tech": "у живых авторов в документации 13–17 слов, у машины 8–12",
    "science": "у живых авторов и у машины около 20 слов; машину выдают связки, у живых 0,4 на фразу, у машины 0,1",
    "legal": "у живых авторов около 23 слов, замер по двум текстам",
}

# «ж/д» это сокращение, а не частица.
PARTICLE_RE = re.compile(r"(?<![а-яё])(же|ведь|вот|ну|уж|разве|ж)(?![а-яё/])|(?<![а-яё])[а-яё]+-то(?![а-яё])", re.I)
# «Кто-то», «где-то», «какой-то»: неопределённые местоимения, а не частица.
INDEFINITE_TO = {
    "кто", "кого", "кому", "кем", "ком", "что", "чего", "чему", "чем", "чём",
    "где", "когда", "куда", "откуда", "почему", "зачем", "отчего", "сколько", "как", "чей",
}
INDEFINITE_TO_PREFIXES = ("как", "чь")

# Служебная разметка чат-ботов, утёкшая в текст. Ищется по исходному тексту,
# до вырезания ссылок: иначе utm_source пропадёт вместе с адресом. Список сверен
# 2026-11-28 с реестрами Википедии (ВП:ПРГЕН и Signs of AI writing/Markup): формы
# ChatGPT, Gemini ([span_1](start_span)), Grok, Perplexity ([web:1]) и блок
# :::writing{variant="document" …}.
LEAK_RE = re.compile(
    r"utm_source=(?:chatgpt\.com|openai|copilot|perplexity|claude\.ai)|referrer=grok\.com"
    r"|oaicite|oai_citation|contentReference\s*\[|attributableIndex"
    r"|grok[-_]card|grok_render_citation_card_json|\bciteturn\d"
    r"|(?<![a-zа-яё])i?turn\d+(?:search|news|view|file|fetch|image)\d+"
    r"|\[cite(?:_start)?(?::\s*[\d, ]+)?\]"
    r"|\[span_\d+\]\((?:start|end)_span\)"
    r"|\[(?:attached_file|web):\d+\]|ppl-ai-file-upload"
    r"|:::\s*\w+\{\w+=[\"“”«]?(?:document|standard|chat_message)\b"
    r"|【\d+(?::\d+)?†[^】]*】",
    re.I,
)
# Обёртка ответа ассистента, если её скопировали вместе с текстом. Замер на
# корпусе 2026-09-30: у Sonnet 5.5, Opus 5.5 и Fable 5.1 обёртка в 24 текстах
# из 24, у живых авторов ни разу.
WRAPPER_OPEN_RE = re.compile(
    r"^\s*Вот\s+(?:\S+\s+){0,2}?(?:вариант|текст|черновик|пост|статья|статью|письмо|новость|аннотация|аннотацию|"
    r"раздел|описание|версия|версию|страниц[аы])\b[^\n]{0,150}[.:]\s*$",
    re.I,
)
# Предложение доработать сам текст. «Если нужно, могу прислать текст договора»
# и «Хотите, я пришлю английскую версию?» в письме это не обёртка, поэтому фраза
# с глаголом пересылки перед предметом не засчитывается.
_NO_SEND = (
    r"(?:(?!\b(?:прислать|выслать|отправить|направить|переслать|передать|скинуть|приложить|"
    r"пришлю|вышлю|отправлю|направлю|перешлю|передам|скину|приложу)\b)[^.?\n]){0,60}?"
)
WRAPPER_OFFER_RE = re.compile(
    r"(?:Если\s+(?:нужно|надо|хотите|захотите|понадобится)|При\s+необходимости)[^.\n]{0,40}?\bмогу\b" + _NO_SEND
    + r"\b(?:верси|вариант|текст|тон|объ[её]м|заголов|покороче|подлиннее|английск|сократить|переписать|адаптировать)"
    r"|\bХотите(?:\s+ли\s+вы)?,?\s+(?:чтобы\s+)?я\b" + _NO_SEND
    + r"\b(?:верси|вариант|покороче|подлиннее|сокращу|сократил|перепишу|переписал|адаптирую|адаптировал|преобразую|преобразовал)",
    re.I,
)
# Граница слова после глагола: «пока не додумался» это не признание в домысле.
WRAPPER_DISCLOSURE_RE = re.compile(
    r"\b(?:я\s+)?(?:домыслил[аи]?|додумал[аи]?|добавил[аи]?\s+от\s+себя)\b|\bзамечани[йя]\s+по\s+тексту\b",
    re.I,
)
# Незаполненная заглушка: «[телефон, e-mail]», «[№ ___ от ___]», «[Укажите раздел…]»,
# «[Your Name]», «INSERT_SOURCE_URL», «2026-XX-XX». Пометка [уточнить] у write-ru своя
# и сюда не входит; ссылки Markdown [текст](...) и [текст][1] тоже.
PLACEHOLDER_RE = re.compile(
    r"\[(?!уточнить)[^\]\n]{0,40}(?:телефон|e-?mail|почт|адрес|контакт|ФИО|имя|название|дата|ссылк|сумм|№|_{3,})[^\]\n]{0,40}\](?![(\[])"
    r"|\[(?:Опишите|Укажите|Вставьте|Добавьте|Впишите)\b[^\]\n]{0,200}\](?![(\[])"
    r"|(?-i:\[(?:Your|Insert|Company|Client|Recipient)\s[A-Za-z' ]{1,40}\])(?![(\[])"
    r"|(?-i:\b(?:INSERT|PASTE)_[A-Z0-9_]{3,}\b)|\b20\d\d-XX-XX\b",
    re.I,
)
# Низкий вес, привычки моделей 2026 года: в живых текстах корпуса не встретились,
# но выборка мала (24 текста на 8 тем).
NIKAKIH_RE = re.compile(r"(?:^|[.!?]\s+)Никаких\s+[а-яё]+", re.M)
START_WITH_RE = re.compile(r"Если\s+вы\b[^.!?\n]{0,100},\s*начните\s+с\b", re.I)
MODEL_HEADING_RE = re.compile(
    r"^\W*(?:что\s+получилось|что\s+мы\s+сделали|с\s+чего\s+вс[её]\s+началось|что\s+это\s+значит\s+для\s+вас)\W*$",
    re.I,
)

# Что не проверяем: код, ссылки, цитаты Markdown. Это не текст автора.
FENCED_RE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.M | re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
URL_RE = re.compile(r"(?:https?://|www\.)[^\s)\]>»]+", re.I)
BLOCKQUOTE_RE = re.compile(r"^[ \t]*>.*$", re.M)
NUMBER_RE = re.compile(r"\d+([.,]\d+)?")
# Только пиктограммы. Кружки, стрелки и галочки (●, ►, ➢, ✓, ▪) это обычные маркеры
# списков Word и PDF; они считаются эмодзи, лишь когда за ними стоит селектор U+FE0F.
# Второй класс это знаки, которые и без селектора рисуются как эмодзи (⏳ ☕ ⛔ ✅ ➕ ⭐).
EMOJI_BULLET_RE = re.compile(
    r"^\s*(?:[\U0001F1E6-\U0001FAFF]"
    r"|[⌚⌛⏩-⏬⏰⏳◽◾☔☕♈-♓♿⚓⚡⚪⚫"
    r"⚽⚾⛄⛅⛎⛔⛪⛲⛳⛵⛺⛽✅✊✋✨❌❎"
    r"❓-❕❗➕-➗➰➿⬛⬜⭐⭕]"
    r"|[←-⯿]️|[0-9#*]️?⃣)"
)
BOLD_HEADING_ITEM_RE = re.compile(r"^\s*(?:[-*•]\s*)?\*\*[^*\n]{2,60}[:.]\*\*")
CAPS_AFTER_COLON_RE = re.compile(r":\s+[А-ЯЁ][а-яё]+")
HEADING_RE = re.compile(r"^\s*#{1,6}\s+(.+)$")
# Неверный знак на месте тире и прочерка. Уместность самого тире скрипт не судит,
# это проверка чтением по каталогу. Дефис вместо тире чаще печатает человек
# (на клавиатуре нет тире), поэтому вес низкий: это ошибка набора, не след генерации.
# Маркер списка «- пункт» в начале строки, стрелки «->», таблицы и флаги «-v» не ловятся.
SPACED_HYPHEN_RE = re.compile(r"(?<=[^\s|\-<])[ \t]+-{1,2}[ \t]+(?=[^\s|\->])")
UNSPACED_DASH_RE = re.compile(r"(?<=[А-Яа-яЁё])—(?=[А-Яа-яЁё])")
# «2020-2025», «5-7 дней». Цепочки вроде телефона 8-800-555-35-35 и ISO-даты не ловятся.
HYPHEN_RANGE_RE = re.compile(r"(?<![\d\-–—./:,])\d{1,4}-\d{1,4}(?![\d\-–—./:,]|-?[А-Яа-яЁёA-Za-z])")
# «ГОСТ 2105-95», «№ 12-34», «ст. 15-1»: номер, а не диапазон.
ID_BEFORE_RE = re.compile(r"(?:ГОСТ(?:\s*Р)?|ОСТ|ТУ|СП|СНиП|СанПиН|№|арт\.?|ст\.|п\.|ч\.)\s*$", re.I)
TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:\-|]+\|?\s*$")

# «Не только… но и» и «не столько… сколько» на корпусе 2026-12-17 у живых авторов
# в 6 текстах из 37, у моделей в 7 из 59: вес низкий.
CONTRAST_PATTERNS = [
    (r"(?<![а-яё])не просто (?![а-яё]*так)", "не просто X, а Y", "Средний"),
    (r"(?<![а-яё])не только\b", "не только X, но и Y", "Низкий"),
    (r"(?<![а-яё])не столько\b", "не столько X, сколько Y", "Низкий"),
    (r"(?<![а-яё])не потому,? что\b", "не потому что X, а потому что Y", "Средний"),
    (r"(?<![а-яё])(?:дело|проблема|вопрос|суть) не в\b", "дело не в X, дело в Y", "Средний"),
    (r"(?<![а-яё])это не [^.!?\n]{2,60}[.!?] это\b", "это не X. это Y", "Средний"),
    # Текст проходит norm(), поэтому «ё» в шаблоне не совпала бы никогда.
    (r"(?<![а-яё])перестает быть\b", "перестаёт быть X и становится Y", "Средний"),
]

# Ошибки грамотности: управление, сочетаемость, плеоназмы, паронимы, наращение.
# Пары из правил LanguageTool (ru/grammar.xml) и справок Грамоты.ру. Только
# однозначные сочетания: шаблон, который ловит и верную фразу («имеет роль
# администратора», «по окончанию слова», «оплатить за коллегу», «в течении
# Днепра», «подвели результаты матчей», «эффектный способ»), сюда не входит.
# Каждое слово закрыто справа границей, иначе основа ловит соседние слова
# («товар» в «товарища», «обратно» в «обратное»). Ищутся по тексту после
# norm(): строчные, «ё» как «е»; пробел между словами не переходит строку.
# Вес низкий, в плотность не входит: это ошибки человека, модели 2026 года их
# почти не делают. Профиль их не отключает: ошибка остаётся ошибкой в любом жанре.
_NOUNS_GEN = (
    r"(?:приказа|приказов|договора|договоров|графика|расписания|плана|закона|устава|пункта|статьи|решения|"
    r"постановления|положения|распоряжения|указания|требования|требований|правил|условий|"
    r"протокола|акта|инструкций|рекомендаций)"
)
_MONTHS_PREP = r"(?:январе|феврале|марте|апреле|мае|июне|июле|августе|сентябре|октябре|ноябре|декабре)"
_CLOTHES = (
    r"(?:куртку|куртки|шапку|шапки|пальто|очки|маску|перчатки|кофту|платье|костюм|сапоги|ботинки|кроссовки|"
    r"наушники|свитер|брюки|джинсы|рубашку|обувь|халат|шарф)"
)
# Слова времени после «в течении»: без них «в течении болезни», «в течении реки» верны.
_TIME = (
    r"(?:года|лет|полугода|месяца|месяцев|недели|недель|дня|дней|суток|часа|часов|получаса|"
    r"минуты|минут|секунды|секунд|сезона|срока|периода|времени|жизни|смены|квартала|века|десятилетия|десятилетий)"
)
_TIME_MOD = (
    r"(?:всего|всей|всех|этого|этой|этих|того|той|тех|многих|нескольких|ряда|последнего|последней|последних|"
    r"ближайшего|ближайшей|ближайших|следующего|следующей|следующих|первого|первой|первых|долгого|длительного|"
    r"рабочего|рабочей|учебного|целого|целой|одного|одной|двух|трех|четырех|пяти|шести|семи|восьми|девяти|"
    r"десяти|полутора|\d+)"
)
GRAMMAR_PATTERNS = [
    (r"(?<![а-яё])(?:согласно|вопреки)\s+" + _NOUNS_GEN + r"(?![а-яё])",
     "Управление: «согласно» и «вопреки» требуют дательного: «согласно приказу»"),
    # Только в начале фразы или после «сразу»: «скучали по приезду отца» и
    # «определили по прибытию поезда» верны. «По истечению» только со сроком.
    (r"(?:\A|(?<=[.!?,;:\n—]))\s*(?:сразу\s+)?по\s+(?:приезду|прибытию)(?![а-яё])"
     r"|(?<![а-яё])сразу\s+по\s+(?:приезду|прибытию)(?![а-яё])"
     r"|(?<![а-яё])по\s+истечению\s+(?:срока|сроков|\d|времени|гарантийного|договора|периода)(?![а-яё])",
     "Управление: «по» в значении «после» требует предложного: «по приезде», «по истечении срока»"),
    (r"(?<![а-яё])(?:оплат(?:ить|ил|ила|или|ите|им|ит|ят|ишь|ив)|оплачен[оаы]?|оплачу|оплачива\w*)\s+за\s+"
     r"(?:проезд|услуги|услугу|квартиру|покупку|покупки|товар|товары|обучение|заказ|заказы|жилье|"
     r"электроэнергию|коммуналку|коммунальные|телефон|интернет|парковку|стоянку|билет|билеты|доставку|лечение|ремонт)(?![а-яё])",
     "Управление: «оплатить проезд» без «за»; с «за» глагол «заплатить»"),
    (r"(?<![а-яё])в\s+течении\s+(?:" + _TIME_MOD + r"\s+){0,2}" + _TIME + r"(?![а-яё])"
     r"|(?<![а-яё])в\s+течении\s+\d",
     "Предлог: «в течение» о времени пишется с «е» на конце"),
    (r"(?<![а-яё])(?:представленн|предоставленн)\w*\s+неудобств",
     "Паронимы: «доставленные неудобства»"),
    (r"(?<![а-яё])(?:сыгра|игра)(?:ет|ют|л|ла|ли|ло|ть)\s+(?:[а-яё]+\s+){0,2}значение(?![а-яё])",
     "Сочетаемость: «играет роль» или «имеет значение»"),
    (r"(?<![а-яё])цен[аы]\s+(?:на\s+[а-яё]+\s+)?(?:[а-яё]+\s+)?(?:по)?дорожа(?:ют|ет|ли|ла|ло|ть)(?![а-яё])"
     r"|(?<![а-яё])подорожа(?:ли|ла|ют)\s+цены(?![а-яё])|(?<![а-яё])подорожани\w*\s+цен(?![а-яё])",
     "Сочетаемость: дорожают товары, а цены растут"),
    (r"(?<![а-яё])(?:имеет|имеют|имел|имела|имело|имели|иметь)\s+место\s+быть",
     "Сочетаемость: «имеет место» или «есть»"),
    (r"(?<![а-яё])(?:свободн\w+\s+ваканси|подари(?:ть|л|ла|ли|м|т|шь)\s+подар(?:ок|ки|ка|ков|ком|кам|ками)(?![а-яё])|главн\w+\s+суть|"
     r"(?:верну|возвраща)\w*\s+обратно(?![а-яё])|памятн\w+\s+сувенир|совместн\w+\s+сотрудничеств|взаимн\w+\s+сотрудничеств|"
     r"внутренн\w+\s+интерьер|в\s+месяце\s+" + _MONTHS_PREP + r"(?![а-яё])|" + _MONTHS_PREP + r"\s+месяце(?![а-яё]))",
     "Плеоназм: одно из слов повторяет смысл другого"),
    # «Эффектный способ», «эффектное средство выразительности» верны.
    (r"(?<![а-яё])эффектн\w+\s+(?:лечени|препарат|средств\w*\s+от(?![а-яё]))",
     "Паронимы: «эффективный» значит действенный, «эффектный» значит яркий"),
    (r"(?<![а-яё])(?:оде(?:ть|л|ла|ли|ну|нь|ньте|нет|нешь|нут)|одева(?:ть|ет|ем|ешь|ют|л|ла|ли|й|йте|ю))\s+"
     r"(?:[а-яё]+(?:ую|ые|ий|ый|ое|ой|ая)\s+)?" + _CLOTHES + r"(?![а-яё])",
     "Паронимы: надеть что-то на себя, одеть кого-то"),
    (r"(?<![а-яё])экономическ\w+\s+автомобил(?:ь|я|ю|ем|е|и|ей|ям|ями|ях)(?![а-яё])"
     r"|(?<![а-яё])жилищн\w+\s+дом(?:а|у|ом|е|ов|ам|ами|ах)?(?![а-яё])",
     "Паронимы: «экономичный автомобиль», «жилой дом»"),
    (r"(?<![а-яё])по-моему\s+мнени", "Орфография: «по моему мнению» без дефиса"),
    # «К 1990-м годам» верно: у десятилетия наращение нужно.
    (r"(?<![\d.])\d{4}-(?:го|ого|ом|м|му)\s+(?:год|году|года|годом|г\.)(?![а-яё])",
     "Наращение: «в 2015 году», «2015 года» без «-го» и «-м»"),
]
# Пробел внутри шаблона не переходит строку: ошибка не склеивается из двух абзацев.
GRAMMAR_PATTERNS = [(re.compile(rx.replace(r"\s", r"[^\S\n]")), label) for rx, label in GRAMMAR_PATTERNS]
# Модальные оговорки: точные формы. Через каталог основа «способ» ловила
# «способ обеспечить», а «может, статья» проходила через запятую. Прошедшее
# время («мог стать чемпионом») и отрицание («не может стать причиной») это
# утверждения, а не оговорки.
MODAL_RE = re.compile(
    r"(?<![а-яё])(?<!не\s)(?:может|могут)\s+(?:также\s+|существенно\s+|значительно\s+|сильно\s+|потенциально\s+)?"
    r"(?:стать|повлиять)(?![а-яё])"
    r"|(?<![а-яё])призван[аоы]?\s+(?:решить|обеспечить|помочь|стать)(?![а-яё])"
    r"|(?<![а-яё])способ(?:ен|на|но|ны)\s+обеспечить(?![а-яё])"
)


def norm(s):
    return s.replace("ё", "е").replace("Ё", "Е").lower()


def strip_code(text):
    return INLINE_CODE_RE.sub("", FENCED_RE.sub("", text))


_UI_ITEM = r"[«\"]?[А-ЯЁA-Z][А-Яа-яЁёA-Za-z0-9-]*(?:\s[а-яёa-z0-9-]+){0,3}[»\"]?"
# Путь по интерфейсу: «Настройки → Интеграции → Вебхуки». Надписи повторяют экран,
# это не текст автора.
UI_PATH_RE = re.compile(_UI_ITEM + r"(?:\s*(?:→|->)\s*" + _UI_ITEM + r")+")


def strip_non_prose(text):
    """Вырезает код, ссылки, цитаты Markdown и пути по интерфейсу. Возвращает текст для подсчёта."""
    return UI_PATH_RE.sub("", URL_RE.sub("", BLOCKQUOTE_RE.sub("", strip_code(text))))


def find_leaks(text):
    """Ищет по тексту со ссылками, но без кода: в коде разметку цитируют, а не оставляют."""
    return [m.group(0) for m in LEAK_RE.finditer(strip_code(text))]


NOUN_IYA = r"(ие|ия|ию|ием|ией|ии|ий|иям|иями|иях)"
ADJ_FULL = r"ый|ий|ой|ая|яя|ое|ее|ые|ие|ого|его|ой|ей|ому|ему|ым|им|ую|юю|ыми|ими|ых|их|ом|ем"
ADJ = "(" + ADJ_FULL + r"|о|е)"
# Слова, у которых усечённая основа ловит чужое: «в части» ловило «в частном»,
# «важно отметить» ловило бы «важные отметки».
EXACT_WORDS = {"части", "отметить"}


def word_regex(w, single=False):
    """Регулярка на одно слово с учётом парадигмы, чтобы «данных» не ловилось как «данный».

    Для однословных фраз основа длиннее: у «знакомо» без контекста
    короткая основа ловила «знаков»."""
    n = len(w)
    if w in EXACT_WORDS:
        return re.escape(w)
    if w == "данный":
        # Без «данным» и «данными»: это почти всегда «сведения» («по данным Росстата»,
        # «с данными клиентов»).
        return r"данн(ый|ая|ое|ого|ой|ому|ую|ом)"
    # Возвратный глагол остаётся возвратным: «считается, что» не должно ловить
    # «считает, что», а «является» должно ловить «являются» и «являлось».
    if w.endswith(("ется", "ётся")) and n >= 7:
        return re.escape(w[:-4]) + r"(?:[её]тся|[ую]тся|лся|лась|лось|лись)"
    if w.endswith("ится") and n >= 7:
        return re.escape(w[:-4]) + r"(?:ится|[ая]тся|ился|илась|илось|ились)"
    if w.endswith(("ние", "ция", "сия", "тие", "ствие")) and n >= 6:
        return re.escape(w[:-2]) + NOUN_IYA
    if w.endswith("ший") and n >= 6:
        # Без краткой формы: «лучший» ловило сравнительную степень «лучше».
        return re.escape(w[:-2]) + "(" + ADJ_FULL + ")"
    if w.endswith(("ый", "ий", "ой")) and n >= 6:
        return re.escape(w[:-2]) + ADJ
    # Наречие не склоняется: «конечно» не должно ловить «конечном», «крайне» «крайней».
    if single and w.endswith(("о", "е")):
        return re.escape(w)
    if single and n >= 6:
        return re.escape(w[: n - 1]) + r"[а-яё]{0,3}"
    if n >= 7:
        return re.escape(w[: n - 2]) + r"[а-яё]{0,4}"
    if n >= 5:
        return re.escape(w[: n - 1]) + r"[а-яё]{0,3}"
    return re.escape(w)


def phrase_to_regex(phrase):
    words = re.findall(r"[а-яёa-z-]+", norm(phrase))
    if not words:
        return None
    # «Конечно!», «Отличный вопрос!»: реплика ассистента, а не слово. Только точная
    # форма с восклицанием, иначе ловится «есть, конечно» и «в конечном итоге».
    if phrase.rstrip().endswith("!"):
        body = r"[\s,]+".join(re.escape(w) for w in words) + r"\s*!"
        return re.compile(r"(?<![а-яё])" + body, re.I)
    parts = [word_regex(w, single=(len(words) == 1)) for w in words]
    body = r"[\s,]+".join(parts)
    return re.compile(r"(?<![а-яё])" + body + r"(?![а-яё])", re.I)


def clean_phrase(cell):
    cell = cell.strip()
    m = re.match(r"^«([^»]+)»", cell)
    if m:
        cell = m.group(1)
    cell = cell.strip(" .")
    if any(tok in cell for tok in ("[", "X", "Y", " N ", "...")):
        return None
    if ":" in cell and len(cell.split()) > 4:
        return None
    if len(cell.split()) > 10 or len(cell) < 3:
        return None
    return cell


def parse_catalog(path):
    """Возвращает список (фраза, секция, вес, замена)."""
    text = Path(path).read_text(encoding="utf-8-sig")
    writer_mode = "stop-words" in Path(path).name
    weight = "Средний"
    section = ""
    items = []
    seen = set()

    def add(phrase, sec, w, repl=""):
        p = clean_phrase(phrase)
        if not p:
            return
        key = norm(p)
        if key in seen:
            return
        seen.add(key)
        items.append((p, sec, w, repl.strip()))

    for line in text.splitlines():
        s = line.strip()
        m = re.match(r"^#\s+(Высокий|Средний|Низкий) вес", s)
        if m:
            weight = m.group(1)
            continue
        m = re.match(r"^##\s+(.+)$", s)
        if m:
            section = m.group(1).strip()
            if writer_mode:
                weight = WRITER_SECTION_WEIGHTS.get(section, "Средний")
            continue
        if not section or section in EXAMPLE_SECTIONS:
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 2 or set(cells[0]) <= {"-", " ", ":"}:
                continue
            if cells[0] in ("Находка", "Не пиши", "Признак", "Что", "Значение", "Вес"):
                continue
            if section in TABLE_PHRASE_SECTIONS:
                add(cells[0], section, weight, cells[1])
            continue
        if s.startswith("- "):
            body = s[2:].strip()
            quoted = re.findall(r"«([^»]+)»", body)
            if body.startswith("«") and 1 <= len(quoted) <= 2:
                add(quoted[0], section, weight)
            continue
        if section in COMMA_LIST_SECTIONS and "," in s and not s.startswith(("«", "*", ">")):
            tokens = [t.strip(" .") for t in s.split(",")]
            if len(tokens) >= 4 and all(len(t.split()) <= 3 for t in tokens):
                for t in tokens:
                    add(t, section, weight)
    return items


def split_paragraphs(text):
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return paras or [text]


def find_lexical(text, catalog, disabled):
    compiled = []
    for phrase, section, weight, repl in catalog:
        if section in disabled:
            continue
        rx = phrase_to_regex(phrase)
        if rx:
            compiled.append((rx, phrase, section, weight, repl))
    paras = split_paragraphs(text)
    hits = []
    offset = 0
    ntext = norm(text)
    for pi, para in enumerate(paras):
        start = ntext.find(norm(para), offset)
        if start < 0:
            start = offset
        offset = start + len(para)
        npara = norm(para)
        for rx, phrase, section, weight, repl in compiled:
            for m in rx.finditer(npara):
                # «не просто X, а Y» уже считается бинарным контрастом, второй раз
                # как усилитель «просто» не идёт.
                if norm(phrase) == "просто" and re.search(r"(?<![а-яё])не\s+$", npara[: m.start()]):
                    continue
                hits.append({
                    "quote": para[m.start(): m.end()],
                    "phrase": phrase,
                    "type": section,
                    "weight": weight,
                    "replacement": repl,
                    "paragraph": pi + 1,
                    "span": (start + m.start(), start + m.end()),
                })
    # Убираем вложенные совпадения: длинная фраза важнее короткой.
    hits.sort(key=lambda h: (h["span"][0], -(h["span"][1] - h["span"][0])))
    kept = []
    last_end = -1
    for h in hits:
        if h["span"][0] < last_end:
            continue
        kept.append(h)
        last_end = h["span"][1]
    return kept, paras


def is_title_case(line):
    """Три и больше слов, и каждое с прописной: «Как Мы Работаем». Предлоги тоже считаются.

    Аббревиатуры (API, РФ) и капслок не в счёт: «ЦЕНТРАЛЬНАЯ АВТОШКОЛА» это не калька
    с английского. Заголовок делится по точке: в «Шаг 1. Получите ключ» два предложения.
    Считаются только русские слова: в «Настройка Docker Compose» и «Getting Started Guide»
    прописные стоят по правилам английского. Заголовок с отчеством это ФИО."""
    for part in re.split(r"[.!?:]\s+", line):
        words = [w for w in re.findall(r"[А-ЯЁа-яё-]+", part) if len(w) >= 2 and not w.isupper()]
        if any(re.search(r"(?:ович|евич|ьич|[мкт]ич|овн|евн|ичн)(?:а|у|ем|ом|е|ой|ы)?$", w) for w in words):
            continue
        if len(words) >= 3 and all(w[0].isupper() for w in words):
            return True
    return False


CONNECTIVE_RE = re.compile(
    r"(?<![а-яё])(потому что|поэтому|хотя|так что|а значит|значит|поскольку|чтобы|если|когда|пока|раз|"
    r"но|однако|зато|котор(?:ый|ая|ое|ые|ого|ой|ому|ую|ым|ыми|ых|ом))(?![а-яё])",
    re.I,
)


def sentence_stats(text):
    """Средняя длина фразы, связки на фразу, доля абзацев из одной фразы.

    Считается по прозе: заголовки, пункты списков, таблицы и жирные строки-заголовки
    не входят. Меньше пяти фраз: статистика не считается."""
    prose = []
    for p in split_paragraphs(text):
        lines = [ln for ln in p.splitlines() if ln.strip() and not re.match(r"^\s*(#|[-*•]\s|\d+[.)]\s|\||\*\*[^*]+\*\*\s*$)", ln)]
        if lines:
            prose.append(" ".join(lines))
    sents = [s for p in prose for s in re.split(r"(?<=[.!?…])\s+", p.strip()) if len(s.split()) >= 2]
    if len(sents) < 5:
        return None
    one = sum(1 for p in prose if len([s for s in re.split(r"(?<=[.!?…])\s+", p.strip()) if s]) == 1)
    return {
        "mean_words": round(statistics.mean(len(s.split()) for s in sents), 1),
        "connectives_per_sentence": round(len(CONNECTIVE_RE.findall(" ".join(sents))) / len(sents), 2),
        "one_sentence_paragraphs": round(one / len(prose), 2),
        "sentences": len(sents),
    }


def find_dashes(text):
    """Неверный знак на месте тире и прочерка. Вес низкий: в плотность не входит."""
    def around(m):
        s = text[max(0, m.start() - 15): m.end() + 15]
        return " ".join(s.split())

    out = []
    prose = [ln for ln in text.splitlines() if not ln.lstrip().startswith("|")]
    body = "\n".join(prose)
    for rx, label in (
        (SPACED_HYPHEN_RE, "Дефис вместо тире между словами: « - »"),
        (UNSPACED_DASH_RE, "Тире без пробелов между словами"),
        (HYPHEN_RANGE_RE, "Дефис в диапазоне чисел вместо тире: «5-7»"),
    ):
        found = [
            around(m) for m in rx.finditer(body)
            if rx is not HYPHEN_RANGE_RE or not ID_BEFORE_RE.search(body[max(0, m.start() - 12): m.start()])
        ]
        if found:
            out.append(("Низкий", "Типографика и вёрстка", label, found[:3], len(found)))
    cells = [
        ln.strip()[:50] for ln in text.splitlines()
        if ln.lstrip().startswith("|") and not TABLE_SEP_RE.match(ln)
        and any(c.strip() in ("-", "--") for c in ln.strip().strip("|").split("|"))
    ]
    if cells:
        out.append(("Низкий", "Типографика и вёрстка", "Дефис как прочерк в таблице вместо «—»", cells[:3], len(cells)))
    # Короткое тире с пробелами ставит автозамена Word; оно допустимо, если стоит везде.
    em, en = body.count(" — "), body.count(" – ")
    if em and en:
        out.append(("Низкий", "Типографика и вёрстка", f"Разные знаки тире в одном тексте: «—» {em}, «–» {en}", [], min(em, en)))
    return out


def find_structural(text, paras, disabled):
    out = []
    lines = text.splitlines()
    title_case = []
    intro_outro = []
    model_headings = []
    for ln in lines:
        m = HEADING_RE.match(ln)
        # Жирная строка целиком тоже бывает заголовком: «**Что получилось**».
        b = re.match(r"^\s*\*\*([^*\n]{2,60})\*\*\s*$", ln)
        marked = m.group(1) if m else (b.group(1) if b else "")
        h = marked or (ln.strip() if 0 < len(ln.strip()) < 70 and not ln.strip().endswith((".", ",", ":", ";", "!", "?")) and not ln.strip().startswith(("-", "|", ">", "*")) else "")
        if not h:
            continue
        # Заголовки С Больших Букв ищем только в размеченных заголовках: короткая
        # строка без точки бывает ФИО адресата, «Виктору Сергеевичу Лаптеву».
        if marked and is_title_case(h):
            title_case.append(h)
        if re.match(r"^\W*(введение|заключение|итоги|выводы|резюме)\W*$", h, re.I):
            intro_outro.append(h)
        if MODEL_HEADING_RE.match(h):
            model_headings.append(h)
    # Обёртка: вступление «Вот вариант…» первой строкой или прямо перед разделителем ---.
    nonempty = [ln for ln in lines if ln.strip()]
    opener = [nonempty[0].strip()] if nonempty and WRAPPER_OPEN_RE.match(nonempty[0]) else []
    for i, ln in enumerate(nonempty[1:], 1):
        if re.match(r"^\s*(-{3,}|\*{3,}|_{3,})\s*$", ln) and WRAPPER_OPEN_RE.match(nonempty[i - 1]) and nonempty[i - 1].strip() not in opener:
            opener.append(nonempty[i - 1].strip())
    if opener:
        out.append(("Высокий", "Артефакты диалога", "Обёртка ответа: вступление ассистента перед текстом", [o[:60] for o in opener], len(opener)))
    offers = [m.group(0) for m in WRAPPER_OFFER_RE.finditer(text)]
    if offers:
        out.append(("Высокий", "Артефакты диалога", "Обёртка ответа: предложение доработать текст", [o[:60] for o in offers[:3]], len(offers)))
    disclosed = [m.group(0) for m in WRAPPER_DISCLOSURE_RE.finditer(text)]
    if disclosed:
        out.append(("Высокий", "Артефакты диалога", "Обёртка ответа: признание в домысле или замечания к тексту", disclosed[:3], len(disclosed)))
    holders = PLACEHOLDER_RE.findall(text)
    if holders:
        out.append(("Средний", "Заглушки", "Незаполненные заглушки", holders[:3], len(holders)))
    if model_headings:
        out.append(("Низкий", "Привычки моделей 2026", "Заголовки-шаблоны", model_headings[:3], len(model_headings)))
    nik = [m.group(0).strip(" .!?") for m in NIKAKIH_RE.finditer(text)]
    if nik:
        out.append(("Низкий", "Привычки моделей 2026", "«Никаких X» в начале фразы", nik[:3], len(nik)))
    advice = [m.group(0)[:60] for m in START_WITH_RE.finditer(text)]
    if advice:
        out.append(("Низкий", "Привычки моделей 2026", "Совет-шаблон «Если вы…, начните с…»", advice[:3], len(advice)))
    if title_case and "Заголовки С Больших Букв" not in disabled:
        out.append(("Высокий", "Типографика и вёрстка", "Заголовки С Больших Букв", title_case[:3], len(title_case)))
    if intro_outro and "Композиция" not in disabled:
        out.append(("Высокий", "Композиция", "Разделы «Введение»/«Заключение»", intro_outro, len(intro_outro)))
    emoji = [ln.strip()[:40] for ln in lines if EMOJI_BULLET_RE.match(ln)]
    if emoji:
        out.append(("Высокий", "Типографика и вёрстка", "Эмодзи как маркеры списка", emoji[:3], len(emoji)))
    # Средний вес: так же устроены обычная документация и README.
    bold_items = [ln.strip()[:50] for ln in lines if BOLD_HEADING_ITEM_RE.match(ln)]
    if len(bold_items) >= 3:
        out.append(("Средний", "Типографика и вёрстка", "Пункты «**Заголовок:** пояснение» подряд", bold_items[:3], len(bold_items)))
    caps = CAPS_AFTER_COLON_RE.findall(text)
    if len(caps) >= 2:
        # Низкий вес: на корпусе 2026-09-30 у живых авторов 3 из 35, у машин 2 из 59.
        out.append(("Низкий", "Типографика и вёрстка", "Прописная после двоеточия (проверь, не имена ли это)", caps[:3], len(caps)))
    out.extend(find_dashes(text))
    for rx, label, weight in CONTRAST_PATTERNS:
        found = re.findall(r"[^.!?\n]{0,30}" + rx + r"[^.!?\n]{0,30}", norm(text), re.I)
        if found:
            out.append((weight, "Бинарные контрасты", label, [f.strip() for f in found[:3]], len(found)))
    ntext = norm(text)
    for rx, label in GRAMMAR_PATTERNS:
        # Цитата из исходного текста (norm() длину не меняет) и дотягивается до
        # конца слова: часть шаблонов ловит по основе.
        found = [text[m.start(): m.end() + len(re.match(r"[а-яё]*", ntext[m.end():]).group(0))].strip()
                 for m in rx.finditer(ntext)]
        if found:
            out.append(("Низкий", "Грамотность", label, found[:3], len(found)))
    if "Модальные оговорки" not in disabled:
        modal = [text[m.start(): m.end()] for m in MODAL_RE.finditer(ntext)]
        if modal:
            out.append(("Низкий", "Модальные оговорки", "Смягчение вместо утверждения", modal[:3], len(modal)))
    if "Ритм" not in disabled:
        sents = [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) >= 3]
        lens = [len(s) for s in sents]
        runs = 0
        for i in range(len(lens) - 2):
            a, b, c = lens[i: i + 3]
            if max(a, b, c) - min(a, b, c) <= 0.15 * max(a, b, c):
                runs += 1
        if runs:
            out.append(("Низкий", "Ритм", "Три предложения подряд почти одной длины", [], runs))
        plens = [len(p) for p in paras if len(p) > 60]
        if len(plens) >= 3 and statistics.pstdev(plens) / statistics.mean(plens) < 0.2:
            out.append(("Низкий", "Ритм", "Все абзацы почти одного размера", [], len(plens)))
        # Порог по корпусу 2026-09-30: у живых авторов средняя фраза короче 12 слов
        # в 4 текстах из 21, у write-ru до правки связок было 0,12 на фразу против 0,29.
        st = sentence_stats(text)
        if st and st["mean_words"] < 12 and st["connectives_per_sentence"] < 0.15:
            out.append(("Низкий", "Ритм", f"Рубленый текст: средняя фраза {st['mean_words']} слова, связок {st['connectives_per_sentence']} на фразу (в лендинге и «О компании» это норма жанра)", [], 1))
    return out


def is_particle(tok):
    t = norm(tok)
    if t.endswith("-то"):
        stem = t[:-3]
        return stem not in INDEFINITE_TO and not stem.startswith(INDEFINITE_TO_PREFIXES)
    return True


def counter_signals(text):
    particles = [m.group(0) for m in PARTICLE_RE.finditer(text) if is_particle(m.group(0))]
    numbers = NUMBER_RE.findall(text)
    # Имена: слово с прописной не в начале предложения и не после кавычки.
    names = re.findall(r"(?<![.!?»\n]\s)(?<![.!?»\n])\s([А-ЯЁ][а-яё]{2,})", text)
    return {
        "particles": len(particles),
        "particle_examples": sorted(set(p.lower() for p in particles))[:6],
        "numbers": len(numbers),
        "capitalized_mid_sentence": len(names),
    }


def verdict(high, leaks, density, even, signals):
    if leaks:
        return "сильные следы генерации", "в тексте служебная разметка чат-бота"
    if high >= 2:
        return "сильные следы генерации", "две и больше находок высокого веса"
    if high == 1 and density > 3:
        return "сильные следы генерации", "находка высокого веса и плотность выше 3"
    if high == 1:
        return "слабые следы", "одна находка высокого веса при плотности до 3, проверь контекст"
    if density > 6:
        if even and signals["particles"] == 0:
            return "сильные следы генерации", "плотность выше 6, распределение ровное, частиц нет"
        return "слабые следы", "плотность выше 6, но распределение неровное или есть контрпризнаки"
    if density >= 3:
        return "слабые следы", "плотность от 3 до 6"
    return "следов не найдено", "плотность ниже 3, высокого веса нет"


def analyze(raw, catalog, domain):
    disabled = DOMAIN_DISABLE.get(domain, set())
    leaks = find_leaks(raw)
    text = strip_non_prose(raw)
    # В документации заголовок «Получение токена» это норма жанра, лексику в нём не проверяем.
    lex_text = re.sub(r"^[ \t]*#{1,6}[ \t]+.*$", "", text, flags=re.M) if "Лексика в заголовках" in disabled else text
    hits, paras = find_lexical(lex_text, catalog, disabled)
    structural = find_structural(text, paras, disabled)
    if leaks:
        structural.insert(0, ("Высокий", "Утечка служебной разметки", "Служебная разметка чат-бота", leaks[:3], len(leaks)))
    chars = len(text)
    by_weight = {w: 0 for w in WEIGHTS}
    for h in hits:
        by_weight[h["weight"]] += 1
    # Структурное правило считается одной находкой, сколько бы строк оно ни поймало.
    for w, _, _, _, n in structural:
        by_weight[w] += 1
    counted = by_weight["Высокий"] + by_weight["Средний"]
    # Округляем до сравнения с порогами: иначе 3,04 печатается как «3.0»
    # рядом с причиной «плотность выше 3».
    density = round(counted / chars * 1000, 1) if chars else 0
    per_para = [0] * len(paras)
    for h in hits:
        if h["weight"] != "Низкий":
            per_para[h["paragraph"] - 1] += 1
    long_paras = [i for i, p in enumerate(paras) if len(p) > 150]
    empty = [i + 1 for i in long_paras if per_para[i] == 0]
    even = bool(long_paras) and not empty
    signals = counter_signals(text)
    v, why = verdict(by_weight["Высокий"], leaks, density, even, signals)
    by_type = {}
    for h in hits:
        by_type[h["type"]] = by_type.get(h["type"], 0) + 1
    for _, t, _, _, n in structural:
        by_type[t] = by_type.get(t, 0) + 1
    return {
        "chars": chars,
        "excluded_chars": len(raw) - chars,
        "paragraphs": len(paras),
        "domain": domain,
        "by_weight": by_weight,
        "by_type": dict(sorted(by_type.items(), key=lambda kv: -kv[1])),
        "density": density,
        "per_paragraph": per_para,
        "paragraphs_without_hits": empty,
        "even": even,
        "counter_signals": signals,
        "sentences": sentence_stats(text),
        "verdict": v,
        "verdict_reason": why,
        "hits": [{k: v2 for k, v2 in h.items() if k != "span"} for h in hits],
        "structural": [
            {"weight": w, "type": t, "label": l, "examples": ex, "count": n}
            for w, t, l, ex, n in structural
        ],
    }


def render(r):
    lines = []
    lines.append(f"Знаков: {r['chars']}   Абзацев: {r['paragraphs']}   Профиль: {r['domain']}")
    if r["excluded_chars"]:
        lines.append(f"Исключено из подсчёта: {r['excluded_chars']} знаков (код, ссылки, цитаты, пути интерфейса). Номера абзацев считаются по тексту без исключённого.")
    bw = r["by_weight"]
    lines.append(f"Находки: высокий {bw['Высокий']}, средний {bw['Средний']}, низкий {bw['Низкий']}")
    lines.append(f"Плотность по скрипту: {r['density']} на 1000 знаков (высокий + средний вес, фразы каталога и структура; без того, что досчитывает модель)")
    dist = " ".join(str(n) for n in r["per_paragraph"])
    kind = "ровное" if r["even"] else "неровное"
    extra = f", чистые абзацы: {r['paragraphs_without_hits']}" if r["paragraphs_without_hits"] else ""
    lines.append(f"Распределение по абзацам: {dist}  ({kind}{extra})")
    cs = r["counter_signals"]
    ex = ", ".join(cs["particle_examples"]) if cs["particle_examples"] else "нет"
    lines.append(f"Контрпризнаки: частицы {cs['particles']} ({ex}), числа {cs['numbers']}, слова с прописной внутри фразы {cs['capitalized_mid_sentence']}")
    ss = r["sentences"]
    if ss:
        norm_line = RHYTHM_NORMS.get(r["domain"], RHYTHM_NORMS["post"])
        lines.append(f"Фразы: средняя {ss['mean_words']} слова, связок {ss['connectives_per_sentence']} на фразу, абзацев из одной фразы {round(ss['one_sentence_paragraphs'] * 100)}% ({norm_line})")
    lines.append(f"Предварительный вердикт скрипта: {r['verdict']} ({r['verdict_reason']})")
    if r["chars"] < 1000:
        lines.append("Текст короче 1000 знаков: плотность неустойчива, одна находка сдвигает её на единицу и больше. Вердикт по плотности считай ориентиром, решают находки высокого веса.")
    if r["by_type"]:
        lines.append("По типам: " + ", ".join(f"{t} {n}" for t, n in r["by_type"].items()))
    lines.append("")
    lines.append("Структура:")
    if not r["structural"]:
        lines.append("  ничего не найдено")
    for s in r["structural"]:
        ex = ("  напр.: " + " | ".join(s["examples"])) if s["examples"] else ""
        lines.append(f"  [{s['weight'].lower()}] {s['type']}: {s['label']} ×{s['count']}{ex}")
    lines.append("")
    lines.append("Лексические находки (по весу):")
    order = {w: i for i, w in enumerate(WEIGHTS)}
    for h in sorted(r["hits"], key=lambda h: (order[h["weight"]], h["paragraph"])):
        repl = f" → {h['replacement']}" if h["replacement"] else ""
        lines.append(f"  [{h['weight'].lower()}] {h['type']} | абз. {h['paragraph']} | «{h['quote']}»{repl}")
    if not r["hits"]:
        lines.append("  ничего не найдено")
    lines.append("")
    lines.append("Скрипт не видит: нанизывание падежей, спрятанного деятеля, ложную субъектность вне списка, воду, повтор сказанного, выдуманные факты. Это досчитывает модель.")
    return "\n".join(lines)


FACT_RES = (
    ("числа и даты", re.compile(r"\d+(?:[.,:/]\d+)*\s*%?")),
    ("ссылки", URL_RE),
    ("названия в кавычках", re.compile(r"«[^«»\n]{1,60}»")),
    ("слова с прописной внутри фразы", re.compile(r"(?<=[а-яёa-z0-9,;:)»\"]\s)[А-ЯЁA-Z][А-ЯЁа-яёA-Za-z-]{2,}")),
)


def fact_diff(original, edited):
    """Что из проверяемого пропало или появилось при правке. Порядок не важен, повторы важны."""
    out = []
    for label, rx in FACT_RES:
        a = [norm(x.strip().rstrip(".,;:")) for x in rx.findall(original)]
        b = [norm(x.strip().rstrip(".,;:")) for x in rx.findall(edited)]
        lost = [x for x in set(a) if a.count(x) > b.count(x)]
        added = [x for x in set(b) if b.count(x) > a.count(x)]
        if lost or added:
            out.append((label, sorted(lost), sorted(added)))
    return out


def render_diff(diff):
    blind = "Имя в начале фразы скрипт от обычного слова не отличает: такие имена сверь глазами."
    if not diff:
        return "Сверка с исходником: числа, даты, ссылки, названия и имена внутри фраз на месте. " + blind
    lines = ["Сверка с исходником: проверь каждое расхождение, правка не должна терять и добавлять факты."]
    for label, lost, added in diff:
        if lost:
            lines.append(f"  {label}, пропало: " + ", ".join(lost[:10]))
        if added:
            lines.append(f"  {label}, появилось: " + ", ".join(added[:10]))
    lines.append(blind)
    return "\n".join(lines)


def decode(data, name):
    """Разбирает байты как UTF-8, UTF-16 или cp1251: так пишут файлы PowerShell и Блокнот."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", errors="replace")
    elif data.count(b"\x04") + data.count(b"\x00") > len(data) // 3:
        # UTF-16 без BOM: у кириллицы каждый второй байт 0x04, у латиницы и пробелов 0x00.
        odd = sum(1 for b in data[1::2] if b in (0, 4))
        even = sum(1 for b in data[0::2] if b in (0, 4))
        text = data.decode("utf-16-le" if odd >= even else "utf-16-be", errors="replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            print(f"{name}: не UTF-8, читаю как cp1251. Если в цитатах кракозябры, сохраните текст в UTF-8.", file=sys.stderr)
            text = data.decode("cp1251", errors="replace")
    return text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")


def read_text(path):
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        sys.exit(f"Не удалось прочитать файл {path}: {e.strerror or e}")
    return decode(data, f"Файл {path}")


def main():
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Считает маркеры машинного и слабого письма в русском тексте.")
    ap.add_argument("file", help="путь к тексту или - для stdin")
    ap.add_argument("--domain", default="full", choices=sorted(DOMAIN_DISABLE), help="профиль домена")
    ap.add_argument("--catalog", help="путь к каталогу маркеров (по умолчанию ищется рядом со скриптом)")
    ap.add_argument("--json", action="store_true", help="вывести JSON вместо отчёта")
    ap.add_argument("--diff", metavar="ИСХОДНИК", help="после правки: сверить числа, даты, ссылки и имена с исходным текстом")
    args = ap.parse_args()

    if args.catalog:
        catalog_path = Path(args.catalog)
    else:
        here = Path(__file__).resolve().parent
        candidates = [here.parent / "references" / "markers.md", here.parent / "references" / "stop-words.md"]
        catalog_path = next((c for c in candidates if c.exists()), None)
        if catalog_path is None:
            sys.exit("Каталог не найден. Укажите --catalog.")

    if args.file == "-":
        text = decode(sys.stdin.buffer.read(), "stdin")
    else:
        text = read_text(args.file)

    catalog = parse_catalog(catalog_path)
    result = analyze(text, catalog, args.domain)
    result["catalog"] = str(catalog_path)
    result["catalog_phrases"] = len(catalog)
    if args.diff:
        diff = fact_diff(read_text(args.diff), text)
        result["fact_diff"] = [{"type": t, "lost": l, "added": a} for t, l, a in diff]
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
        if args.diff:
            print("")
            print(render_diff(diff))


if __name__ == "__main__":
    main()
