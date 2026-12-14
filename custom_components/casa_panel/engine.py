"""Lógica de decisión del termostato virtual: pura, sin Home Assistant, para poder probarla a fondo.

Idea: con histéresis, el termostato enciende cuando la temperatura se aleja de la consigna lo bastante
y apaga cuando la alcanza; entre medias mantiene lo que esté haciendo. Dos protecciones:

- Ciclo mínimo: tras encender o apagar no se vuelve a cambiar hasta que pasa ese tiempo (protege
  compresores y válvulas). Apagar por seguridad (modo apagado, sonda sin datos) nunca espera.
- Sonda sin datos: si no hay ninguna lectura válida, todo se apaga. Un calentador sin vigilancia
  es peor que uno apagado.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

HEAT = "heat"
COOL = "cool"
OFF = "off"


@dataclass(frozen=True)
class Decision:
    """Qué hacer con la salida del modo activo y por qué."""

    turn_on: bool | None  # True = encender, False = apagar, None = dejarlo como está
    reason: str


def mean_temperature(values: Iterable[object]) -> float | None:
    """Media de las lecturas válidas (descarta 'unavailable', 'unknown', vacíos y no numéricos)."""
    good: list[float] = []
    for v in values:
        try:
            x = float(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if x == x and x not in (float("inf"), float("-inf")):  # descarta NaN e infinitos
            good.append(x)
    return sum(good) / len(good) if good else None


def decide(
    mode: str,
    current: float | None,
    target: float | None,
    cold_tolerance: float,
    hot_tolerance: float,
    output_on: bool,
    seconds_since_change: float | None,
    min_cycle_s: float = 0,
) -> Decision:
    """Decide si encender, apagar o mantener la salida del modo activo."""
    if mode == OFF:
        return Decision(False if output_on else None, "modo apagado")
    if mode not in (HEAT, COOL):
        return Decision(False if output_on else None, "modo desconocido")
    if current is None or target is None:
        return Decision(False if output_on else None, "sin lectura válida: salida apagada por seguridad")

    if mode == HEAT:
        want_on = current <= target - cold_tolerance        # demasiado frío: calentar
        want_off = current >= target + hot_tolerance         # ya pasa: parar
    else:
        want_on = current >= target + hot_tolerance          # demasiado calor: enfriar
        want_off = current <= target - cold_tolerance        # ya baja: parar

    if want_on and not output_on:
        wanted, reason = True, "por debajo de la consigna" if mode == HEAT else "por encima de la consigna"
    elif want_off and output_on:
        wanted, reason = False, "consigna alcanzada"
    else:
        return Decision(None, "dentro de la banda")

    # Ciclo mínimo: solo frena los cambios por regulación; los de seguridad ya se devolvieron arriba.
    if min_cycle_s and seconds_since_change is not None and seconds_since_change < min_cycle_s:
        return Decision(None, f"esperando el ciclo mínimo ({int(min_cycle_s - seconds_since_change)} s)")
    return Decision(wanted, reason)
