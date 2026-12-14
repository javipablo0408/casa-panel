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
    # Tipos de dispositivo propios (cada uno es un panel en el menú) y la clasificación manual.
    # types: [{"id": "t_x", "name": "Radiadores", "icon": "🔥"}]   cats: {entity_id: id_de_tipo}
    "types": [],
    "cats": {},
    # Fondo de pantalla por estancia: {nombre_estancia: "/casa_panel_bg/<id>.jpg?v=<ts>"}
    "bg": {},
}
