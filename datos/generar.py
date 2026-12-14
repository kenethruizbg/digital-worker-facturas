"""Genera 30 facturas de proveedor en PDF (3 maquetaciones distintas), los pedidos de compra
con lo recibido en almacén, y la verdad para evaluar. Todo es ficticio.

    uv run python -m datos.generar
"""

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

from fpdf import FPDF

AQUI = Path(__file__).resolve().parent
random.seed(7)
FUENTE_TTF = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"

PROVEEDORES = [
    ("Suministros Industriales Tajo S.L.", "B11111118"),
    ("Papelería Técnica Norte S.A.", "A22222227"),
    ("Hidráulica Guadarrama S.L.", "B33333336"),
    ("Logística Henares S.L.", "B44444445"),
    ("Electro Componentes Jarama S.L.", "B55555554"),
    ("Limpiezas Manzanares S.L.", "B66666663"),
]
ARTICULOS = [("Guantes nitrilo (caja 100)", 8.5), ("Rodamiento 6204", 4.2), ("Cinta embalar 48 mm", 1.9),
             ("Manguera hidráulica 1/2\" (m)", 12.75), ("Palé europeo", 11.0), ("Tóner láser negro", 64.0),
             ("Cable 2,5 mm² (rollo 100 m)", 58.0), ("Detergente industrial 25 L", 39.9), ("Filtro aceite HF-35", 17.3)]

# caso -> decisión y motivo esperados
ESPERADO = {
    "ok": ("aprobada", ""), "precio": ("revisar", "precio"), "cantidad": ("revisar", "cantidad"),
    "sin_pedido": ("revisar", "sin_pedido"), "duplicada": ("duplicada", "duplicada"), "cerrado": ("revisar", "pedido_cerrado"),
    "aritmetica": ("revisar", "aritmetica"), "cif": ("revisar", "cif"),
}
CASOS = ["ok"] * 21 + ["precio", "cantidad", "sin_pedido", "duplicada", "cerrado", "aritmetica", "cif", "precio", "cantidad"]


def eur(x: float, estilo: int) -> str:
    s = f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €" if estilo != 2 else f"EUR {s}"


