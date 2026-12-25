"""The processes of the build: how many, and how they are run. Their number
never changes what is written, only how long it takes and how much memory."""
import ctypes
import multiprocessing
import os
import signal
import sys
from concurrent.futures import ProcessPoolExecutor

# GB: what one more worker may take on top of the parent, and what is left free
# (measured, see docs/tech/optim-cuisson.md)
PER_WORKER = 1.0
RESERVE = 1.0

_TASK = None


def available():
    """GB this process can still take: the machine's, or its cgroup's if less."""
    free = float("inf")
    try:
        with open("/proc/meminfo") as f:
            free = next(int(line.split()[1]) * 1024 for line in f if line.startswith("MemAvailable:"))
        with open("/proc/self/cgroup") as f:
            group = "/sys/fs/cgroup" + f.read().split("::", 1)[1].split("\n")[0]
        with open(group + "/memory.max") as most, open(group + "/memory.current") as used:
            free = min(free, int(most.read()) - int(used.read()))
    except (OSError, StopIteration, IndexError, ValueError):  # no limit ("max"), not Linux
        pass
    return free / 1e9


def fits(each, cores=None, free=None):
    """How many tasks of `each` GB to run at once: one per core this process may
    use, fewer if the memory left does not hold them, never less than one."""
    if cores is None:
        cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    free = available() if free is None else free
    return max(1, int(min(cores, (free - RESERVE) / max(each, 1e-9))))


def workers(cores=None, free=None):
    """VILLAGE_JOBS if set, else what fits."""
    asked = os.environ.get("VILLAGE_JOBS")
    return max(1, int(asked)) if asked else fits(PER_WORKER, cores, free)


def parallel(task, items):
    """[task(item)] in the order of `items`, in forked processes that see the
    caller's modules as they are now. Serial where fork is not safe (macOS) or
    with one worker. An error or a death in a worker raises here."""
    count = min(workers(), len(items))
    if sys.platform != "linux" or count < 2:
        return [task(item) for item in items]
    global _TASK
    _TASK = task
    with ProcessPoolExecutor(count, multiprocessing.get_context("fork"), _start, (os.getpid(),)) as pool:
        return list(pool.map(_run, items))


def _run(item):
    return _TASK(item)


def _start(parent):
    os.environ["LP_NUM_THREADS"] = "0"  # OpenGL draws on the calling thread, the pixels are the same
    # a killed build leaves no worker behind to write into the next one's out/
    ctypes.CDLL(None).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    if os.getppid() != parent:
        os._exit(1)
