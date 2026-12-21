"""Cerebro térmico: demanda por zonas, impulsión y arranque de la máquina. Puro: sin Home Assistant.

Es el algoritmo de las automatizaciones «Calefaccion · Cerebro termico» y de la curva de impulsión
(plantillas YAML), escrito una sola vez para **N zonas** y parametrizado por el perfil de la máquina
(`Params`, ver profile.py). Las pruebas lo comparan con las plantillas originales renderizadas con el
motor de plantillas de Home Assistant (tests/test_brain_golden.py), de modo que, con los parámetros de
la Haier, da el mismo resultado que el YAML.

Qué decide, en cada ciclo:
1. Por zona: si pide calor (o frío) con histéresis aprendida, si está «en uso» (horario, ocupación o
   ventana de precalentado) y cuánto le falta.
2. De la máquina: si arrancar o parar, la consigna de impulsión (curva con compensación climática, o
   valor fijo), si toca escribirla (límite de frecuencia) y el límite de demanda.

Las redondeos son los de las plantillas (el `round` de Home Assistant es el `round` de Python).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

NO_SCHEDULE = 9999  # «este horario no se enciende nunca» (mismo valor que usan las plantillas)

# Valores que se usan cuando una lectura no está disponible: los mismos `float(x)` de las plantillas.
D_TEMP, D_SETPOINT, D_BUFFER, D_OUTDOOR, D_APPLIED = 20.0, 21.0, 20.0, 10.0, 35.0


def fnum(value, default):
    """Equivale al filtro `float(default)` de las plantillas: lo no numérico («unavailable», None…) da el valor por defecto."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    return v if math.isfinite(v) else default  # «nan» e «inf» no son lecturas: nunca deben llegar a una consigna


def clamp(x: float, lo: float, hi: float) -> float:
    return min(max(x, lo), hi)


@dataclass(frozen=True)
class Params:
    """Parámetros propios de la máquina. Los valores por omisión son los de la Haier R290 de la instalación de referencia."""

    # Depósito (volante de inercia): umbrales de arranque, marcha y espera por estación.
    buffer_start_winter: float = 25.0   # invierno: arranca si el depósito está por debajo de esto
    buffer_run_winter: float = 50.0     # invierno: ya en marcha, sigue mientras esté por debajo
    buffer_wait_winter: float = 35.0    # invierno: por encima hay margen para esperar
    buffer_start_summer: float = 14.0   # verano: arranca si el depósito está por encima de esto
    buffer_run_summer: float = 10.0
    buffer_wait_summer: float = 14.0
    # Límite de demanda: escalones por peso de la demanda (suma de déficits de las zonas que piden).
    demand_steps: tuple[tuple[float, int], ...] = ((0.3, 30), (1.0, 40), (2.0, 50))
    demand_max: int = 60
    demand_min: int = 30
    demand_urgent_bonus: int = 10
    demand_margin_gain: int = 3
    # Escritura de la consigna de impulsión y bloqueo de rearranque.
    write_interval_s: float = 1200.0
    write_step: float = 0.5
    restart_block_s: float = 1200.0
    fixed_supply_winter: float = 35.0   # impulsión cuando la curva está desactivada
    fixed_supply_summer: float = 14.0
    # Límites absolutos de lo que se le escribe a la máquina (nunca fuera de estos).
    supply_min_winter: float = 20.0
    supply_max_winter: float = 55.0
    supply_min_summer: float = 5.0
    supply_max_summer: float = 24.0
    # Zona.
    urgent_deficit: float = 1.5
    overshoot_max: float = 1.5
    lag_max: float = 180.0
    hysteresis_without_overshoot: float = 0.3
    overshoot_min_effective: float = 0.05
    curve_factor: float = 1.08


@dataclass(frozen=True)
class Zone:
    name: str
    temp: float
    setpoint: float
    overshoot: float = 0.0        # aprendido (sin acotar: se acota aquí)
    lag_min: float = 0.0          # aprendido (sin acotar)
    mins_to_start: float = NO_SCHEDULE  # minutos hasta que su horario se enciende (NO_SCHEDULE si no aplica)
    occupied: bool = False        # sensor «en uso» de la zona
    learning_cycle: bool = False  # la zona está en un ciclo de aprendizaje (fase I de la curva)
    ramp_up: float = 0.0          # rampa de subida aprendida (°C/h)
    slope: float = 0.6            # pendiente de su curva
    offset: float = 0.0           # offset de su curva
    model_supply: float | None = None  # impulsión que calcula el modelo de la habitación (solo si el instalador la deja mandar)


@dataclass(frozen=True)
class ZoneResult:
    name: str
    overshoot: float
    lag_min: float
    in_use: bool
    wants_heat_raw: bool
    wants_cool_raw: bool
    deficit: float
    urgent: bool
    asks: bool


