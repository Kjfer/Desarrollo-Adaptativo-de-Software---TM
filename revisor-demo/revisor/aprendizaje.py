"""Mejora continua: registro de validaciones humanas y recalibración controlada del indicio de IA."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime
from pathlib import Path

from revisor.autoria import calibrar

DIR = Path(".revisor")
DB = DIR / "revisor.db"
MODELO = DIR / "modelo.json"
CANDIDATO = DIR / "candidato.json"

VEREDICTOS = ("ia_confirmada", "humano_confirmado", "hibrido", "no_concluyente")
EVIDENCIAS = ("declaracion_autor", "explicacion_revision", "otra")
FPR_MAXIMO = 0.05
UMBRAL_ALTO_MINIMO = 50.0  # nunca se marca "alto" con menos de 50% de probabilidad estimada


def conectar() -> sqlite3.Connection:
    DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS casos (
        id TEXT PRIMARY KEY, fecha TEXT, ruta TEXT, estilo REAL, puntaje REAL, nivel TEXT, version TEXT)""")
    con.execute("""CREATE TABLE IF NOT EXISTS validaciones (
        id INTEGER PRIMARY KEY AUTOINCREMENT, caso TEXT, fecha TEXT, veredicto TEXT, evidencia TEXT,
        notas TEXT, revisor TEXT, estilo REAL, puntaje REAL, version TEXT)""")
    return con


def guardar_casos(resultados_autoria: list[dict]) -> None:
    con = conectar()
    ahora = datetime.now().isoformat(timespec="seconds")
    for r in resultados_autoria:
        con.execute("INSERT OR REPLACE INTO casos VALUES (?,?,?,?,?,?,?)",
                    (r["caso"], ahora, r["archivo"], r["estilo"], r["puntaje"], r["nivel"], r["version_detector"]))
    con.commit()
    con.close()


