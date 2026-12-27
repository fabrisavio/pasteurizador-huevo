"""v2: perfil de temperatura dentro de las placas y letalidad de todo el recorrido.

Hasta v1.4 cada sección de placas era una caja: entrada y salida por ε-NTU. La
letalidad se contaba solo en el tubo, y a la T legal. Acá se sigue a la
partícula más rápida por todo el recorrido del producto:

    [regeneración, crudo] → [calentamiento] → tubo → [regeneración, pasteurizado] → línea

Perfil axial. En contracorriente con U y cp constantes en la sección, la
diferencia de temperatura entre las corrientes varía exponencialmente con la
posición: ΔT(x) = ΔT(0)·exp(NTU_c·(C_c/C_h − 1)·x), con x de 0 a 1 en el
sentido del fluido frío. Es la misma ecuación diferencial de la que sale ε-NTU,
así que reproduce exactamente las T de entrada y salida de la sección. Con U
variable el modelo ya usa el U medio de la sección; para el perfil alcanza.

Temperatura de la superficie en contacto con el producto: la del producto más
la caída en su película, q/h = U·ΔT/h. Es la que importa para el espesamiento
y el ensuciamiento (la pared misma está un poco más caliente, del otro lado del
depósito).

Tiempos. En el canal, la partícula más rápida va a (2n+1)/(n+1) veces la
velocidad media (laminar entre placas paralelas; 1,5 si es newtoniano). El
chevron mezcla y la acerca a la media: tomar la más rápida es el lado seguro
para la letalidad. Para el tiempo sobre la T de espesamiento se usa la media.

La norma solo acredita la letalidad del tubo de retención: lo que suman las
placas es margen real de inocuidad, no algo que permita achicar el tubo.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .config import Config, Producto
from .seccion_phe import Seccion


@dataclass
class PerfilSeccion:
    x: np.ndarray            # 0 → 1 en el sentido del fluido frío
    T_fria: np.ndarray
    T_caliente: np.ndarray


def perfil_seccion(sec: Seccion, n: int = 201) -> PerfilSeccion:
    """T de las dos corrientes a lo largo de una sección en contracorriente."""
    x = np.linspace(0.0, 1.0, n)
    C_f = sec.Q / (sec.Tf_out - sec.Tf_in)
    C_c = sec.Q / (sec.Tc_in - sec.Tc_out)
    UA = sec.NTU * min(C_f, C_c)
    dT0 = sec.Tc_out - sec.Tf_in            # punta fría: entra el frío, sale el caliente
    k = UA * (1.0 / C_c - 1.0 / C_f)
    if abs(k) < 1e-9:                        # mismos C de los dos lados: ΔT constante
        T_f = sec.Tf_in + UA / C_f * dT0 * x
        dT = np.full_like(x, dT0)
    else:
        dT = dT0 * np.exp(k * x)
        T_f = sec.Tf_in + UA / C_f * dT0 * (np.exp(k * x) - 1.0) / k
    return PerfilSeccion(x, T_f, T_f + dT)


def factor_canal(n: float) -> float:
    """v_max/v_media entre placas paralelas, laminar, ley de potencia."""
    return (2 * n + 1) / (n + 1)


@dataclass
class Tramo:
    nombre: str
    t_rapida: float          # min, partícula más rápida
    t_media: float           # min
    T: np.ndarray            # T del producto a lo largo del tramo, en su sentido de avance
    T_superficie: np.ndarray | None = None   # superficie en contacto (solo si se calienta)
    F: float = 0.0           # min equivalentes a T_ref, partícula más rápida
    t_sobre_espesa: float = 0.0              # min a la media con el producto sobre T_espesa

    @property
    def T_max(self) -> float:
        return float(self.T.max())

    @property
    def T_sup_max(self) -> float:
        return float(self.T_superficie.max()) if self.T_superficie is not None else float("nan")


@dataclass
class Recorrido:
    clave: str
    tramos: list[Tramo] = field(default_factory=list)
    F_legal: float = 0.0     # min a T_ref: el tubo a la T legal, como hasta v1.4
    D_ref: float = 1.0

    @property
    def F(self) -> float:
        return sum(t.F for t in self.tramos)

    @property
    def logs(self) -> float:
        return self.F / self.D_ref

    @property
    def logs_legal(self) -> float:
        return self.F_legal / self.D_ref

    def logs_hasta(self, nombre: str) -> float:
        """Log acumulados hasta el final del tramo nombrado (incluido)."""
        F = 0.0
        for t in self.tramos:
            F += t.F
            if t.nombre == nombre:
                break
        return F / self.D_ref


def _letalidad(T: np.ndarray, t_min: float, p: Producto) -> float:
    k = p.cinetica
    return float(t_min * np.mean(10 ** ((T - k.T_ref_C) / k.z_C)))


def _sobre(T: np.ndarray, t_min: float, T_lim: float | None) -> float:
    return 0.0 if T_lim is None else float(t_min * np.mean(T > T_lim))


def _tramo_placas(nombre: str, sec: Seccion, det, lado: str, p: Producto, cfg: Config,
                  arreglo) -> Tramo:
    """El producto en una sección de placas: lado 'fria' (se calienta) o 'caliente' (se enfría)."""
    pf = perfil_seccion(sec)
    canal = getattr(det, lado)
    t_media = arreglo.pasos * cfg.placa.L / canal.v / 60.0
    T_med = 0.5 * (pf.T_fria.mean() + pf.T_caliente.mean())
    t_rap = t_media / factor_canal(p.reologia(T_med).n)
    if lado == "fria":
        T = pf.T_fria                                   # avanza con x
        T_sup = T + det.U / canal.h * (pf.T_caliente - pf.T_fria)
    else:
        T = pf.T_caliente[::-1]                         # avanza contra x
        T_sup = None
    tr = Tramo(nombre, t_rap, t_media, T, T_sup)
    tr.F = _letalidad(T, t_rap, p)
    tr.t_sobre_espesa = _sobre(T, t_media, p.T_espesa)
    return tr


def recorrido(cfg: Config, res, clave: str) -> Recorrido:
    """La partícula más rápida de un producto, a su T de entrada de diseño."""
    eq = res.equipo
    p = cfg.productos[clave]
    v = res.en_diseno(clave)
    k = p.cinetica
    rc = Recorrido(clave, D_ref=k.D_ref_min)
    if v.regen is not None:
        rc.tramos.append(_tramo_placas("regeneración, crudo", v.regen, v.det_regen, "fria",
                                       p, cfg, eq.arreglo_regen))
    rc.tramos.append(_tramo_placas("calentamiento", v.calent, v.det_calent, "fria",
                                   p, cfg, eq.arreglo_calent))
    # Tubo: de la salida del calentamiento a la T de operación, lineal con el largo
    r = eq.tubo.elegido.productos[clave]
    T_tubo = np.linspace(v.T_calent_salida, cfg.T_operacion(p), 201)
    tubo = Tramo("tubo de retención", r.t_rapida_min, r.t_media_min, T_tubo)
    tubo.F = _letalidad(T_tubo, r.t_rapida_min, p)
    tubo.t_sobre_espesa = _sobre(T_tubo, r.t_media_min, p.T_espesa)
    rc.tramos.append(tubo)
    if v.regen is not None:
        rc.tramos.append(_tramo_placas("regeneración, pasteurizado", v.regen, v.det_regen,
                                       "caliente", p, cfg, eq.arreglo_regen))
    if cfg.t_linea_secador:
        t_lin = cfg.t_linea_secador / 60.0
        T_lin = np.full(2, v.T_salida)
        linea = Tramo("línea al secador", t_lin / r.flujo.factor, t_lin, T_lin)
        linea.F = _letalidad(T_lin, linea.t_rapida, p)
        linea.t_sobre_espesa = _sobre(T_lin, t_lin, p.T_espesa)
        rc.tramos.append(linea)
    # Lo de siempre: el tubo a la T legal, con la partícula más rápida
    rc.F_legal = r.t_rapida_min * 10 ** ((p.T_holding - k.T_ref_C) / k.z_C)
    return rc


def recorridos(cfg: Config, res) -> dict[str, Recorrido]:
    return {k: recorrido(cfg, res, k) for k in cfg.productos}


# -----------------------------------------------------------------------------
# Salida: tabla en Markdown y figura del recorrido
# -----------------------------------------------------------------------------
def _c(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def escribir(cfg: Config, rcs: dict[str, Recorrido], carpeta) -> "Path":
    from pathlib import Path
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    L = ["# Recorrido de la partícula más rápida (v2)", "",
         "Log de Salmonella acumulados por tramo, con la T real del producto en cada punto. "
         "«Legal»: el tubo a la T legal, como se calculaba hasta v1.4. La norma solo acredita el "
         "tubo; el resto es margen real.", "",
         "| Producto | Legal | " + " | ".join(t.nombre.capitalize() for t in
                                               max(rcs.values(), key=lambda r: len(r.tramos)).tramos)
         + " | Total |", ""]
    nombres = [t.nombre for t in max(rcs.values(), key=lambda r: len(r.tramos)).tramos]
    L[-1] = "|" + "---|" * (len(nombres) + 3)
    for k, rc in rcs.items():
        por = {t.nombre: t.F / rc.D_ref for t in rc.tramos}
        celdas = [f"+{_c(por[n])}" if n in por else "—" for n in nombres]
        L.append(f"| {k} | {_c(rc.logs_legal)} | " + " | ".join(celdas) + f" | **{_c(rc.logs)}** |")
    L += ["", "## Temperaturas y espesamiento", "",
          "| Producto | Empieza a espesar (°C) | T máx. del producto (°C) | T máx. de la superficie "
          "en el calentamiento (°C) | Tiempo sobre la T de espesamiento (min, a la media) |",
          "|---|---|---|---|---|"]
    for k, rc in rcs.items():
        p = cfg.productos[k]
        cal = next(t for t in rc.tramos if t.nombre == "calentamiento")
        L.append(f"| {k} | {_c(p.T_espesa, 1) if p.T_espesa else '—'} "
                 f"| {_c(max(t.T_max for t in rc.tramos))} | {_c(cal.T_sup_max)} "
                 f"| {_c(sum(t.t_sobre_espesa for t in rc.tramos), 1)} |")
    ruta = carpeta / "recorrido.md"
    ruta.write_text("\n".join(L) + "\n", encoding="utf-8")
    figura(cfg, rcs, carpeta / "recorrido.png")
    return ruta


def figura(cfg: Config, rcs: dict[str, Recorrido], ruta) -> None:
    """Un panel por producto: T de la partícula más rápida contra su tiempo. Imagen estática."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    SURF, TXT, TXT2, GRID, BANDA = "#ffffff", "#191919", "#666666", "#e6e6e6", "#f2f2f2"
    COLOR = {"HP": "#257de0", "YP": "#f47230", "CP": "#00b894"}   # slots 1–3, validados de a pares
    NOMBRE = {"HP": "Huevo entero", "YP": "Yema", "CP": "Clara concentrada"}
    corto = {"regeneración, crudo": "regen.", "calentamiento": "calent.",
             "tubo de retención": "tubo", "regeneración, pasteurizado": "regen.",
             "línea al secador": "línea"}

    fig, axs = plt.subplots(1, len(rcs), figsize=(4.1 * len(rcs), 3.9), dpi=200, sharey=False)
    fig.patch.set_facecolor(SURF)
    for ax, (k, rc) in zip(np.atleast_1d(axs), rcs.items()):
        p = cfg.productos[k]
        ax.set_facecolor(SURF)
        t0, ts, Ts, fin_tubo = 0.0, [], [], 0.0
        for tr in rc.tramos:
            ts.append(t0 + np.linspace(0, tr.t_rapida, len(tr.T)))
            Ts.append(tr.T)
            if tr.nombre == "tubo de retención":     # lo único que acredita la norma
                ax.axvspan(t0, t0 + tr.t_rapida, color=BANDA, lw=0, zorder=0)
                fin_tubo = t0 + tr.t_rapida
            if tr.t_rapida > 0.3:
                ax.text(t0 + tr.t_rapida / 2, 1.01, corto[tr.nombre],
                        transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                        fontsize=7.5, color=TXT2)
            t0 += tr.t_rapida
        T_all = np.concatenate(Ts)
        ax.plot(np.concatenate(ts), T_all, color=COLOR[k], lw=2, zorder=3, solid_capstyle="round")
        meseta = float(np.median(next(t.T for t in rc.tramos if t.nombre == "tubo de retención")))
        lineas = [(p.T_holding, f"legal {_c(p.T_holding, 1)} °C", (0, (1, 2)))]
        if p.T_espesa:
            if abs(p.T_espesa - p.T_holding) < 0.05:
                lineas = [(p.T_holding, f"legal y espesa {_c(p.T_holding, 1)} °C", (0, (4, 3)))]
            else:
                lineas.append((p.T_espesa, f"espesa {_c(p.T_espesa, 1)} °C", (0, (4, 3))))
        for T_l, txt, ls in lineas:
            ax.axhline(T_l, color=TXT2, lw=1, ls=ls, zorder=2)
            debajo = T_l < meseta                      # la etiqueta, del lado sin curva
            ax.text(fin_tubo - 0.05, T_l + (-0.25 if debajo else 0.25), txt, ha="right",
                    va="top" if debajo else "bottom", fontsize=7.5, color=TXT2, zorder=4)
        ax.set_ylim(T_all.min() - 2, max(T_all.max(), *(l[0] for l in lineas)) + 2.5)
        ax.set_title(NOMBRE[k], loc="left", fontsize=10, color=TXT, fontweight="bold", pad=14)
        ax.text(0.98, 0.04, f"{_c(rc.logs_legal, 1)} log legal → {_c(rc.logs, 1)} log",
                transform=ax.transAxes, ha="right", va="bottom", fontsize=8.5, color=TXT)
        ax.set_xlim(0, t0)
        ax.set_xlabel("tiempo de la partícula más rápida (min)", fontsize=8, color=TXT2)
        ax.tick_params(colors=TXT2, labelsize=7.5, length=0)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: _c(v, 0)))
    np.atleast_1d(axs)[0].set_ylabel("T del producto (°C)", fontsize=8, color=TXT2)
    fig.text(0.01, 0.985, "Lo que vive la partícula más rápida en el pasteurizador",
             fontsize=12, color=TXT, fontweight="bold", va="top")
    fig.text(0.01, 0.925, "La letalidad extra sale sobre todo del tubo, que trabaja sobre la T legal; "
             "las placas suman poco. En gris, el tubo: lo único que acredita la norma.",
             fontsize=8.5, color=TXT2, va="top")
    fig.text(0.01, 0.01, "Modelo paramétrico del pasteurizador · github.com/fabrisavio/pasteurizador-huevo",
             fontsize=7, color=TXT2)
    fig.subplots_adjust(left=0.06, right=0.985, top=0.76, bottom=0.17, wspace=0.18)
    fig.savefig(ruta, facecolor=SURF)
    plt.close(fig)
