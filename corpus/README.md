# Корпус для проверки скрипта

Реальные русские тексты, на которых проверяется `check.py`. Файлы из `stop-slop-ru/evals/files/` для этого не годятся: их писала модель, и писала нарочно как карикатуры.

Сами тексты лежат в `corpus/texts/human/` и `corpus/texts/machine/` и в git не идут: они чужие. Здесь только список источников, чтобы корпус можно было собрать заново, и последние цифры.

## Правила отбора

- **Человеческий текст** опубликован до ноября 2022 года, то есть до ChatGPT. Дата проверяема: на странице или по снимку веб-архива.
- **Машинный текст** признан машинным кем-то снаружи: разметкой датасета или признанием автора. Своё суждение «похоже на ИИ» основанием не считается.
- Текст скачан дословно, curl и разбор HTML. WebFetch не годится, он пересказывает.
- От 800 до 5000 знаков, при длинном источнике берётся сплошной кусок.
- Файл начинается с комментария: `<!-- source: URL | published: дата | domain: профиль | label: human|machine | provenance: ... | excerpt: yes|no -->`. Из него скрипт прогона берёт профиль и метку.

## Прогон

```
python tools/run_corpus.py
python tools/run_corpus.py --old 799de77
```

Второй вариант ставит рядом версию из коммита.

## Результаты

Сначала машинных текстов было 11, все из датасетов. Потом добавились 24 сырых ответа Sonnet 5.5, Opus 5.5 и Fable 5.1 на брифы из [briefs.md](briefs.md), файлы `g_*`.

| Версия | Живые (21) | Машинные из датасетов (11) | Все машинные (35) |
|--------|------------|----------------------------|-------------------|
| `799de77`, до правок | нет 12, слабые 3, сильные 6 | нет 5, слабые 1, сильные 5 | нет 26, слабые 1, сильные 8 |
| `63a60fd` | нет 17, слабые 4, сильные 0 | нет 7, слабые 2, сильные 2 | нет 30, слабые 2, сильные 3 |
| с обёрткой ответа | нет 17, слабые 4, сильные 0 | нет 7, слабые 2, сильные 2 | нет 9, слабые 14, сильные 12 |
| `77d09a0`, конец правок 2026-09-30 | нет 18, слабые 3, сильные 0 | нет 8, слабые 1, сильные 2 | нет 10, слабые 13, сильные 12 |
| правки 2026-11-28 | нет 18, слабые 3, сильные 0 | нет 8, слабые 1, сильные 2 | нет 10, слабые 13, сильные 12 |
| правки 2026-12-17, живых стало 31 | нет 25, слабые 6, сильные 0 | нет 8, слабые 1, сильные 2 | нет 10, слабые 13, сильные 12 |

2026-12-17 в `texts/human/` добавлены десять деловых писем, файлы `h_letter_*`: три письма Минфина, три письма и претензии компаний с vc.ru, четыре образца писем поставщику и покупателю. У семи «следов нет», у трёх «слабые» (два письма Минфина и письмо ЮMoney, плотность до 5,0), находок высокого веса нет. Вместе с контрольным набором живых текстов теперь 47: нет 39, слабые 8, сильные 0. Рабочей переписки между коллегами и писем с замечаниями к проекту документа с проверяемой датой найти не удалось, поэтому правила обёртки на таких письмах проверены только составленными фразами.

Правки 2026-11-28 новых текстов в корпус не добавляли. В скрипте исправлены ложные срабатывания («считает, что» как пассив, «лучше» как «лучший», «по данным» как «данный», маркеры списков Word как эмодзи) и расширены правила утечки разметки и заглушек. Плотность сдвинулась у 27 текстов из 96, считая контрольный набор, вердикт не сменился ни у одного. Правило на «стоит уточнить перед публикацией» ловило один машинный текст (`g_opus_landing`), но в скрипт не вошло: теми же словами пишут люди в чек-листах, а деловых писем и чек-листов в корпусе почти нет.

### Замеры после 2026-11-28