def validar(caso: str, veredicto: str, evidencia: str, notas: str, revisor: str) -> str:
    con = conectar()
    fila = con.execute("SELECT estilo, puntaje, version FROM casos WHERE id = ?", (caso,)).fetchone()
    if not fila:
        con.close()
        raise SystemExit(f"No existe el caso {caso}. Ejecuta antes 'revisor revisar' o 'revisor reporte'.")
    con.execute("INSERT INTO validaciones (caso, fecha, veredicto, evidencia, notas, revisor, estilo, puntaje, version)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (caso, datetime.now().isoformat(timespec="seconds"), veredicto, evidencia, notas, revisor, *fila))
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM validaciones").fetchone()[0]
    con.close()
    return f"Validación registrada para {caso} ({veredicto}). Total de validaciones: {n}."


def modelo_activo() -> dict | None:
    if MODELO.exists():
        return json.loads(MODELO.read_text(encoding="utf-8"))
    return None


# ---------- utilidades estadísticas (sin dependencias externas) ----------

def _auc(puntajes: list[float], etiquetas: list[int]) -> float:
    pos = [p for p, e in zip(puntajes, etiquetas) if e == 1]
    neg = [p for p, e in zip(puntajes, etiquetas) if e == 0]
    if not pos or not neg:
        return float("nan")
    ganadas = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return ganadas / (len(pos) * len(neg))


def _fpr(puntajes: list[float], etiquetas: list[int], umbral: float) -> float:
    neg = [p for p, e in zip(puntajes, etiquetas) if e == 0]
    return sum(p >= umbral for p in neg) / len(neg) if neg else 0.0


def _ajustar_logistica(xs: list[float], ys: list[int], iteraciones: int = 4000, tasa: float = 0.5,
                       l2: float = 0.01) -> tuple[float, float]:
    w, b, n = 0.0, 0.0, len(xs)
    for _ in range(iteraciones):
        gw = gb = 0.0
        for x, y in zip(xs, ys):
            p = 1 / (1 + math.exp(-(b + w * x)))
            gw += (p - y) * x
            gb += p - y
        w -= tasa * (gw / n + l2 * w)
        b -= tasa * gb / n
    return w, b


def _umbral_alto(puntajes: list[float], etiquetas: list[int]) -> float:
    """Umbral que mantiene la tasa de falsos positivos en FPR_MAXIMO o menos, con margen."""
    positivos = sorted(p for p, e in zip(puntajes, etiquetas) if e == 1)
    negativos = [p for p, e in zip(puntajes, etiquetas) if e == 0]
    for u in positivos:
        if _fpr(puntajes, etiquetas, u) <= FPR_MAXIMO:
            debajo = max((n for n in negativos if n < u), default=0.0)
            return round(max(UMBRAL_ALTO_MINIMO, (u + debajo) / 2), 1)
    return 99.0


def recalibrar(minimo: int, aprobar: bool) -> str:
    con = conectar()
    filas = con.execute("SELECT veredicto, estilo FROM validaciones WHERE estilo IS NOT NULL").fetchall()
    con.close()
    datos = [(1 if v == "ia_confirmada" else 0, e) for v, e in filas if v in ("ia_confirmada", "humano_confirmado")]
    lineas = [f"Validaciones utilizables (IA confirmada o humano confirmado): {len(datos)}"]
    if len(datos) < minimo or len({d[0] for d in datos}) < 2:
        lineas.append(f"Se necesitan al menos {minimo} casos, con ejemplos de ambas clases. No se recalibra todavía.")
        return "\n".join(lineas)

    ys = [d[0] for d in datos]
    w, b = _ajustar_logistica([d[1] / 100 for d in datos], ys)
    actual = modelo_activo()
    v_actual = actual["version"] if actual else "v1.0"
    mayor, menor = v_actual.lstrip("v").split(" ")[0].split(".")
    candidato = {"version": f"v{mayor}.{int(menor) + 1}", "peso": round(w, 4), "sesgo": round(b, 4)}

    p_cand = [calibrar(candidato, d[1]) for d in datos]
    p_act = [calibrar(actual, d[1]) if actual else d[1] for d in datos]
    umbral = _umbral_alto(p_cand, ys)
    candidato.update({
        "umbral_alto": umbral, "umbral_medio": round(umbral * 0.6, 1),
        "auc": round(_auc(p_cand, ys), 3), "fpr": round(_fpr(p_cand, ys, umbral), 3),
        "n": len(datos), "fecha": datetime.now().isoformat(timespec="seconds"),
    })
    umbral_act = actual["umbral_alto"] if actual else 70
    auc_act, fpr_act = _auc(p_act, ys), _fpr(p_act, ys, umbral_act)
    CANDIDATO.write_text(json.dumps(candidato, indent=2), encoding="utf-8")

    lineas += [
        "",
        f"{'':22}{'Actual (' + v_actual + ')':>22}{'Candidata (' + candidato['version'] + ')':>24}",
        f"{'AUROC':22}{auc_act:>22.3f}{candidato['auc']:>24.3f}",
        f"{'Falsos positivos':22}{fpr_act:>22.1%}{candidato['fpr']:>24.1%}",
        f"{'Umbral de nivel alto':22}{umbral_act:>22.1f}{umbral:>24.1f}",
    ]
    mejora = candidato["auc"] >= (auc_act if not math.isnan(auc_act) else 0) and candidato["fpr"] <= FPR_MAXIMO
    if not mejora:
        lineas.append("\nResultado: la versión candidata NO mejora. Se descarta y sigue la versión actual.")
    elif aprobar:
        MODELO.write_text(json.dumps(candidato, indent=2), encoding="utf-8")
        lineas.append(f"\nResultado: versión aprobada. La versión activa ahora es {candidato['version']}.")
    else:
        lineas.append("\nResultado: la versión candidata mejora. Un responsable debe aprobarla con "
                      "'revisor recalibrar --aprobar'.")
    return "\n".join(lineas)
