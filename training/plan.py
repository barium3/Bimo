"""One point-based schedule for all joint tasks."""
import math

EPOCHS = 80
MILESTONES = (20, 40, 60, 80)
PROBES = (1, 3, 6, 10, 15, 20, 25, 30, 35, 40, 50, 60, 70, 80)
WARMUP = 0.25
PEAK = 2e-4
FLOOR = 5e-6


def schedule(epochs):
    return tuple(sorted({p for p in PROBES if p <= epochs} | {epochs}))


def rate(passes, epochs=EPOCHS):
    if passes <= WARMUP:
        return PEAK * passes / WARMUP
    progress = min(1., (passes - WARMUP) / (epochs - WARMUP))
    return FLOOR + (PEAK - FLOOR) * (1 + math.cos(math.pi * progress)) * .5


def config(epochs):
    return dict(curve='point-cosine-v2', warmup_passes=WARMUP, peak=PEAK,
                floor=FLOOR, probes=list(schedule(epochs)))


if __name__ == '__main__':
    for e in (WARMUP, *schedule(EPOCHS)):
        print(f'{e:5g} {rate(e):.10f}')
