# Casa Panel

Un panel propio dentro de Home Assistant, pensado para dos personas:

- **El usuario** ve su casa en lenguaje claro: resumen, estancias, luces, clima, persianas, accesos y energía. Nada de menús de HA.
- **El instalador** (cualquier usuario *administrador* de HA) tiene una pestaña extra, **Instalador**, para dejar la casa a punto sin tocar ficheros.

Es una **integración de HA** (se instala con HACS), no una web aparte: usa la sesión del usuario, así que no hay tokens ni contraseñas en el código.

Probado contra **Home Assistant 2026.12** (mínimo exigido en `hacs.json`).

## Por qué escala

Un solo código para todas las casas. Lo que cambia entre instalaciones se resuelve solo o se ajusta desde el panel:

| Cambia entre casas | Cómo se resuelve |
|---|---|
| Qué dispositivos hay | **Autodescubrimiento**: lee entidades y áreas de HA. La navegación solo muestra las categorías que existen (una casa sin persianas no ve «Persianas»). |
| Cómo se llaman / dónde están | Usa las **áreas** de HA. El instalador puede renombrar y reasignar estancia por dispositivo. |
| Qué se enseña | El instalador marca/desmarca cada dispositivo. Sensores técnicos y entidades de diagnóstico quedan ocultos por defecto. |
| Sensor de consumo / solar | Se elige en la pestaña Instalador. |
| Copiar una casa a otra | **Descargar JSON / Aplicar JSON** en la pestaña Instalador. Lo que no exista allí se ignora. |

Actualizar todas las casas = publicar una versión nueva en GitHub; HACS avisa (o actualiza) en cada instalación. Su configuración se conserva porque vive en el almacenamiento de HA, no en el código.

## Instalación (por casa, ~2 min)

1. En HACS: *Repositorios personalizados* → añade `https://github.com/javipablo0408/casa-panel` (categoría *Integración*) → instalar.
2. Reinicia Home Assistant.
3. *Ajustes › Dispositivos y servicios › Añadir integración › Casa Panel*.
4. Aparece **Casa** en la barra lateral. Entra como administrador → pestaña **Instalador**.

## Qué sabe manejar

Luces (con brillo), clima y termostatos (consigna, modo, estado), persianas y puertas de garaje (abrir/parar/cerrar/posición), cerraduras (con confirmación al abrir), interruptores/enchufes/ventiladores, escenas y scripts, sensores de temperatura/humedad/potencia/energía y sensores de apertura, movimiento, humo, fugas… Cualquier otra entidad se puede añadir a mano desde el instalador.

## Seguridad

La pestaña Instalador solo se muestra a administradores, y **además** el backend rechaza `casa_panel/set_config` a cualquier usuario no administrador. Un usuario normal puede manejar lo que se muestra, pero no cambiar la configuración.

## Desarrollo

```
custom_components/casa_panel/   integración (backend Python + frontend en frontend/casa-panel.js)
dev/index.html                  simulador de HA para ver el panel sin HA (?admin=0, ?dark=1, ?vacio=1)
tests/                          pruebas del backend contra HA real
```

- Simulador: `python -m http.server 8765` en esta carpeta y abre `http://localhost:8765/dev/index.html`.
- Pruebas del backend: necesitan **Linux** (HA usa `fcntl`) y Python ≥ 3.14. Corren solas en GitHub Actions (`.github/workflows/tests.yml`); en local: `pip install pytest-homeassistant-custom-component && pytest`.
- Estado de verificación: el frontend se probó en navegador con el simulador; el backend se comprobó importándolo contra HA 2026.12.2 (APIs y firmas válidas). **Las pruebas automáticas del backend aún no se han ejecutado** (ni en Windows ni con 2026.12, porque el plugin oficial va por detrás de HA).

## Limitaciones actuales

- Las entidades se agrupan por **áreas de HA**; asegúrate de tenerlas bien definidas en cada casa.
- Dispositivos con controles muy específicos (p. ej. aerotermia con muchos parámetros) aparecen como entidades genéricas. El siguiente paso previsto son «tarjetas especializadas» opcionales por tipo de dispositivo, activables desde el instalador.
- La configuración es global a la instalación (no por usuario).
