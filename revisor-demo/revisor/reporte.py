"""Salidas del revisor: terminal, JSON, Markdown y HTML."""

from __future__ import annotations

import html
import re
import json
from datetime import datetime
from pathlib import Path

from revisor.calidad import ResultadoArchivo

ORDEN_SEV = {"alta": 0, "media": 1, "baja": 2}
AVISO = ("El indicio de autoría es una estimación, no un veredicto. Un nivel alto significa "
         "'conviene revisar este caso con su autor', nunca 'este código es de IA'.")


def _rel(ruta: str) -> str:
    try:
        return str(Path(ruta).resolve().relative_to(Path.cwd()))
    except ValueError:
        return ruta


def a_dict(calidad: list[ResultadoArchivo], autoria: dict[str, dict] | None) -> dict:
    archivos = []
    for r in calidad:
        d = r.a_dict()
        d["archivo"] = _rel(r.archivo)
        for h in d["hallazgos"]:
            h["archivo"] = _rel(h["archivo"])
        if autoria is not None:
            d["autoria"] = autoria.get(r.archivo)
        archivos.append(d)
    puntajes = [r.puntaje for r in calidad]
    return {
        "herramienta": "Prototipo de la propuesta 0.1.0",
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "resumen": {
            "archivos": len(calidad),
            "hallazgos": sum(len(r.hallazgos) for r in calidad),
            "por_severidad": {s: sum(h.severidad == s for r in calidad for h in r.hallazgos)
                              for s in ("alta", "media", "baja")},
            "puntaje_promedio": round(sum(puntajes) / len(puntajes), 1) if puntajes else None,
        },
        "archivos": archivos,
    }


def texto(calidad: list[ResultadoArchivo], autoria: dict[str, dict] | None) -> str:
    salida = []
    for r in calidad:
        salida.append(f"\n{_rel(r.archivo)}  —  puntaje de calidad {r.puntaje}/100")
        for h in sorted(r.hallazgos, key=lambda h: (ORDEN_SEV[h.severidad], h.linea)):
            salida.append(f"  línea {h.linea:<4} {h.severidad.upper():<6} {h.mp}  {h.practica}: {h.mensaje}")
            salida.append(f"  {'':10}{'':7}↳ {h.correccion}")
        if not r.hallazgos:
            salida.append("  Sin hallazgos.")
        if autoria is not None:
            a = autoria.get(r.archivo)
            if a:
                p = "-" if a["puntaje"] is None else f"{a['puntaje']:.0f}"
                salida.append(f"  Indicio de IA: {a['nivel'].upper()} ({p}/100) · caso {a['caso']}")
                for e in a["evidencias"]:
                    salida.append(f"    · {e}")
                if a["preguntas"]:
                    salida.append("  Preguntas sugeridas para conversar con el autor:")
                    for i, q in enumerate(a["preguntas"], 1):
                        salida.append(f"    {i}. {q}")
    d = a_dict(calidad, None)["resumen"]
    salida.append(
        f"\nResumen: {d['archivos']} archivos, {d['hallazgos']} hallazgos "
        f"(alta {d['por_severidad']['alta']}, media {d['por_severidad']['media']}, "
        f"baja {d['por_severidad']['baja']}). Puntaje promedio: {d['puntaje_promedio']}/100"
    )
    if autoria is not None:
        salida.append(f"\nNota: {AVISO}")
    return "\n".join(salida)


def markdown(calidad: list[ResultadoArchivo], autoria: dict[str, dict] | None) -> str:
    md = ["# Reporte de revisión de código", ""]
    for r in calidad:
        md += [f"## `{_rel(r.archivo)}` — {r.puntaje}/100", "",
               "| Línea | Severidad | ID | Práctica | Detalle | Corrección |", "|---|---|---|---|---|---|"]
        for h in sorted(r.hallazgos, key=lambda h: (ORDEN_SEV[h.severidad], h.linea)):
            md.append(f"| {h.linea} | {h.severidad} | {h.mp} | {h.practica} | {h.mensaje} | {h.correccion} |")
        md.append("")
    return "\n".join(md)


