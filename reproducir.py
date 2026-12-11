"""
Reproduce todo el trabajo con un solo comando:

    python reproducir.py

Ejecuta, uno detras de otro y con el mismo Python:
    1. scripts/ejemplo.py           -> ejemplo correcto y validacion con la referencia
    2. scripts/run_experimentos.py  -> 3 escenarios x 30 semillas -> results/*.csv
    3. scripts/tabla_grafica.py     -> results/tabla_resultados.md y figures/grafica_comparacion.png
"""

import subprocess
import sys
from pathlib import Path

CARPETA = Path(__file__).resolve().parent

SCRIPTS = [
    CARPETA / "scripts" / "ejemplo.py",
    CARPETA / "scripts" / "run_experimentos.py",
    CARPETA / "scripts" / "tabla_grafica.py",
]

for script in SCRIPTS:
    print()
    print("=" * 60)
    print("Ejecutando", script.name)
    print("=" * 60)
    # check=True: si un script falla, se para aqui y no sigue con datos malos
    subprocess.run([sys.executable, str(script)], check=True)

print()
print("Listo. Resultados en results/ y grafica en figures/.")
