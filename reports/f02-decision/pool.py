"""Generate labelled post-read simulations independent of production imports."""

import random


def pools():
    rng = random.Random(786703)
    for case in range(48):
        cap = rng.randint(34, 81) * 100_000
        size = rng.randint(16, 32)
        occupants = rng.randint(1, 4)
        total = case % 3 != 0
        items = []
        for i in range(15):
            rent = cap + rng.randint(-15, 4) * 100_000
            unit, person = rng.randrange(4) * 50000, rng.randrange(4) * 50000
            area = size + rng.randint(-3, 10)
            complete = rng.random() > 0.32
            known_area = rng.random() > 0.2
            peak = rent + (rng.randint(1, 12) * 100000 if rng.random() < 0.35 else 0)
            closed = rng.random() < 0.16
            due = peak + (unit + person * occupants if total else 0)
            reject = closed or due > cap or (known_area and area < size)
            hard = not reject and known_area and (not total or complete)
            items.append(
                {
                    "key": f"sim-{case}-{i}",
                    "rent": rent,
                    "peak": peak,
                    "unit": unit,
                    "person": person,
                    "area": area if known_area else None,
                    "complete": complete,
                    "closed": closed,
                    "grade": 0 if reject else (2 if hard else 1),
                }
            )
        yield {
            "split": "dev" if case < 12 else "holdout",
            "case": case,
            "max_rent": cap,
            "size": size,
            "occupants": occupants,
            "total": total,
            "items": items,
        }