def resumen_tabla(calidad: list[ResultadoArchivo], autoria: dict[str, dict]) -> str:
    orden = {"alto": 0, "medio": 1, "bajo": 2, "insuficiente": 3}
    filas = [f"{'Caso':<11} {'Indicio de IA':<17} {'Calidad':>7}  Archivo"]
    for r in sorted(calidad, key=lambda r: (orden[autoria[r.archivo]["nivel"]], r.puntaje)):
        x = autoria[r.archivo]
        p = "–" if x["puntaje"] is None else f"{x['puntaje']:.0f}"
        filas.append(f"{x['caso']:<11} {x['nivel'] + ' (' + p + ')':<17} {r.puntaje:>7}  {_rel(r.archivo)}")
    return "\n".join(filas)


def guardar_json(datos: dict, ruta: str) -> None:
    Path(ruta).write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


_CSS = """
:root{--ink:#1f2328;--quiet:#59636e;--line:#d1d9e0;--bg:#f6f8fa;--alta:#cf222e;--media:#bf8700;--baja:#57606a;--ok:#1a7f37;--acc:#0969da}
*{box-sizing:border-box}body{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--ink);margin:0;background:#fff}
main{max-width:1100px;margin:0 auto;padding:32px 24px 64px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 12px}
.sub{color:var(--quiet);margin:0 0 24px}.aviso{background:#fff8c5;border:1px solid #d4a72c66;border-radius:8px;padding:12px 16px;margin:0 0 24px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:8px}
.kpi{border:1px solid var(--line);border-radius:10px;padding:14px 16px}.kpi b{display:block;font-size:26px}.kpi span{color:var(--quiet);font-size:13px}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:var(--bg);font-weight:600}.badge{display:inline-block;border-radius:20px;padding:1px 10px;font-size:12px;font-weight:600;border:1px solid}
.alta{color:var(--alta);border-color:var(--alta)}.media{color:var(--media);border-color:var(--media)}.baja{color:var(--baja);border-color:var(--baja)}
.alto{color:#fff;background:var(--alta);border-color:var(--alta)}.bajo{color:var(--ok);border-color:var(--ok)}.medio{color:var(--media);border-color:var(--media)}.insuficiente{color:var(--baja);border-color:var(--baja)}
details{border:1px solid var(--line);border-radius:10px;margin:12px 0;padding:0 16px}summary{cursor:pointer;padding:14px 0;font-weight:600}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-bottom:16px}@media(max-width:800px){.cols{grid-template-columns:1fr}}
.caja{background:var(--bg);border-radius:8px;padding:12px 16px}.caja h3{font-size:14px;margin:0 0 8px}.caja ul,.caja ol{margin:0;padding-left:20px}
code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:13px;background:var(--bg);padding:1px 4px;border-radius:4px}
.corr{color:var(--quiet);font-size:13px}.num{text-align:right}footer{color:var(--quiet);font-size:13px;margin-top:40px}
"""


