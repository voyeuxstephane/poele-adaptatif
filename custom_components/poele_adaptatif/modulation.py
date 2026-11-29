"""Puissance recommandée pour la stabilité du salon (logique pure, simulation seulement).

À partir du modèle appris (learner.py), on simule la température du salon pendant l'heure et demie
qui vient pour plusieurs puissances constantes (arrêt, 30 % … 100 %) en tenant compte de ce que
le poêle vient de faire (latence + inertie). La puissance recommandée est celle qui garde le salon
au plus près de la consigne, un dépassement coûtant plus cher qu'un léger creux. Rien n'est commandé.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from . import learner as lr

HORIZON_MIN = 90
OVERSHOOT_WEIGHT = 3.0
POWER_TIE_BREAK = 1e-4  # à coût égal, la puissance la plus basse (moins de pellets)


@dataclass
class Recommendation:
    power: int  # 0 = arrêt conseillé
    predicted: float  # température prévue à la fin de l'horizon avec la puissance recommandée
    predicted_if_unchanged: float  # idem si le poêle garde sa puissance actuelle
    peak: float  # maximum prévu avec la puissance recommandée
    peak_if_unchanged: float
    holding_power: float  # puissance d'équilibre qui maintient la consigne (%)
    costs: dict[int, float] = field(default_factory=dict)

    @property
    def stop_advised(self) -> bool:
        return self.power == 0


def holding_power(model: lr.Model, setpoint: float, t_out: float) -> float:
    """Puissance (%) qui compense exactement les pertes à la consigne."""
    if model.a100 <= 0:
        return 0.0
    return max(0.0, 100.0 * model.k * (setpoint - t_out) / model.a100)


def _future(
    model: lr.Model,
    room0: float,
    out_hist: Sequence[float],
    power_hist: Sequence[float],
    room_now: float,
    out_future: float,
    power: float,
    horizon: int,
) -> list[float]:
    n = len(power_hist)
    powers = list(power_hist) + [power] * horizon
    outs = list(out_hist) + [out_future] * horizon
    sim = lr.simulate(room0, outs, powers, model)
    bias = room_now - sim[n - 1]  # recale sur la mesure actuelle
    return [v + bias for v in sim[n:]]


def _cost(temps: Sequence[float], setpoint: float, tol: float) -> float:
    total = 0.0
    for t in temps:
        d = t - setpoint
        w = OVERSHOOT_WEIGHT if d > tol else 1.0
        total += w * d * d
    return total / len(temps)


def recommend(
    model: lr.Model,
    room_hist: Sequence[float],
    out_hist: Sequence[float],
    power_hist: Sequence[float],
    out_future: float,
    setpoint: float,
    tolerance: float = 0.3,
    p_min: int = 30,
    p_max: int = 100,
    step: int = 5,
    horizon: int = HORIZON_MIN,
) -> Recommendation | None:
    """room_hist/out_hist/power_hist : une valeur par minute, la dernière = maintenant (≥ 30 min)."""
    n = len(room_hist)
    if n < 30 or len(out_hist) != n or len(power_hist) != n:
        return None
    room_now = room_hist[-1]
    current = float(power_hist[-1])
    candidates = [0] + list(range(p_min, p_max + 1, step))
    costs: dict[int, float] = {}
    paths: dict[int, list[float]] = {}
    for p in candidates:
        path = _future(model, room_hist[0], out_hist, power_hist, room_now, out_future, p, horizon)
        paths[p] = path
        costs[p] = _cost(path, setpoint, tolerance) + POWER_TIE_BREAK * p
    best = min(costs, key=lambda p: costs[p])
    unchanged = _future(model, room_hist[0], out_hist, power_hist, room_now, out_future, current, horizon)
    return Recommendation(
        power=best,
        predicted=paths[best][-1],
        predicted_if_unchanged=unchanged[-1],
        peak=max(paths[best]),
        peak_if_unchanged=max(unchanged),
        holding_power=holding_power(model, setpoint, out_future),
        costs=costs,
    )
