from custom_components.poele_adaptatif import learner as lr
from custom_components.poele_adaptatif import modulation as mod

M = lr.Model(a100=1.8, k=0.02, latency=10, tau=20)


def _hist(t_room, power, n=120, t_out=3.0):
    return [t_room] * n, [t_out] * n, [power] * n


def test_holding_power():
    p = mod.holding_power(M, 20.0, 3.0)
    assert 15 < p < 22  # 0.02*17/1.8 = 18.9 %


def test_far_below_setpoint_asks_for_full_power():
    r, o, p = _hist(17.0, 0.0)
    rec = mod.recommend(M, r, o, p, 3.0, 20.0)
    assert rec.power == 100


def test_at_setpoint_recommends_low_power():
    r, o, p = _hist(20.0, 30.0)
    rec = mod.recommend(M, r, o, p, 3.0, 20.0)
    assert rec.power in (0, 30)
    assert rec.peak <= 20.6


def test_overshoot_advises_stop_when_hot_and_high_power():
    # salon à 20,4 °C avec la puissance à 90 % depuis longtemps : la chaleur qui arrive suffit
    r, o, p = _hist(20.4, 90.0)
    rec = mod.recommend(M, r, o, p, 3.0, 20.0)
    assert rec.stop_advised
    assert rec.peak_if_unchanged > rec.peak + 0.5


def test_too_short_history():
    assert mod.recommend(M, [20.0] * 10, [3.0] * 10, [50.0] * 10, 3.0, 20.0) is None