def html_reporte(calidad: list[ResultadoArchivo], autoria: dict[str, dict], directorio: str) -> str:
    datos = a_dict(calidad, autoria)
    e = html.escape
    res = datos["resumen"]
    altos = sum(1 for a in autoria.values() if a["nivel"] == "alto")
    filas = []
    orden_nivel = {"alto": 0, "medio": 1, "bajo": 2, "insuficiente": 3}
    ordenados = sorted(calidad, key=lambda r: (orden_nivel.get(autoria[r.archivo]["nivel"], 4), r.puntaje))
    for r in ordenados:
        a = autoria[r.archivo]
        p = "–" if a["puntaje"] is None else f"{a['puntaje']:.0f}"
        filas.append(
            f"<tr><td><a href='#{a['caso']}'><code>{e(_rel(r.archivo))}</code></a></td>"
            f"<td class='num'>{r.puntaje}</td><td class='num'>{len(r.hallazgos)}</td>"
            f"<td><span class='badge {a['nivel']}'>{a['nivel']}</span> {p}</td><td><code>{a['caso']}</code></td></tr>"
        )
    detalles = []
    for r in ordenados:
        a = autoria[r.archivo]
        hall = "".join(
            f"<tr><td class='num'>{h.linea}</td><td><span class='badge {h.severidad}'>{h.severidad}</span></td>"
            f"<td>{h.mp}</td><td>{e(h.practica)}<div class='corr'>{e(h.mensaje)}</div></td>"
            f"<td class='corr'>{e(h.correccion)}</td><td class='corr'>{e(h.origen)}</td></tr>"
            for h in sorted(r.hallazgos, key=lambda h: (ORDEN_SEV[h.severidad], h.linea))
        ) or "<tr><td colspan='6'>Sin hallazgos.</td></tr>"
        evid = "".join(f"<li>{e(x)}</li>" for x in a["evidencias"]) or "<li>Sin señales relevantes.</li>"
        preg = "".join("<li>" + re.sub(r"`([^`]+)`", r"<code>\1</code>", e(x)) + "</li>" for x in a["preguntas"]) or "<li>No se requiere revisión con el autor.</li>"
        senales = (f"Puntaje de estilo: {a['estilo'] if a['estilo'] is not None else '–'} · "
                   f"detector {e(a['version_detector'])}")
        detalles.append(f"""
<details id="{a['caso']}" {'open' if a['nivel'] == 'alto' else ''}>
<summary><code>{e(_rel(r.archivo))}</code> · calidad {r.puntaje}/100 · indicio <span class='badge {a['nivel']}'>{a['nivel']}</span> · {a['caso']}</summary>
<p class="corr">{r.lineas_codigo} líneas de código · complejidad máxima {r.complejidad_max}{' en <code>' + e(r.funcion_mas_compleja) + '</code>' if r.funcion_mas_compleja else ''} · índice de mantenibilidad {r.mantenibilidad}</p>
<div class="cols"><div class="caja"><h3>Evidencias del indicio</h3><ul>{evid}</ul><p class="corr">{senales}</p></div>
<div class="caja"><h3>Preguntas sugeridas para la revisión con el autor</h3><ol>{preg}</ol>
<p class="corr">Registrar el resultado: <code>revisor validar {a['caso']} --veredicto ... --evidencia ...</code></p></div></div>
<table><tr><th class='num'>Línea</th><th>Severidad</th><th>ID</th><th>Práctica</th><th>Corrección</th><th>Origen</th></tr>{hall}</table>
<p></p></details>""")

    pagina = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Reporte de revisión de código</title><style>{_CSS}</style></head>
<body><main><h1>Reporte de revisión de código</h1><p class="sub">Generado el {datos['fecha'].replace('T', ' ')} · demo académica</p>
<div class="aviso">{e(AVISO)}</div>
<div class="kpis"><div class="kpi"><b>{res['archivos']}</b><span>archivos analizados</span></div>
<div class="kpi"><b>{res['puntaje_promedio']}</b><span>puntaje de calidad promedio</span></div>
<div class="kpi"><b style="color:var(--alta)">{res['por_severidad']['alta']}</b><span>hallazgos de severidad alta</span></div>
<div class="kpi"><b>{res['hallazgos']}</b><span>hallazgos en total</span></div>
<div class="kpi"><b>{altos}</b><span>casos con indicio alto (revisar con el autor)</span></div></div>
<h2>Archivos, ordenados por prioridad de revisión</h2>
<table><tr><th>Archivo</th><th class='num'>Calidad</th><th class='num'>Hallazgos</th><th>Indicio de IA</th><th>Caso</th></tr>{''.join(filas)}</table>
<h2>Detalle por archivo</h2>{''.join(detalles)}
<footer>Prototipo académico 0.1.0 · Malas prácticas: Ruff, Bandit, Pylint, Vulture, Radon y reglas AIP · Indicio de IA: rasgos de estilo del código.</footer>
</main></body></html>"""
    Path(directorio).mkdir(parents=True, exist_ok=True)
    destino = Path(directorio) / "index.html"
    destino.write_text(pagina, encoding="utf-8")
    guardar_json(datos, str(Path(directorio) / "reporte.json"))
    return str(destino)