Новых вердиктов эти правки не дали, но каталог и скрипт ссылаются на их цифры. Тире, контрасты, оговорки и ритм мерили на 37 живых текстах, до того как 2026-12-17 добавились десять писем; частицы, обёртку и порог 6 уже на 47. Норму длины фразы для письма с новыми письмами не пересчитывали.

- **2026-12-08, тире.** Дефис вместо тире («Москва - столица») нашёлся в 14 живых текстах из 37 и в одном машинном из 59. Неверный знак получил низкий вес.
- **2026-12-17, контрасты и оговорки.** «Не только X, но и Y» и «не столько X, сколько Y» есть у живых авторов в 6 текстах из 37, у моделей в 7 из 59: вес низкий. Модальные оговорки в точных формах не встретились ни у кого.
- **2026-12-17, ритм по жанрам.** Медианы длины фразы легли в таблицу `RHYTHM_NORMS` скрипта и в `write-ru/references/technique.md`.
- **2026-12-17, частицы.** Частицы есть в 35 из 48 текстов моделей 2026 года и в 18 из 47 живых (с десятью письмами, добавленными в этот день); у машинных текстов из датасетов в 1 из 11. По жанрам: в профиле `full` медиана у живых 0 на тысячу знаков (без частиц 19 текстов из 28), у моделей 2026 года 0,49 (без частиц 4 из 24); в постах у живых 0,69, у моделей 0,46, но живых постов пять. Частицы из вердикта скрипта убраны.
- **2026-12-17, обёртка.** Все 13 находок «предложение доработать» и «признание в домысле» стоят после 80% текста. Скрипт засчитывает их только после 70%, признание только от первого лица, «замечания по тексту» только отдельной строкой с двоеточием. На всех 106 текстах, с новыми письмами, ни вердикт, ни набор находок высокого веса не изменились.
- **2026-12-17, порог 6.** Ни у одного из 106 текстов плотность по скрипту не выше 6, максимум 5,7. Ветка вердикта «плотность выше 6» реальными текстами не проверена, как и итоговая плотность с находками чтения: корпус меряет только скрипт.

Живые тексты скрипт больше не называет машиной. Машинные тексты из датасетов он почти не видит: медиана плотности у живых 1,6, у машинных 1,7. Каталог ловит грубые признаки вроде «Конечно!» и эмодзи, а научные аннотации GPT-4 и статьи GigaChat и YandexGPT написаны без них. Три из пяти машинных текстов старая версия поймала случайно, на ошибке с «в конечном итоге».

Модели 2026 года по лексике чистые. Их выдаёт обёртка ответа: вступление «Вот вариант…», предложение доработать, признание в домысле. Правила обёртки подобраны на тех же 24 текстах, так что цифра в последней строке завышена. Если человек скопировал только сам текст, без обёртки, скрипт его почти не видит.

Слабые места корпуса. Четыре машинных текста из датасетов это короткие научные аннотации. Пример из Википедии склеен из шести фрагментов. У 24 новых текстов восемь общих тем. Живых текстов в жанрах лендинга, документации API и делового письма нет.

Файлы `writer/before_*` и `writer/after_*` это выход `write-ru` до и после коммита `60a7649` на тех же брифах, с журналами прогона. Скрипт у обеих версий даёт «следов нет».

## Контрольный набор

Папка `texts/holdout/`. На этих текстах правила не подбирались, они проверяют, что правила работают на новых данных.

- `hg_*`: 24 сырых ответа Sonnet 5.5, Opus 5.5 и Fable 5.1 на брифы из [briefs-holdout.md](briefs-holdout.md). Темы другие, чем в `briefs.md`. В половине брифов просьба «только текст».
- `hh_*`: 16 живых текстов до ноября 2022 года в жанрах, которых не хватало: лендинги, «О нас», деловые письма, документация API, региональные новости.

| Группа | Следов нет | Слабые | Сильные |
|--------|------------|--------|---------|
| hg, брифы без запрета комментариев (12) | 1 | 9 | 2 |
| hg, «только текст» (12) | 10 | 2 | 0 |
| hh, живые (16) | 14 | 2 | 0 |

Обёртку ответа правила ловят и на новых темах: 11 из 12, пропущена аннотация Opus, которую он написал вовсе без обёртки. Без обёртки скрипт почти слеп: 2 из 12.

