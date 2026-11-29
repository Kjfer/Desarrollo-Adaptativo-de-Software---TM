# Prototipo académico: malas prácticas e indicio de IA en código Python

Prototipo de una propuesta de investigación. Es una herramienta de línea de comandos, `revisor`, que revisa **un archivo o una carpeta** de código Python y entrega dos resultados separados:

1. **Malas prácticas.** Combina analizadores libres (Ruff, Bandit, Pylint, Vulture y Radon) con cinco reglas propias para defectos típicos del código generado por IA. Cada hallazgo indica la línea, la severidad y cómo corregirlo, y cada archivo recibe un puntaje de calidad de 0 a 100.
2. **Indicio de autoría por IA.** Analiza rasgos de estilo del código (comentarios, docstrings, anotaciones de tipo, nombres, manejo de errores) y entrega un nivel **bajo, medio o alto**, con las razones y tres preguntas para conversar con el autor. **Es una estimación, nunca un veredicto.**

Además, el revisor aprende de las revisiones humanas: se registra lo que se concluyó en cada caso y, con suficientes casos, se recalibra el indicio.

## 1. Instalación (una sola vez)

Necesitas **Python 3.10 o superior**.

```bash
cd revisor-demo
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux o macOS
pip install -e .
revisor --help
```

## 2. Uso con tu propio código

Abre una terminal **en la carpeta donde está el código que quieres revisar** (con el entorno virtual activo).

**Paso 1. Crea el perfil (opcional, pero recomendado).**

```bash
revisor init
```

Se crea `perfil.toml`. Lo más importante es la lista `permitidas`, con los paquetes de terceros que tu código usa de verdad. Los imports que no estén en esa lista se marcan como "paquete no verificado", por si se trata de un paquete inventado por una IA.

```toml
[revision]
excluir = [".venv", "venv"]
permitidas = ["pandas", "openpyxl"]
ignorar = []            # prácticas que no quieres ver, por ejemplo ["MP13"]
```

**Paso 2. Revisa un archivo o una carpeta en la terminal.**

```bash
revisor revisar mi_script.py
revisor revisar src/
```

**Paso 3. Genera un reporte en HTML.**

```bash
revisor reporte src/
```

Abre `reporte/index.html` en el navegador. Ahí se ven los archivos ordenados por prioridad de revisión y, para cada uno, sus hallazgos, su indicio de IA con las evidencias y las preguntas sugeridas para el autor.

**Paso 4 (opcional). Registra lo que concluyó la revisión humana.**

Cada archivo tiene un ID de caso (por ejemplo `REP-1A2B3C`). Después de conversar con el autor, registra el resultado:

```bash
revisor validar REP-1A2B3C --veredicto ia_confirmada --evidencia declaracion_autor
revisor validar REP-9F8E7D --veredicto humano_confirmado --evidencia explicacion_revision
```

- Veredictos: `ia_confirmada`, `humano_confirmado`, `hibrido`, `no_concluyente`.
- Evidencias: `declaracion_autor`, `explicacion_revision`, `otra`.

**Paso 5 (opcional). Recalibra el indicio cuando tengas suficientes casos.**

```bash
revisor recalibrar             # propone una versión nueva; por defecto pide 100 casos validados
revisor recalibrar --aprobar   # la activa, solo si mejora sin aumentar los falsos positivos
```

Los casos y las versiones se guardan en la carpeta `.revisor/`, dentro de la carpeta desde donde ejecutas los comandos.

## 3. Cómo leer los resultados

- **Puntaje de calidad:** se parte de 100 y se restan 10 puntos por hallazgo de severidad alta, 4 por media y 1 por baja. Cada práctica cuenta como máximo tres veces por archivo.
- **Indicio de IA:**
  - *bajo:* no hay rasgos llamativos;
  - *medio:* hay varios rasgos típicos de asistentes de IA;
  - *alto:* conviene conversar con el autor;
  - *insuficiente:* el archivo tiene menos de 25 líneas de código.
- Un indicio alto **no significa que el código sea de IA**. El código escrito a mano de forma muy prolija (con tipos y docstrings en todas partes) también puede salir medio o alto. Por eso existen la conversación con el autor y la recalibración.

## 4. Catálogo de malas prácticas

| ID | Práctica | Severidad |
|---|---|---|
| MP01 | `except` vacío o genérico que oculta errores | alta |
| MP02 | Contraseña, token o clave escrita en el código | alta |
| MP03 | SQL armado concatenando texto | alta |
| MP04 | Uso de `eval`/`exec` o de `shell=True` | alta |
| MP05 | Import de un paquete no verificado (posible paquete inventado por IA) | alta |
| MP06 | Argumento por defecto mutable | media |
| MP07 | Función demasiado compleja | media |
| MP08 | Función con demasiadas ramas o sentencias | media |
| MP09 | Demasiados parámetros | media |
| MP10 | Bloques de código duplicados entre archivos | media |
| MP11 | Código o variable definida y nunca usada | media |
| MP12 | Import sin uso | baja |
| MP13 | Número mágico | baja |
| MP14 | Código comentado que quedó en el archivo | baja |
| MP15 | Variable global modificada desde una función | media |
| MP16 | Comentario que repite lo que hace la línea | baja |
| MP17 | Manejo de errores que solo imprime y continúa | media |
| MP18 | Marcador sin completar (`pass`, `TODO`, `NotImplementedError`) | media |
| MP20 | Nombre que no sigue PEP 8 | baja |
| MP21 | Comparación con `None`/`True`/`False` usando `==` | baja |
| MP22 | Nombre no definido | alta |
| MP23 | Otra advertencia de seguridad | media |
| MP24 | Error de sintaxis | alta |

MP02, MP05, MP16, MP17 y MP18 son reglas propias; el resto viene de los analizadores existentes.

## 5. Estructura del código

```
revisor/
  cli.py              comandos: init, revisar, reporte, validar, recalibrar
  calidad.py          malas prácticas: ejecuta los analizadores y une sus resultados
  reglas_aip.py       las cinco reglas propias
  catalogo.py         catálogo de malas prácticas (MP01–MP24)
  autoria/
    estilometria.py   rasgos de estilo del código
    __init__.py       nivel de indicio y preguntas para el autor
  aprendizaje.py      registro de validaciones y recalibración
  reporte.py          salida en terminal y reporte HTML
```

## 6. Limitaciones

- El indicio de IA usa solo rasgos de estilo. Sus pesos y umbrales iniciales son hipótesis de trabajo, no valores calibrados con datos reales.
- La recalibración se evalúa con los mismos casos validados. En una investigación completa debe evaluarse también con un conjunto de prueba aparte.
- Los mensajes de detalle de Ruff y Bandit salen en inglés; el nombre de la práctica y la corrección sugerida están en español.
- La detección de código muerto puede marcar funciones que se usan desde fuera de la carpeta revisada.
