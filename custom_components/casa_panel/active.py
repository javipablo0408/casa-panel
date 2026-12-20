"""Modo activo de la calefacción: lo único de Casa Panel que escribe en la máquina.

Alcance mínimo a propósito:

* Escribe **solo la consigna de impulsión** (el rol `supply_setpoint`, un `number` o `input_number`). No arranca ni
  para la máquina, no cambia su modo y no toca ningún relé.
* Solo escribe con la máquina ya en marcha, con el modo de la máquina acorde con la estación y cuando el cerebro
  también la mantendría encendida.
* Nunca sale de los límites del perfil ni de los de la propia entidad, no mueve la consigna más de `max_jump` grados
  por escritura y respeta el intervalo mínimo entre escrituras del perfil.
* **No se guarda armado.** Tras reiniciar Home Assistant, recargar la integración o cambiar la configuración de la
  calefacción, vuelve a sombra hasta que el instalador lo arme otra vez.
* Se para solo (vuelve a sombra) si faltan lecturas varios ciclos seguidos, si falla una escritura o si la consigna
  leída no es la escrita (otro sistema escribe en ella o la máquina no la acepta).

Este módulo es puro: no llama a Home Assistant. `heating.Shadow` le pasa lo leído y ejecuta lo que decide.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

WRITE_DOMAINS = ("number", "input_number")
BAD = ("unavailable", "unknown", "", None)

# Evidencia mínima de la comparación en sombra para armar sin forzar.
MIN_CYCLES = 100
MIN_MACHINE_AGREE = 85.0     # % de ciclos en los que el cerebro y la instalación coinciden en marcha o paro
MIN_SUPPLY_CYCLES = 30       # ciclos con ambos en marcha en los que se pudo comparar la consigna
MIN_SUPPLY_AGREE = 70.0      # % de esos ciclos con la consigna a menos de 1 °C

MAX_JUMP_DEFAULT = 3.0       # °C como máximo por escritura
MAX_JUMP_RANGE = (0.5, 10.0)
INVALID_LIMIT = 3            # ciclos seguidos sin lecturas antes de pararse
CONFLICT_LIMIT = 3           # ciclos seguidos con la consigna leída distinta de la escrita
VERIFY_AFTER_S = 60.0        # segundos que se le dan a la máquina para reflejar lo escrito
TOLERANCE = 0.6              # °C de diferencia aceptable entre lo escrito y lo leído
LOG_MAX = 50


class ActiveError(ValueError):
    """No se puede armar. `reasons` son los motivos; `needs_force` dice si solo falta evidencia y se puede forzar."""

    def __init__(self, reasons: list[str], needs_force: bool = False) -> None:
        super().__init__(" ".join(reasons))
        self.reasons = reasons
        self.needs_force = needs_force


@dataclass(frozen=True)
class Action:
    kind: str                  # "write" | "disarm"
    value: float | None
    old: float | None
    reason: str


def readiness(stats: dict[str, Any]) -> list[str]:
    """Lo que falta en la comparación en sombra para fiarse del cerebro. Vacío = hay evidencia suficiente."""
    gaps: list[str] = []
    cycles = int(stats.get("cycles") or 0)
    if cycles < MIN_CYCLES:
        gaps.append(f"Solo hay {cycles} ciclos comparados; hacen falta al menos {MIN_CYCLES}.")
    agree = stats.get("machine_agree_pct")
    if cycles >= MIN_CYCLES and (agree is None or agree < MIN_MACHINE_AGREE):
        gaps.append(f"El cerebro coincide con tu instalación en marcha y paro el {agree if agree is not None else 0} % de las veces; hacen falta {MIN_MACHINE_AGREE:g} %.")
    sc = int(stats.get("supply_cycles") or 0)
    if sc < MIN_SUPPLY_CYCLES:
        gaps.append(f"La consigna de impulsión solo se ha podido comparar en {sc} ciclos; hacen falta al menos {MIN_SUPPLY_CYCLES}.")
    else:
        within = stats.get("supply_within_1_pct")
        if within is None or within < MIN_SUPPLY_AGREE:
            gaps.append(f"La consigna de impulsión queda a menos de 1 °C de la tuya el {within if within is not None else 0} % de las veces; hacen falta {MIN_SUPPLY_AGREE:g} %.")
    return gaps


def prerequisites(cfg: dict[str, Any], profile_status: str | None, last: dict[str, Any] | None, supply_state: str | None) -> tuple[list[str], list[str]]:
    """(motivos que impiden armar, avisos). Lo primero no se puede forzar."""
    blockers: list[str] = []
    warnings: list[str] = []
    roles, extras = cfg.get("roles", {}), cfg.get("extras", {})
    if cfg.get("mode") != "shadow":
        blockers.append("La calefacción tiene que estar en modo sombra.")
    if profile_status != "verified":
        blockers.append("El perfil de la máquina no está verificado: no se le deja escribir.")
    sup = roles.get("supply_setpoint")
    if not sup:
        blockers.append("Falta enlazar la consigna de impulsión de la máquina.")
    elif sup.split(".")[0] not in WRITE_DOMAINS:
        blockers.append("La consigna de impulsión tiene que ser un «number» o un «input_number».")
    if not roles.get("power"):
        blockers.append("Falta enlazar la marcha y paro de la máquina.")
    if sup and supply_state in BAD:
        blockers.append("La consigna de impulsión no está disponible ahora mismo.")
    if not last or not last.get("valid"):
        blockers.append("El último ciclo no tiene todas las lecturas imprescindibles.")
    if extras.get("applied_ts") or extras.get("curve_value"):
        warnings.append("Tu instalación ya escribe esta consigna (hay entidades de su automatización enlazadas). "
                        "Desactiva esa automatización antes de armar, o las dos se pelearán por la misma consigna; "
                        "si se detecta, Casa Panel se para sola.")
    return blockers, warnings


def write_limits(season_lo: float, season_hi: float, attrs: dict[str, Any]) -> tuple[float, float, float | None]:
    """Límites de lo que se puede escribir: los del perfil recortados por los de la propia entidad, y su paso."""
    lo, hi, step = season_lo, season_hi, None

    def num(key: str) -> float | None:
        try:
            v = float(attrs.get(key))
        except (TypeError, ValueError):
            return None
        return v if math.isfinite(v) else None

    mn, mx, st = num("min"), num("max"), num("step")
    if mn is not None:
        lo = max(lo, mn)
    if mx is not None:
        hi = min(hi, mx)
    if st is not None and st > 0:
        step = st
    return lo, hi, step


async def async_write(hass: Any, entity: str, value: float) -> None:
    """La única llamada a un servicio de todo el cerebro: fija el valor de una entidad numérica y espera a que termine."""
    domain = entity.split(".")[0]
    if domain not in WRITE_DOMAINS or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ActiveError([f"No se puede escribir «{value}» en «{entity}»."])
    await hass.services.async_call(domain, "set_value", {"entity_id": entity, "value": value}, blocking=True)


def _clamp(x: float, lo: float, hi: float) -> float:
    return min(max(x, lo), hi)


class Governor:
    """Estado y reglas del modo activo. Decide; no ejecuta."""

    def __init__(self, saved_log: Any = None) -> None:
        self.armed = False
        self.since: float | None = None
        self.forced = False
        self.max_jump = MAX_JUMP_DEFAULT
        self.last_write_ts = 0.0
        self.last_written: float | None = None
        self.invalid = 0
        self.conflicts = 0
        self.reason: str | None = None     # por qué se paró la última vez
        self.auto_stop = False             # True si esa parada la decidió el propio sistema (lecturas, escritura fallida, conflicto)
        self.note: str | None = None       # qué está esperando ahora
        clean = [e for e in (saved_log if isinstance(saved_log, list) else []) if isinstance(e, dict)][-LOG_MAX:]
        self.log: deque[dict[str, Any]] = deque(clean, maxlen=LOG_MAX)

    # ---- armar y parar ----
    def arm(self, now: float, max_jump: float | None, forced: bool) -> None:
        mj = self.max_jump if max_jump is None else max_jump
        if isinstance(mj, bool) or not isinstance(mj, (int, float)) or not math.isfinite(mj) or not (MAX_JUMP_RANGE[0] <= mj <= MAX_JUMP_RANGE[1]):
            raise ActiveError([f"El salto máximo por escritura tiene que estar entre {MAX_JUMP_RANGE[0]:g} y {MAX_JUMP_RANGE[1]:g} °C."])
        self.armed, self.since, self.forced, self.max_jump = True, now, bool(forced), float(mj)
        self.last_write_ts = now          # la primera escritura espera al intervalo mínimo
        self.last_written = None
        self.invalid = self.conflicts = 0
        self.reason = self.note = None
        self.auto_stop = False
        self.log.append({"ts": now, "kind": "arm", "forced": bool(forced), "max_jump": float(mj)})

    def disarm(self, reason: str, now: float, auto: bool = False) -> bool:
        """Vuelve a sombra. Devuelve si estaba armado. `auto` marca una parada que decidió el propio sistema (no una orden ni un reinicio)."""
        if not self.armed:
            return False
        self.armed, self.reason, self.note, self.auto_stop = False, reason, None, bool(auto)
        self.log.append({"ts": now, "kind": "disarm", "reason": reason})
        return True

    # ---- un ciclo ----
    def step(self, *, now: float, valid: bool, would: dict[str, Any], actual: float | None, machine_on: bool,
             mode_ok: bool | None, lo: float, hi: float, step: float | None) -> Action | None:
        if not self.armed:
            return None
        if not valid or actual is None:
            self.invalid += 1
            self.note = "Faltan lecturas imprescindibles: no se escribe."
            if self.invalid >= INVALID_LIMIT:
                return self._stop(f"faltaron lecturas imprescindibles durante {INVALID_LIMIT} ciclos seguidos", now)
            return None
        self.invalid = 0
        if self.last_written is not None and now - self.last_write_ts >= VERIFY_AFTER_S:
            if abs(actual - self.last_written) > TOLERANCE:
                self.conflicts += 1
                self.note = f"La consigna leída ({actual:g}) no es la escrita ({self.last_written:g}): no se vuelve a escribir."
                if self.conflicts >= CONFLICT_LIMIT:
                    return self._stop(f"la consigna leída ({actual:g}) no es la que se escribió ({self.last_written:g}) en {CONFLICT_LIMIT} ciclos seguidos: "
                                      "otro sistema escribe en ella o la máquina no la acepta", now)
                return None
            self.conflicts = 0
        if mode_ok is False:
            self.note = "El modo de la máquina no coincide con la estación: no se escribe."
            return None
        if not machine_on:
            self.note = "La máquina está parada: no se escribe."
            return None
        if not would.get("machine_on"):
            self.note = "El cerebro no mantendría la máquina en marcha ahora: no se escribe."
            return None
        if not would.get("write_supply"):
            self.note = "Sin nada que escribir: se espera al intervalo mínimo o a un cambio suficiente."
            return None
        if not lo <= hi:
            return self._stop("los límites de la consigna son incompatibles", now)
        target = would.get("supply")
        if isinstance(target, bool) or not isinstance(target, (int, float)) or not math.isfinite(target):
            self.note = "El cerebro no ha dado un valor válido: no se escribe."
            return None
        want = float(target)
        value = _clamp(want, lo, hi)
        if abs(value - actual) > self.max_jump:
            value = actual + math.copysign(self.max_jump, value - actual)
        q = step if step else 0.5
        value = _clamp(round(round(value / q) * q, 4), lo, hi)
        if abs(value - actual) < 0.01:
            self.note = "La consigna ya es la correcta."
            return None
        self.note = None
        self.last_write_ts, self.last_written = now, value
        self.log.append({"ts": now, "kind": "write", "old": round(actual, 2), "new": round(value, 2), "target": round(want, 2)})
        return Action("write", value, actual, f"consigna de impulsión {actual:g} a {value:g}")

    def _stop(self, reason: str, now: float) -> Action:
        self.disarm(reason, now, auto=True)
        return Action("disarm", None, None, reason)

    def public(self) -> dict[str, Any]:
        return {"armed": self.armed, "since": self.since, "forced": self.forced, "max_jump": self.max_jump, "reason": self.reason, "auto_stop": self.auto_stop,
                "note": self.note, "last_write_ts": self.last_write_ts or None, "last_written": self.last_written, "log": list(self.log)}
