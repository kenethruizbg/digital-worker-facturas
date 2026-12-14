"""Panel de cobros: resultado de la última ejecución, PDFs y extracto.

    uv run uvicorn app:app --port 8770
"""

import csv
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

RAIZ = Path(__file__).resolve().parent
app = FastAPI(title="Digital Worker de facturas")


@app.get("/api/ejecucion")
def ejecucion() -> dict:
    p = RAIZ / "resultados" / "ejecucion.json"
    if not p.exists():
        raise HTTPException(404, "Ejecuta primero: uv run python -m evals.ejecutar")
    return json.loads(p.read_text())


@app.get("/api/pedidos")
def pedidos() -> list[dict]:
    with open(RAIZ / "datos" / "pedidos.csv", newline="") as fh:
        return list(csv.DictReader(fh))


@app.get("/facturas/{nombre}")
def factura(nombre: str) -> FileResponse:
    p = (RAIZ / "datos" / "facturas" / nombre).resolve()
    if p.parent != (RAIZ / "datos" / "facturas").resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="application/pdf")


@app.get("/")
def inicio() -> FileResponse:
    return FileResponse(RAIZ / "static" / "index.html")
