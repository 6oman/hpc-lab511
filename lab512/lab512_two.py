"""Лабораторная 5.12. Опыт «два вычислителя».

Один и тот же расчёт выполняется 2 раза:
  * последовательно (эталон);
  * в 2 потоках;
  * в 2 процессах.
Для каждой библиотеки отдельно: чистый Python (держит GIL), NumPy (код на C,
отпускает GIL на время работы с массивами), Numba (машинный код, nogil=True
отпускает GIL; parallel=True создаёт собственные потоки).
Ожидание по теории: где GIL не отпущен, потоки чуть МЕДЛЕННЕЕ эталона
(переключение потоков, псевдопараллелизм); процессы и потоки без GIL —
почти в 2 раза быстрее.

Запуск:  python lab512_two.py [точек_в_задаче] [повторов]
"""
import os
import platform
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool

import numba
import numpy as np

from lab512_compare import monte_carlo_pi
from lab512_numba import mc_numba_prange, numba_task, warm_worker

POINTS = 2_000_000         # для чистого Python; NumPy и Numba считают в SCALE раз
SCALE = 20                 # больше точек, чтобы расчёт длился сопоставимое время
REPEATS = 20
JOBS = 2                                       # два вычисления, два вычислителя


def numpy_chunked(args):
    """NumPy по частям по 1 млн точек: не держит в памяти гигантские массивы."""
    n, seed = args
    rng = np.random.default_rng(seed)
    hits, left = 0, n
    while left:
        m = min(left, 1_000_000)
        x = rng.random(m)
        y = rng.random(m)
        hits += int(np.count_nonzero(x * x + y * y <= 1.0))
        left -= m
    return hits


def seq(func, tasks):
    return [func(t) for t in tasks]


def threads(func, tasks):
    with ThreadPoolExecutor(max_workers=JOBS) as ex:
        return list(ex.map(func, tasks))


def timeit(run, points, repeats):
    """Список времён (с) для повторов; первый прогон — разминка."""
    run([(points // 100, 0)] * JOBS)                         # прогрев
    times = []
    for r in range(repeats):
        tasks = [(points, r * 10 + i) for i in range(JOBS)]
        t0 = time.perf_counter()
        run(tasks)
        times.append(time.perf_counter() - t0)
    return times


def main():
    points = int(sys.argv[1]) if len(sys.argv) > 1 else POINTS
    repeats = int(sys.argv[2]) if len(sys.argv) > 2 else REPEATS
    print(f"Платформа: {platform.system()} {platform.machine()}, Python "
          f"{platform.python_version()}, NumPy {np.__version__}, Numba "
          f"{numba.__version__}, логических ядер: {os.cpu_count()}")
    sp = lambda v: f"{v:_}".replace("_", " ")
    print(f"Расчёт выполняется {JOBS} раза; точек в расчёте: Python {sp(points)}, "
          f"NumPy и Numba {sp(points * SCALE)}; повторов: {repeats}\n")
    numba_task((10, 0)); mc_numba_prange(10, np.arange(2))   # компиляция заранее

    rows = []
    with Pool(JOBS) as pool_py, Pool(JOBS, initializer=warm_worker) as pool_nb:
        plan = [
            ("Python", "последовательно", lambda t: seq(monte_carlo_pi, t)),
            ("Python", "2 потока", lambda t: threads(monte_carlo_pi, t)),
            ("Python", "2 процесса", lambda t: pool_py.map(monte_carlo_pi, t, 1)),
            ("NumPy", "последовательно", lambda t: seq(numpy_chunked, t)),
            ("NumPy", "2 потока", lambda t: threads(numpy_chunked, t)),
            ("NumPy", "2 процесса",
             lambda t: pool_py.map(numpy_chunked, t, 1)),
            ("Numba", "последовательно", lambda t: seq(numba_task, t)),
            ("Numba", "2 потока (nogil)", lambda t: threads(numba_task, t)),
            ("Numba", "2 потока (prange)",
             lambda t: mc_numba_prange(t[0][0], np.array([s for _, s in t]))),
            ("Numba", "2 процесса", lambda t: pool_nb.map(numba_task, t, 1)),
        ]
        numba.set_num_threads(min(JOBS, numba.config.NUMBA_NUM_THREADS))
        for lib, mode, run in plan:
            n = points if lib == "Python" else points * SCALE
            rows.append((lib, mode, timeit(run, n, repeats)))

    print(f"{'Библиотека':11}{'Режим':20}{'Сред.':>8}{'Мед.':>8}{'σ':>8}"
          f"{'Мин.':>8}{'Макс.':>8}{'K':>7}  Итог")
    base = {}
    for lib, mode, t in rows:
        m = statistics.mean(t)
        base.setdefault(lib, m)
        k = base[lib] / m
        verdict = ("эталон" if mode == "последовательно" else
                   "медленнее" if k < 0.97 else
                   "почти так же" if k < 1.2 else
                   "почти в 2 раза быстрее" if k >= 1.7 else "быстрее")
        print(f"{lib:11}{mode:20}{m:8.4f}{statistics.median(t):8.4f}"
              f"{statistics.stdev(t):8.4f}{min(t):8.4f}{max(t):8.4f}"
              f"{k:7.2f}  {verdict}")
    print("\nВремя в секундах на 2 расчёта. K — ускорение относительно "
          "последовательного запуска той же библиотеки (максимум по теории 2).")


if __name__ == "__main__":
    main()
