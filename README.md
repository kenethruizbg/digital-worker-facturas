# Digital Worker: validación de facturas de proveedor

Un trabajador digital de cuentas a pagar. Lee facturas de proveedor en PDF (tres maquetaciones distintas), las cruza con el pedido de compra y con lo recibido en almacén, y decide: **aprobada**, **a revisión** (con motivo) o **duplicada**. Para lo que no aprueba, deja al revisor una nota con la acción concreta que propone.

- **Proceso:** el antes y el después (AS-IS y TO-BE) y la especificación completa están en [docs/especificacion.md](docs/especificacion.md).
- **Reparto del trabajo:** el modelo extrae y redacta. Lo que se paga lo deciden reglas que el equipo de cuentas a pagar puede leer: aritmética, duplicados, pedido, CIF, precio pactado y cantidad recibida.
- **Datos:** todo es ficticio y se genera con `datos/generar.py`. Las 9 facturas con problemas están puestas a propósito: precio por encima de lo pactado, más unidades de las recibidas, sin pedido, duplicada, pedido cerrado, cuentas que no cuadran y CIF que no es el del proveedor.

## Resultados (14/12/2026, claude-opus-5-5, esfuerzo low, 30 facturas)

| | |
|---|---|
| Campos extraídos correctamente | 240/240 |
| Decisiones correctas (decisión y motivo) | 30/30 |
| Aprobadas sin intervención | 21 |
| A revisión humana | 9 |
| **Aprobadas indebidamente** | **0** |
| Tiempo, 30 facturas en paralelo | 18 s |

**Lo que enseñó la primera pasada (21/30).** En 9 facturas el extractor marcó una duda de lectura: el bloque del cliente salía cortado en el margen. Tenía razón. Era un fallo de maquetación de mi generador de PDF en uno de los tres formatos. Como una duda de lectura manda la factura a revisión, el sistema no aprobó nada a ciegas. Corregí el PDF, no el agente.

## Cómo se prueba

```bash
ant auth login                    # o define ANTHROPIC_API_KEY
uv run python -m datos.generar    # 30 facturas, pedidos y verdad
uv run pytest -q                  # las reglas reproducen la verdad con una extracción perfecta
uv run python -m evals.ejecutar   # pipeline completo con Claude
uv run uvicorn app:app --port 8770
```
