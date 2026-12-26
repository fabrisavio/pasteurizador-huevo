"""Optimización (v1.4): con qué decisiones el equipo cumple con menos placas.

Las decisiones que quedan después de la sensibilidad son pocas y discretas:

- con o sin bomba de refuerzo en el crudo (cambia el Δp que admite el crudo de
  la regeneración: sin refuerzo lo limita el vacío de la bomba de tiempo),
- Δp que se admite en el producto a presión y en el agua,
- margen de diseño del agua bajo su tope,
- margen de diseño de la regeneración (yema y clara más frías que 50 °C),
- yema por la regeneración o por el bypass.

Además de cumplir en la base, el equipo elegido tiene que aguantar, ya
construido, los escenarios de robustez de la config: extremos de la
sensibilidad y la reología medida por Atılgan. Así la sensibilidad entra en la
optimización: no se elige un equipo que solo cumple si los datos son exactos.

Con ~0,1 s por corrida se recorren todas las combinaciones: no hace falta un
optimizador. Cada una se diseña, se verifica en todo el rango de entrada y se
descarta si no cumple, si el margen real hasta el tope de agua queda por debajo
del mínimo o si la escalera de presiones no cierra. Entre las que quedan, gana
la de menor costo anual: la inversión (placas y, si hace falta, la bomba de
refuerzo con su control de presión diferencial) anualizada, más la electricidad
de las bombas. El calor no entra: lo fija el producto y casi no cambia.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from . import presiones as pz
from . import sensibilidad as sens
from .config import Config
from .pasteurizador import correr


@dataclass
class Opciones:
    margen_min: float
    precio_placa: float
    eficiencia: float
    precio_kWh: float
    costo_refuerzo: float
    frc: float                      # factor de recuperación del capital
    supuestos: pz.Supuestos
    refuerzo: list[bool]
    dp_producto: list[float]
    dp_agua: list[float]
    margen_diseno: list[float]
    margen_regen: list[float]
    bypass_yema: list[bool]
    robustez: list[tuple[str, object]] = field(default_factory=list)


def cargar(ruta: str | Path) -> Opciones:
    with open(ruta, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    p, dec = d["presiones"], d["decisiones"]
    return Opciones(
        margen_min=d["margen_min_agua_C"], precio_placa=d["precio_placa_USD"],
        eficiencia=d["eficiencia_bombas"], precio_kWh=d["precio_electricidad_USD_kWh"],
        costo_refuerzo=d["costo_refuerzo_USD"],
        frc=_frc(d["tasa_anual"], d["vida_anios"]),
        supuestos=pz.Supuestos(
            vacio_admisible=p["vacio_admisible_bar"], perdida_succion=p["perdida_succion_bar"],
            diferencial_min=p["diferencial_min_bar"], subida_salida=p["subida_salida_m"],
            succion_con_refuerzo=p["succion_con_refuerzo_bar"], presion_max=p["presion_max_bar"]),
        refuerzo=dec["refuerzo"], dp_producto=dec["dp_producto_bar"], dp_agua=dec["dp_agua_bar"],
        margen_diseno=dec["margen_diseno_C"], margen_regen=dec["margen_regen_C"],
        bypass_yema=dec["bypass_yema"],
        robustez=[(e["param"], e["valor"]) for e in d.get("escenarios_robustez", [])],
    )


def _frc(i: float, n: int) -> float:
    """Factor de recuperación del capital: la cuota anual que paga 1 USD invertido."""
    return i / (1 - (1 + i) ** -n)


@dataclass
class Caso:
    refuerzo: bool
    dp_producto: float
    dp_agua: float
    margen_diseno: float
    margen_regen: float
    bypass_yema: bool
    placas_regen: int = 0
    placas_calent: int = 0
    arreglo: str = ""
    margen_real: float = float("nan")   # °C hasta el tope de agua, el peor en todo el rango
    dp_crudo: float = float("nan")      # bar, crudo de la regeneración (el peor producto)
    descarga: float = float("nan")      # bar, bomba de tiempo (el peor producto)
    kWh_anio: float = float("nan")      # electricidad de la bomba de agua y la de tiempo
    calor: float = float("nan")         # MWh/año
    factible: bool = False
    motivo: str = ""
    inversion: float = float("nan")     # USD: placas y refuerzo
    costo_anual: float = float("nan")   # USD/año: inversión anualizada + electricidad

    @property
    def placas(self) -> int:
        return self.placas_regen + self.placas_calent

    def clave_orden(self):
        return (round(self.costo_anual, 2), -self.margen_real, self.placas)


def configurar(cfg: Config, op: Opciones, c: Caso) -> Config:
    lim_crudo = c.dp_producto if c.refuerzo else op.supuestos.lim_crudo_sin_refuerzo()
    prods = dict(cfg.productos)
    if c.bypass_yema:
        prods["YP"] = replace(prods["YP"], bypass_regen=True)
    return replace(cfg, productos=prods, dp_max_placas=c.dp_producto * 1e5,
                   dp_max_crudo=lim_crudo * 1e5, dp_max_agua=c.dp_agua * 1e5,
                   margen_agua=c.margen_diseno, margen_regen=c.margen_regen)


def evaluar(cfg: Config, op: Opciones, c: Caso) -> Caso:
    cc = configurar(cfg, op, c)
    try:
        r = correr(cc)
    except (RuntimeError, ValueError) as e:     # algún arreglo imposible
        c.motivo = str(e)
        return c
    eq = r.equipo
    c.placas_regen, c.placas_calent = eq.placas_regen, eq.placas_calent
    c.arreglo = f"{eq.arreglo_regen} / {eq.arreglo_calent}"
    c.margen_real = min(cfg.productos[k].T_max_agua - v.T_agua_necesaria
                        for k, vs in r.verificaciones.items() for v in vs)
    c.calor = sum(r.en_diseno(k).E_calor_MWh_anio for k in cc.productos)
    # Escalera de presiones de cada producto, a su T de entrada de diseño
    t = eq.tubo.elegido
    desnivel = t.horquillas.desnivel if t.horquillas else 0.0
    alertas, dp_cr, desc, kWh = list(r.alertas), 0.0, 0.0, 0.0
    for k, p in cc.productos.items():
        v = r.en_diseno(k)
        rho = p.termicas(p.T_entrada).rho
        e = pz.escalera(
            k, rho,
            v.det_regen.fria.dp / 1e5 if v.det_regen else None,
            v.det_regen.caliente.dp / 1e5 if v.det_regen else None,
            v.det_calent.fria.dp / 1e5, t.productos[k].dp / 1e5, desnivel,
            op.supuestos, c.refuerzo)
        alertas += e.alertas
        dp_cr = max(dp_cr, v.det_regen.fria.dp / 1e5 if v.det_regen else 0.0)
        desc = max(desc, e.descarga)
        # potencia hidráulica = caudal × presión; con la eficiencia, eléctrica
        W_prod = p.m / rho * e.descarga * 1e5
        W_agua = eq.m_agua / 983.0 * v.det_calent.caliente.dp
        kWh += (W_prod + W_agua) / op.eficiencia * p.horas_anio / 1000
    c.dp_crudo, c.descarga, c.kWh_anio = dp_cr, desc, kWh
    c.inversion = c.placas * op.precio_placa + (op.costo_refuerzo if c.refuerzo else 0.0)
    c.costo_anual = op.frc * c.inversion + kWh * op.precio_kWh
    if alertas:
        c.motivo = alertas[0]
    elif c.margen_real < op.margen_min - 1e-9:
        c.motivo = f"margen de {c.margen_real:.2f} °C, bajo el mínimo de {op.margen_min:.2f}"
    else:
        # El equipo ya construido, con cada escenario de robustez (el tubo va justo
        # al caudal de la bomba de tiempo: no se chequea acá)
        for clave, valor in op.robustez:
            ch = sens.chequear(sens.aplicar(cc, clave, valor), eq, con_tubo=False)
            if not ch.cumple:
                c.motivo = f"no aguanta {clave} = {valor}: {ch.alertas[0]}"
                break
        else:
            c.factible = True
    return c


def recorrer(cfg: Config, op: Opciones) -> list[Caso]:
    casos = []
    for ref, dpp, dpa, m, mr, by in itertools.product(op.refuerzo, op.dp_producto, op.dp_agua,
                                                      op.margen_diseno, op.margen_regen,
                                                      op.bypass_yema):
        casos.append(evaluar(cfg, op, Caso(ref, dpp, dpa, m, mr, by)))
    return casos


def mejores(casos: list[Caso]) -> dict[bool, Caso | None]:
    """El mejor caso factible con y sin bomba de refuerzo."""
    out = {}
    for ref in (False, True):
        fact = [c for c in casos if c.refuerzo == ref and c.factible]
        out[ref] = min(fact, key=Caso.clave_orden) if fact else None
    return out


# -----------------------------------------------------------------------------
# Reporte
# -----------------------------------------------------------------------------
def _c(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def _fila(c: Caso) -> str:
    return (f"| {'sí' if c.refuerzo else 'no'} | {'bypass' if c.bypass_yema else 'regeneración'} "
            f"| {_c(c.dp_producto, 1)} | {_c(c.dp_agua, 1)} | {_c(c.margen_diseno, 1)} "
            f"| {_c(c.margen_regen, 0)} "
            f"| {c.placas_regen} + {c.placas_calent} = **{c.placas}** | {c.arreglo} "
            f"| {_c(c.margen_real)} | {_c(c.dp_crudo)} | {_c(c.descarga)} | {c.kWh_anio:.0f} "
            f"| {c.inversion:,.0f} | {c.costo_anual:,.0f} |").replace(",", ".")


def escribir(casos: list[Caso], base: Caso, op: Opciones, carpeta: str | Path) -> Path:
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    with open(carpeta / "optimizacion.csv", "w", encoding="utf-8") as f:
        f.write("refuerzo,bypass_yema,dp_producto_bar,dp_agua_bar,margen_diseno_C,margen_regen_C,placas_regen,"
                "placas_calent,placas,margen_real_C,dp_crudo_bar,descarga_bar,kWh_anio,"
                "calor_MWh_anio,factible,motivo\n")
        for c in casos:
            f.write(f"{c.refuerzo},{c.bypass_yema},{c.dp_producto},{c.dp_agua},{c.margen_diseno},{c.margen_regen},"
                    f"{c.placas_regen},{c.placas_calent},{c.placas},{c.margen_real:.3f},"
                    f"{c.dp_crudo:.3f},{c.descarga:.3f},{c.kWh_anio:.1f},{c.calor:.2f},"
                    f"{c.factible},\"{c.motivo}\"\n")
    m = mejores(casos)
    cab = ("| Refuerzo | Yema | Δp producto (bar) | Δp agua (bar) | Margen agua (°C) "
           "| Margen regen. (°C) "
           "| Placas | Arreglo (regen. / calent.) | Margen real (°C) | Δp crudo (bar) "
           "| Descarga bomba de tiempo (bar) | Bombas (kWh/año) | Inversión (USD) "
           "| Costo anual (USD/año) |")
    sep = "|" + "---|" * 14
    L = ["# Optimización del pasteurizador", "",
         f"Restricciones: margen real hasta el tope de agua ≥ {_c(op.margen_min)} °C en todo el "
         f"rango de entrada; Δp de cada corriente bajo su límite; sin refuerzo, vacío en la bomba "
         f"de tiempo ≤ {_c(op.supuestos.vacio_admisible)} bar (el crudo admite "
         f"{_c(op.supuestos.lim_crudo_sin_refuerzo())} bar); pasteurizado ≥ "
         f"{_c(op.supuestos.diferencial_min, 3)} bar sobre el crudo; descarga ≤ "
         f"{_c(op.supuestos.presion_max, 1)} bar; y el equipo construido aguanta "
         + ", ".join(f"{k} = {v}" for k, v in op.robustez) + ". "
         f"{len(casos)} combinaciones, "
         f"{sum(c.factible for c in casos)} factibles.", "",
         "## Base (v1.3) contra lo mejor de cada arquitectura", "", cab, sep, _fila(base)]
    for ref in (False, True):
        if m[ref]:
            L.append(_fila(m[ref]))
    L += ["", f"La base: {'factible' if base.factible else 'no factible: ' + base.motivo}.", ""]
    L += [f"Inversión: {op.precio_placa:.0f} USD por placa y {op.costo_refuerzo:,.0f} USD la bomba "
          f"de refuerzo con su control de presión diferencial; anualizada con un factor de "
          f"{_c(op.frc, 3)}. Electricidad a {_c(op.precio_kWh)} USD/kWh.".replace(",", ".", 1), ""]
    for ref in (False, True):
        fact = sorted((c for c in casos if c.refuerzo == ref and c.factible), key=Caso.clave_orden)
        L += [f"## {'Con' if ref else 'Sin'} bomba de refuerzo: las 8 mejores", "", cab, sep]
        L += [_fila(c) for c in fact[:8]]
        L.append("")
    ruta = carpeta / "optimizacion.md"
    ruta.write_text("\n".join(L) + "\n", encoding="utf-8")
    return ruta
