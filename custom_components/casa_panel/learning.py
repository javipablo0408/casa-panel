"""Aprendizaje térmico por zona: rampa de subida y bajada, lag de precalentado y overshoot.

Es la versión en Python de tres automatizaciones del algoritmo original («Inicio de ciclo», «Fin de ciclo +
arranque de overshoot» y «Monitor de overshoot»), con la misma matemática. Lo que allí vivía en helpers
(`input_number` e `input_boolean`) aquí es el estado de `ZoneLearn`, que se guarda en el almacén de la integración.

Módulo puro: no importa Home Assistant ni lee entidades, así que se prueba contra las plantillas originales.

Diferencias deliberadas con el YAML:
  * Si una temperatura no está disponible, quien llama no aprende en ese ciclo (el YAML usaba 20 °C como
    si fuera una lectura real, y aprendía con ese dato falso).
  * Las temperaturas guardadas se acotan a 0–40 °C. El YAML las rechazaba con error al salirse del rango del
    helper, y dejaba el resto de la automatización a medias.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, fields
from typing import Any

ALPHA = 0.3            # peso de la medida nueva en la media móvil
MONITOR_MINUTES = 20   # minutos que se rastrea el pico tras cortar la demanda
RAMP_MAX = 5.0         # °C/h
OVERSHOOT_MAX = 1.5    # °C
LAG_MAX = 180.0        # min
TEMP_MAX = 40.0        # °C
CYCLES_MAX = 9999

# Rangos de cada valor guardado: los mismos que tenían los helpers.
RANGES = {
    "ramp_up": (0.0, RAMP_MAX), "ramp_down": (0.0, RAMP_MAX), "overshoot": (0.0, OVERSHOOT_MAX), "lag_min": (0.0, LAG_MAX),
    "cycles": (0, CYCLES_MAX), "cycle_t0": (0.0, TEMP_MAX), "t_cut": (0.0, TEMP_MAX), "t_peak": (0.0, TEMP_MAX),
    "cycle_ts0": (0.0, 4102444800.0), "measuring_since": (0.0, 4102444800.0),
}


def _num(value: Any, default: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


@dataclass(frozen=True)
class ZoneLearn:
    """Estado aprendido de una zona. Los valores por defecto son los que usaba el YAML cuando el helper estaba vacío."""

    ramp_up: float = 0.0           # rampa de subida aprendida (°C/h)
    ramp_down: float = 0.0         # rampa de bajada aprendida (°C/h)
    overshoot: float = 0.0         # overshoot aprendido (°C)
    lag_min: float = 0.0           # adelanto de precalentado aprendido (min)
    cycles: int = 0                # ciclos aprendidos
    cycle_active: bool = False     # hay un ciclo de calentamiento en curso
    cycle_t0: float = 20.0         # temperatura al empezar el ciclo
    cycle_ts0: float = 0.0         # hora de inicio del ciclo
    t_cut: float = 20.0            # temperatura al cortar la demanda
    t_peak: float = 20.0           # pico tras el corte
    measuring: bool = False        # midiendo overshoot
    measuring_since: float = 0.0   # hora en que empezó la medición

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: Any) -> ZoneLearn:
        """Lee un estado guardado sin fiarse de él: lo desconocido se ignora y lo corrupto vuelve a su valor por defecto."""
        base = ZoneLearn()
        if not isinstance(data, dict):
            return base
        out: dict[str, Any] = {}
        for f in fields(ZoneLearn):
            if f.name not in data:
                continue
            raw = data[f.name]
            if f.name in ("cycle_active", "measuring"):
                out[f.name] = raw is True
            elif f.name == "cycles":
                lo, hi = RANGES["cycles"]
                out[f.name] = int(_clamp(_num(raw, 0), lo, hi))
            else:
                lo, hi = RANGES[f.name]
                out[f.name] = _clamp(_num(raw, getattr(base, f.name)), lo, hi)
        return ZoneLearn(**out)


def _replace(z: ZoneLearn, **kw: Any) -> ZoneLearn:
    return ZoneLearn(**{**asdict(z), **kw})


def _ema(measure: float, previous: float, digits: int) -> float:
    """Primera medida tal cual; después media móvil (0,3 de la nueva y 0,7 de la anterior)."""
    return round(measure if previous == 0 else (ALPHA * measure + (1 - ALPHA) * previous), digits)


def cycle_start(z: ZoneLearn, temp: float, setpoint: float, winter: bool, now_ts: int) -> ZoneLearn:
    """Se ha dado marcha a la demanda: si la zona está fuera de consigna, empieza un ciclo."""
    outside = (temp < setpoint) if winter else (temp > setpoint)
    if not outside:
        return z
    return _replace(z, cycle_active=True, cycle_t0=_clamp(temp, 0, TEMP_MAX), cycle_ts0=float(now_ts))


def cycle_end(z: ZoneLearn, temp: float, setpoint: float, winter: bool, now_ts: int) -> ZoneLearn:
    """Se ha cortado la demanda: cierra el ciclo (rampa, lag) y empieza a medir el overshoot."""
    if not z.cycle_active:
        return z
    hours = min(max((now_ts - z.cycle_ts0) / 3600, 0.05), 12)
    delta = (temp - z.cycle_t0) if winter else (z.cycle_t0 - temp)
    ramp = _ema(round(max(delta / hours, 0), 2), z.ramp_up, 2)  # el YAML redondea la medida antes de mezclarla
    mins = int((now_ts - z.cycle_ts0) / 60)
    reached = (temp >= (setpoint - 0.3)) if winter else (temp <= (setpoint + 0.3))
    lag = z.lag_min
    if reached and 5 <= mins <= 180:
        lag = min(_ema(float(mins), z.lag_min, 0), LAG_MAX)
    t = _clamp(temp, 0, TEMP_MAX)
    return _replace(z, ramp_up=min(ramp, RAMP_MAX), lag_min=lag, cycles=min(z.cycles + 1, CYCLES_MAX), t_cut=t, t_peak=t,
                    measuring=True, measuring_since=float(now_ts), cycle_active=False)


def monitor(z: ZoneLearn, temp: float, winter: bool, now_ts: float) -> ZoneLearn:
    """Una vez por minuto tras el corte: rastrea el pico y, a los 20 minutos, fija el overshoot y la rampa de bajada."""
    if not z.measuring:
        return z
    peak = max(z.t_peak, temp) if winter else min(z.t_peak, temp)
    z = _replace(z, t_peak=_clamp(peak, 0, TEMP_MAX))
    if (now_ts - z.measuring_since) / 60 < MONITOR_MINUTES:
        return z
    overshoot = round(max((peak - z.t_cut) if winter else (z.t_cut - peak), 0), 2)
    new_ov = _ema(overshoot, z.overshoot, 2)
    drop = max((z.t_cut - temp) if winter else (temp - z.t_cut), 0)
    new_down = _ema(round(drop / (MONITOR_MINUTES / 60), 2), z.ramp_down, 2)
    return _replace(z, overshoot=min(new_ov, OVERSHOOT_MAX), ramp_down=min(new_down, RAMP_MAX), measuring=False)