**Профиль вёрстки проверен и не принят.** Шесть признаков: жирный от одного раза на тысячу знаков, тире от 1,5, буква «ё», средняя фраза до 14 слов, абзацы из одной фразы от 40%, нет скобок. На обучающих текстах правило «4 из 6» отметило 19 из 24 машинных и 1 из 21 живого. На контрольных 15 из 24 машинных и 3 из 16 живых («О нас» и документация: короткие фразы и абзацы там норма жанра). Каждый шестой живой текст с ложной находкой это слишком много, в каталог профиль не вошёл.

### Источники контрольного набора

| Файл | Метка | Профиль | Дата | Источник | Как проверена дата |
|------|-------|---------|------|----------|--------------------|
| hh_about_brenda | human | full | 2020-07-15 | https://web.archive.org/web/20200715165709id_/https://brenda.ru/about | снимок веб-архива 2020-07-15, © 2018 на странице |
| hh_about_mastersky | human | full | 2021-01-25 | https://web.archive.org/web/20210125140653id_/https://www.mastersky.pro/about/ | снимок веб-архива 2021-01-25 |
| hh_about_vkusleba | human | full | 2021-12-18 | https://web.archive.org/web/20211218023818id_/https://bakeryvkushleba.ru/ | снимок веб-архива 2021-12-18 |
| hh_doc_amocrm | human | tech | 2020-12-09 | https://web.archive.org/web/20201209093109id_/https://www.amocrm.ru/developers/content/api/account | снимок веб-архива 2020-12-09, © 2009-2020 на странице |
| hh_doc_bitrix | human | tech | 2021-01-23 | https://web.archive.org/web/20210123145130id_/https://dev.1c-bitrix.ru/rest_help/ | снимок веб-архива 2021-01-23, © 2001-2021 на странице |
| hh_doc_ymaps | human | tech | 2020-12-22 | https://web.archive.org/web/20201222004809id_/https://yandex.ru/dev/maps/jsapi/doc/2.1/quick-start/index.html/ | снимок веб-архива 2020-12-22, © 2020 на странице |
| hh_land_argo | human | full | 2021-01-27 | https://web.archive.org/web/20210127090751id_/https://www.argoclass.ru/ | снимок веб-архива 2021-01-27, лендинг автошколы |
| hh_land_avtoorel | human | full | 2021-01-21 | https://web.archive.org/web/20210121230017id_/http://avtoshkolaorel.ru/ | снимок веб-архива 2021-01-21, лендинг автошколы |
| hh_land_beowulf | human | full | 2021-01-19 | https://web.archive.org/web/20210119180955id_/https://beowulf.school/ | снимок веб-архива 2021-01-19, лендинг школы английского (отзывы датированы 2017-2019) |
| hh_land_lavka | human | full | 2021-01-24 | https://web.archive.org/web/20210124162327id_/http://lavkapekarya.ru/ | снимок веб-архива 2021-01-24, лендинг сети булочных (в тексте новости от декабря 2020) |
| hh_letter_arenda | human | full | 2020-04-23 | https://vc.ru/legal/122465-shablon-pisma-ob-umenshenii-arendnoi-platy-v-svyazi-s-koronavirusom | datePublished 2020-04-23 на странице vc.ru |
| hh_letter_buslik | human | full | 2020-03-24 | https://probusiness.io/management/6906-gendirektor-buslik-napisal-partneram-pismo-o-fors-mazhore-posmotrite-vozmozhno-i-vam-pridetsya-eto-sdelat.html | datePublished 2020-03-24 в разметке страницы |
| hh_letter_tinkov | human | full | 2017-01-20 | https://vc.ru/flood/21435-tinkoff-nocoffee | datePublished 2017-01-20 на странице vc.ru |
| hh_news_chelkp | human | full | 2022-03-24 | https://www.chel.kp.ru/online/news/4678784/ | article:published_time 2022-03-24 в разметке страницы KP.RU Челябинск |
| hh_news_ngs | human | full | 2021-04-17 | https://ngs.ru/text/gorod/2021/04/17/69869948/ | datePublished 2021-04-17 в разметке страницы НГС (Новосибирск) |
| hh_news_perm_topol | human | full | 2019-12-05 | https://59.ru/text/gorod/2019/12/05/66385414/ | datePublished 2019-12-05 в разметке страницы 59.ru (Пермь) |

