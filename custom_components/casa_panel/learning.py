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

# Autocalibración de la curva (calefaccion_autonomia.yaml)
ERR_ALPHA = 0.03       # peso de la medida nueva en la media móvil del error de confort (~3 h a 5 min por medida)
ERR_REJECT = 4.0       # las lecturas a más de ±4 °C de la consigna se descartan (sensor erróneo)
ERR_DEADBAND = 0.4     # entre ±0,4 °C de error medio no se toca la curva
SLOPE_MIN, SLOPE_MAX, SLOPE_STEP = 0.3, 1.2, 0.05
OFFSET_MIN, OFFSET_MAX, OFFSET_STEP = -3.0, 3.0, 0.5
# Inercia del suelo radiante
INERTIA_DEFAULT = 600.0   # minutos por grado cuando aún no se ha medido nada
INERTIA_TIMEOUT_S = 8 * 3600
INERTIA_MIN_DEGREES = 0.5

# Rangos de cada valor guardado: los mismos que tenían los helpers.
RANGES = {
    "ramp_up": (0.0, RAMP_MAX), "ramp_down": (0.0, RAMP_MAX), "overshoot": (0.0, OVERSHOOT_MAX), "lag_min": (0.0, LAG_MAX),
    "cycles": (0, CYCLES_MAX), "cycle_t0": (0.0, TEMP_MAX), "t_cut": (0.0, TEMP_MAX), "t_peak": (0.0, TEMP_MAX),
    "cycle_ts0": (0.0, 4102444800.0), "measuring_since": (0.0, 4102444800.0),
    "err_ema": (-10.0, 10.0), "slope": (SLOPE_MIN, SLOPE_MAX), "offset": (OFFSET_MIN, OFFSET_MAX), "adjustments": (0, CYCLES_MAX),
    "inertia_hs": (0.0, 100000.0), "inertia_t0": (0.0, TEMP_MAX), "inertia_ts0": (0.0, 4102444800.0),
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
    err_ema: float = 0.0           # error de confort medio (temperatura - consigna), media móvil
    slope: float | None = None     # pendiente de la curva de la zona; None = aún sin inicializar
    offset: float | None = None    # desplazamiento de la curva de la zona
    adjustments: int = 0           # veces que la autocalibración ha movido la curva de esta zona
    inertia_hs: float = INERTIA_DEFAULT  # minutos por grado que tarda la zona en llegar a la consigna
    inertia_pending: bool = False  # hay una medición de inercia en curso
    inertia_t0: float = 20.0       # temperatura al subir la consigna
    inertia_ts0: float = 0.0       # hora en que se subió la consigna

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
            if f.name in ("cycle_active", "measuring", "inertia_pending"):
                out[f.name] = raw is True
            elif f.name in ("slope", "offset"):
                if raw is None:
                    continue  # sigue sin inicializar
                lo, hi = RANGES[f.name]
                out[f.name] = _clamp(_num(raw, lo), lo, hi)
            elif f.name in ("cycles", "adjustments"):
                lo, hi = RANGES[f.name]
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


# ---------------------------------------------------------------------------------------------------------------
# Autocalibración de la curva por zona
# ---------------------------------------------------------------------------------------------------------------
def error_ema(z: ZoneLearn, temp: float | None, setpoint: float | None, in_schedule: bool) -> ZoneLearn:
    """Cada 5 min en invierno: media móvil (~3 h) de (temperatura - consigna) mientras el horario de la zona está en confort."""
    if temp is None or setpoint is None or not in_schedule:
        return z
    err = temp - setpoint
    if abs(err) > ERR_REJECT:
        return z
    return _replace(z, err_ema=_clamp(round(z.err_ema + ERR_ALPHA * (err - z.err_ema), 2), -10, 10))


def init_curve(z: ZoneLearn, slope: float, offset: float) -> ZoneLearn:
    """Primera vez: la curva de la zona parte de la que ya tenía (acotada a los límites del suelo radiante)."""
    if z.slope is not None and z.offset is not None:
        return z
    return _replace(z, slope=_clamp(slope, SLOPE_MIN, SLOPE_MAX), offset=_clamp(offset, OFFSET_MIN, OFFSET_MAX))


def autocalibrate(z: ZoneLearn, in_schedule: bool) -> tuple[ZoneLearn, bool]:
    """Cada 6 h: frío medio sube la curva, calor medio la baja, dentro de ±0,4 °C no se toca. Devuelve (zona, ¿cambió?)."""
    if z.slope is None or z.offset is None:
        return z, False
    paso = 0 if not in_schedule else (1 if z.err_ema < -ERR_DEADBAND else (-1 if z.err_ema > ERR_DEADBAND else 0))
    s_new = round(_clamp(z.slope + SLOPE_STEP * paso, SLOPE_MIN, SLOPE_MAX), 2)
    n_new = round(_clamp(z.offset + OFFSET_STEP * paso, OFFSET_MIN, OFFSET_MAX), 1)
    if paso == 0 or (s_new == z.slope and n_new == z.offset):
        return z, False
    return _replace(z, slope=s_new, offset=n_new, adjustments=min(z.adjustments + 1, CYCLES_MAX)), True


# ---------------------------------------------------------------------------------------------------------------
# Inercia (suelo radiante): cuánto tarda una zona en llegar a la consigna tras subirla
# ---------------------------------------------------------------------------------------------------------------
def inertia_start(z: ZoneLearn, temp: float, setpoint: float, now_ts: float) -> ZoneLearn:
    """Se ha subido la consigna en invierno. Si la zona ya está en ella, no hay nada que medir."""
    if temp >= setpoint:
        return z
    return _replace(z, inertia_pending=True, inertia_t0=_clamp(temp, 0, TEMP_MAX), inertia_ts0=float(now_ts))


def inertia_check(z: ZoneLearn, temp: float, setpoint: float, now_ts: float) -> ZoneLearn:
    """La zona llega a la consigna: media móvil 7/8 de minutos por grado. A las 8 h sin llegar, se abandona."""
    if not z.inertia_pending:
        return z
    if temp >= setpoint:
        minutes = (now_ts - z.inertia_ts0) / 60
        degrees = temp - z.inertia_t0
        z = _replace(z, inertia_pending=False)
        if degrees > INERTIA_MIN_DEGREES:
            return _replace(z, inertia_hs=_clamp(round((z.inertia_hs * 7 + round(minutes / degrees)) / 8), 0, 100000))
        return z
    if now_ts - z.inertia_ts0 >= INERTIA_TIMEOUT_S:
        return _replace(z, inertia_pending=False)
    return z
