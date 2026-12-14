"""Comprobaciones estáticas del frontend (no necesitan navegador ni Home Assistant)."""
from __future__ import annotations

import re
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "custom_components" / "casa_panel" / "frontend" / "casa-panel.js"


def _source() -> str:
    return JS.read_text(encoding="utf-8")


def test_no_property_shadows_a_method():
    """Una propiedad con el nombre de un método lo tapa y rompe todas sus llamadas.

    Pasó de verdad: el estado de la pestaña Servicios se llamaba `this._svc`, igual que el método que
    ejecuta las acciones sobre dispositivos; tras asignarlo, encender una luz o subir la consigna
    lanzaba «this._svc is not a function».
    """
    src = _source()
    methods = set(re.findall(r"^  (?:async |static )?(?:get |set )?([A-Za-z_$][\w$]*)\([^)]*\)\s*\{", src, re.M)) - {"if", "for", "while", "switch", "catch", "function"}
    assigned = set(re.findall(r"this\.([A-Za-z_$][\w$]*)\s*(?:\?\?|\|\||&&)?=(?!=)", src))
    clash = sorted(methods & assigned)
    assert not clash, f"propiedades que tapan métodos: {clash}"
    assert len(methods) > 60, "el análisis no ha encontrado los métodos de la clase"   # evita un falso verde


def test_device_actions_still_call_the_service_helper():
    src = _source()
    assert re.search(r"^  _svc\(d, s, data\)", src, re.M), "falta el método que ejecuta las acciones"
    assert len(re.findall(r"this\._svc\(", src)) >= 8


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print("OK   ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1; print("FALLA", name, "->", type(e).__name__, e)
    sys.exit(1 if fails else 0)
