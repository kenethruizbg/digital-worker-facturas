"""Digital Worker de facturas de proveedor: extrae con Claude, valida con reglas y decide.

Paso 1, extraer (modelo): PDF -> JSON con esquema fijo.
Paso 2, validar (código): aritmética, CIF, pedido, precio pactado, cantidad recibida, duplicados.
Paso 3, decidir (código): aprobada, revisar (con motivo) o duplicada.
Paso 4, explicar (modelo): una nota corta para la persona que revisa, solo en las que no se aprueban.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Callable

import anthropic

MODELO = os.environ.get("MODELO", "claude-opus-5-5")
TOL_PRECIO = 0.02  # 2 % sobre el precio pactado
TOL_IMPORTE = 0.02  # céntimos de redondeo

ESQUEMA = {
    "type": "object",
    "properties": {
        "proveedor": {"type": "string"}, "cif_proveedor": {"type": "string"},
        "numero_factura": {"type": "string"}, "fecha": {"type": "string", "description": "AAAA-MM-DD"},
        "pedido": {"type": "string", "description": "Referencia del pedido del cliente, tal cual. Vacío si no aparece."},
        "lineas": {"type": "array", "items": {"type": "object", "properties": {
            "descripcion": {"type": "string"}, "cantidad": {"type": "number"}, "precio_unitario": {"type": "number"}},
            "required": ["descripcion", "cantidad", "precio_unitario"], "additionalProperties": False}},
        "base": {"type": "number", "description": "Base imponible tal como aparece impresa"},
        "iva": {"type": "number"}, "total": {"type": "number"},
        "dudas": {"type": "string", "description": "Solo problemas de lectura. Vacío si todo se lee bien."},
    },
    "required": ["proveedor", "cif_proveedor", "numero_factura", "fecha", "pedido", "lineas", "base", "iva", "total", "dudas"],
    "additionalProperties": False,
}


def validar(f: dict, pedidos: dict, vistas: dict) -> tuple[str, str, list[str]]:
    """Devuelve (decisión, motivo principal, detalles). Determinista y auditable."""
    clave = (f["cif_proveedor"].strip().upper(), f["numero_factura"].strip().upper())
    if clave in vistas:
        return "duplicada", "duplicada", [f"Misma factura que {vistas[clave]}"]
    det = []
    suma = round(sum(l["cantidad"] * l["precio_unitario"] for l in f["lineas"]), 2)
    if abs(suma - f["base"]) > TOL_IMPORTE or abs(round(f["base"] * 0.21, 2) - f["iva"]) > TOL_IMPORTE \
            or abs(f["base"] + f["iva"] - f["total"]) > TOL_IMPORTE:
        det.append(f"Las cuentas no cuadran: líneas {suma:.2f}, base {f['base']:.2f}, IVA {f['iva']:.2f}, total {f['total']:.2f}")
        return "revisar", "aritmetica", det
    if f["dudas"].strip():
        return "revisar", "lectura", [f["dudas"]]
    p = pedidos.get(f["pedido"].strip().upper())
    if p is None:
        return "revisar", "sin_pedido", [f"Sin pedido reconocible ('{f['pedido']}')"]
    if p["cif"] != f["cif_proveedor"].strip().upper():
        return "revisar", "cif", [f"El CIF de la factura ({f['cif_proveedor']}) no es el del proveedor del pedido ({p['cif']})"]
    if p["estado"] != "abierto":
        return "revisar", "pedido_cerrado", [f"El pedido {p['pedido']} está {p['estado']}"]
    pactado = {l["descripcion"].lower(): l for l in p["lineas"]}
    for l in f["lineas"]:
        ref = pactado.get(l["descripcion"].lower())
        if ref is None:
            return "revisar", "linea_no_pedida", [f"'{l['descripcion']}' no está en el pedido"]
        if l["precio_unitario"] > ref["precio_unitario"] * (1 + TOL_PRECIO):
            det.append(f"'{l['descripcion']}': {l['precio_unitario']:.2f} € frente a {ref['precio_unitario']:.2f} € pactados")
        rec = p["recibido"].get(ref["descripcion"], 0)
        if l["cantidad"] > rec:
            det.append(f"'{l['descripcion']}': facturadas {l['cantidad']:g}, recibidas {rec:g}")
    if det:
        return "revisar", "precio" if "pactados" in det[0] else "cantidad", det
    return "aprobada", "", []


class Trabajador:
    def __init__(self, llamar: Callable[..., Any] | None = None):
        if llamar is None:
            cliente = anthropic.Anthropic()

            def llamar(**kw: Any) -> Any:
                return cliente.beta.messages.create(
                    model=MODELO, betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kw)

        self._llamar = llamar
        self.tokens = 0

    def _texto(self, resp: Any) -> str:
        uso = getattr(resp, "usage", None)
        self.tokens += (getattr(uso, "input_tokens", 0) or 0) + (getattr(uso, "output_tokens", 0) or 0)
        if resp.stop_reason != "end_turn":
            raise RuntimeError(f"respuesta incompleta: {resp.stop_reason}")
        return "".join(b.text for b in resp.content if b.type == "text")

    def extraer(self, pdf: Path) -> dict:
        datos = base64.standard_b64encode(pdf.read_bytes()).decode()
        resp = self._llamar(
            max_tokens=4000,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA}},
            messages=[{"role": "user", "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": datos}},
                {"type": "text", "text": "Extrae esta factura de proveedor. Copia los importes tal como aparecen impresos, "
                 "aunque no cuadren: no los corrijas. Fechas en AAAA-MM-DD. Si no aparece referencia de pedido, deja 'pedido' vacío. "
                 "Descripciones de línea literales."},
            ]}])
        return json.loads(self._texto(resp))

    def nota(self, f: dict, motivo: str, detalles: list[str]) -> str:
        resp = self._llamar(
            max_tokens=1500, output_config={"effort": "low"},
            system="Escribes notas para el equipo de cuentas a pagar. Dos o tres frases, en español, sin markdown: "
                   "qué pasa con la factura y qué acción concreta propones (p. ej. pedir abono, confirmar con almacén, llamar al proveedor).",
            messages=[{"role": "user", "content": json.dumps({"factura": {k: f[k] for k in ("proveedor", "numero_factura", "pedido", "total")},
                                                               "motivo": motivo, "detalles": detalles}, ensure_ascii=False)}])
        return self._texto(resp).strip()
