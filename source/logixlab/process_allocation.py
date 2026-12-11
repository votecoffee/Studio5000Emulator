"""Bounded allocation for two process demands and an optional CV target."""
from itertools import combinations
from math import fsum


def _dot(left, right):
    return fsum(a * b for a, b in zip(left, right))


def _intersection(planes):
    """Solve three normalized plane equations by elimination with pivoting."""
    rows = [list(normal) + [value] for normal, value in planes]
    for column in range(3):
        pivot = max(range(column, 3), key=lambda i: abs(rows[i][column]))
        if abs(rows[pivot][column]) < 1e-12:
            return None
        rows[column], rows[pivot] = rows[pivot], rows[column]
        divisor = rows[column][column]
        rows[column] = [cell / divisor for cell in rows[column]]
        for i in range(3):
            if i != column:
                factor = rows[i][column]
                rows[i] = [a - factor * b for a, b in zip(rows[i], rows[column])]
    return tuple(row[3] for row in rows)


def allocate(demands, bounds, target, previous, priorities):
    """Minimize ordered residuals over the bounded three-output feasible region."""
    units = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    goals = []
    for gains, demand in demands:
        scale = max(map(abs, gains))
        if scale:
            normalized = tuple(gain / scale for gain in gains)
            demand /= scale
            lo = fsum(min(gain * a, gain * b) for gain, (a, b) in zip(normalized, bounds))
            hi = fsum(max(gain * a, gain * b) for gain, (a, b) in zip(normalized, bounds))
            goals.append((normalized, min(hi, max(lo, demand))))
    if target is not None:
        index, value = target
        goals.append((units[index], value))
    # Preferred channels get the residual after higher-priority goals are met.
    for index in reversed(priorities):
        goals.append((units[index], previous[index]))
    fixed = [(units[i], low) for i, (low, high) in enumerate(bounds) if low == high]
    planes = list(goals)
    for i, (low, high) in enumerate(bounds):
        if low != high:
            planes.extend(((units[i], low), (units[i], high)))

    # The absolute-error objectives are linear between the goal planes.
    # A lexicographic minimum is available at a vertex of this partition.
    best = tuple(min(high, max(low, value)) for (low, high), value in zip(bounds, previous))
    score = tuple(round(abs(_dot(normal, best) - value), 9) for normal, value in goals)
    for extra in combinations(planes, 3 - len(fixed)):
        point = _intersection((*fixed, *extra))
        if point is None or any(x < low - 1e-8 or x > high + 1e-8 for x, (low, high) in zip(point, bounds)):
            continue
        point = tuple(min(high, max(low, x)) for x, (low, high) in zip(point, bounds))
        trial = tuple(round(abs(_dot(normal, point) - value), 9) for normal, value in goals)
        if trial < score:
            score, best = trial, point
    return best
