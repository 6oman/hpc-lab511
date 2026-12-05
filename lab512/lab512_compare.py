"""Лабораторная 5.12. Сравнение: один поток, потоки, процессы (и numpy).

Задача: оценка числа pi методом Монте-Карло. Функция запускается
10 раз (10 задач) в каждом режиме, и каждый замер повторяется 10 раз
(«10 раз по 10»). Статистика считается в самом коде.

Запуск:  python lab512_compare.py [точек_на_задачу] [повторов]
"""
import csv
import math
import os
import platform
import random
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool

import numpy as np

TASKS = 10            # сколько раз запускается функция за один замер
REPEATS = 10          # сколько раз повторяется замер
POINTS = 1_000_000    # точек в одной задаче


def monte_carlo_pi(args):
    """Сколько из n случайных точек квадрата 1x1 попало в четверть круга."""
    n, seed = args
    rnd = random.Random(seed)          # свой генератор у каждой задачи
    rand = rnd.random
    hits = 0
    for _ in range(n):
        x = rand()
        y = rand()
        if x * x + y * y <= 1.0:
            hits += 1
    return hits


def monte_carlo_pi_numpy(args):
    """То же самое, но векторно через numpy (код на C)."""
    n, seed = args
    rng = np.random.default_rng(seed)
    x = rng.random(n)
    y = rng.random(n)
    return int(np.count_nonzero(x * x + y * y <= 1.0))


def make_tasks(points, repeat_no):
    # Разные seed для каждой задачи и каждого повтора: задачи не считают
    # одни и те же точки, а результат воспроизводим.
    return [(points, repeat_no * 1000 + i) for i in range(TASKS)]


def run_sync(tasks, func=monte_carlo_pi):
    return [func(t) for t in tasks]


def run_threads(tasks, workers):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(monte_carlo_pi, tasks))


def run_pool(tasks, pool):
    return pool.map(monte_carlo_pi, tasks, chunksize=1)


def measure(name, runner, points, repeats):
    times, pi_values = [], []
    runner(make_tasks(points // 100, 999))       # прогрев, не учитывается
    for r in range(repeats):
        tasks = make_tasks(points, r)
        t0 = time.perf_counter()
        hits = runner(tasks)
        times.append(time.perf_counter() - t0)
        pi_values.append(4 * sum(hits) / (points * len(tasks)))
    return {
        "name": name,
        "mean": statistics.mean(times),
        "median": statistics.median(times),
        "sd": statistics.stdev(times) if len(times) > 1 else 0.0,
        "min": min(times),
        "max": max(times),
        "pi": statistics.mean(pi_values),
    }


def main():
    points = int(sys.argv[1]) if len(sys.argv) > 1 else POINTS
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else REPEATS
    cores = os.cpu_count()
    try:
        import psutil
        physical = psutil.cpu_count(logical=False)
    except ImportError:
        physical = "неизвестно (нет psutil)"
    gil = getattr(sys, "_is_gil_enabled", lambda: True)()

    print(f"Платформа: {platform.system()} {platform.machine()}, "
          f"Python {platform.python_version()}, логических ядер: {cores}, физических: {physical}, GIL включён: {gil}")
    print(f"Задач за замер: {TASKS}; точек в задаче: {points:_}; "
          f"повторов: {repeats}\n".replace("_", " "))

    results = [measure("Один поток", run_sync, points, repeats)]
    results.append(measure(f"Потоки ({TASKS})",
                           lambda t: run_threads(t, TASKS), points, repeats))

    # Пулы процессов: p = 1, 2, 5, 10 — делители числа задач, чтобы задачи
    # делились между процессами поровну (без «хвоста» в последней волне).
    counts = sorted({p for p in (1, 2, 5, 10) if p <= min(cores, TASKS)})
    for p in counts:
        with Pool(processes=p) as pool:          # пул создаётся один раз
            results.append(measure(f"Процессы (Pool, p={p})",
                                   lambda t: run_pool(t, pool), points, repeats))

    results.append(measure("numpy, один поток",
                           lambda t: run_sync(t, monte_carlo_pi_numpy),
                           points, repeats))

    base = results[0]["mean"]
    print(f"{'Вариант':26}{'Сред.':>8}{'Мед.':>8}{'σ':>8}{'Мин.':>8}"
          f"{'Макс.':>8}{'K':>7}{'E':>7}{'pi':>10}")
    rows = []
    for r in results:
        k = base / r["mean"]
        p = 1
        if r["name"].startswith("Процессы"):
            p = int(r["name"].split("p=")[1].rstrip(")"))
        e = k / p
        print(f"{r['name']:26}{r['mean']:8.3f}{r['median']:8.3f}{r['sd']:8.3f}"
              f"{r['min']:8.3f}{r['max']:8.3f}{k:7.2f}"
              f"{(f'{e:7.2f}' if p > 1 else '      -')}{r['pi']:10.5f}")
        rows.append({**r, "K": k, "E": e if p > 1 else ""})

    print(f"\nВремя в секундах на {TASKS} задач. K — ускорение относительно "
          f"одного потока, E = K/p — эффективность.")
    print(f"Точное pi = {math.pi:.5f}")

    out = f"timings_{platform.system().lower()}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Результаты сохранены в {out}")


if __name__ == "__main__":       # обязательно для multiprocessing на macOS
    main()
