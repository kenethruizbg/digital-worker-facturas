"""Las reglas, con una extracción perfecta, deben dar exactamente la verdad."""
import json
from pathlib import Path

from evals.ejecutar import cargar_pedidos
from agente.trabajador import validar

DATOS = Path(__file__).resolve().parent.parent / "datos"


def extraccion_perfecta(v):
    return {"proveedor": v["proveedor"], "cif_proveedor": v["cif_impreso"], "numero_factura": v["numero"], "fecha": v["fecha"],
            "pedido": v["pedido_impreso"], "lineas": v["lineas"], "base": v["base_impresa"], "iva": v["iva"], "total": v["total"], "dudas": ""}


def test_reglas_reproducen_la_verdad():
    pedidos, vistas = cargar_pedidos(), {}
    for v in json.loads((DATOS / "verdad.json").read_text()):
        f = extraccion_perfecta(v)
        d, m, _ = validar(f, pedidos, vistas)
        vistas.setdefault((f["cif_proveedor"], f["numero_factura"]), v["archivo"])
        assert (d, m) == (v["decision"], v["motivo"]), v["archivo"]


def test_duda_de_lectura_va_a_revision():
    v = json.loads((DATOS / "verdad.json").read_text())[0]
    f = {**extraccion_perfecta(v), "dudas": "el total está borroso"}
    assert validar(f, cargar_pedidos(), {})[:2] == ("revisar", "lectura")
