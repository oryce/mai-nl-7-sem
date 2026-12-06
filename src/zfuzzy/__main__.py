import argparse
import json
from pathlib import Path

from . import ZDistribution, cluster, generate, make_logger, save_numbers


def main():
    parser = argparse.ArgumentParser(
        description="Нечёткие z-величины: GUI или воспроизводимая демонстрация"
    )
    parser.add_argument("--demo", action="store_true", help="Демонстрация без GUI")
    parser.add_argument("--n", type=int, default=150)
    parser.add_argument("--seed", type=int, default=42)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--k", type=int)
    mode.add_argument("--threshold", type=float)
    parser.add_argument("--levels", type=int, default=81)
    parser.add_argument("--alpha-min", type=float, default=0.001)
    parser.add_argument("--out", default="output")
    parser.add_argument("--plot", action="store_true", help="Сохранить PNG с помощью matplotlib")
    parser.add_argument(
        "--alpha", type=float, default=0.5, help="Уровень сечения для точечного графика (m, l)"
    )
    args = parser.parse_args()
    if not args.demo:
        from .gui import main as gui_main

        gui_main()
        return
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    logger = make_logger(out / "session.log")
    try:
        numbers = generate(args.n, args.seed, args.levels, args.alpha_min)
        save_numbers(out / "numbers.json", numbers)
        logger.info(
            "N=%s seed=%s levels=%s alpha_min=%s", args.n, args.seed, args.levels, args.alpha_min
        )
        for f in numbers:
            logger.info("VALUE %s %s %s", f.name, f.alphas, [(c.left, c.right) for c in f.cuts])
        opts = (
            {"threshold": args.threshold}
            if args.threshold is not None
            else {"k": args.k if args.k is not None else 3}
        )
        result = cluster(numbers, **opts)
        summary = {
            "parameters": vars(args),
            "clustering": opts,
            "labels": result.labels,
            "clusters": [
                {
                    "id": i + 1,
                    "members": [j + 1 for j in group],
                    "size": len(group),
                    "diameter": result.diameters[i],
                }
                for i, group in enumerate(result.clusters)
            ],
        }
        (out / "clusters.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        save_numbers(out / "representatives.json", result.representatives)
        # Отдельный пример с контролируемыми параметрами и одной сеткой.
        grid = numbers[0].alphas
        a = ZDistribution(6, 10, 1, 1).fuzzy(grid, "A")
        b = ZDistribution(8, 12, 2, 0.8).fuzzy(grid, "B")
        operations = [a, b, a + b, a - b, a * b, a / b]
        save_numbers(out / "arithmetic.json", operations)
        logger.info("COMPARE A,B=%s DISTANCE=%s", a.compare(b), a.distance(b))
        for f in operations:
            logger.info("ARITHMETIC %s rank=%s cuts=%s", f.name, f.representative(), f.cuts)
        for row in summary["clusters"]:
            text = f"Кластер {row['id']}: N={row['size']}, диаметр={row['diameter']:.6g}"
            print(text)
            logger.info(text)
        if args.plot:
            plot(out, numbers, result, operations, args.alpha)
        print(f"Результаты: {out.resolve()}")
    except (ValueError, OverflowError, ZeroDivisionError) as exc:
        logger.exception("Ошибка параметров или численного диапазона")
        parser.error(str(exc))


def plot(out, numbers, result, operations, alpha):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for f in operations:
        axes[0].plot(
            [c.left for c in f.cuts] + [c.right for c in reversed(f.cuts)],
            list(f.alphas) + list(reversed(f.alphas)),
            label=f.name,
        )
    axes[0].set(xlabel="x", ylabel="μ(x)", title="Арифметика α-сечений")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)
    for label, members in enumerate(result.clusters):
        ms, ls = zip(*(numbers[i].midpoint_length(alpha) for i in members))
        axes[1].scatter(ms, ls, s=20, color=f"C{label % 10}", label=f"Кластер {label + 1}")
    axes[1].set(
        xlabel="m — середина α-сечения",
        ylabel="l — длина α-сечения",
        title=f"Проекция величин на плоскость (m, l), α={alpha:g}",
    )
    if len(result.clusters) <= 12:
        axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "plots.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
