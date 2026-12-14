"""Constantes de Casa Panel."""
DOMAIN = "casa_panel"
PANEL_URL = "casa"
STATIC_URL = "/casa_panel_static"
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
}
