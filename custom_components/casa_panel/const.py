"""Constantes de Casa Panel."""
DOMAIN = "casa_panel"
PANEL_URL = "casa"
STATIC_URL = "/casa_panel_static"
BG_DIR = "casa_panel_bg"          # carpeta dentro de /config con los fondos de estancia
BG_URL = "/casa_panel_bg"
BG_MAX_BYTES = 2_500_000
STORAGE_KEY = "casa_panel.config"
STORAGE_VERSION = 1

# Configuración por instalación (la edita el instalador desde el propio panel).
DEFAULT_CONFIG = {
    "title": "Casa",
    "hidden": [],   # entity_id que NO se muestran aunque lo harían por defecto
    "shown": [],    # entity_id que SÍ se muestran aunque no lo harían por defecto
    "names": {},    # entity_id -> nombre personalizado
    "rooms": {},    # entity_id -> area_id (o nombre libre de estancia)
    "energy": {"consumo": None, "solar": None},
    # Termostatos agrupados: un termostato "virtual" que gobierna varios climate.
    # [{"id": "g1", "name": "Radiadores", "members": ["climate.a", "climate.b"], "room": "<area_id>"}]
    "groups": [],
    # Termostatos «de par»: una temperatura y (opcionalmente) una consigna que no son un `climate` (Modbus, ESPHome, PLC…).
    # [{"id": "t1", "name": "Z1", "temp": "sensor.x_temperatura", "setpoint": "number.x_setpoint", "room": "<area_id>"}]
    "therms": [],
    # Control horario por termostato: {"climate.x" o "therm:<id>": {"on": bool, "comfort": 21, "eco": 17, "plan": [bloques]}}
    "tsched": {},
    # Relés (electroválvulas) que sigue cada termostato: {"mode": "heat"|"cool", "margin": 0.3, "items": {"climate.x": {"on": true, "switches": ["switch.rele_1"], "respect_off": true}}}
    "outputs": {"mode": "heat", "margin": 0.3, "items": {}},
    # Vista de máquina (aerotermia…): perfil con diseño de panel y prefijo de sus entidades. {"profile": "haier_r290", "prefix": "haier_r290"}
    "machine": {},
    "machines": [],
    "alerts": {},
    # Tipos de dispositivo propios (cada uno es un panel en el menú) y la clasificación manual.
    # types: [{"id": "t_x", "name": "Radiadores", "icon": "🔥"}]   cats: {entity_id: id_de_tipo}
    "types": [],
    "cats": {},
    # Fondo de pantalla por estancia: {nombre_estancia: "/casa_panel_bg/<id>.jpg?v=<ts>"}
    "bg": {},
}
