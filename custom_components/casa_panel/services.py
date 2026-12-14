"""Instalación guiada de servicios de la casa (Mosquitto, Zigbee2MQTT, Tailscale) vía Supervisor.

Solo funciona en Home Assistant OS / Supervised (necesita Supervisor). Principios:
- Idempotente: lo que ya está instalado no se reinstala, ni se reinicia lo que ya funciona.
- Nunca pisa configuración existente (p. ej. el puerto serie o las credenciales MQTT de Zigbee2MQTT).
- Las credenciales MQTT se leen del servicio de Supervisor y se escriben solo en las opciones del
  complemento: no se guardan en Casa Panel ni se registran en el log.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.hassio import is_hassio

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SERVICES: dict[str, dict[str, Any]] = {
    "mosquitto": {"slug": "core_mosquitto", "name": "Mosquitto broker", "repo": None},
    "zigbee2mqtt": {
        "slug": "45df7312_zigbee2mqtt",
        "name": "Zigbee2MQTT",
        "repo": "https://github.com/zigbee2mqtt/hassio-zigbee2mqtt",
    },
    "tailscale": {
        "slug": "a0d7b954_tailscale",
        "name": "Tailscale",
        "repo": "https://github.com/hassio-addons/repository",
    },
}
# Mosquitto primero: Zigbee2MQTT lo necesita.
ORDER = ["mosquitto", "zigbee2mqtt", "tailscale"]

_JOB_KEY = f"{DOMAIN}_services_job"
_TASK_KEY = f"{DOMAIN}_services_task"

START_TIMEOUT = 120      # s esperando a que un complemento arranque
STORE_TIMEOUT = 60       # s esperando a que aparezca un complemento tras añadir su repositorio
MQTT_FLOW_TIMEOUT = 90   # s esperando el descubrimiento MQTT de Supervisor


def _client(hass: HomeAssistant):
    from homeassistant.components.hassio.handler import get_supervisor_client

    return get_supervisor_client(hass)


def _raw(hass: HomeAssistant):
    from homeassistant.components.hassio.handler import get_supervisor_passthrough_client

    return get_supervisor_passthrough_client(hass)


def _job(hass: HomeAssistant) -> dict[str, Any]:
    return hass.data.setdefault(_JOB_KEY, {"running": False, "finished": None, "steps": []})


def job_snapshot(hass: HomeAssistant) -> dict[str, Any]:
    """Copia del estado de la instalación, segura para enviar por websocket."""
    j = _job(hass)
    return {"running": j["running"], "finished": j["finished"], "steps": [dict(s) for s in j["steps"]]}


async def _serial_devices(hass: HomeAssistant) -> list[dict[str, str]]:
    """Adaptadores USB-serie con ruta estable (/dev/serial/by-id/...)."""
    try:
        res = await _raw(hass).send_command("/hardware/info", method="get")
    except Exception:  # noqa: BLE001 - sin acceso al hardware: simplemente no hay lista
        return []
    out = []
    for d in (res or {}).get("data", {}).get("devices", []):
        by_id = d.get("by_id") or ""
        if d.get("subsystem") == "tty" and by_id.startswith("/dev/serial/by-id/"):
            out.append({"path": by_id, "name": by_id.rsplit("/", 1)[-1]})
    return out


async def async_status(hass: HomeAssistant) -> dict[str, Any]:
    """Estado de los tres servicios y de la instalación en curso."""
    if not is_hassio(hass):
        return {"supervisor": False, "services": {}, "serial": [], "job": job_snapshot(hass)}
    client = _client(hass)
    installed = {a.slug: a for a in await client.addons.list()}
    services: dict[str, Any] = {}
    for key, meta in SERVICES.items():
        a = installed.get(meta["slug"])
        services[key] = {
            "name": meta["name"],
            "installed": a is not None,
            "state": a.state.value if a is not None else None,
            "version": a.version if a is not None else None,
        }
    z = installed.get(SERVICES["zigbee2mqtt"]["slug"])
    if z is not None:
        try:
            info = await client.addons.addon_info(z.slug)
            services["zigbee2mqtt"]["needs_adapter"] = not ((info.options or {}).get("serial") or {}).get("port")
        except Exception:  # noqa: BLE001
            services["zigbee2mqtt"]["needs_adapter"] = False
    return {
        "supervisor": True,
        "services": services,
        "serial": await _serial_devices(hass),
        "job": job_snapshot(hass),
    }


def async_start_install(hass: HomeAssistant, services: list[str], zigbee_port: str | None = None) -> bool:
    """Lanza la instalación en segundo plano. False si ya hay una en marcha."""
    job = _job(hass)
    if job["running"]:
        return False
    order = [k for k in ORDER if k in services]
    job.update(
        running=True,
        finished=None,
        steps=[{"key": k, "name": SERVICES[k]["name"], "state": "pending", "detail": ""} for k in order],
    )
    hass.data[_TASK_KEY] = hass.async_create_task(_run(hass, job, zigbee_port))
    return True


async def _run(hass: HomeAssistant, job: dict[str, Any], port: str | None) -> None:
    runners = {"mosquitto": _do_mosquitto, "zigbee2mqtt": _do_z2m, "tailscale": _do_tailscale}
    try:
        for step in job["steps"]:
            if step["key"] == "zigbee2mqtt" and any(s["key"] == "mosquitto" and s["state"] == "error" for s in job["steps"]):
                step["state"], step["detail"] = "skipped", "Necesita Mosquitto, que ha fallado"
                continue
            step["state"] = "running"
            try:
                await runners[step["key"]](hass, step, port)
                if step["state"] == "running":
                    step["state"] = "done"
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001 - cualquier fallo se muestra al instalador
                _LOGGER.warning("Fallo instalando %s: %s", step["key"], err)
                step["state"], step["detail"] = "error", str(err) or type(err).__name__
    finally:
        job["running"] = False
        job["finished"] = time.time()


# ---------------------------------------------------------------- piezas comunes
async def _ensure_installed(hass: HomeAssistant, key: str, step: dict[str, Any]) -> bool:
    """Instala el complemento si falta (añadiendo su repositorio). True si lo ha instalado ahora."""
    from aiohasupervisor.models import StoreAddRepository

    client, meta = _client(hass), SERVICES[key]
    slug = meta["slug"]
    if slug in {a.slug for a in await client.addons.list()}:
        return False
    if meta["repo"] and slug not in {a.slug for a in await client.store.addons_list()}:
        step["detail"] = "Añadiendo el repositorio del complemento"
        await client.store.add_repository(StoreAddRepository(repository=meta["repo"]))
        await client.store.reload()
        deadline = time.monotonic() + STORE_TIMEOUT
        while slug not in {a.slug for a in await client.store.addons_list()}:
            if time.monotonic() > deadline:
                raise RuntimeError("El complemento no aparece en la tienda tras añadir su repositorio")
            await asyncio.sleep(2)
    step["detail"] = "Instalando (puede tardar unos minutos)"
    await client.store.install_addon(slug)
    return True


async def _start(hass: HomeAssistant, key: str, step: dict[str, Any]) -> None:
    """Arranca el complemento si no lo está y espera a que lo esté."""
    from aiohasupervisor.models import AddonBoot, AddonsOptions, AddonState

    client, slug = _client(hass), SERVICES[key]["slug"]
    info = await client.addons.addon_info(slug)
    if info.boot != AddonBoot.AUTO:
        await client.addons.set_addon_options(slug, AddonsOptions(boot=AddonBoot.AUTO))
    if info.state == AddonState.STARTED:
        return
    step["detail"] = "Arrancando"
    await client.addons.start_addon(slug)
    deadline = time.monotonic() + START_TIMEOUT
    while (await client.addons.addon_info(slug)).state != AddonState.STARTED:
        if time.monotonic() > deadline:
            raise RuntimeError("El complemento no ha llegado a arrancar; revisa su registro")
        await asyncio.sleep(2)


# ---------------------------------------------------------------- por servicio
async def _do_mosquitto(hass: HomeAssistant, step: dict[str, Any], port: str | None) -> None:
    fresh = await _ensure_installed(hass, "mosquitto", step)
    await _start(hass, "mosquitto", step)
    step["detail"] = "Instalado" if fresh else "Ya estaba instalado"
    if hass.config_entries.async_entries("mqtt"):
        return
    step["detail"] += "; conectando Home Assistant con MQTT"
    if await _confirm_mqtt(hass):
        step["detail"] = step["detail"].replace("; conectando Home Assistant con MQTT", "; MQTT conectado")
    else:
        step["detail"] = "Instalado. Confirma la integración MQTT en Ajustes › Dispositivos y servicios"


async def _confirm_mqtt(hass: HomeAssistant) -> bool:
    """Acepta el descubrimiento MQTT que Supervisor ofrece al arrancar Mosquitto."""
    deadline = time.monotonic() + MQTT_FLOW_TIMEOUT
    while time.monotonic() < deadline:
        if hass.config_entries.async_entries("mqtt"):
            return True
        for flow in hass.config_entries.flow.async_progress_by_handler("mqtt"):
            try:
                await hass.config_entries.flow.async_configure(flow["flow_id"], {})
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("No se pudo confirmar el descubrimiento MQTT: %s", err)
        await asyncio.sleep(3)
    return bool(hass.config_entries.async_entries("mqtt"))


async def _mqtt_credentials(hass: HomeAssistant) -> dict[str, Any] | None:
    try:
        res = await _raw(hass).send_command("/services/mqtt", method="get")
    except Exception:  # noqa: BLE001
        return None
    data = (res or {}).get("data") or {}
    return data if data.get("host") and data.get("username") else None


async def _do_z2m(hass: HomeAssistant, step: dict[str, Any], port: str | None) -> None:
    from aiohasupervisor.models import AddonsOptions

    client, slug = _client(hass), SERVICES["zigbee2mqtt"]["slug"]
    fresh = await _ensure_installed(hass, "zigbee2mqtt", step)
    cfg = dict((await client.addons.addon_info(slug)).options or {})
    changed = False

    mqtt = dict(cfg.get("mqtt") or {})
    if not mqtt.get("user"):
        creds = await _mqtt_credentials(hass)
        if creds is None:
            raise RuntimeError("No hay un broker MQTT disponible: instala Mosquitto primero")
        scheme = "mqtts" if creds.get("ssl") else "mqtt"
        mqtt.update(server=f"{scheme}://{creds['host']}:{creds.get('port', 1883)}", user=creds["username"], password=creds.get("password", ""))
        mqtt.setdefault("base_topic", "zigbee2mqtt")
        cfg["mqtt"], changed = mqtt, True

    serial = dict(cfg.get("serial") or {})
    if not serial.get("port") and port:
        serial["port"] = port
        cfg["serial"], changed = serial, True

    if changed:
        step["detail"] = "Configurando"
        await client.addons.set_addon_options(slug, AddonsOptions(config=cfg))

    if serial.get("port"):
        await _start(hass, "zigbee2mqtt", step)
        step["detail"] = "Instalado y en marcha" if fresh else "En marcha"
    else:
        # Sin adaptador conocido no se arranca (fallaría en bucle): el instalador lo elige después.
        step["state"] = "attention"
        step["detail"] = "Instalado. Falta elegir el adaptador Zigbee y arrancarlo"


async def _do_tailscale(hass: HomeAssistant, step: dict[str, Any], port: str | None) -> None:
    fresh = await _ensure_installed(hass, "tailscale", step)
    await _start(hass, "tailscale", step)
    if fresh:
        step["state"], step["detail"] = "attention", "Instalado. Falta iniciar sesión en Tailscale"
    else:
        step["detail"] = "Ya estaba instalado y en marcha"
