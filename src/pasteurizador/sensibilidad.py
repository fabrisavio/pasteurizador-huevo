"""Sensibilidad: qué supuestos mueven el diseño y cuánto se pueden equivocar.

Solo se mueven parámetros inciertos (propiedades, ensuciamiento, correlación,
caudales). Las decisiones de diseño (DN, Δp máximo, ΔT del agua, aislación)
quedan para la optimización: mezclarlas confunde las dos preguntas.

Dos modos, dos preguntas:

- Rediseño (tornado): si el supuesto valiera otra cosa, ¿qué equipo saldría?
  Cada parámetro va a su valor bajo y a su valor alto, de a uno por vez.
- Equipo fijo (puntos de quiebre): con el equipo de la config base ya
  construido, ¿hasta qué factor puede estar mal el supuesto antes de que deje
  de cumplir? Se busca por bisección el primer factor que da una alerta.

La salida principal es el área que pide el calentamiento (continua, en m²) y
no la cantidad de placas: las placas son enteras y van a saltos, y esconden la
sensibilidad real.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from .config import Config
from .holding import elegir_tubo
from .pasteurizador import Equipo, Resultado, correr, productos_tubo, verificar_producto

# Factores que multiplican el valor de la config; "correlacion" se reemplaza.
_FOULING = ("Rf_regen", "Rf_calent", "Rf_agua")


@dataclass
class Parametro:
    clave: str
    nombre: str
    bajo: float | str
    alto: float | str
    fuente: str
    quiebre_hasta: float | None = None   # se busca el quiebre entre 1 y este factor
    tornado: bool = True                 # False: solo se le busca el quiebre
    quiebre_con_tubo: bool = True        # False: el quiebre mira solo las placas


def cargar(ruta: str | Path) -> list[Parametro]:
    with open(ruta, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    return [Parametro(clave=k, nombre=v["nombre"], bajo=v.get("bajo"), alto=v.get("alto"),
                      fuente=v["fuente"], quiebre_hasta=v.get("quiebre_hasta"),
                      tornado=v.get("tornado", True),
                      quiebre_con_tubo=v.get("quiebre_con_tubo", True))
            for k, v in d["parametros"].items()]


def aplicar(cfg: Config, clave: str, valor) -> Config:
    """Una copia de la config con el parámetro movido. La original no se toca."""
    if clave in _FOULING:
        return replace(cfg, **{clave: getattr(cfg, clave) * valor})
    if clave.startswith("K_"):
        k = clave[2:]
        p = cfg.productos[k]
        return replace(cfg, productos={**cfg.productos, k: replace(p, factor_K=p.factor_K * valor)})
    if clave in ("cp", "k"):
        campo = f"factor_{clave}"
        return replace(cfg, productos={k: replace(p, **{campo: getattr(p, campo) * valor})
                                       for k, p in cfg.productos.items()})
    if clave == "caudal":
        return replace(cfg, productos={k: replace(p, m=p.m * valor)
                                       for k, p in cfg.productos.items()})
    if clave == "correlacion":
        return replace(cfg, correlacion=valor)
    if clave.startswith("reologia_"):
        k = clave[len("reologia_"):]
        return replace(cfg, productos={**cfg.productos,
                                       k: replace(cfg.productos[k], modelo_reologia=valor)})
    raise ValueError(f"Parámetro de sensibilidad desconocido: {clave}")


# -----------------------------------------------------------------------------
# Qué se mide
# -----------------------------------------------------------------------------
@dataclass
class Medida:
    """Un equipo rediseñado con el parámetro movido."""
    placas: int
    placas_regen: int
    placas_calent: int
    A_calent: float      # m², lo que pide el producto que más pide (continuo)
    L_tubo: float        # m que pide el producto que gobierna el tubo
    calor: float         # MWh/año
    margen_agua: float   # °C, el menor (tope − necesaria) en todo el rango de entrada
    margen_dp: float     # bar, el menor (máximo − Δp) en las placas
    gobierna_calent: str
    cumple: bool


@dataclass
class Chequeo:
    """El equipo base, ya construido, operando con el parámetro movido."""
    cumple: bool
    margen_agua: float
    margen_dp: float
    margen_tubo: float   # m de tubo que sobran (negativo: falta tubo)
    alertas: list[str] = field(default_factory=list)


def _margenes(cfg: Config, verifs) -> tuple[float, float]:
    m_agua, m_dp = math.inf, math.inf
    for v in verifs:
        p = cfg.productos[v.clave]
        m_agua = min(m_agua, p.T_max_agua - v.T_agua_necesaria
                     if not math.isnan(v.T_agua_necesaria) else -math.inf)
        for det, lims in ((v.det_regen, (cfg.lim_crudo, cfg.dp_max_placas)),
                          (v.det_calent, (cfg.dp_max_placas, cfg.lim_agua))):
            if det is not None:
                for lado, lim in zip((det.fria, det.caliente), lims):
                    m_dp = min(m_dp, (lim - lado.dp) / 1e5)
    return m_agua, m_dp


def medir(res: Resultado) -> Medida:
    eq, cfg = res.equipo, res.cfg
    m_agua, m_dp = _margenes(cfg, [v for vs in res.verificaciones.values() for v in vs])
    return Medida(
        placas=eq.placas_regen + eq.placas_calent,
        placas_regen=eq.placas_regen, placas_calent=eq.placas_calent,
        A_calent=max(d.calent.A for d in eq.disenos.values()),
        L_tubo=max(r.L_requerido for r in eq.tubo.elegido.productos.values()),
        calor=sum(res.en_diseno(k).E_calor_MWh_anio for k in cfg.productos),
        margen_agua=m_agua, margen_dp=m_dp,
        gobierna_calent=eq.gobierna_calent, cumple=res.cumple,
    )


def chequear(cfg: Config, eq: Equipo, con_tubo: bool = True) -> Chequeo:
    """Verifica el equipo eq (diseñado con otra config) con las propiedades de cfg."""
    alertas: list[str] = []
    verifs = []
    for p in cfg.productos.values():
        for T in sorted({p.T_entrada, *p.T_entrada_rango}):
            v = verificar_producto(p, eq, cfg, T)
            verifs.append(v)
            alertas += v.alertas
    m_agua, m_dp = _margenes(cfg, verifs)
    # Tubo: con el DN instalado, ¿qué largo pediría cada producto con estas propiedades?
    tubo = elegir_tubo(productos_tubo(cfg, eq.perdida_tubo), cfg.DN_diam, cfg.criterios,
                       cfg.dp_max_holding, cfg.v_CIP, cfg.geometria_tubo, cfg.DN_ext,
                       cfg.factor_dp, eq.tubo.elegido.DN)
    L_req = max(r.L_requerido for r in tubo.elegido.productos.values())
    margen_tubo = eq.tubo.elegido.L - L_req
    if con_tubo and margen_tubo < -1e-6:
        alertas.append(f"el tubo instalado ({eq.tubo.elegido.L:.1f} m) es corto: pide {L_req:.1f} m")
    if con_tubo and tubo.elegido.dp_max * cfg.factor_dp > cfg.dp_max_holding:
        alertas.append(f"Δp del tubo {tubo.elegido.dp_max * cfg.factor_dp / 1e5:.2f} bar sobre el máximo")
    return Chequeo(not alertas, m_agua, m_dp, margen_tubo, list(dict.fromkeys(alertas)))


# -----------------------------------------------------------------------------
# Tornado y puntos de quiebre
# -----------------------------------------------------------------------------
@dataclass
class FilaTornado:
    param: Parametro
    bajo: Medida
    alto: Medida
    fijo_bajo: Chequeo
    fijo_alto: Chequeo


def tornado(cfg: Config, params: list[Parametro]) -> tuple[Medida, Equipo, list[FilaTornado]]:
    res_base = correr(cfg)
    base, eq = medir(res_base), res_base.equipo
    filas = []
    for p in (p for p in params if p.tornado):
        c_b, c_a = aplicar(cfg, p.clave, p.bajo), aplicar(cfg, p.clave, p.alto)
        filas.append(FilaTornado(p, medir(correr(c_b)), medir(correr(c_a)),
                                 chequear(c_b, eq), chequear(c_a, eq)))
    # De mayor a menor efecto sobre el área de calentamiento, como se lee un tornado
    filas.sort(key=lambda f: -abs(f.alto.A_calent - f.bajo.A_calent))
    return base, eq, filas


@dataclass
class Quiebre:
    param: Parametro
    factor: float | None      # primer factor que rompe; None si aguanta hasta quiebre_hasta
    motivo: str               # la primera alerta en el quiebre


def quiebre(cfg: Config, eq: Equipo, p: Parametro, tol: float = 0.005) -> Quiebre:
    """Bisección en escala logarítmica entre 1 (cumple) y quiebre_hasta."""
    f_max, t = p.quiebre_hasta, p.quiebre_con_tubo
    ch = chequear(aplicar(cfg, p.clave, f_max), eq, t)
    if ch.cumple:
        return Quiebre(p, None, "")
    lo, hi = 1.0, f_max   # lo cumple, hi no
    while hi / lo > 1 + tol:
        mid = math.sqrt(lo * hi)
        if chequear(aplicar(cfg, p.clave, mid), eq, t).cumple:
            lo = mid
        else:
            hi = mid
    return Quiebre(p, hi, chequear(aplicar(cfg, p.clave, hi), eq, t).alertas[0])


def quiebres(cfg: Config, eq: Equipo, params: list[Parametro]) -> list[Quiebre]:
    return [quiebre(cfg, eq, p) for p in params if p.quiebre_hasta]


# -----------------------------------------------------------------------------
# Salida: CSV, reporte en Markdown y figura del tornado
# -----------------------------------------------------------------------------
def _c(x: float, nd: int = 2) -> str:
    """Número con coma decimal, como se escribe en el informe."""
    return f"{x:.{nd}f}".replace(".", ",")


def _rango(p: Parametro) -> str:
    if isinstance(p.alto, str):
        return "modelo alternativo"
    return f"×{_c(p.bajo, 2).rstrip('0').rstrip(',')} a ×{_c(p.alto, 2).rstrip('0').rstrip(',')}"


def _cumple(ch: Chequeo) -> str:
    return "sí" if ch.cumple else "no"


def escribir(base: Medida, filas: list[FilaTornado], qs: list[Quiebre],
             carpeta: str | Path) -> Path:
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)

    # CSV: una fila por extremo, en SI salvo el área (m²) y el calor (MWh/año)
    with open(carpeta / "sensibilidad.csv", "w", encoding="utf-8") as f:
        f.write("parametro,extremo,valor,A_calent_m2,placas,placas_regen,placas_calent,"
                "calor_MWh_anio,margen_agua_C,margen_dp_bar,L_tubo_m,rediseno_cumple,"
                "equipo_base_cumple\n")
        f.write(f"base,,,{base.A_calent:.4f},{base.placas},{base.placas_regen},"
                f"{base.placas_calent},{base.calor:.3f},{base.margen_agua:.3f},"
                f"{base.margen_dp:.3f},{base.L_tubo:.3f},{base.cumple},True\n")
        for fi in filas:
            for extremo, m, ch, val in (("bajo", fi.bajo, fi.fijo_bajo, fi.param.bajo),
                                        ("alto", fi.alto, fi.fijo_alto, fi.param.alto)):
                f.write(f"{fi.param.clave},{extremo},{val},{m.A_calent:.4f},{m.placas},"
                        f"{m.placas_regen},{m.placas_calent},{m.calor:.3f},{m.margen_agua:.3f},"
                        f"{m.margen_dp:.3f},{m.L_tubo:.3f},{m.cumple},{ch.cumple}\n")

    L = [
        "# Sensibilidad del pasteurizador",
        "",
        f"**Base:** {base.placas} placas ({base.placas_regen} de regeneración + "
        f"{base.placas_calent} de calentamiento); el calentamiento pide {_c(base.A_calent)} m² "
        f"(gobierna {base.gobierna_calent}). Margen al tope de agua: {_c(base.margen_agua)} °C; "
        f"margen de Δp en placas: {_c(base.margen_dp)} bar; tubo {_c(base.L_tubo, 1)} m; "
        f"calor {_c(base.calor, 1)} MWh/año.",
        "",
        "## Tornado: qué equipo saldría con cada supuesto en un extremo",
        "",
        "Cada parámetro se mueve solo, a los extremos de su rango; el resto queda en la base. "
        "«Equipo base cumple»: el equipo de 62 placas y 66 m, ya construido, operando con ese valor.",
        "",
        "| Parámetro | Rango | Área de calentamiento (m²) | Placas | Calor (MWh/año) "
        "| Equipo base cumple | Fuente |",
        "|---|---|---|---|---|---|---|",
    ]
    for fi in filas:
        b, a = fi.bajo, fi.alto
        L.append(f"| {fi.param.nombre} | {_rango(fi.param)} | {_c(b.A_calent)} – {_c(a.A_calent)} "
                 f"| {b.placas} – {a.placas} | {_c(b.calor, 1)} – {_c(a.calor, 1)} "
                 f"| {_cumple(fi.fijo_bajo)} / {_cumple(fi.fijo_alto)} | {fi.param.fuente} |")
    L += [
        "",
        "## Puntos de quiebre: cuánto aguanta el equipo construido",
        "",
        "Con el equipo base, el factor sobre el valor de diseño a partir del cual algo deja de "
        "cumplir (tope de agua, Δp de 1 bar, 50 °C al secador o largo del tubo). Los factores de "
        "viscosidad se aplican parejos en todo el rango de temperatura.",
        "",
        "| Parámetro | Aguanta hasta | Qué falla primero |",
        "|---|---|---|",
    ]
    for q in qs:
        nota = "" if q.param.quiebre_con_tubo else " (solo placas: el tubo va justo al caudal de la bomba de tiempo)"
        if q.factor is None:
            L.append(f"| {q.param.nombre}{nota} | más de ×{_c(q.param.quiebre_hasta, 0)} | nada |")
        else:
            L.append(f"| {q.param.nombre}{nota} | ×{_c(q.factor)} | {q.motivo} |")
    ruta = carpeta / "sensibilidad.md"
    ruta.write_text("\n".join(L) + "\n", encoding="utf-8")
    figura_tornado(base, filas, carpeta / "tornado.png")
    return ruta


def figura_tornado(base: Medida, filas: list[FilaTornado], ruta: str | Path) -> None:
    """Tornado del área de calentamiento. Imagen estática: modo claro, sin hover."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, PathPatch
    from matplotlib.path import Path as MPath

    SURF, TXT, TXT2, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
    S_BAJO, S_ALTO = "#257de0", "#f47230"   # slots 1 y 2 de la paleta validada

    n = len(filas)
    fig, ax = plt.subplots(figsize=(9.6, 0.62 * n + 2.3), dpi=200)
    fig.patch.set_facecolor(SURF)
    ax.set_facecolor(SURF)
    h = 0.42                                   # alto de barra, en filas
    x0 = base.A_calent
    xs = [m.A_calent for f in filas for m in (f.bajo, f.alto)]
    span = max(xs) - min(xs)
    ax.set_xlim(min(xs) - span * 0.16, max(xs) + span * 0.16)
    ax.set_ylim(-0.6, n - 0.2)
    fig.subplots_adjust(left=0.36, right=0.97, top=0.85, bottom=0.12)

    # radio de 4 px en pantalla, pasado a unidades de cada eje
    px_x = ax.transData.transform((1, 0))[0] - ax.transData.transform((0, 0))[0]
    px_y = ax.transData.transform((0, 1))[1] - ax.transData.transform((0, 0))[1]
    r_px = 4 * fig.dpi / 72

    def barra(y, x1, color):
        """Barra recta en la base y redondeada en el extremo del dato."""
        largo = abs(x1 - x0)
        if largo < 1e-9:
            return
        s_ = 1 if x1 > x0 else -1
        rx, ry = min(r_px / px_x, largo / 2), min(r_px / px_y, h / 2)
        y0, y1 = y - h / 2, y + h / 2
        verts = [(x0, y0), (x1 - s_ * rx, y0), (x1, y0), (x1, y0 + ry), (x1, y1 - ry),
                 (x1, y1), (x1 - s_ * rx, y1), (x0, y1), (x0, y0)]
        codes = [MPath.MOVETO, MPath.LINETO, MPath.CURVE3, MPath.CURVE3, MPath.LINETO,
                 MPath.CURVE3, MPath.CURVE3, MPath.LINETO, MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), facecolor=color, linewidth=0))

    for i, f in enumerate(filas):
        y = n - 1 - i
        for m, color in ((f.bajo, S_BAJO), (f.alto, S_ALTO)):
            barra(y, m.A_calent, color)
            if m.placas != base.placas:
                dx = span * 0.012
                ha = "left" if m.A_calent > x0 else "right"
                ax.text(m.A_calent + (dx if ha == "left" else -dx), y, f"{m.placas} placas",
                        va="center", ha=ha, fontsize=8.5, color=TXT)
        if all(abs(m.A_calent - x0) < 0.02 * span for m in (f.bajo, f.alto)):
            ax.text(x0 + span * 0.03, y, "casi no mueve el área", va="center", ha="left",
                    fontsize=8.5, color=TXT2, style="italic")
        ax.text(-0.01, y + 0.09, f.param.nombre, transform=ax.get_yaxis_transform(),
                ha="right", va="bottom", fontsize=9, color=TXT)
        ax.text(-0.01, y - 0.07, _rango(f.param), transform=ax.get_yaxis_transform(),
                ha="right", va="top", fontsize=8, color=TXT2)

    ax.axvline(x0, color=TXT, linewidth=1, zorder=1)
    ax.text(x0, n - 0.2, f"base: {_c(x0)} m², {base.placas} placas", ha="center",
            va="bottom", fontsize=8.5, color=TXT, clip_on=False)
    ax.set_yticks([])
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: _c(v, 1)))
    ax.tick_params(axis="x", colors=TXT2, labelsize=8.5, length=0)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xlabel("Área que pide el calentamiento (m²)", color=TXT2, fontsize=9)
    fig.text(0.02, 0.965, "¿Qué supuesto mueve más el diseño del pasteurizador?",
             fontsize=13, color=TXT, fontweight="bold", va="top")
    fig.text(0.02, 0.925, "Cada parámetro a los extremos de su rango, de a uno; el resto en la base.",
             fontsize=9, color=TXT2, va="top")
    fig.legend(handles=[Patch(facecolor=S_BAJO, label="extremo bajo del rango"),
                        Patch(facecolor=S_ALTO, label="extremo alto o modelo alternativo")],
               loc="upper left", bbox_to_anchor=(0.012, 0.905), ncol=2, frameon=False,
               fontsize=8.5, labelcolor=TXT, handlelength=1.2)
    fig.text(0.02, 0.012, "Modelo paramétrico del pasteurizador · github.com/fabrisavio/pasteurizador-huevo",
             fontsize=7.5, color=TXT2)
    fig.savefig(ruta, facecolor=SURF)
    plt.close(fig)