## Источники

| Файл | Метка | Профиль | Дата | Источник | Происхождение |
|------|-------|---------|------|----------|---------------|
| h_ainl_abstract_0 | human | science | до 2025 | https://huggingface.co/datasets/iis-research-team/AINL-Eval-2025 (dev_full.csv) | метка датасета `abstract`, аннотация из статьи |
| h_ainl_abstract_1 | human | science | до 2025 | то же | то же |
| h_cl_chto_takoe_ling | human | science | 2019 | https://cyberleninka.ru/article/n/chto-takoe-lingvistika | дата публикации на странице |
| h_cl_formal_ling | human | science | 2017 | https://cyberleninka.ru/article/n/russkiy-yazyk-i-formalnaya-lingvistika | то же |
| h_cl_ru_internet | human | science | 2013 | https://cyberleninka.ru/article/n/russkiy-yazyk-i-internet | то же |
| h_full_tinkoff_about | human | full | 2021-01-22 | https://web.archive.org/web/20210122203717id_/https://www.tinkoff.ru/about/ | снимок веб-архива |
| h_github_readme_ru | human | tech | 2019-09-01 | https://github.com/devopshq/ExampleProject/blob/master/README.md | последний коммит в README, есть «Введение» |
| h_gov_press | human | full | 2021-04-15 | http://government.ru/news/42000/ | дата в тексте, канцелярит |
| h_habr_interview | human | post | 2020-09-12 | https://habr.com/ru/post/490000/ | дата публикации на странице |
| h_habr_qsoa | human | tech | 2020-11-08 | https://habr.com/ru/post/525000/ | то же |
| h_habr_revit | human | tech | 2021-04-01 | https://habr.com/ru/post/550000/ | то же, пункты с жирным заголовком |
| h_habr_webrtc | human | tech | 2019-12-13 | https://habr.com/ru/post/480000/ | то же |
| h_legal_ivi_agreement | human | legal | 2018-01-26 | https://web.archive.org/web/20210211005936id_/https://www.ivi.ru/info/agreement | редакция в тексте, снимок 2021 |
| h_legal_yandex_tos | human | legal | 2020-12-31 | https://web.archive.org/web/20201231212051id_/https://yandex.ru/legal/rules/ | снимок веб-архива |
| h_letter_minfin_granty | human | full | 2021-06-22 | https://base.garant.ru/401478560/ | дата в заголовке письма Минфина, N 03-03-06/1/49096 |
| h_letter_minfin_ndfl | human | full | 2021-12-01 | https://www.kontur-extern.ru/info/normativ/document/8/410231-pismo-fns-rf-ot-07-12-2021-n-bs-4-11-17021 | дата в тексте: письмо Минфина N 03-04-07/97412, приложение к письму ФНС от 07.12.2021; фрагмент |
| h_letter_minfin_vklad | human | full | 2021-06-09 | https://base.garant.ru/401477708/ | дата в заголовке письма Минфина, N 03-03-06/1/45468; первые две трети письма |
| h_letter_ppt_lizing | human | full | 2020-07-20 | https://ppt.ru/art/dokumenty/instruktsiya-oformlyaem-pismo-ob-otsrochke-platezhey-po-lizingu | datePublished и dateModified 2020-07-20 в разметке; образец письма лизинговой компании |
| h_letter_ppt_otsrochka | human | full | 2020-06-09 | https://ppt.ru/art/oplata/kak-prosit-ob-otsrochke-platezha | datePublished и dateModified 2020-06-09 в разметке; образец просьбы об отсрочке |
| h_letter_ppt_reklamatsiya | human | full | 2020-11-28 | https://ppt.ru/art/pretenziya/reklamatsiya | datePublished и dateModified 2020-11-28 в разметке; образец рекламации с условными реквизитами |
| h_letter_spmag_otvet | human | full | 2018-11-13 | https://spmag.ru/articles/otvet-na-pretenziyu-obrazec | дата 13.11.2018 на странице, в письме исх. от 30.10.2018; в разметке даты нет |
| h_letter_yandex_dbs_claim | human | full | 2021-05-24 | https://vc.ru/claim/249799-za-ves-period-sotrudnichestva-yandeks-market-ni-razu-ne-zaplatil-nam | datePublished 2021-05-24 в разметке; публичная претензия магазина, фрагмент |
| h_letter_yandex_pvz_open | human | full | 2021-07-20 | https://vc.ru/trade/271697-yandeks-market-stavit-pod-ugrozu-i-zakrytie-punktov-vydachi-obrashchenie | datePublished 2021-07-20 в разметке; открытое письмо владельцев ПВЗ, начало |
| h_letter_yoomoney_partner | human | full | 2021-01-12 | https://vc.ru/claim/196039 | datePublished 2021-01-12 в разметке; письмо ЮMoney партнёру, процитировано в посте |
| h_lj_dublin | human | post | 2016-05-22 | https://travel-fanat.livejournal.com/131404.html | дата записи ЖЖ |
| h_lj_slovakia | human | post | 2016-05-08 | https://travel-fanat.livejournal.com/129440.html | то же |
| h_rt_press | human | full | 2021-11-09 | https://www.company.rt.ru/press/news_ir/news/d461086/ | пресс-релиз, дата в тексте |
| h_tg_tema_380 | human | post | 2018-02-15 | https://t.me/temalebedev/380 | дата сообщения |
| h_tg_tema_388 | human | post | 2018-02-16 | https://t.me/temalebedev/388 | то же |
| h_vc_news_x5 | human | full | 2021-01-22 | https://vc.ru/trade/199693-vladelec-pyaterochek-otchitalsya-o-roste-vyruchki-cifrovyh-servisov-pochti-v-pyat-raz-v-2020-godu-do-20-1-mlrd-rubley | дата публикации на странице |
| h_vc_smartofood | human | full | 2021-11-25 | https://vc.ru/food/324612-smartofud-ot-malenkoi-dostavki-do-it-startapa-kak-restoranu-konkurirovat-na-ravnyh-s-krupnym-brendom | то же |
| m_ainl_gemma_0 | machine | science | 2025 | https://huggingface.co/datasets/iis-research-team/AINL-Eval-2025 (dev_full.csv) | метка датасета: gemma-2-27b |
| m_ainl_gpt_0 | machine | science | 2025 | то же | gpt-4-turbo |
| m_ainl_gpt_1 | machine | science | 2025 | то же | gpt-4-turbo |
| m_ainl_llama_0 | machine | science | 2025 | то же | llama-3.3-70b |
| m_llmtrace_gemma_article | machine | post | 2025 | https://huggingface.co/datasets/iitolstykh/LLMTrace_detection (valid.jsonl, topic_id 6c3fbeeae71b593c3464002d5851aa26) | метка датасета: gemma-2-27b-it |
| m_llmtrace_gigachat_article | machine | tech | 2025 | то же, topic_id f2538507b5c235eb37017e4231cdf037 | gigachat |
| m_llmtrace_gigachatmax_news | machine | full | 2025 | то же, topic_id 38b316e73360ee073604f75e6c67e2cb | GigaChat-Max |
| m_llmtrace_gpt35_news | machine | full | 2025 | то же, topic_id 4628efb60bdc1511abf22ae8be8bbafc | gpt-3.5 |
| m_llmtrace_yagpt_article | machine | full | 2025 | то же, topic_id 717757ef60b4e7abde626042f399b5b8 | yagpt |
| m_vc_polar | machine | post | 2025-03-26 | https://vc.ru/offline/1886866-kak-ya-promenyal-ofis-na-polyarnuyu-stanciyu-zapiski-aitishnika-vo-ldah | автор признался в https://dtf.ru/chatgpt/3804931 (2025-06-02): текст написал Claude, правка лёгкая |
| m_wiki_prgen_examples | machine | full | 2025 | https://ru.wikipedia.org/wiki/Википедия:Признаки_сгенерированности_текста | шесть примеров со страницы, склеены в один файл |
