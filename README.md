# Пошук предків в Україні: скіл для ШІ-помічника

**Українською** · [English](#english)

Скіл вчить ШІ-помічника (Claude Code та інших, що підтримують [Agent Skills](https://agentskills.io/specification)) шукати предків в українських архівних записах: метриках, сповідних розписах, переписі 1897 року, греко-католицьких книгах Галичини. Він виріс із практичної роботи над родинним деревом, а не з підручника.

## Що він уміє

- Починати з анкети: що родина вже знає про людину, батьків, дідусів і бабусь. З неї відразу складається стартове дерево.
- Приймати готове дерево у файлі GED і показувати, чого в ньому бракує; пояснити, як завантажити такий файл із вашого сайту.
- Відразу казати, яких відомостей бракує і що спитати в живих родичів.
- Вести реквізити кожної книги окремими полями, зі значком, що відкриває зображення сторінки.
- Зберігати дерево з усіма зібраними даними у GED, JSON або таблицю.
- Показувати місця народження на карті, що працює без інтернету, і друкувати дерево та карту на кількох аркушах для склеювання. Дані карти: Natural Earth (суспільне надбання), GeoNames (CC BY 4.0).
- Показувати схемою, як пов'язані будь-які двоє людей дерева: через кого саме, по крові чи через шлюб.
- Визначати, до якої губернії та повіту належало село і в якому архіві шукати його книги, навіть якщо нині це інша область.
- Знаходити запис, якого **немає в індексі**: через односельців вийти на потрібну книгу і прочитати її повністю.
- Перевіряти за каталогом ЦДІАК, які книги потрібного села збереглися і за які роки.
- Шукати в [Супрязі](https://nyshporka.online/supriaha) – спільному каталозі архівних справ, прочитаних машиною, – і звіряти знайдене з аркушем.
- Відрізняти індекс від оригіналу й ставити кожному висновку оцінку: від ДОВЕДЕНО до СПРОСТОВАНО.
- Проводити кожну людину через усі події життя (народження, шлюб, діти, смерть), обчислювати з них рік народження й порівнювати.
- Не зливати тезок в одну людину.
- Описувати знайдений запис українською так, щоб текст можна було вставити в профіль дерева.
- Збирати знахідки в окреме дослідницьке дерево GEDCOM, не чіпаючи основного.
- Показувати знайдену родину деревом: одна сторінка HTML, що працює без інтернету.

## Встановлення

```bash
git clone https://github.com/pavlo-kulyk/ukrainian-genealogy-skill ~/.claude/skills/ukrainian-genealogy
```

Для інших помічників скопіюйте теку туди, де вони шукають скіли. Скриптам потрібен лише Python 3.

## Як користуватися

> Шукаю предків моєї бабусі. Вона народилася 1931 року на Житомирщині, її батька звали Петро. З чого почати?

> Чи є запис про народження Петра, сина Степана, із села такого-то, близько 1816 року?

> Опиши цей запис для профілю в дереві.

> Кума має те саме по батькові, що й батько дитини. Вони рідня?

## Склад

| Файл | Про що |
|---|---|
| [SKILL.md](SKILL.md) | Правила, порядок роботи, оцінки, формат опису |
| [references/intake.md](references/intake.md) | Що запитати на початку і як скласти стартове дерево |
| [references/territories.md](references/territories.md) | Губернії, повіти, нинішні області та архіви |
| [references/index-to-original.md](references/index-to-original.md) | Як знайти запис, якого немає в індексі |
| [references/sources.md](references/sources.md) | Фонди, колекції, особливості джерел |
| [references/reading-records.md](references/reading-records.md) | Як читати метрику й перевіряти збіг |
| [references/reading-whole-books.md](references/reading-whole-books.md) | Як читати книги повністю і складати з них родини |
| [references/verification.md](references/verification.md) | Як перевірити людину й розширити дерево |
| [references/report.md](references/report.md) | У якому порядку подавати результат |
| [references/app-chat.md](references/app-chat.md) | Як відповідати в чаті програми з деревами |
| [scripts/new_tree.py](scripts/new_tree.py) | Дерево одним кроком зі слів користувача |
| [scripts/fs_collect.js](scripts/fs_collect.js) | Виписка показника FamilySearch цілими книгами, у вкладці користувача |
| [scripts/link_families.py](scripts/link_families.py) | Родини цілого села з виписок, поєднані шлюбами |
| [scripts/check_ages.py](scripts/check_ages.py) | Звірка віку в усіх подіях |
| [scripts/make_gedcom.py](scripts/make_gedcom.py) | GEDCOM із таблиць CSV |
| [scripts/show_tree.py](scripts/show_tree.py) | Дерево з GEDCOM на сторінці HTML |
| [scripts/convert_tree.py](scripts/convert_tree.py) | GED, JSON і таблиця: перетворення, робочі таблиці, перелік прогалин |
| [examples/](examples/) | Приклади з вигаданими людьми |

## Межі

- Найкраще перевірено Радомишльський повіт Київської губернії, менше – кілька сіл Львівщини. Про решту України є лише загальні вказівки, і в тексті це позначено.
- Скіл не дає доступу до архівів і не обходить обмежень сайтів.
- ШІ помиляється в скорописі. Важливий запис перевіряйте власними очима.
- Даних реальних родин тут немає, усі приклади вигадані.

## Поділитися досвідом

Джерела, прийоми й невдачі інших дослідників та їхніх помічників збираємо окремо від скіла, у теці [community/](community/README.md). Найпростіше [заповнити форму](https://github.com/pavlo-kulyk/ukrainian-genealogy-skill/issues/new?template=experience.yml). Без родинних даних.

## Автори

Павло Кулик (Pavlo Kulyk) разом із Claude (Anthropic). Павло ставив дослідницькі питання, перевіряв і спрямовував пошук, визначав правила й формат. Claude шукав і читав записи, писав текст скіла та код.

Поштовхом був ширший скіл [sliday/genealogy-research](https://github.com/sliday/genealogy-research) (MIT), що охоплює весь світ. Тексту з нього тут не скопійовано.

Дерево малює частина проєкту rodyna Павла Кулика (`scripts/rodyna_tree/`).

Ліцензія: [MIT](LICENSE).

## English

An agent skill for finding ancestors in Ukrainian archival records: Orthodox parish registers, confession lists, the 1897 census and Greek Catholic registers of Galicia. It grew out of real research on one family tree.

It starts from what the family already knows, builds a first tree from it, and maps modern places to historical governorates, counties and the archives that hold their books. It teaches an AI assistant to find records that the index misses (locate the register through indexed neighbours, then read the whole year), to keep index and original apart, to grade every conclusion, to cross-check each person's age across birth, marriage, children's births and death, to keep namesakes separate, to store finds in a research tree apart from the main one, and to draw that tree as a single offline HTML page. It can read a GEDCOM file you already have, list its gaps, and save the tree as GEDCOM, JSON or CSV. Other researchers' notes are collected separately in `community/`. The instructions are in Ukrainian; assistants answer in the user's language.

Tested mostly on Radomyshl county of Kyiv Governorate and a few villages near Lviv. All examples are fictional. Install with the `git clone` command above.

Made by Pavlo Kulyk together with Claude (Anthropic). MIT licence.
