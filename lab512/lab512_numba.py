"""Лабораторная 5.12, часть с Numba.

Та же задача (pi методом Монте-Карло, 10 задач x 10 повторов), но функция
скомпилирована Numba в машинный код. Сравниваются:
  * чистый Python и numpy (база для сравнения);
  * Numba в одном потоке;
  * Numba + потоки (nogil=True отпускает GIL, поэтому потоки впервые ускоряют);
  * Numba parallel=True + prange (Numba сама делит цикл по своим потокам);
  * Numba + процессы (Pool, каждый процесс берёт готовый код из кэша).
Отдельно измеряется цена компиляции: ленивая JIT, «жадная» компиляция
по сигнатуре и загрузка из дискового кэша (cache=True) в новом процессе.

Запуск:  python lab512_numba.py [точек_на_задачу] [повторов]
"""
import math
import os
import platform
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool

import numba
import numpy as np
from numba import njit, prange

from lab512_compare import (TASKS, REPEATS, POINTS, make_tasks, measure,
                            monte_carlo_pi, monte_carlo_pi_numpy, run_sync)


@njit(nogil=True, cache=True)
def _mc_one(n, seed):
    """Одна задача: сколько из n точек попало в четверть круга.
    Вызывается из других njit-функций — так Numba оптимизирует цикл лучше,
    чем при прямом вызове из Python (проверено замером: ~2 раза)."""
    np.random.seed(seed)                 # у каждого потока Numba своё состояние
    hits = 0
    for _ in range(n):
        x = np.random.random()
        y = np.random.random()
        if x * x + y * y <= 1.0:
            hits += 1
    return hits


def _batch(n, seeds):
    """Несколько задач подряд (обычный цикл)."""
    out = np.empty(len(seeds), dtype=np.int64)
    for i in range(len(seeds)):
        out[i] = _mc_one(n, seeds[i])
    return out


# Основная версия: nogil — отпускает GIL, cache — сохраняет машинный код на диск
mc_numba = njit(nogil=True, cache=True)(_batch)


@njit(parallel=True, cache=True)
def mc_numba_prange(n, seeds):
    """Все задачи в одном вызове: prange раздаёт итерации потокам Numba."""
    out = np.empty(len(seeds), dtype=np.int64)
    for i in prange(len(seeds)):
        out[i] = _mc_one(n, seeds[i])
    return out


def numba_task(args):
    """Одна задача (n, seed) — обёртка для потоков и процессов."""
    n, seed = args
    return int(mc_numba(n, np.array([seed], dtype=np.int64))[0])


def run_numba_threads(tasks, workers):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(numba_task, tasks))


def run_numpy_threads(tasks, workers):
    """numpy в потоках: тяжёлые операции numpy идут в C без GIL."""
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(monte_carlo_pi_numpy, tasks))


def run_numba_prange(tasks):
    seeds = np.array([s for _, s in tasks], dtype=np.int64)
    return list(mc_numba_prange(tasks[0][0], seeds))


def warm_worker():
    """initializer пула: каждый процесс заранее загружает код из кэша."""
    numba_task((10, 0))


SIG = "int64[:](int64, int64[:])"


def _fresh(mode):
    """Запускается в НОВОМ процессе: цена первого вызова при разных режимах."""
    seeds = np.arange(1, dtype=np.int64)
    t0 = time.perf_counter()
    if mode == "lazy":                    # ленивая JIT: компиляция при 1-м вызове
        f = njit(_batch)
    elif mode == "eager":                 # жадная: компиляция при объявлении
        f = njit(SIG)(_batch)
    else:                                 # кэш: код уже лежит в __pycache__
        f = mc_numba
    t1 = time.perf_counter()
    f(10, seeds)
    t2 = time.perf_counter()
    f(10, seeds)
    t3 = time.perf_counter()
    print(t1 - t0, t2 - t1, t3 - t2)


def compile_costs():
    """Секунды: (объявление, 1-й вызов, 2-й вызов) для каждого режима."""
    here = os.path.dirname(os.path.abspath(__file__))
    res = {}
    for mode in ("lazy", "eager", "cache"):
        out = subprocess.run(
            [sys.executable, "-c", f"import lab512_numba as m; m._fresh('{mode}')"],
            cwd=here, capture_output=True, text=True).stdout.split()
        res[mode] = [float(x) for x in out]
    return res