@dataclass(frozen=True)
class Plant:
    """Estado de la instalación en este ciclo."""

    winter: bool
    machine_on: bool
    block_active: bool            # bloqueo de rearranque activo
    zone_call_on: bool            # el relé de demanda (L2) está encendido
    learning_on: bool             # aprendizaje térmico activo
    occupancy_learning_on: bool   # aprendizaje por ocupación activo
    schedule_state: str           # 'on' | 'off' | otro: horario de la máquina
    mins_to_schedule: float       # minutos hasta que el horario de la máquina se enciende
    t_buffer: float | None        # None: la máquina no tiene lectura de depósito
    t_outdoor: float
    t_outdoor_3h: float | None    # previsión a 3 h; None → se usa la actual
    curve_value: float | None     # impulsión calculada por la curva; None → impulsión fija
    applied_supply: float         # última consigna escrita
    applied_ts: float             # cuándo (0 = nunca)
    now_ts: float
    force_write: bool = False     # p. ej. al dar marcha la L2: se escribe sin esperar


@dataclass(frozen=True)
class Decision:
    zones: tuple[ZoneResult, ...]
    precalentar_ventana: bool
    horario_ok: bool
    demanda_activa: bool
    demanda_peso: float
    demanda_urgente: bool
    deposito_pide_arranque: bool
    deposito_dentro_de_ciclo: bool
    dep_ok_espera: bool
    delta_cop: float
    margen_extra: float
    margen_espera: float
    final_imp: float
    puede_escribir_consigna: bool
    demand_limit: int
    # Acciones
    pump_and_zone_call_on: bool
    machine_on: bool
    eco_on: bool
    write_supply: bool
    block_restart: bool


def minutes_to_next(state: str, next_event_ts: float | None, now_ts: float) -> float:
    """Minutos hasta el próximo encendido de un horario que ahora está apagado (NO_SCHEDULE si no aplica)."""
    if next_event_ts and state == "off":
        return round((next_event_ts - now_ts) / 60)
    return NO_SCHEDULE


def block_expired(block_on: bool, age_s: float, p: Params = Params()) -> bool:
    """El bloqueo de rearranque se libera pasado su tiempo (robusto a reinicios porque usa la edad real)."""
    return block_on and age_s >= p.restart_block_s


def _quantize(v: float, step: float) -> float:
    return round(round(v / step) * step, 1)


def _demand_limit(weight: float, urgent: bool, extra: float, wait: float, p: Params) -> int:
    base = p.demand_max
    for thr, val in p.demand_steps:
        if weight < thr:
            base = val
            break
    if urgent:
        return int(min(base + p.demand_urgent_bonus, p.demand_max))
    if extra > 0:
        return int(min(base + int(extra * p.demand_margin_gain), p.demand_max))
    if wait > 0:
        return int(max(base - int(wait * p.demand_margin_gain), p.demand_min))
    return int(base)


