"""Генерация, JSON, запись действий в журнал."""

import json
import logging
import random
from pathlib import Path

from .core import FuzzyNumber, Interval, ZDistribution, alpha_grid


def make_logger(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("zfuzzy." + str(path.resolve()))
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
    return logger


def generate(n=150, seed=42, levels=81, alpha_min=0.001):
    """Создать n синтетических нечётких величин на одной сетке alpha.

    Генерируются параметры функций, а не случайные значения x из плотности.
    Один элемент результата — целая FuzzyNumber с собственными сечениями.
    Для каждого элемента независимо выбираются:
        базовая область положения из {0,5,10};
        loc = область + равномерное смещение от 0.05 до 0.6;
        k1 от 5 до 11, k2 от 12 до 22, scale от 0.6 до 1.4.

    Три области нужны для наглядной демонстрации разделённых по положению
    функций. Эти метки не передаются кластеризации: она видит только
    сечения. В режиме порога число найденных групп не обязано равняться 3.

    Args:
        n: Целое число величин от 10 до 300 включительно.
        seed: Начальное состояние локального random.Random; позволяет
            повторить набор при том же генераторе и окружении, не меняя
            глобальное состояние random.
        levels: Число уровней общей сетки, передаётся в alpha_grid.
        alpha_min: Нижний сохраняемый уровень принадлежности.

    Returns:
        Список FuzzyNumber с именами Z001, Z002, ... .

    Raises:
        ValueError: n или параметры сетки вне допустимых диапазонов.
    """
    if not isinstance(n, int) or not 10 <= n <= 300:
        raise ValueError("Количество должно быть целым от 10 до 300")
    rng = random.Random(seed)
    grid = alpha_grid(levels, alpha_min)
    result = []
    # Демонстрационный набор с тремя областями положения. Метки кластеров
    # не передаются алгоритму; число найденных кластеров задаётся пользователем.
    for i in range(n):
        center = rng.choice((0.0, 5.0, 10.0))
        distribution = ZDistribution(
            rng.uniform(5, 11),
            rng.uniform(12, 22),
            center + rng.uniform(0.05, 0.6),
            rng.uniform(0.6, 1.4),
        )
        result.append(distribution.fuzzy(grid, f"Z{i + 1:03d}"))
    return result


def save_numbers(path, numbers):
    payload = {
        "format": "zfuzzy-alpha-v1",
        "numbers": [
            {"name": f.name, "alphas": list(f.alphas), "cuts": [[c.left, c.right] for c in f.cuts]}
            for f in numbers
        ],
    }
    Path(path).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )


def load_numbers(path):
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if obj.get("format") != "zfuzzy-alpha-v1":
        raise ValueError("Неизвестный формат JSON")
    numbers = [
        FuzzyNumber(
            tuple(row["alphas"]), tuple(Interval(*c) for c in row["cuts"]), str(row["name"])
        )
        for row in obj["numbers"]
    ]
    if not numbers:
        raise ValueError("Файл содержит пустой набор")
    if any(f.alphas != numbers[0].alphas for f in numbers):
        raise ValueError("Все величины должны иметь одну сетку α")
    return numbers
