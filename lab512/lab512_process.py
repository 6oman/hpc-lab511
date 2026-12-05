"""Лабораторная 5.12. Пример работы с объектом Process.

Несколько «вычислителей» считают pi методом Монте-Карло, каждый в своём
процессе. Программа выводит идентификаторы процессов (PID родителя и
детей) и показывает основные методы и атрибуты Process: start(), join(),
is_alive(), terminate(), exitcode, daemon, name, а также подкласс с
переопределённым run(). Результаты возвращаются через очередь Queue.

Запуск:  python lab512_process.py
"""
import os
import random
import time
from multiprocessing import Process, Queue, current_process


def count_hits(n, seed):
    rnd = random.Random(seed)
    rand = rnd.random
    hits = 0
    for _ in range(n):
        x = rand()
        y = rand()
        if x * x + y * y <= 1.0:
            hits += 1
    return hits


def worker(n, seed, queue):
    """Функция, которую выполняет дочерний процесс (через target)."""
    me = current_process()
    hits = count_hits(n, seed)
    queue.put((me.name, os.getpid(), os.getppid(), 4 * hits / n))


class PiProcess(Process):
    """Второй способ: наследник Process с собственным методом run()."""

    def __init__(self, n, seed, queue):
        super().__init__(name=f"PiProcess-{seed}")
        self.n, self.seed, self.queue = n, seed, queue

    def run(self):
        hits = count_hits(self.n, self.seed)
        self.queue.put((self.name, os.getpid(), os.getppid(), 4 * hits / self.n))


def endless():
    """Процесс, который никогда не закончится сам: для terminate()."""
    while True:
        time.sleep(0.1)


def main():
    print(f"Родительский процесс: PID {os.getpid()}")
    queue = Queue()

    # 1) Process(target=...): start() запускает, join() ждёт завершения.
    procs = [Process(target=worker, args=(500_000, s, queue), name=f"Вычислитель-{s}")
             for s in range(3)]
    procs.append(PiProcess(500_000, 3, queue))        # 2) подкласс с run()
    for p in procs:
        print(f"  {p.name}: до start() is_alive={p.is_alive()}, pid={p.pid}")
        p.start()
    for p in procs:
        print(f"  {p.name}: после start() pid={p.pid}, is_alive={p.is_alive()}")

    results = [queue.get() for _ in procs]   # забрать данные до join()
    for p in procs:
        p.join()                              # дождаться завершения
    print("\nРезультаты (имя, PID, PID родителя, pi):")
    for name, pid, ppid, pi in sorted(results):
        print(f"  {name:22} PID {pid:>6}  родитель {ppid:>6}  pi ≈ {pi:.4f}")
    print("Коды завершения:", {p.name: p.exitcode for p in procs})

    # 3) terminate(): принудительная остановка, exitcode отрицательный.
    stuck = Process(target=endless, name="Бесконечный", daemon=True)
    stuck.start()
    time.sleep(0.3)
    print(f"\n{stuck.name}: PID {stuck.pid}, daemon={stuck.daemon}, "
          f"is_alive={stuck.is_alive()}")
    stuck.terminate()
    stuck.join()
    print(f"после terminate(): is_alive={stuck.is_alive()}, "
          f"exitcode={stuck.exitcode} (минус номер сигнала SIGTERM)")


if __name__ == "__main__":
    main()
