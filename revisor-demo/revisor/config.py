"""Carga del perfil de revisión (perfil.toml)."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


PLANTILLA = """# Perfil del revisor
[revision]
# Carpetas que no se revisan
excluir = [".venv", "venv", "build", "dist"]

# Paquetes de terceros que el código usa de verdad.
# Cualquier otro import de terceros se marca como "paquete no verificado" (MP05).
permitidas = ["pandas", "numpy", "requests"]

# Prácticas que se decide no reportar, por ejemplo ["MP13", "MP20"]
ignorar = []

[indicio]
umbral_medio = 40
umbral_alto = 70
# Librerías que el equipo NO suele usar; si aparecen, suman al indicio (opcional)
construcciones_no_usadas = []
"""


@dataclass
class Perfil:
    excluir: list[str] = field(default_factory=lambda: [".venv", "venv", "build", "dist"])
    permitidas: set[str] = field(default_factory=set)
    ignorar: set[str] = field(default_factory=set)
    umbral_medio: float = 40
    umbral_alto: float = 70
    construcciones_no_usadas: list[str] = field(default_factory=list)


def cargar_perfil(ruta: str | None) -> Perfil:
    perfil = Perfil()
    if not ruta:
        if Path("perfil.toml").exists():
            ruta = "perfil.toml"
        else:
            return perfil
    datos = tomllib.loads(Path(ruta).read_text(encoding="utf-8"))
    rev = datos.get("revision", {})
    perfil.excluir = rev.get("excluir", perfil.excluir)
    perfil.permitidas = {p.lower().replace("-", "_") for p in rev.get("permitidas", [])}
    perfil.ignorar = {x.upper() for x in rev.get("ignorar", [])}
    ind = datos.get("indicio", {})
    perfil.umbral_medio = ind.get("umbral_medio", perfil.umbral_medio)
    perfil.umbral_alto = ind.get("umbral_alto", perfil.umbral_alto)
    perfil.construcciones_no_usadas = ind.get("construcciones_no_usadas", [])
    return perfil
