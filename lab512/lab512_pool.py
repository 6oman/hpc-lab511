"""Лабораторная 5.12. Пример пула процессов (Pool).

Задача: как точность оценки pi методом Монте-Карло зависит от числа
точек. Для каждого размера выборки (10^4 ... 10^6) пул процессов
считает 8 независимых оценок, затем по ним находится средняя ошибка.
Показаны три способа раздать задачи пулу: map, imap_unordered и
apply_async, а также какой процесс (PID) выполнил какую задачу.

Запуск:  python lab512_pool.py
"""
import math
import os
import random
import time
from multiprocessing import Pool, current_process

SIZES = [10_000, 100_000, 1_000_000]   # число точек в одной оценке
ESTIMATES = 8                          # независимых оценок на размер


def estimate_pi(task):
    """Одна оценка pi. Возвращает размер, оценку и PID исполнителя."""
    n, seed = task
    rnd = random.Random(seed)
    rand = rnd.random
    hits = 0
    for _ in range(n):
        x = rand()
        y = rand()
        if x * x + y * y <= 1.0:
            hits += 1
    return n, 4 * hits / n, os.getpid()


def init_worker():
    """Выполняется один раз при старте каждого процесса пула."""
    print(f"  запущен {current_process().name}, PID {os.getpid()}")


def main():
    tasks = [(n, n + i) for n in SIZES for i in range(ESTIMATES)]
    workers = min(4, os.cpu_count())
    print(f"Главный процесс PID {os.getpid()}, процессов в пуле: {workers}")

    with Pool(processes=workers, initializer=init_worker) as pool:
        # 1) map: результаты в том же порядке, что и задачи.
        t0 = time.perf_counter()
        results = pool.map(estimate_pi, tasks)
        t_map = time.perf_counter() - t0

        # 2) imap_unordered: результаты по мере готовности.
        t0 = time.perf_counter()
        order = [r[0] for r in pool.imap_unordered(estimate_pi, tasks[-ESTIMATES:])]
        t_imap = time.perf_counter() - t0

        # 3) apply_async: одна задача отдаётся пулу без ожидания.
        future = pool.apply_async(estimate_pi, ((5_000_000, 42),))
        print("  apply_async: задача отправлена, главный процесс не ждёт")
        big = future.get()        # здесь ждём результат

    print(f"\nmap: {len(tasks)} задач за {t_map:.3f} с")
    print(f"{'Точек':>10}{'Сред. pi':>12}{'Ср. ошибка':>12}  PID исполнителей")
    for n in SIZES:
        part = [r for r in results if r[0] == n]
        mean_pi = sum(r[1] for r in part) / len(part)
        err = sum(abs(r[1] - math.pi) for r in part) / len(part)
        pids = sorted({r[2] for r in part})
        print(f"{n:>10}{mean_pi:>12.5f}{err:>12.5f}  {pids}")
    print("Ошибка уменьшается примерно в sqrt(10) ≈ 3,2 раза при росте выборки в 10 раз.")
    print(f"\nimap_unordered: {len(order)} задач за {t_imap:.3f} с")
    print(f"apply_async: 5 000 000 точек, pi ≈ {big[1]:.5f}, PID {big[2]}")


if __name__ == "__main__":
    main()
