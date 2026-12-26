"""Escalera de presiones del circuito de producto (v1.4).

En la regeneración, una chapa separa el crudo del pasteurizado. Si la placa se
pica, el pasteurizado tiene que fugar hacia el crudo y no al revés: va por lo
menos 1 psi (0,069 bar) más alto en todo momento (PMO de la FDA, ítem 16p). La
disposición que lo asegura:

    tanque de nivel constante ─► [regeneración, crudo] ─► BOMBA DE TIEMPO
        ─► [calentamiento] ─► tubo de retención ─► válvula de desvío
        ─► [regeneración, pasteurizado] ─► sube ≥ 30 cm sobre el crudo ─► secador

- Sin bomba de refuerzo, el lado crudo de la regeneración va en succión: su Δp
  se suma al vacío en la entrada de la bomba de tiempo. Eso limita el Δp del
  crudo, no la diferencia de presión (el crudo queda bajo la atmosférica).
- Con bomba de refuerzo, el crudo entra a la regeneración con presión: el vacío
  deja de limitar, pero el pasteurizado tiene que salir todavía más alto (una
  válvula de contrapresión) y la bomba de refuerzo va enclavada a un control de
  presión diferencial.

Presiones manométricas en bar. Es un balance de escalones, no un cálculo de
cañerías: las líneas entre equipos entran como supuestos de la config.
"""

from __future__ import annotations

from dataclasses import dataclass

G = 9.81


@dataclass
class Supuestos:
    vacio_admisible: float = 0.6     # bar de vacío en la entrada de la bomba de tiempo
    perdida_succion: float = 0.1     # bar, línea del tanque a la bomba (sin la regeneración)
    diferencial_min: float = 0.069   # bar, 1 psi (PMO, ítem 16p)
    subida_salida: float = 0.30      # m sobre el crudo más alto (PMO: 12 in)
    succion_con_refuerzo: float = 0.1  # bar en la entrada de la bomba de tiempo con refuerzo
    presion_max: float = 6.0         # bar, la que se admite en placas y bomba de tiempo

    def lim_crudo_sin_refuerzo(self) -> float:
        """bar de Δp que admite el crudo de la regeneración si va en succión."""
        return self.vacio_admisible - self.perdida_succion


@dataclass
class Escalera:
    producto: str
    con_refuerzo: bool
    succion: float        # bar en la entrada de la bomba de tiempo (negativo: vacío)
    crudo_entrada: float  # bar del crudo al entrar a la regeneración (punta fría)
    contrapresion: float  # bar del pasteurizado al salir de la regeneración (punta fría)
    descarga: float       # bar a la salida de la bomba de tiempo
    alertas: list[str]


def escalera(producto: str, rho: float, dp_crudo: float | None, dp_past: float | None,
             dp_calent: float, dp_tubo: float, desnivel_tubo: float,
             s: Supuestos, con_refuerzo: bool) -> Escalera:
    """Presiones en los puntos que fija la norma, para un producto. Δp en bar.

    dp_crudo / dp_past: None si el producto va por el bypass de la regeneración.
    """
    alertas = []
    dc = dp_crudo or 0.0
    columna = rho * G * s.subida_salida / 1e5
    if con_refuerzo:
        succion = s.succion_con_refuerzo
        crudo = succion + dc            # el refuerzo empuja lo que pide la regeneración
    else:
        crudo = 0.0                     # rebalse del tanque por debajo de la regeneración (PMO)
        succion = -s.perdida_succion - dc
        if succion < -s.vacio_admisible - 1e-9:
            alertas.append(f"{producto}: {-succion:.2f} bar de vacío en la bomba de tiempo, "
                           f"sobre los {s.vacio_admisible:.2f} admitidos")
    # El pasteurizado sale de la regeneración por lo menos 30 cm arriba y 1 psi sobre el crudo
    contra = max(columna, crudo + s.diferencial_min) if dp_past is not None else columna
    descarga = (contra + (dp_past or 0.0) + dp_tubo + rho * G * desnivel_tubo / 1e5 + dp_calent)
    if descarga > s.presion_max + 1e-9:
        alertas.append(f"{producto}: {descarga:.2f} bar en la descarga de la bomba de tiempo, "
                       f"sobre los {s.presion_max:.1f} admitidos")
    return Escalera(producto, con_refuerzo, succion, crudo, contra, descarga, alertas)
