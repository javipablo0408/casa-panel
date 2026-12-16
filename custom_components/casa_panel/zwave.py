"""Alta guiada de Z-Wave JS: conduce el asistente oficial de Home Assistant desde el panel.

No se reimplementa nada del complemento: el asistente de la integración `zwave_js` ya instala el
complemento, genera las claves de seguridad, pide la región de radio, lo arranca y crea la entrada.
Casa Panel solo responde a sus pasos y, en medio, deja que el instalador elija el adaptador USB
(la lista sale del propio asistente, así que siempre es una ruta que Home Assistant acepta).

Principios:
- Solo actúa cuando el instalador lo pide y siempre sobre una red nueva (las claves las genera el
  complemento). Para restaurar una red existente se usa el asistente de Home Assistant.
- No guarda ni registra claves: no pasan por aquí.
- Si ya hay una entrada Z-Wave JS, no se toca.
- La gestión de la red (añadir, quitar o reparar dispositivos) la hace el panel con la API
  websocket de la propia integración; este módulo solo cubre la instalación.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.hassio import is_hassio

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

ZWAVE = "zwave_js"
# Las mismas regiones que ofrece el asistente de Home Assistant.
REGIONS = [
    "Australia/New Zealand", "China", "Europe", "Hong Kong", "India",
    "Israel", "Japan", "Korea", "Russia", "USA",
]
DEFAULT_REGION = "Europe"

FLOW_TIMEOUT = 30 * 60   # s para todo el asistente: instalar el complemento puede tardar mucho
POLL = 2                 # s entre consultas mientras hay una tarea en curso

_KEY = f"{DOMAIN}_zwave_job"
_TASK = f"{DOMAIN}_zwave_task"

_ABORTS = {
    "addon_install_failed": "No se pudo instalar el complemento Z-Wave JS; revisa el registro de Supervisor",
    "addon_start_failed": "El complemento Z-Wave JS no arranca: comprueba el adaptador y su registro",
    "addon_already_configured": "Otra entrada de Z-Wave JS ya usa el complemento",
    "already_configured": "Esta red Z-Wave ya estaba configurada",
    "already_in_progress": "Hay otro asistente de Z-Wave abierto en Home Assistant; ciérralo y repite",
    "usb_ports_failed": "Home Assistant no ha podido listar los puertos USB",
    "cannot_connect": "No se puede conectar con el servidor Z-Wave JS",
}


class ZwaveError(Exception):
    """Fallo del alta, con un mensaje apto para mostrar al instalador."""


def _new_job() -> dict[str, Any]:
    return {"state": "idle", "detail": "", "adapters": [], "entry_id": None, "finished": None,
            "flow_id": None, "form": None, "answers": {}}


def _job(hass: HomeAssistant) -> dict[str, Any]:
    return hass.data.setdefault(_KEY, _new_job())


def snapshot(hass: HomeAssistant) -> dict[str, Any]:
    """Estado del alta, seguro para enviar por websocket (sin identificadores internos)."""
    j = _job(hass)
    return {"state": j["state"], "detail": j["detail"], "adapters": list(j["adapters"]),
            "entry_id": j["entry_id"], "finished": j["finished"]}


def async_status(hass: HomeAssistant) -> dict[str, Any]:
    entries = [{"entry_id": e.entry_id, "title": e.title, "state": getattr(e.state, "value", str(e.state))}
               for e in hass.config_entries.async_entries(ZWAVE)]
    return {"supervisor": is_hassio(hass), "entries": entries, "setup": snapshot(hass),
            "regions": REGIONS, "default_region": DEFAULT_REGION}


def _busy(job: dict[str, Any]) -> bool:
    return job["state"] in ("installing", "starting", "choose")


def async_start(hass: HomeAssistant) -> str:
    """Abre el asistente en segundo plano. Devuelve started, busy o configured."""
    job = _job(hass)
    if hass.config_entries.async_entries(ZWAVE):
        return "configured"
    if _busy(job):
        return "busy"
    job.update(_new_job(), state="installing", detail="Abriendo el asistente de Z-Wave JS")
    hass.data[_TASK] = hass.async_create_task(_run(hass, job, None))
    return "started"


def async_choose(hass: HomeAssistant, usb_path: str, rf_region: str) -> bool:
    """Responde con el adaptador y la región elegidos. False si no se estaba esperando."""
    job = _job(hass)
    if job["state"] != "choose" or job["form"] is None:
        return False
    if usb_path not in {a["path"] for a in job["adapters"]}:
        raise ZwaveError("Ese adaptador no está en la lista que ofrece Home Assistant")
    if rf_region not in REGIONS:
        raise ZwaveError("Región de radio desconocida")
    job["answers"] = {"usb_path": usb_path, "rf_region": rf_region}
    form, job["form"] = job["form"], None
    job.update(state="starting", detail="Configurando y arrancando Z-Wave JS")
    hass.data[_TASK] = hass.async_create_task(_run(hass, job, form))
    return True


async def async_cancel(hass: HomeAssistant) -> None:
    """Cierra el asistente abierto (si lo hay) y deja el alta como al principio."""
    job = _job(hass)
    task = hass.data.pop(_TASK, None)
    if task is not None and not task.done():
        task.cancel()
    flow_id = job.get("flow_id")
    if flow_id:
        try:
            hass.config_entries.flow.async_abort(flow_id)
        except Exception:  # noqa: BLE001 - ya no existía
            pass
    job.update(_new_job())


def _port_choices(schema: Any) -> dict[str, str]:
    """Adaptadores que admite el formulario `configure_addon_user` (ruta -> nombre)."""
    for key, validator in (getattr(schema, "schema", None) or {}).items():
        if getattr(key, "schema", key) != "usb_path":
            continue
        box = getattr(validator, "container", None)
        if isinstance(box, dict):
            return {str(k): str(v) for k, v in box.items()}
        if box is not None:
            return {str(k): str(k) for k in box}
    return {}


async def _run(hass: HomeAssistant, job: dict[str, Any], form: Any) -> None:
    try:
        mgr = hass.config_entries.flow
        result = form
        if result is None:
            result = await mgr.async_init(ZWAVE, context={"source": "user"})
        await _pump(hass, job, result)
    except asyncio.CancelledError:
        raise
    except Exception as err:  # noqa: BLE001 - cualquier fallo se muestra al instalador
        _LOGGER.warning("Fallo en el alta de Z-Wave JS: %s", err)
        flow_id = job.get("flow_id")
        if flow_id:
            try:
                hass.config_entries.flow.async_abort(flow_id)
            except Exception:  # noqa: BLE001
                pass
        job.update(state="error", detail=str(err) or type(err).__name__, flow_id=None, form=None, finished=time.time())


async def _pump(hass: HomeAssistant, job: dict[str, Any], result: Any) -> None:
    """Avanza el asistente hasta que termina o necesita una decisión del instalador."""
    mgr = hass.config_entries.flow
    deadline = time.monotonic() + FLOW_TIMEOUT
    while True:
        if time.monotonic() > deadline:
            raise ZwaveError("El asistente tardó demasiado y se ha cancelado")
        job["flow_id"] = result.get("flow_id") or job["flow_id"]
        flow_id, kind = job["flow_id"], result["type"]

        if kind == FlowResultType.CREATE_ENTRY:
            entry = result.get("result")
            entry_id = getattr(entry, "entry_id", None) or next(
                (e.entry_id for e in hass.config_entries.async_entries(ZWAVE)), None)
            job.update(state="done", detail="Z-Wave JS instalado y conectado", entry_id=entry_id,
                       flow_id=None, form=None, finished=time.time())
            return
        if kind == FlowResultType.ABORT:
            reason = result.get("reason") or "desconocido"
            job["flow_id"] = None
            raise ZwaveError(_ABORTS.get(reason, f"El asistente de Home Assistant se ha cancelado ({reason})"))

        if kind == FlowResultType.MENU:
            if "intent_recommended" not in (result.get("menu_options") or []):
                raise ZwaveError("El asistente de Z-Wave JS ha cambiado y Casa Panel no lo reconoce")
            result = await mgr.async_configure(flow_id, {"next_step_id": "intent_recommended"})
        elif kind == FlowResultType.FORM:
            step = result.get("step_id")
            if step == "configure_addon_user":
                ports = _port_choices(result.get("data_schema"))
                if not job["answers"].get("usb_path"):
                    if not ports:
                        raise ZwaveError("No se encuentra ningún adaptador Z-Wave USB: conéctalo y repite")
                    job.update(state="choose", detail="Elige el adaptador Z-Wave",
                               adapters=[{"path": p, "name": n} for p, n in ports.items()], form=result)
                    return
                result = await mgr.async_configure(flow_id, {"usb_path": job["answers"]["usb_path"]})
            elif step == "rf_region":
                result = await mgr.async_configure(flow_id, {"rf_region": job["answers"].get("rf_region") or DEFAULT_REGION})
            elif step == "network_type":
                result = await mgr.async_configure(flow_id, {"network_type": "new"})
            elif step in ("hassio_confirm", "on_supervisor"):
                result = await mgr.async_configure(flow_id, {})
            else:
                raise ZwaveError(f"El asistente pide un paso desconocido ({step}); termínalo en Ajustes de Home Assistant")
        elif kind in (FlowResultType.SHOW_PROGRESS, FlowResultType.SHOW_PROGRESS_DONE):
            if kind == FlowResultType.SHOW_PROGRESS:
                action = result.get("progress_action")
                if action == "install_addon":
                    job.update(state="installing", detail="Instalando el complemento Z-Wave JS (puede tardar unos minutos)")
                elif action == "start_addon":
                    job.update(state="starting", detail="Arrancando Z-Wave JS")
                await asyncio.sleep(POLL)
            result = await mgr.async_configure(flow_id)
        else:
            raise ZwaveError(f"El asistente devolvió un resultado inesperado ({kind})")
