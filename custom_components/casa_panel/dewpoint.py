"""Protección contra condensación: el suelo radiante no debe enfriarse por debajo del punto de rocío del aire.

Si el agua o la superficie del suelo está más fría que el punto de rocío, el vapor del aire se condensa: gotas, humedad en el
pavimento y moho. Por eso la refrigeración por suelo se bloquea cuando

    punto de rocío + margen  >=  temperatura fría de referencia

La temperatura fría de referencia es la que lee una sonda opcional (la impulsión del agua o el propio suelo) o, si no la hay,
la temperatura mínima de impulsión que el instalador ha indicado («asumida»). El punto de rocío sale de la temperatura y la
humedad del aire (fórmula de Magnus, válida de -45 a 60 °C).

Reglas de seguridad:

* sin lectura de humedad (la sonda está configurada pero no responde) o sin lectura de temperatura, **se bloquea**: es mejor
  no enfriar que arriesgar condensación a ciegas;
* una histéresis evita que la salida parpadee: tras bloquear, solo se libera cuando el punto de rocío más el margen queda
  por debajo del límite en `HYSTERESIS` grados;
* cerrar una válvula siempre es seguro, así que el bloqueo ignora el ciclo mínimo del equipo.

Todo lo que decide es puro (sin Home Assistant) y se prueba aparte. Las temperaturas se entienden en °C.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

MARGIN_MIN, MARGIN_MAX, DEFAULT_MARGIN = 0.5, 6.0, 2.0
SURFACE_MIN, SURFACE_MAX, DEFAULT_SURFACE = 8.0, 30.0, 18.0
HYSTERESIS = 0.5
_BAD = ("unavailable", "unknown", "", None)
_A, _B = 17.62, 243.12   # constantes de Magnus (agua líquida, °C)

DEFAULTS: dict[str, Any] = {"enabled": True, "margin": DEFAULT_MARGIN, "min_surface": DEFAULT_SURFACE, "surface_sensor": None}

StateFn = Callable[[str], "tuple[str, dict[str, Any]] | None"]


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v in _BAD:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def dew_point(temp_c: float | None, rh: float | None) -> float | None:
    """Punto de rocío en °C, o None si la temperatura o la humedad no son válidas (humedad fuera de 1–100 %)."""
    if temp_c is None or rh is None or not (-45.0 <= temp_c <= 60.0) or not (1.0 <= rh <= 100.0):
        return None
    g = math.log(rh / 100.0) + _A * temp_c / (_B + temp_c)
    return _B * g / (_A - g)


@dataclass(frozen=True)
class Verdict:
    state: str                    # ok · blocked · no_humidity · no_temp · off
    blocked: bool
    dew: float | None = None      # punto de rocío (°C)
    limit: float | None = None    # temperatura fría de referencia (°C)
    margin: float = DEFAULT_MARGIN
    reason: str | None = None     # texto para el panel; None si no hay nada que decir

    def public(self) -> dict[str, Any]:
        """Lo que se publica como atributo de la entidad."""
        return {"state": self.state, "blocked": self.blocked,
                "dew": None if self.dew is None else round(self.dew, 1),
                "limit": None if self.limit is None else round(self.limit, 1), "margin": self.margin}


def _fmt(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")


def evaluate(prev_blocked: bool, temp_c: float | None, rh: float | None, surface_c: float | None, margin: float,
             min_surface: float, hysteresis: float = HYSTERESIS) -> Verdict:
    """Decide si hay riesgo de condensación. `surface_c` es la lectura de la sonda fría; si es None vale `min_surface`."""
    limit = min_surface if surface_c is None else surface_c
    if temp_c is None:
        return Verdict("no_temp", True, None, limit, margin, "refrigeración bloqueada: no hay lectura de temperatura")
    if rh is None:
        return Verdict("no_humidity", True, None, limit, margin, "refrigeración bloqueada: no hay lectura de humedad")
    dew = dew_point(temp_c, rh)
    if dew is None:
        return Verdict("no_humidity", True, None, limit, margin, "refrigeración bloqueada: la humedad leída no es válida")
    risk = dew + margin
    blocked = risk >= limit or (prev_blocked and risk + hysteresis >= limit)
    if not blocked:
        return Verdict("ok", False, dew, limit, margin)
    return Verdict("blocked", True, dew, limit, margin,
                   f"refrigeración bloqueada por condensación: punto de rocío {_fmt(dew)} °C con margen de {_fmt(margin)} °C "
                   f"frente a un límite de {_fmt(limit)} °C")


# ----------------------------------------------------------------------------- configuración
def settings(raw: Any) -> dict[str, Any]:
    """Ajustes con los valores por defecto aplicados, sin validar (para leer lo ya guardado)."""
    d = dict(DEFAULTS)
    if isinstance(raw, dict):
        d.update({k: raw[k] for k in DEFAULTS if k in raw})
    return d


def validate(raw: Any, st: StateFn | None, label: str = "Condensación") -> dict[str, Any]:
    """Valida {enabled, margin, min_surface, surface_sensor}; devuelve una copia limpia. Lanza ValueError con el motivo."""
    if raw is None:
        return dict(DEFAULTS)
    if not isinstance(raw, dict):
        raise ValueError(f"{label}: formato no válido")
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError(f"{label}: «activa» debe ser verdadero o falso")
    margin, surface = raw.get("margin", DEFAULT_MARGIN), raw.get("min_surface", DEFAULT_SURFACE)
    for name, v, lo, hi in (("el margen", margin, MARGIN_MIN, MARGIN_MAX), ("la temperatura mínima de impulsión", surface, SURFACE_MIN, SURFACE_MAX)):
        if isinstance(v, bool) or _num(v) is None or not (lo <= float(v) <= hi):
            raise ValueError(f"{label}: {name} debe estar entre {lo:g} y {hi:g} °C")
    sensor = raw.get("surface_sensor") or None
    if sensor is not None:
        if not isinstance(sensor, str) or sensor.split(".")[0] != "sensor":
            raise ValueError(f"{label}: la sonda fría debe ser un sensor")
        if st is not None:        # sin acceso a Home Assistant solo se comprueba el formato
            found = st(sensor)
            if found is None:
                raise ValueError(f"{label}: no existe {sensor}")
            if (found[1] or {}).get("device_class") not in (None, "temperature"):
                raise ValueError(f"{label}: {sensor} no es una sonda de temperatura")
    return {"enabled": enabled, "margin": float(margin), "min_surface": float(surface), "surface_sensor": sensor}


def read_inputs(st: StateFn, humidity: str | None, surface_sensor: str | None) -> tuple[float | None, float | None]:
    """(humedad %, temperatura fría °C) leídas de Home Assistant; None si no hay lectura válida."""
    def value(eid: str | None) -> float | None:
        found = st(eid) if eid else None
        return None if found is None else _num(found[0])
    return value(humidity), value(surface_sensor)
