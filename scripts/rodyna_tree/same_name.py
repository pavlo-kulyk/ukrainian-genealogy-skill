"""Чи це одне ім'я, записане по-різному: іншою абеткою (Ivan Koval), іншою мовою (Иван, Jan) або по-церковному (Алексій).

``skeleton`` зводить написання до спільного вигляду, ``GIVEN`` – відповідники імен, які за буквами не збігаються.
Збіг означає лише однакове ім'я, а не ту саму людину. Файл копіюють до інших проєктів без змін.
"""
from __future__ import annotations

import re
import unicodedata

_CYRILLIC = dict(zip("абвгґдеєёжзиіїйклмнопрстуфхцчшщыэюяѣѳѵ", (
    "a", "b", "v", "h", "h", "d", "e", "e", "e", "z", "z", "i", "i", "i", "i", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f", "h", "c", "c",
    "s", "s", "i", "e", "iu", "ia", "e", "f", "i")))
_LATIN = (("shch", "s"), ("szcz", "s"), ("sch", "s"), ("sh", "s"), ("sz", "s"), ("tch", "c"), ("ch", "c"), ("cz", "c"), ("ts", "c"), ("tz", "c"),
          ("zh", "z"), ("rz", "z"), ("kh", "h"), ("ph", "f"), ("th", "t"), ("ck", "k"), ("x", "ks"), ("w", "v"), ("g", "h"), ("j", "i"), ("y", "i"),
          ("ł", "l"), ("ß", "s"))

# одне ім'я в рядку: українською, по-церковному, російською, польською, англійською, німецькою
GIVEN = """
Павло Павел Paul Paulus Pawel
Петро Петр Peter Piotr
Іван Іоанн Иоанн Йоан John Jan Johann Johannes Ivan
Олексій Алексій Алексей Alexius Alexey Aleksy
Олександр Александр Alexander Aleksander Oleksander
Олександра Александра Alexandra Aleksandra
Микола Николай Ніколай Миколай Nicholas Nikolai Mikolaj Nicolaus
Михайло Михаил Михаїл Michael Mikhail Michal Mykhailo
Дмитро Димитрій Дмитрий Димитрий Demetrius Dmitry Dymitr
Федір Феодор Федор Теодор Theodore Theodor Teodor Fedir
Кузьма Косма Козьма Cosmas Kosma
Василь Василій Василий Basil Vasily Bazyli Vasyl
Григорій Григорий Gregory Grzegorz Gregor Hryhorii Грицько
Георгій Георгий Юрій Юрий Єгор Егор George Jerzy Georg
Яків Яков Іаков Jacob Jakub Jakob James
Йосип Осип Іосиф Иосиф Joseph Jozef Josef
Степан Стефан Stephen Szczepan Stefan Steven
Андрій Андрей Andrew Andrzej Andreas
Сергій Сергей Sergius Sergei
Семен Симеон Симон Simon Szymon Simeon
Данило Даниил Даниїл Daniel
Гаврило Гавриил Гавриїл Gabriel
Ілля Илья Ілія Илия Elias Eliasz Elijah
Лука Лукаш Luke Lukasz Lucas
Матвій Матвей Матфей Матфій Matthew Mateusz Matthias
Марко Марк Mark Marek Marcus
Пилип Филипп Филип Philip Filip
Хома Фома Thomas Tomasz
Панас Опанас Афанасій Афанасий Athanasius Atanazy
Юхим Єфим Ефим Євфимій Евфимий Euthymius
Остап Євстафій Евстафий Eustace Eustachy
Микита Никита Нікіта Nicetas
Кирило Кирилл Кирил Cyril Cyryl
Тимофій Тимофей Тимотей Timothy Tymoteusz
Захар Захарій Захарий Zachary Zachariasz
Лев Леон Leo Leon
Олег Oleg
Володимир Владимир Vladimir Wlodzimierz
Антон Антоній Антоний Anthony Antoni Anton
Євген Евгений Євгеній Eugene Eugeniusz
Терентій Терешко Терентий Terence
Ганна Анна Anna Anne Hanna Ann Hannah
Марія Мария Мар'я Mary Maria Marie
Олена Єлена Елена Гелена Helen Helena Elena
Єлизавета Єлисавета Елизавета Елисавета Elizabeth Elzbieta Elisabeth
Катерина Екатерина Єкатерина Catherine Katarzyna Katharina Katherine
Параска Параскева Парасковія Прасковья Paraskeva
Євдокія Евдокия Явдоха Eudokia Evdokia
Єфросинія Євфросинія Ефросинья Пріська Euphrosyne
Юлія Юліанія Уляна Ульяна Иулиания Juliana Julia
Ірина Ирина Ярина Орина Irene Irena
Тетяна Татьяна Татіана Tatiana
Наталія Наталья Наталка Natalie Natalia
Ксенія Ксения Оксана Аксинья Xenia Oksana
Меланія Мелания Маланка Melania Melanie
Агафія Агафья Гапка Гафія Agatha Agata
Феодосія Феодосия Тодоська Федосія Theodosia
Текля Фекла Thecla Tekla
Пелагія Пелагея Палажка Pelagia
Софія София Софья Sophia Zofia Sophie
Христина Кристина Christina Krystyna
Марта Марфа Martha Marta
Мотрона Мотря Матрона Матрена Matrona
Настасія Анастасія Анастасия Anastasia
Варвара Barbara
Домна Домнікія Домникия Dominica
"""


def skeleton(word: str) -> str:
    """«Коваль», «Koval» і «Kowal» -> одна основа; «Софія» і «Sofiya» -> «sofia»."""
    s = unicodedata.normalize("NFC", word).lower()
    s = "".join(_CYRILLIC.get(c, c) for c in s)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    if re.search("[a-z]", word.lower()):
        for a, b in _LATIN:
            s = s.replace(a, b)
    s = re.sub(r"[^a-z]", "", s.replace("ie", "e"))
    return re.sub(r"(.)\1+", r"\1", s)


_GROUPS: dict[str, set[int]] = {}
for _n, _line in enumerate(GIVEN.strip().splitlines()):
    for _word in _line.split():
        _GROUPS.setdefault(skeleton(_word), set()).add(_n)


def words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:['\u2019\u02bc`-][^\W\d_]+)*", unicodedata.normalize("NFC", text))


def matches(query: str, name: str) -> bool:
    """Чи кожне слово запиту є в імені, хай і в іншому написанні. Початок слова теж годиться."""
    have = [skeleton(w) for w in words(name)]
    want = [skeleton(w) for w in words(query)]
    if not want or not all(want):
        return False
    # повне ім'я має збігтися цілком («Анна» – не «Анастасія»), решта слів може бути початком («Ков» – «Koval»)
    return all(any(w == h or (_GROUPS[w] & _GROUPS.get(h, set()) if w in _GROUPS else len(w) > 2 and h.startswith(w)) for h in have) for w in want)
