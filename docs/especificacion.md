# Digital Worker: validación de facturas de proveedor

## Cómo se hace hoy (AS-IS)

1. Las facturas llegan en PDF al buzón de cuentas a pagar, cada proveedor con su formato.
2. Una persona copia a mano proveedor, CIF, número, fecha, pedido, líneas e importes en el ERP.
3. Abre el pedido de compra y el albarán de almacén, y compara precio y cantidad línea por línea.
4. Si algo no cuadra, escribe al comprador o al proveedor. Si cuadra, aprueba el pago.

**Problemas:**
- 4 a 8 minutos por factura;
- errores de tecleo;
- duplicados que se pagan dos veces;
- facturas aprobadas con precios por encima de lo pactado, porque comparar línea a línea cansa.

## Cómo queda (TO-BE)

| Paso | Quién | Qué |
|---|---|---|
| 1. Extraer | Modelo (Claude, salida estructurada) | PDF a JSON con esquema fijo. Copia los importes como aparecen, aunque no cuadren, y anota lo que no se lee bien |
| 2. Validar | Código | Aritmética, duplicado, pedido existe, CIF del pedido, pedido abierto, precio ≤ pactado + 2 %, cantidad ≤ recibida |
| 3. Decidir | Código | `aprobada`, `revisar` (con un único motivo principal) o `duplicada` |
| 4. Explicar | Modelo | En las que no se aprueban, una nota de 2–3 frases con la acción concreta que propone |
| 5. Revisar | Persona | Solo ve las de `revisar` y `duplicada`, con la nota y el PDF al lado |

El modelo nunca decide si se paga una factura. Eso lo deciden reglas que el equipo de cuentas a pagar puede leer y cambiar.

## Especificación

**Entradas:**
- PDF de factura;
- pedidos de compra con líneas, precio pactado, estado y cantidad recibida en almacén (`datos/pedidos.csv`).

**Salida por factura:** datos extraídos, decisión, motivo, detalles y la nota para el revisor cuando la hay.

**Motivos, en orden de prioridad (se informa el primero que falla):**

| Motivo | Regla |
|---|---|
| `duplicada` | Mismo CIF y número de factura que una ya procesada |
| `aritmetica` | La suma de las líneas, la base, el IVA al 21 % y el total no cuadran (tolerancia de 0,02 €) |
| `lectura` | El extractor anotó que algún campo no se lee bien |
| `sin_pedido` | No hay referencia de pedido o no existe |
| `cif` | El CIF de la factura no es el del proveedor del pedido (posible fraude o error) |
| `pedido_cerrado` | El pedido ya está cerrado |
| `linea_no_pedida` | La factura cobra un artículo que no está en el pedido |
| `precio` | Precio unitario por encima del pactado en más de un 2 % |
| `cantidad` | Se facturan más unidades de las recibidas en almacén |

**Límites conocidos:**
- No compara descripciones parecidas pero no idénticas (por ejemplo, "Tóner negro" frente a "Tóner láser negro"). En producción haría falta un maestro de artículos o una correspondencia aprobada por una persona.
- Solo maneja IVA al 21 %.