def decide(zones: Sequence[Zone], plant: Plant, p: Params = Params()) -> Decision:
    """Decide demanda, impulsión y arranque de la máquina para un ciclo."""
    winter = plant.winter
    lags = [clamp(z.lag_min, 0, p.lag_max) for z in zones]
    max_lag = max(lags, default=0.0)
    precal = bool(
        plant.learning_on and plant.schedule_state == "off" and plant.mins_to_schedule > 0
        and plant.mins_to_schedule <= max_lag and max_lag > 0
    )
    horario_ok = plant.schedule_state == "on" or precal

    results: list[ZoneResult] = []
    for z, lag in zip(zones, lags):
        ov = clamp(z.overshoot, 0, p.overshoot_max)
        in_use = (
            (not plant.occupancy_learning_on) or z.occupied
            or (plant.learning_on and lag > 0 and 0 < z.mins_to_start <= lag)
            or (plant.learning_on and precal and z.mins_to_start <= lag)
        )
        # Histéresis: con el relé de demanda encendido se usa el overshoot aprendido; si no, la consigna.
        if plant.zone_call_on:
            heat = (z.temp < (z.setpoint - ov)) if ov > p.overshoot_min_effective else (z.temp < (z.setpoint + p.hysteresis_without_overshoot))
            cool = (z.temp > (z.setpoint + ov)) if ov > p.overshoot_min_effective else (z.temp > (z.setpoint - p.hysteresis_without_overshoot))
        else:
            heat, cool = z.temp < z.setpoint, z.temp > z.setpoint
        deficit = round(max(z.setpoint - z.temp, 0) if winter else max(z.temp - z.setpoint, 0), 2)
        urgent = deficit > p.urgent_deficit
        asks = bool((heat if winter else cool) and (in_use or urgent))
        results.append(ZoneResult(z.name, ov, lag, bool(in_use), bool(heat), bool(cool), deficit, urgent, asks))

    demanda_activa = any(r.asks for r in results)
    demanda_urgente = any(r.urgent for r in results)
    peso = round(sum(r.deficit for r in results if r.asks), 2)

    t_ext = clamp(plant.t_outdoor, -15, 40)
    t_3h = t_ext if plant.t_outdoor_3h is None else plant.t_outdoor_3h
    delta_cop = round((t_ext - t_3h) if winter else (t_3h - t_ext), 1)

    t = plant.t_buffer
    if t is None:  # sin lectura de depósito: sin restricción por depósito
        dep_arranque, dep_ciclo, dep_espera = True, plant.machine_on, False
    elif winter:
        dep_arranque = t < p.buffer_start_winter
        dep_ciclo = plant.machine_on and t < p.buffer_run_winter
        dep_espera = t > p.buffer_wait_winter
    else:
        dep_arranque = t > p.buffer_start_summer
        dep_ciclo = plant.machine_on and t > p.buffer_run_summer
        dep_espera = t < p.buffer_wait_summer

    margen_extra = round(min(delta_cop * 0.5, 3.0), 1) if delta_cop > 1.0 else 0
    margen_espera = round(min(abs(delta_cop) * 0.4, 2.0), 1) if (delta_cop < -1.0 and dep_espera and not demanda_urgente) else 0

    if plant.curve_value is not None and math.isfinite(plant.curve_value):
        v = plant.curve_value
    else:
        v = p.fixed_supply_winter if winter else p.fixed_supply_summer
    lo, hi = (p.supply_min_winter, p.supply_max_winter) if winter else (p.supply_min_summer, p.supply_max_summer)
    final_imp = _quantize(clamp(v, lo, hi), p.write_step)

    age = plant.now_ts - plant.applied_ts
    puede = bool(
        plant.force_write or plant.applied_ts == 0
        or (age >= p.write_interval_s and abs(final_imp - plant.applied_supply) >= p.write_step)
    )
    limit = _demand_limit(peso, demanda_urgente, margen_extra, margen_espera, p)

    start = bool(horario_ok and demanda_activa and not plant.block_active and (dep_arranque or dep_ciclo))
    return Decision(
        zones=tuple(results), precalentar_ventana=precal, horario_ok=bool(horario_ok), demanda_activa=demanda_activa,
        demanda_peso=peso, demanda_urgente=demanda_urgente, deposito_pide_arranque=bool(dep_arranque),
        deposito_dentro_de_ciclo=bool(dep_ciclo), dep_ok_espera=bool(dep_espera), delta_cop=delta_cop,
        margen_extra=margen_extra, margen_espera=margen_espera, final_imp=final_imp, puede_escribir_consigna=puede,
        demand_limit=limit,
        pump_and_zone_call_on=demanda_activa, machine_on=start, eco_on=start and not winter,
        write_supply=start and puede,
        # Había demanda y horario pero el depósito está caliente en invierno: se bloquea el rearranque.
        block_restart=bool((not start) and horario_ok and demanda_activa and not plant.block_active and winter),
    )


@dataclass(frozen=True)
class CurveSite:
    """Ajustes de la curva propios de la instalación (los `input_number.curva_*` del YAML)."""

    gain: float = 1.0
    boost: float = 2.0
    min_winter: float = 28.0
    max_winter: float = 45.0
    min_summer: float = 12.0
    max_summer: float = 18.0


def flow_temperature(zones: Sequence[Zone], winter: bool, t_outdoor: float, site: CurveSite = CurveSite(), p: Params = Params()) -> float:
    """Impulsión por curva Loxone, individual por zona: la de la zona más exigente (máximo en invierno, mínimo en verano)."""
    ct = clamp(t_outdoor if math.isfinite(t_outdoor) else D_OUTDOOR, -15, 40)
    fts: list[float] = []
    for z in zones:
        pide = (winter and z.temp < z.setpoint) or ((not winter) and z.temp > z.setpoint)
        if not pide:
            continue
        if winter and z.model_supply is not None and math.isfinite(z.model_supply):
            fts.append(z.model_supply)   # el modelo de la habitación: la impulsión más baja que llega a su consigna a tiempo
            continue
        d = (z.setpoint - z.temp) if winter else (z.temp - z.setpoint)
        fase = d > 1.0 or z.learning_cycle
        tt = z.setpoint + (site.gain * d) + (site.boost if fase else 0)
        adapt = (1.0 if (0 < z.ramp_up < 0.25) else 0) - (0.5 if z.overshoot > 0.5 else 0)
        if winter:
            fts.append(tt + z.slope * p.curve_factor * (tt - ct) + z.offset + adapt)
        else:
            fts.append(tt - z.slope * p.curve_factor * (ct - tt) - z.offset - adapt)
    if winter:
        lo, hi = site.min_winter, site.max_winter
        raw = max(fts) if fts else lo
    else:
        lo, hi = site.min_summer, site.max_summer
        raw = min(fts) if fts else hi
    return _quantize(min(max(lo, raw), hi), 0.5)
