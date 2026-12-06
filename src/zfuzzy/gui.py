"""Tkinter GUI. Matplotlib используется исключительно для графиков."""

import json
import queue
import sys
import threading
from bisect import bisect_right

from . import ZDistribution, alpha_grid, cluster, generate, load_numbers, make_logger, save_numbers


def main():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError as exc:
        raise SystemExit(
            "Для GUI нужен Python с Tkinter. На macOS установите Python и "
            "python-tk одной версии через Homebrew (см. README.md). "
            "На Linux установите python3-tk."
        ) from exc
    if sys.platform == "darwin" and tk.TkVersion < 8.6:
        raise SystemExit(
            f"Обнаружен устаревший Tk {tk.TkVersion} в {sys.executable}. "
            "На macOS он может показывать пустое окно. "
            "Запустите GUI через Python с Tk >= 8.6; "
            "инструкция установки есть в README.md, раздел «macOS»."
        )

    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure

    root = tk.Tk()
    root.title("Нечёткие величины — z-распределение Фишера")
    root.geometry("1240x820")
    numbers = []
    logger = make_logger("output/session.log")
    events = queue.Queue()
    busy = False
    # Результат последней кластеризации; None, пока набор не кластеризован
    # или изменён. Цвет кластера j — 'C{j % 10}' из палитры matplotlib.
    cluster_result = None
    table_ids = []
    cut_points = []
    visible_indices = []
    table_selection = ()
    level = 0.5
    level_line = None
    curve_lines = []

    parameters = ttk.LabelFrame(root, text="Ввод величины: k1 > 2, k2 > 0, scale > 0")
    parameters.pack(fill="x", padx=8, pady=5)
    values = {}
    for i, (name, default) in enumerate([("k1", "6"), ("k2", "10"), ("loc", "0"), ("scale", "1")]):
        ttk.Label(parameters, text=name).grid(row=0, column=2 * i, padx=4)
        values[name] = tk.StringVar(value=default)
        ttk.Entry(parameters, textvariable=values[name], width=10).grid(row=0, column=2 * i + 1)

    controls = ttk.Frame(root)
    controls.pack(fill="x", padx=8, pady=5)
    nvar, seedvar = tk.StringVar(value="150"), tk.StringVar(value="42")
    kvar, thresholdvar = tk.StringVar(value="3"), tk.StringVar(value="1.0")
    modevar = tk.StringVar(value="k")
    for name, variable in [
        ("N (10–300)", nvar),
        ("seed", seedvar),
        ("k", kvar),
        ("порог", thresholdvar),
    ]:
        ttk.Label(controls, text=name).pack(side="left", padx=4)
        ttk.Entry(controls, textvariable=variable, width=7).pack(side="left")
    ttk.Radiobutton(controls, text="Заданное k", variable=modevar, value="k").pack(
        side="left", padx=5
    )
    ttk.Radiobutton(controls, text="Диаметр ≤ порога", variable=modevar, value="threshold").pack(
        side="left"
    )
    sliders = ttk.Frame(root)
    sliders.pack(fill="x", padx=8, pady=5)
    slider = tk.Scale(
        sliders, label="α-срез", orient="horizontal", from_=0.01, to=1, resolution=0.01, length=220
    )
    slider.set(0.5)
    slider.pack(side="left", padx=10)
    width_slider = tk.Scale(
        sliders,
        label="Самые широкие, %",
        orient="horizontal",
        from_=0,
        to=100,
        resolution=1,
        length=220,
    )
    width_slider.pack(side="left", padx=10)

    actions = ttk.Frame(root)
    actions.pack(fill="x", padx=8)
    split = ttk.Panedwindow(root, orient="horizontal")
    split.pack(fill="both", expand=True, padx=8, pady=6)
    left, right = ttk.Frame(split), ttk.Frame(split)
    split.add(left, weight=2)
    split.add(right, weight=3)
    ttk.Label(left, text="Выбор двух строк: Ctrl+щелчок. A — строка с меньшим номером.").pack(
        anchor="w"
    )
    table = ttk.Treeview(
        left, columns=("name", "rank", "width", "cluster"), show="headings", selectmode="extended"
    )
    for col, title, width in [
        ("name", "Имя", 110),
        ("rank", "Ранг", 100),
        ("width", "Ширина", 100),
        ("cluster", "Кластер", 70),
    ]:
        table.heading(col, text=title)
        table.column(col, width=width)
    scroll = ttk.Scrollbar(left, command=table.yview)
    table.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    table.pack(fill="both", expand=True)
    tabs = ttk.Notebook(right)
    tabs.pack(fill="both", expand=True)
    figures = []
    for title in ["Кривые μ(x)", "Точки (m, l)"]:
        frame = ttk.Frame(tabs)
        tabs.add(frame, text=title)
        figure = Figure(figsize=(6, 4), dpi=100)
        figure_canvas = FigureCanvasTkAgg(figure, master=frame)
        figure_canvas.get_tk_widget().pack(fill="both", expand=True)
        figures.append((figure, figure.add_subplot(111), figure_canvas))
    (fig, ax, canvas), (points_fig, points_ax, points_canvas) = figures
    output = tk.Text(root, height=7, wrap="word")
    output.pack(fill="x", padx=8)
    status = tk.StringVar(value="Готово. Журнал: output/session.log. α от 0.001 до 1, 81 уровень.")
    ttk.Label(root, textvariable=status).pack(anchor="w", padx=8, pady=5)

    def say(text):
        output.insert("end", text + "\n")
        output.see("end")
        logger.info(text)

    def log_number(f):
        logger.info(
            "VALUE %s",
            json.dumps(
                {"name": f.name, "alphas": f.alphas, "cuts": [(c.left, c.right) for c in f.cuts]},
                ensure_ascii=False,
            ),
        )

    def refresh(result=None):
        nonlocal cluster_result, table_ids, level
        cluster_result = result
        labels = result.labels if result is not None else None
        table.delete(*table_ids)
        table_ids = [str(i) for i in range(len(numbers))]
        level = max(slider.get(), numbers[0].alphas[0] if numbers else 0)
        for i, f in enumerate(numbers):
            table.insert(
                "",
                "end",
                iid=table_ids[i],
                values=(
                    f.name,
                    f"{f.representative():.5g}",
                    f"{f.mean_width():.5g}",
                    "" if labels is None else labels[i] + 1,
                ),
            )
        filter_rows()

    def filter_rows():
        nonlocal cut_points, visible_indices, table_selection
        cut_points = [f.midpoint_length(level) for f in numbers]
        longest = max((length for _, length in cut_points), default=0)
        threshold = width_slider.get() / 100
        visible_indices = [
            i
            for i, (_, length) in enumerate(cut_points)
            if longest > 0 and length / longest > threshold
        ]
        rows = [table_ids[i] for i in visible_indices]
        visible_rows = set(rows)
        hidden_selection = [row for row in table.selection() if row not in visible_rows]
        if hidden_selection:
            table.selection_remove(*hidden_selection)
        table.set_children("", *rows)
        table_selection = table.selection()

    def curve(f, **style):
        (line,) = ax.plot([], [], markersize=4, markevery=[0], **style)
        curve_lines.append((f, line))
        # Масштаб по x охватывает всю величину, включая часть ниже α.
        ax.update_datalim([(f.cuts[0].left, 0), (f.cuts[0].right, 0)])

    def trim_curves():
        for f, line in curve_lines:
            cut = f.cut(level)
            start = bisect_right(f.alphas, level)
            alphas = list(f.alphas[start:])
            cuts = f.cuts[start:]
            xs = (
                [cut.left]
                + [c.left for c in cuts]
                + [c.right for c in reversed(cuts)]
                + [cut.right]
            )
            ys = [level] + alphas + alphas[::-1] + [level]
            line.set_data(xs, ys)
            line.set_marker("o" if level == 1 and cut.left == cut.right else "None")

    def draw():
        """Нарисовать выделенные величины или все видимые при пустом выделении."""
        nonlocal level_line
        selected = table.selection()
        ax.clear()
        curve_lines.clear()
        if selected or cluster_result is None:
            indices = [int(i) for i in selected[:12]] if selected else visible_indices
            for i in indices:
                f = numbers[i]
                curve(f, label=f.name)
        else:
            visible_labels = set()
            for i in visible_indices:
                label = cluster_result.labels[i]
                curve(numbers[i], color=f"C{label % 10}", linewidth=0.7, alpha=0.25)
                visible_labels.add(label)
            for label, f in enumerate(cluster_result.representatives):
                if label in visible_labels:
                    curve(f, color=f"C{label % 10}", linewidth=2.5, label=f.name)
        if numbers and not selected:
            # В общем виде ось охватывает набор даже при изменении состава фильтра.
            left = min(f.cuts[0].left for f in numbers)
            right = max(f.cuts[0].right for f in numbers)
            ax.update_datalim([(left, 0), (right, 0)])
        ax.autoscale_view(scaley=False)
        trim_curves()
        level_line = ax.axhline(level, color="0.3", linestyle="--", linewidth=1)
        ax.set(xlabel="x", ylabel="μ(x)", ylim=(0, 1.05))
        ax.grid(alpha=0.25)
        if 0 < len(ax.get_legend_handles_labels()[1]) <= 12:
            ax.legend(fontsize=8)
        fig.tight_layout()
        canvas.draw_idle()
        draw_points()

    def draw_points():
        """Показать видимые величины точками (m, l) их сечений на уровне level."""
        points_ax.clear()
        groups = {}
        for i in visible_indices:
            label = cluster_result.labels[i] if cluster_result is not None else None
            groups.setdefault(label, []).append(cut_points[i])
        for label in sorted(groups, key=lambda g: -1 if g is None else g):
            ms, ls = zip(*groups[label])
            if label is None:
                points_ax.scatter(ms, ls, s=18, color="0.6", label="без кластера")
            else:
                points_ax.scatter(
                    ms, ls, s=18, color=f"C{label % 10}", label=f"Кластер {label + 1}"
                )
        selected = [cut_points[int(i)] for i in table.selection()]
        if selected:
            ms, ls = zip(*selected)
            points_ax.scatter(ms, ls, s=90, facecolors="none", edgecolors="black", linewidths=1.5)
        points_ax.set(
            xlabel="m — середина α-сечения",
            ylabel="l — длина α-сечения",
            title=f"Проекция величин на плоскость (m, l), α={level:g}",
        )
        if numbers:
            # Пределы осей не зависят от α: они охватывают сечения всего диапазона
            # ползунка, поэтому при его движении видно, как точки сжимаются.
            low = max(slider.cget("from"), numbers[0].alphas[0])
            bottom = [f.midpoint_length(low) for f in numbers]
            mids = [m for m, _ in bottom] + [
                (c.left + c.right) / 2
                for f in numbers
                for a, c in zip(f.alphas, f.cuts)
                if a >= low
            ]
            longest = max(length for _, length in bottom)
            pad = 0.05 * (max(mids) - min(mids) or 1)
            points_ax.set_xlim(min(mids) - pad, max(mids) + pad)
            points_ax.set_ylim(0, 1.05 * longest or 1)
        points_ax.grid(alpha=0.25)
        if 0 < len(groups) <= 12 and cluster_result is not None:
            points_ax.legend(fontsize=8)
        points_fig.tight_layout()
        points_canvas.draw_idle()

    def slide(value):
        """Обновить видимую часть кривых и точки для выбранного α."""
        nonlocal level
        level = max(float(value), numbers[0].alphas[0] if numbers else 0)
        previous_indices = visible_indices
        filter_rows()
        if visible_indices != previous_indices:
            draw()
            return
        if level_line is not None:
            level_line.set_ydata([level, level])
            trim_curves()
            canvas.draw_idle()
        draw_points()

    def slide_width(_value):
        filter_rows()
        draw()

    def require_idle():
        if busy:
            raise ValueError("Дождитесь завершения текущей операции")

    def guarded(fn):
        def call():
            try:
                require_idle()
                fn()
            except Exception as exc:
                logger.exception("Ошибка операции")
                messagebox.showerror("Ошибка", str(exc))

        return call

    def launch(work, done):
        nonlocal busy
        busy = True
        status.set("Выполняется…")

        def worker():
            try:
                result = work()
                events.put((done, result, None))
            except Exception as exc:
                events.put((done, None, exc))

        threading.Thread(target=worker, daemon=True).start()

    def poll():
        nonlocal busy
        try:
            done, result, error = events.get_nowait()
        except queue.Empty:
            pass
        else:
            busy = False
            status.set("Готово. Журнал: output/session.log")
            try:
                if error:
                    raise error
                done(result)
            except Exception as exc:
                logger.exception("Ошибка фоновой операции")
                messagebox.showerror("Ошибка", str(exc))
        root.after(100, poll)

    def add():
        spec = ZDistribution(**{key: float(v.get()) for key, v in values.items()})
        f = spec.fuzzy(numbers[0].alphas if numbers else alpha_grid(), f"Z{len(numbers) + 1:03d}")
        numbers.append(f)
        say(f"Введено: {spec}; μ(mode) = 1")
        log_number(f)
        refresh()
        draw()

    def generated(result):
        numbers[:] = result
        refresh()
        draw()
        for f in numbers:
            log_number(f)
        say(f"Создано {len(numbers)} величин")

    def generate_click():
        n, seed = int(nvar.get()), int(seedvar.get())
        say(f"Генерация: N={n}, seed={seed}")
        launch(lambda: generate(n, seed), generated)

    def chosen():
        ids = sorted(int(s) for s in table.selection())
        if len(ids) != 2:
            raise ValueError("Выберите ровно две строки с Ctrl")
        return [numbers[i] for i in ids]

    def arithmetic(symbol):
        a, b = chosen()
        if symbol == "compare":
            relation = {-1: "<", 0: "≈", 1: ">"}[a.compare(b)]
            say(f"По среднему середин сечений: {a.name} {relation} {b.name}; d={a.distance(b):.6g}")
            draw()
            return
        operations = {
            "+": lambda: a + b,
            "-": lambda: a - b,
            "*": lambda: a * b,
            "/": lambda: a / b,
        }
        f = operations[symbol]()
        numbers.append(f)
        refresh()
        log_number(f)
        say(f"{f.name}: ранг={f.representative():.6g}, средняя ширина={f.mean_width():.6g}")
        draw()

    def clustered(result):
        refresh(result)
        draw()
        for i, g in enumerate(result.clusters):
            say(
                f"Кластер {i + 1}: N={len(g)}, диаметр={result.diameters[i]:.6g}; номера={[j + 1 for j in g]}"
            )
        for f in result.representatives:
            log_number(f)

    def cluster_click():
        if not numbers:
            raise ValueError("Сначала создайте или загрузите набор")
        snapshot = tuple(numbers)
        opts = (
            {"k": int(kvar.get())}
            if modevar.get() == "k"
            else {"threshold": float(thresholdvar.get())}
        )
        say(f"Кластеризация: {opts}")
        launch(lambda: cluster(snapshot, **opts), clustered)

    def load():
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if path:
            generated(load_numbers(path))
            say(f"Загружено из {path}")

    def save():
        if not numbers:
            raise ValueError("Нет величин для сохранения")
        path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON", "*.json")]
        )
        if path:
            save_numbers(path, numbers)
            say(f"Сохранено {len(numbers)} величин в {path}")

    def show_selected(event=None):
        nonlocal table_selection
        selection = table.selection()
        if selection != table_selection:
            table_selection = selection
            draw()

    def clear():
        numbers.clear()
        refresh()
        draw()
        say("Рабочий набор очищен")

    ttk.Button(parameters, text="Добавить", command=guarded(add)).grid(row=0, column=8, padx=10)
    buttons = [
        ("Сгенерировать", generate_click),
        ("Открыть JSON", load),
        ("Сохранить JSON", save),
        ("Очистить", clear),
        ("Кластеры", cluster_click),
    ]
    for title, fn in buttons:
        ttk.Button(actions, text=title, command=guarded(fn)).pack(side="left", padx=3)
    for symbol in ["+", "-", "*", "/", "compare"]:
        ttk.Button(
            actions,
            text="Сравнить" if symbol == "compare" else symbol,
            command=guarded(lambda s=symbol: arithmetic(s)),
        ).pack(side="left", padx=3)
    table.bind("<<TreeviewSelect>>", show_selected)
    slider.configure(command=slide)
    width_slider.configure(command=slide_width)
    draw()
    poll()
    logger.info("GUI запущен")
    root.mainloop()


if __name__ == "__main__":
    main()
