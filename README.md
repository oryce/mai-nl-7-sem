# Нечёткие величины на основе z-распределения Фишера

Практическая работа МАИ по дисциплине «Неклассические логики». Библиотека
`zfuzzy` строит функции принадлежности и их α-сечения, выполняет интервальную
арифметику, генерирует наборы из 10–300 величин и кластеризует их по заданному
числу групп или по ограничению диаметра. К библиотеке прилагаются графический
интерфейс и консольная демонстрация.

[Скачать пояснительную записку (PDF)](https://github.com/oryce/mai-nl-7-sem/releases/latest/download/zfuzzy-illustrated.pdf)

## Запуск

Нужны Python 3.10+ и [uv](https://docs.astral.sh/uv/). Из корня репозитория
запустите демонстрацию с одним из двух режимов кластеризации.

```bash
uv run --locked zfuzzy --demo --n 150 --seed 42 --k 3
uv run --locked zfuzzy --demo --n 150 --seed 42 --threshold 1.0
```

Файлы JSON и журнал сохраняются в `output/`. Для запуска GUI нужны Tkinter и
графическая сессия. В Debian и Ubuntu Tkinter доступен в пакете `python3-tk`.
Для macOS см. [инструкцию для Homebrew](docs/reference.md#macos).

```bash
uv run --locked --extra plot zfuzzy
```

В активированном виртуальном окружении можно установить библиотеку через
`python -m pip install .`. Для установки с графическим интерфейсом используйте
`python -m pip install ".[plot]"`.

## Структура проекта

- [src/zfuzzy/](src/zfuzzy/) — библиотека, CLI и GUI.
- [tests/](tests/) — автоматические тесты на `unittest`.
- [docs/](docs/) — [задание МАИ](docs/assignment.docx),
  [руководство](docs/reference.md) и [разбор вычислений](docs/how-it-works.md).
- [report/](report/) — пояснительная записка XeLaTeX и исходные иллюстрации.

## Проверки и сборка отчёта

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m unittest discover -s tests -v
```

Для автоформатирования используйте `uv run --locked ruff format .`.
Для сборки отчёта нужны TeX Live с XeLaTeX, `latexmk`, русские переносы
и шрифты Times New Roman и Courier New либо Liberation Serif и Liberation Mono.

```bash
cd report
latexmk -xelatex -file-line-error -halt-on-error -interaction=nonstopmode -outdir=build zfuzzy-illustrated.tex
```

Файл появится в `report/build/zfuzzy-illustrated.pdf`. В
[GitHub Actions](https://github.com/oryce/mai-nl-7-sem/actions) при каждом
push и pull request выполняются проверки Python и сборка в контейнере
[TeX Live](https://github.com/marketplace/actions/github-action-with-texlive).
PDF каждой сборки сохраняется в артефакте `zfuzzy-report` на странице
запуска. Опубликованная версия доступна без входа в GitHub по ссылке в начале README.
