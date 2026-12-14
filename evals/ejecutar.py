"""Procesa las 30 facturas con el Digital Worker y lo compara con la verdad.

    uv run python -m evals.ejecutar
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agente.trabajador import Trabajador, validar

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
CAMPOS = [("cif_proveedor", "cif_impreso"), ("numero_factura", "numero"), ("fecha", "fecha"), ("pedido", "pedido_impreso"),
          ("base", "base_impresa"), ("iva", "iva"), ("total", "total")]


def cargar_pedidos() -> dict:
    return {p["pedido"]: p for p in json.loads((DATOS / "pedidos.json").read_text())}


def igual(a, b) -> bool:
    if isinstance(b, (int, float)):
        try:
            return abs(float(a) - float(b)) <= 0.01
        except (TypeError, ValueError):
            return False
    return str(a).strip().upper() == str(b).strip().upper()


def main() -> None:
    verdad = json.loads((DATOS / "verdad.json").read_text())
    pedidos = cargar_pedidos()
    t = Trabajador()
    t0 = time.time()
    pdfs = [DATOS / "facturas" / v["archivo"] for v in verdad]
    with ThreadPoolExecutor(6) as pool:
        extraidas = list(pool.map(t.extraer, pdfs))
    vistas, filas = {}, []
    for v, f in zip(verdad, extraidas):
        decision, motivo, detalles = validar(f, pedidos, vistas)
        vistas.setdefault((f["cif_proveedor"].strip().upper(), f["numero_factura"].strip().upper()), v["archivo"])
        errores = [f"{k}: {f.get(k)!r} ≠ {v[kv]!r}" for k, kv in CAMPOS if not igual(f.get(k), v[kv])]
        lineas_ok = len(f["lineas"]) == len(v["lineas"]) and all(
            igual(a["cantidad"], b["cantidad"]) and igual(a["precio_unitario"], b["precio_unitario"]) for a, b in zip(f["lineas"], v["lineas"]))
        if not lineas_ok:
            errores.append("líneas")
        filas.append({"archivo": v["archivo"], "caso": v["caso"], "extraida": f, "decision": decision, "motivo": motivo,
                      "detalles": detalles, "esperado": [v["decision"], v["motivo"]],
                      "acierto": [decision, motivo] == [v["decision"], v["motivo"]], "errores_extraccion": errores})
    pendientes = [r for r in filas if r["decision"] != "aprobada"]
    with ThreadPoolExecutor(6) as pool:
        for r, n in zip(pendientes, pool.map(lambda r: t.nota(r["extraida"], r["motivo"], r["detalles"]), pendientes)):
            r["nota"] = n
    campos_tot = len(filas) * (len(CAMPOS) + 1)
    salida = {"fecha": time.strftime("%Y-%m-%d %H:%M"), "facturas": len(filas),
              "campos_correctos": campos_tot - sum(len(r["errores_extraccion"]) for r in filas), "campos_totales": campos_tot,
              "decisiones_correctas": sum(r["acierto"] for r in filas),
              "aprobadas": sum(r["decision"] == "aprobada" for r in filas), "a_revision": len(pendientes),
              "aprobadas_indebidamente": sum(r["decision"] == "aprobada" and r["esperado"][0] != "aprobada" for r in filas),
              "tokens": t.tokens, "segundos": round(time.time() - t0, 1), "filas": filas}
    (RAIZ / "resultados").mkdir(exist_ok=True)
    (RAIZ / "resultados" / "ejecucion.json").write_text(json.dumps(salida, ensure_ascii=False, indent=2))
    print(f"campos {salida['campos_correctos']}/{campos_tot} · decisiones {salida['decisiones_correctas']}/{len(filas)} · "
          f"{salida['aprobadas']} aprobadas · {salida['a_revision']} a revisión · {salida['aprobadas_indebidamente']} aprobadas indebidamente · {salida['segundos']} s")
    for r in filas:
        if not r["acierto"] or r["errores_extraccion"]:
            print(f"  ✗ {r['archivo']} ({r['caso']}): {r['decision']}/{r['motivo']} esperado {r['esperado']} {r['errores_extraccion']} {r['detalles']}")


if __name__ == "__main__":
    main()