def pdf_factura(f: dict, estilo: int, ruta: Path) -> None:
    pdf = FPDF()
    pdf.add_page()
    if Path(FUENTE_TTF).exists():
        pdf.add_font("U", "", FUENTE_TTF)
        fuente = "U"
    else:
        fuente = "Helvetica"
    fecha = date.fromisoformat(f["fecha"])
    fecha_txt = [fecha.strftime("%d/%m/%Y"), fecha.strftime("%d-%m-%Y"), fecha.strftime("%d.%m.%Y")][estilo]
    pdf.set_font(fuente, size=16)
    if estilo == 0:
        pdf.cell(0, 10, f["proveedor"], new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(fuente, size=10)
        pdf.cell(0, 6, f"CIF: {f['cif_impreso']}", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 6, f"FACTURA Nº {f['numero']}   Fecha: {fecha_txt}", new_x="LMARGIN", new_y="NEXT")
        if f["pedido_impreso"]:
            pdf.cell(0, 6, f"Su pedido: {f['pedido_impreso']}", new_x="LMARGIN", new_y="NEXT")
    elif estilo == 1:
        pdf.cell(0, 10, "Factura", align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(fuente, size=10)
        pdf.multi_cell(0, 5, f"{f['proveedor']}\nNIF {f['cif_impreso']}\n\nNúmero: {f['numero']}\nEmitida el {fecha_txt}"
                       + (f"\nReferencia pedido cliente: {f['pedido_impreso']}" if f["pedido_impreso"] else ""),
                       new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.set_font(fuente, size=10)
        pdf.cell(0, 6, f"{f['proveedor']} · C.I.F. {f['cif_impreso']}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(fuente, size=14)
        pdf.cell(0, 9, f"Fra. {f['numero']} / {fecha_txt}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(fuente, size=10)
        pdf.cell(0, 6, f"P.O.: {f['pedido_impreso'] or '-'}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, "Cliente: Talleres Mecanor S.L. (B00000000)", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.cell(95, 7, "Descripción")
    pdf.cell(25, 7, "Cant.", align="R")
    pdf.cell(30, 7, "Precio", align="R")
    pdf.cell(0, 7, "Importe", align="R", new_x="LMARGIN", new_y="NEXT")
    for ln in f["lineas"]:
        pdf.cell(95, 6, ln["descripcion"])
        pdf.cell(25, 6, f"{ln['cantidad']:g}", align="R")
        pdf.cell(30, 6, eur(ln["precio_unitario"], estilo), align="R")
        pdf.cell(0, 6, eur(round(ln["cantidad"] * ln["precio_unitario"], 2), estilo), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    for k, v in (("Base imponible", f["base_impresa"]), ("IVA 21 %", f["iva"]), ("TOTAL", f["total"])):
        pdf.cell(150, 7, k, align="R")
        pdf.cell(0, 7, eur(v, estilo), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(ruta))


def main() -> None:
    (AQUI / "facturas").mkdir(exist_ok=True)
    for p in (AQUI / "facturas").glob("*.pdf"):
        p.unlink()
    hoy = date(2026, 12, 14)
    pedidos, verdad, anterior = [], [], None
    for i, caso in enumerate(CASOS, start=1):
        prov, cif = PROVEEDORES[i % len(PROVEEDORES)]
        lineas_pedido = [{"descripcion": d, "cantidad": random.choice([5, 10, 20, 40]), "precio_unitario": p}
                         for d, p in random.sample(ARTICULOS, random.choice([1, 2, 3]))]
        po = f"PO-26-{4000 + i}"
        recibido = {ln["descripcion"]: ln["cantidad"] for ln in lineas_pedido}
        estado = "abierto"
        lineas = [dict(ln) for ln in lineas_pedido]
        if caso == "precio":
            lineas[0]["precio_unitario"] = round(lineas[0]["precio_unitario"] * 1.12, 2)
        if caso == "cantidad":
            recibido[lineas[0]["descripcion"]] = lineas[0]["cantidad"] // 2
        if caso == "cerrado":
            estado = "cerrado"
        base = round(sum(ln["cantidad"] * ln["precio_unitario"] for ln in lineas), 2)
        iva = round(base * 0.21, 2)
        total = round(base + iva, 2)
        f = {"archivo": f"factura_{i:02d}.pdf", "proveedor": prov, "cif": cif, "cif_impreso": cif,
             "numero": f"{['A', 'FV', '2026-'][i % 3]}{1000 + i * 7}", "fecha": (hoy - timedelta(days=i)).isoformat(),
             "pedido": po, "pedido_impreso": po, "lineas": lineas, "base": base, "base_impresa": base, "iva": iva,
             "total": total, "caso": caso}
        if caso == "sin_pedido":
            f["pedido_impreso"] = ""
        if caso == "aritmetica":
            f["base_impresa"] = round(base + 100, 2)  # la base impresa no cuadra con las líneas
        if caso == "cif":
            f["cif_impreso"] = "B99999990"
        if caso == "duplicada":
            f = {**anterior, "archivo": f"factura_{i:02d}.pdf", "caso": "duplicada"}
            po, lineas_pedido, estado, recibido = None, None, None, None
        else:
            anterior = f
        if po:
            pedidos.append({"pedido": po, "proveedor": prov, "cif": cif, "estado": estado,
                            "lineas": lineas_pedido, "recibido": recibido})
        pdf_factura(f, i % 3, AQUI / "facturas" / f["archivo"])
        decision, motivo = ESPERADO[caso]
        verdad.append({**f, "decision": decision, "motivo": motivo})
    (AQUI / "pedidos.json").write_text(json.dumps(pedidos, ensure_ascii=False, indent=2))
    with open(AQUI / "pedidos.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["pedido", "proveedor", "cif", "estado", "articulo", "cantidad_pedida", "precio_pactado", "cantidad_recibida"])
        for p in pedidos:
            for ln in p["lineas"]:
                w.writerow([p["pedido"], p["proveedor"], p["cif"], p["estado"], ln["descripcion"], ln["cantidad"],
                            ln["precio_unitario"], p["recibido"][ln["descripcion"]]])
    (AQUI / "verdad.json").write_text(json.dumps(verdad, ensure_ascii=False, indent=2))
    print(f"{len(verdad)} facturas, {len(pedidos)} pedidos")


if __name__ == "__main__":
    main()
