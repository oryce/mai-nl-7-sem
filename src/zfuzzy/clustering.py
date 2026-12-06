"""Группировка нечётких величин по сходству их alpha-сечений.

Один объект — вся функция принадлежности, представленная FuzzyNumber.
Расстояние между объектами вычисляет FuzzyNumber.distance по левой и правой
границам на всех уровнях. Столбцы «Ранг» и «Ширина» не заменяют эти данные:
две функции могут иметь одинаковый ранг, но отличаться формой и расстоянием.

Агломеративный алгоритм начинает с одиночных групп и объединяет ближайшие.
Полная связь определяет расстояние между группами по самой далёкой паре
их членов. Она позволяет ограничить диаметр каждой итоговой группы.
Реализация собственная, без sklearn, NumPy и SciPy.
"""

from dataclasses import dataclass
from math import isfinite

from .core import FuzzyNumber, Interval


@dataclass(frozen=True)
class ClusterResult:
    """Итог разбиения с нумерацией объектов и групп от нуля.

    Attributes:
        labels: labels[i] — номер кластера входного объекта numbers[i].
            GUI прибавляет 1 для отображения пользователю.
        clusters: Группы индексов входных объектов. Индексы внутри каждой
            группы упорядочены; группы отсортированы по первому индексу.
        representatives: По одному FuzzyNumber на группу. На каждом
            уровне усреднены левые и правые границы членов группы.
            Это новая средняя форма, не обязательно исходный объект.
        diameters: Максимальное попарное расстояние между членами
            каждой группы; для одиночной группы равно нулю.

    representatives[j], diameters[j] и clusters[j] относятся к одной
    группе j. Представители нужны для графика; при слияниях алгоритм
    использует полную связь между членами, а не расстояния до представителей.
    """

    labels: tuple
    clusters: tuple
    representatives: tuple
    diameters: tuple


def cluster(numbers, *, k=None, threshold=None):
    """Последовательно объединять ближайшие группы методом полной связи.

    Args:
        numbers: Непустой набор FuzzyNumber с одинаковой сеткой alpha.
        k: Желаемое число групп, целое от 1 до N. Выполнить N-k слияний;
            ограничений на диаметр в этом режиме нет.
        threshold: Конечный неотрицательный максимальный диаметр.
            Число групп определяется автоматически. Задать ровно один
            из параметров k и threshold, второй оставить None.

    Расстояние полной связи между группами C1 и C2:
        D(C1,C2) = max(d(a,b) for a in C1 for b in C2),
    где d — FuzzyNumber.distance. Это самая далёкая межгрупповая пара.

    Шаги алгоритма:
        1. Каждый объект образует одиночную группу; вычислить все d(a,b).
        2. Выбрать пару групп с минимальным D. При равенстве расстояний
           выбрать пару по идентификаторам групп; новые ID возрастают.
        3. В режиме threshold остановиться, если выбранное D > threshold.
           Равенство порогу допускается. Иначе объединить выбранную пару.
        4. Для любой оставшейся группы C обновить расстояние:
           D(C1 union C2,C) = max(D(C1,C),D(C2,C)). Самая далёкая пара
           с объединением принадлежит одной из двух старых групп.
        5. Повторять до нужного k или до запрета следующего слияния.

    Диаметр объединения — максимум диаметров старых групп и их полной
    связи D. Одиночные группы имеют диаметр 0, поэтому запрет слияний
    с D > threshold гарантирует итоговые диаметры <= threshold.
    Алгоритм жадный: он не ищет глобально лучшее разбиение или минимальное
    возможное число групп при заданном ограничении диаметра.

    После слияний для каждой группы C строится представитель:
        L_rep(alpha_i) = sum(L_A(alpha_i) for A in C)/len(C),
        R_rep(alpha_i) = sum(R_A(alpha_i) for A in C)/len(C).
    Средние сохраняют вложенность сечений. Представитель может не быть
    z-величиной или членом исходного набора; это не медоид.

    Пример: для точечных величин 0,1,10,11 расстояние равно |x-y|.
    Сначала сливаются 0 и 1 (D=1), затем 10 и 11 (D=1). Между полученными
    группами D=max(10,11,9,10)=11. При k=2 или threshold=1 остаются
    {0,1} и {10,11}, их диаметры равны 1, представители — 0.5 и 10.5.
    При k=1 произойдёт ещё одно слияние в группу диаметра 11;
    при threshold=0.5 останутся четыре одиночные группы.

    Начальные расстояния требуют O(N**2*M), поиск ближайших групп —
    O(N**3); хранение расстояний и сечений — O(N**2+N*M), где M — число
    уровней. Расчёт предназначен для учебных наборов порядка 100–300.

    Returns:
        ClusterResult: метки, состав групп, средние формы и диаметры.

    Raises:
        ValueError: Пустой набор, неверный режим или параметры, разные
            сетки alpha у сравниваемых объектов.
    """
    numbers = tuple(numbers)
    n = len(numbers)
    if not n:
        raise ValueError("Пустой набор")
    if (k is None) == (threshold is None):
        raise ValueError("Задайте только k или только threshold")
    if k is not None and (not isinstance(k, int) or not 1 <= k <= n):
        raise ValueError("Необходимо целое 1 <= k <= N")
    if threshold is not None and (not isfinite(threshold) or threshold < 0):
        raise ValueError("Порог должен быть конечным и неотрицательным")
    groups = {i: [i] for i in range(n)}
    distances = {(i, j): numbers[i].distance(numbers[j]) for i in range(n) for j in range(i + 1, n)}
    original = distances.copy()
    next_id = n
    while len(groups) > (k if k is not None else 1):
        (a, b), d = min(distances.items(), key=lambda item: (item[1], item[0]))
        if threshold is not None and d > threshold:
            break
        others = sorted(set(groups) - {a, b})
        for c in others:
            da = distances[tuple(sorted((a, c)))]
            db = distances[tuple(sorted((b, c)))]
            distances[(c, next_id)] = max(da, db)
        distances = {
            pair: value for pair, value in distances.items() if a not in pair and b not in pair
        }
        groups[next_id] = groups.pop(a) + groups.pop(b)
        next_id += 1
    members = sorted((tuple(sorted(g)) for g in groups.values()), key=lambda g: g[0])
    labels = [0] * n
    reps, diameters = [], []
    for label, group in enumerate(members):
        for i in group:
            labels[i] = label
        cuts = tuple(
            Interval(
                sum(numbers[i].cuts[j].left for i in group) / len(group),
                sum(numbers[i].cuts[j].right for i in group) / len(group),
            )
            for j in range(len(numbers[0].alphas))
        )
        reps.append(FuzzyNumber(numbers[0].alphas, cuts, f"Кластер {label + 1}"))
        diameters.append(max((original[(i, j)] for i in group for j in group if i < j), default=0))
    return ClusterResult(tuple(labels), tuple(members), tuple(reps), tuple(diameters))