def main():
    points = int(sys.argv[1]) if len(sys.argv) > 1 else POINTS
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else REPEATS
    cores = os.cpu_count()
    try:
        import psutil
        physical = psutil.cpu_count(logical=False)
    except ImportError:
        physical = "неизвестно"
    print(f"Платформа: {platform.system()} {platform.machine()}, Python "
          f"{platform.python_version()}, Numba {numba.__version__}, NumPy "
          f"{np.__version__}; логических ядер: {cores}, физических: {physical}; "
          f"потоков Numba: {numba.config.NUMBA_NUM_THREADS}, "
          f"слой потоков: ", end="")
    mc_numba(10, np.arange(2)); mc_numba_prange(10, np.arange(2))  # компиляция/кэш
    print(numba.threading_layer())
    print(f"Задач за замер: {TASKS}; точек в задаче: {points:,}; повторов: "
          f"{repeats}\n".replace(",", " "))

    c = compile_costs()
    print("Цена компиляции в новом процессе (с): объявление / 1-й вызов / 2-й вызов")
    names = {"lazy": "ленивая JIT", "eager": "жадная (сигнатура)",
             "cache": "из кэша на диске"}
    for k, v in c.items():
        print(f"  {names[k]:20}{v[0]:9.4f}{v[1]:9.4f}{v[2]:10.6f}")
    print()

    counts = sorted({p for p in (1, 2, 5, 10) if p <= min(cores, TASKS)})
    res = [measure("Python, один поток", run_sync, points, repeats),
           measure("numpy, один поток",
                   lambda t: run_sync(t, monte_carlo_pi_numpy), points, repeats),
           ]
    for p in counts[1:]:
        res.append(measure(f"numpy + потоки, p={p}",
                           lambda t: run_numpy_threads(t, p), points, repeats))
    res += [measure("Numba, один поток",
                   lambda t: run_sync(t, numba_task), points, repeats)]
    for p in counts[1:]:
        res.append(measure(f"Numba + потоки, p={p}",
                           lambda t: run_numba_threads(t, p), points, repeats))
    for p in counts:
        numba.set_num_threads(p)
        res.append(measure(f"Numba prange, p={p}", run_numba_prange,
                           points, repeats))
    numba.set_num_threads(numba.config.NUMBA_NUM_THREADS)
    for p in counts[1:]:
        with Pool(p, initializer=warm_worker) as pool:
            res.append(measure(f"Numba + Pool, p={p}",
                               lambda t: pool.map(numba_task, t, chunksize=1),
                               points, repeats))

    base = res[0]["mean"]
    own = {"Python": base}                  # однопоточная версия каждого семейства
    for r in res:
        fam = r["name"].split()[0].rstrip(",")
        if "один поток" in r["name"]:
            own[fam] = r["mean"]
    print(f"{'Вариант':24}{'Сред.':>8}{'Мед.':>8}{'σ':>8}{'Мин.':>8}{'Макс.':>8}"
          f"{'K_py':>8}{'K_св':>7}{'E':>6}{'pi':>9}")
    for r in res:
        p = int(r["name"].split("p=")[1]) if "p=" in r["name"] else 1
        k_own = own[r["name"].split()[0].rstrip(",")] / r["mean"]
        e = f"{k_own / p:6.2f}" if p > 1 else "     -"
        print(f"{r['name']:24}{r['mean']:8.4f}{r['median']:8.4f}{r['sd']:8.4f}"
              f"{r['min']:8.4f}{r['max']:8.4f}{base / r['mean']:8.1f}"
              f"{k_own:7.2f}{e}{r['pi']:9.5f}")
    print(f"\nВремя в секундах на {TASKS} задач. K_py — ускорение относительно "
          f"чистого Python, K_св — относительно однопоточной версии того же "
          f"семейства (numpy/Numba), E = K_св/p. Точное pi = {math.pi:.5f}")


if __name__ == "__main__":       # обязательно для multiprocessing на macOS
    main()
