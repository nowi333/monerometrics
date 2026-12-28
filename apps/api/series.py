"""Outils communs aux series temporelles : echantillonnage et mise en contexte.

Module sans acces a la base, donc testable seul.
"""
import statistics

from models import SeriesStats


def decimate(points: list, max_points: int, *values) -> list:
    """Reduit une serie sans en perdre les extremes.

    La serie est coupee en tranches egales et chaque tranche garde son point le
    plus bas et son plus haut, pour chacune des lectures `values`. Un
    echantillonnage regulier sautait les pics : sur un an de prime Haveno, il
    montrait 15,2 % la ou le sommet etait a 24,9 %. Le premier et le dernier
    point restent toujours.
    """
    n = len(points)
    if n <= max_points:
        return points
    buckets = max(1, (max_points - 2) // (2 * len(values)))
    keep = {0, n - 1}
    for b in range(buckets):
        span = range(b * n // buckets, (b + 1) * n // buckets)
        for value in values:
            known = [i for i in span if value(points[i]) is not None]
            if known:
                keep.add(min(known, key=lambda i: value(points[i])))
                keep.add(max(known, key=lambda i: value(points[i])))
    return [points[i] for i in sorted(keep)]


def series_stats(values, timestamps=None, min_samples=24, current=None):
    """Situate the latest value inside the series it belongs to.

    `current` is the value on display when it is not the last of the series: the
    percentile must describe the number the reader sees next to it.

    Returns None below `min_samples`: a percentile over a handful of points
    would look authoritative while meaning nothing, and a panel showing no
    context is honest where one showing false context is not.
    """
    vals = [float(v) for v in values if v is not None]
    if len(vals) < min_samples:
        return None
    current = vals[-1] if current is None else float(current)
    ordered = sorted(vals)
    # Serie plate : un percentile et un ecart a la normale n'y veulent rien dire.
    # C'est le cas du frais de base, fige depuis des annees — l'infobulle du
    # panneau explique pourquoi, la bande de contexte n'a rien a ajouter.
    if ordered[0] == ordered[-1]:
        return None
    med = statistics.median(ordered)
    mad = statistics.median([abs(v - med) for v in vals])
    span = None
    if timestamps and len(timestamps) > 1:
        span = round((timestamps[-1] - timestamps[0]) / 86400, 2)
    first = vals[0]
    return SeriesStats(
        samples=len(vals),
        span_days=span,
        current=round(current, 4),
        percentile=round(sum(1 for v in ordered if v < current) / len(ordered) * 100),
        median=round(med, 4),
        # 1.4826 met l'ecart absolu median a l'echelle d'un ecart-type gaussien
        z_robust=round((current - med) / (1.4826 * mad), 2) if mad else None,
        minimum=round(min(ordered[0], current), 4),
        mean=round(statistics.fmean(vals), 4),
        maximum=round(max(ordered[-1], current), 4),
        first=round(first, 4),
        change=round(current - first, 4),
        change_pct=round((current / first - 1) * 100, 2) if first else None,
    )


def histogram_median(counts) -> int:
    """Mediane d'entiers donnes par (valeur, nombre de fois)."""
    counts = sorted(counts)
    half = sum(n for _v, n in counts) / 2
    seen = 0
    for value, n in counts:
        seen += n
        if seen >= half:
            return value
    return 0


def top_share_history(rows, days: int) -> list[tuple[int, float]]:
    """Part du plus gros pool, jour par jour, sur des periodes de `days` jours.

    `rows` : (jour en epoque, pool, blocs), jours complets seulement. Chaque point
    couvre les `days` jours qui finissent ce jour-la, pour se comparer a une part
    mesuree sur la meme duree. Les blocs non attribues restent au denominateur.
    """
    by_day: dict[int, dict[str, int]] = {}
    for day, pool, n in rows:
        by_day.setdefault(day, {})[pool] = n
    order = sorted(by_day)
    out, window = [], {}
    for i, day in enumerate(order):
        for pool, n in by_day[day].items():
            window[pool] = window.get(pool, 0) + n
        if i >= days:
            for pool, n in by_day[order[i - days]].items():
                window[pool] -= n
        total = sum(window.values())
        named = [n for pool, n in window.items() if pool != 'unknown']
        if i >= days - 1 and total and named:
            out.append((day, max(named) * 100.0 / total))
    return out
