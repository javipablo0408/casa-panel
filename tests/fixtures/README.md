# Plantillas de referencia

`calefaccion_cerebro.yaml` y `cerebro_curva_impulsion.yaml` son copias **sin modificar** de las automatizaciones y
la plantilla de la instalación de referencia. `tests/test_brain_golden.py` las ejecuta con el motor de
plantillas de Home Assistant y comprueba que `brain.py` da el mismo resultado. No las edites: si cambia el
algoritmo original, se sustituyen por la nueva versión y se vuelven a pasar las pruebas.
