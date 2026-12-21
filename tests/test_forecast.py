"""Previsión del tiempo: lectura del pronóstico por horas, resumen y mezcla con la temperatura actual."""
from __future__ import annotations

import datetime as dt

from custom_components.casa_panel import forecast

UTC = dt.timezone.utc
MADRID = (40.4, -3.7)


def ts(y, mo, d, h, mi=0):
    return dt.datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp()


def hourly(start: float, temps, cond="cloudy", cloud=None):
    """Pronóstico por horas con el formato de weather.get_forecasts."""
    out = []
    for i, t in enumerate(temps):
        item = {"datetime": dt.datetime.fromtimestamp(start + i * 3600, UTC).isoformat(), "temperature": t, "condition": cond}
        if cloud is not None:
            item["cloud_coverage"] = cloud
        out.append(item)
    return out


NOW = ts(2026, 12, 21, 12)


def test_the_sun_is_where_it_should_be_in_madrid():
    """Solsticio de invierno: al mediodía solar el sol está a unos 26 grados; de noche, bajo el horizonte."""
    noon = forecast.solar_elevation(*MADRID, ts(2026, 12, 21, 12, 15))
    assert 24.5 <= noon <= 27.5, noon
    assert forecast.solar_elevation(*MADRID, ts(2026, 12, 21, 0)) < -20
    summer = forecast.solar_elevation(*MADRID, ts(2026, 6, 21, 11, 45))
    assert 71 <= summer <= 74.5, summer                       # 90 - 40,4 + 23,4 = 73
    assert forecast.solar_elevation(*MADRID, ts(2026, 12, 21, 7, 0)) < forecast.solar_elevation(*MADRID, ts(2026, 12, 21, 11, 0))


def test_temperatures_ahead_are_interpolated_between_the_hourly_points():
    s = forecast.summarize(hourly(NOW, [10, 12, 14, 16, 18, 20, 22, 24, 22, 20, 18, 16, 14]), NOW)
    assert s["t3"] == 16.0 and s["t6"] == 22.0
    half = forecast.summarize(hourly(NOW - 1800, [10, 12, 14, 16, 18, 20, 22, 24, 22, 20, 18, 16, 14, 12]), NOW)
    assert half["t3"] == 17.0                                 # entre las 15:00 (16) y las 16:00 (18)... a las 15:00 en punto
    assert s["tmin"] == 10.0 and s["tmax"] == 24.0 and s["points"] == 13


def test_a_forecast_that_does_not_reach_the_hour_gives_no_value_for_it():
    s = forecast.summarize(hourly(NOW, [10, 11, 12, 13, 14]), NOW)    # solo 4 horas
    assert s["t3"] == 13.0 and s["t6"] is None


def test_too_little_or_broken_data_gives_nothing():
    assert forecast.summarize([], NOW) is None
    assert forecast.summarize(hourly(NOW, [10, 11]), NOW) is None
    assert forecast.summarize(hourly(NOW - 8 * 3600, [10, 11, 12, 13, 14, 15]), NOW) is None      # todo en el pasado
    bad = [{"datetime": "no es una fecha", "temperature": 5}, {"temperature": 5}, {"datetime": "2026-12-21T12:00:00+00:00", "temperature": "x"}, 7, None]
    assert forecast.parse(bad) == []
    mixed = hourly(NOW, [10, "n/d", 12, None, 14, 15])
    assert len(forecast.parse(mixed)) == 4                   # se descartan solo los puntos sin temperatura


def test_naive_and_z_timestamps_are_read_as_utc():
    assert forecast._ts("2026-12-21T12:00:00Z") == NOW
    assert forecast._ts("2026-12-21T12:00:00") == NOW
    assert forecast._ts("2026-12-21T13:00:00+01:00") == NOW
    assert forecast._ts(True) is None and forecast._ts("") is None


def test_cloudiness_comes_from_the_coverage_or_from_the_condition():
    clear = forecast.summarize(hourly(NOW, [10] * 8, cond="sunny"), NOW)
    cloudy = forecast.summarize(hourly(NOW, [10] * 8, cond="cloudy"), NOW)
    rainy = forecast.summarize(hourly(NOW, [10] * 8, cond="rainy"), NOW)
    assert clear["cloud6"] == 0 and cloudy["cloud6"] == 90 and rainy["cloud6"] == 100
    cov = forecast.summarize(hourly(NOW, [10] * 8, cond="sunny", cloud=40), NOW)
    assert cov["cloud6"] == 40                               # la nubosidad medida manda sobre la condición
    unknown = forecast.summarize(hourly(NOW, [10] * 8, cond="algo-raro"), NOW)
    assert unknown["cloud6"] == 50


def test_the_expected_sun_is_higher_when_it_is_clear_than_when_it_is_cloudy_and_zero_at_night():
    day = dict(lat=MADRID[0], lon=MADRID[1])
    clear = forecast.summarize(hourly(NOW, [12] * 8, cond="sunny"), NOW, **day)
    cloudy = forecast.summarize(hourly(NOW, [12] * 8, cond="cloudy"), NOW, **day)
    rainy = forecast.summarize(hourly(NOW, [12] * 8, cond="rainy"), NOW, **day)
    assert clear["solar6"] > cloudy["solar6"] > rainy["solar6"] == 0.0
    assert 0.15 < clear["solar6"] < 0.35                     # de las 12:00 a las 18:00 UTC en diciembre el sol baja de 26° y se pone: 0,23
    night = ts(2026, 12, 21, 22)
    assert forecast.summarize(hourly(night, [8] * 8, cond="sunny"), night, **day)["solar6"] == 0.0
    assert forecast.summarize(hourly(NOW, [12] * 8, cond="sunny"), NOW)["solar6"] is None       # sin coordenadas no se estima


def test_the_curve_temperature_mixes_the_current_and_the_forecast_by_weight():
    assert forecast.blend(10.0, 6.0, 4.0, 0.0) == 10.0       # peso 0: como hasta ahora
    assert forecast.blend(10.0, 6.0, 4.0, 1.0) == 5.0        # peso 1: solo la media de +3 h y +6 h
    assert forecast.blend(10.0, 6.0, 4.0, 0.5) == 7.5
    assert forecast.blend(10.0, 6.0, None, 1.0) == 6.0       # si no llega a +6 h, vale +3 h
    assert forecast.blend(10.0, None, None, 1.0) == 10.0     # sin previsión no se inventa nada
    assert forecast.blend(10.0, 6.0, 4.0, 7.0) == 5.0        # el peso se limita a 1


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, e)
    sys.exit(1 if fails else 0)
