"""Tests de la optimización (v1.4): escalera de presiones, límites por corriente y casos clave."""

from pathlib import Path

import pytest

from pasteurizador import config, optimizacion as o, presiones as pz
from pasteurizador.pasteurizador import correr

RAIZ = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def cfg():
    return config.cargar(RAIZ / "config" / "base.yaml")


@pytest.fixture(scope="module")
def op():
    return o.cargar(RAIZ / "config" / "optimizacion.yaml")


def test_frc():
    assert o._frc(0.10, 10) == pytest.approx(0.16275, rel=1e-4)


def test_escalera_sin_refuerzo_el_crudo_suma_vacio():
    s = pz.Supuestos()
    e = pz.escalera("X", 1030, 0.3, 0.2, 0.3, 0.1, 1.3, s, con_refuerzo=False)
    assert e.succion == pytest.approx(-s.perdida_succion - 0.3)
    assert not e.alertas
    e = pz.escalera("X", 1030, 0.8, 0.2, 0.3, 0.1, 1.3, s, con_refuerzo=False)
    assert e.alertas  # 0,9 bar de vacío: más de lo que admite la bomba de tiempo


def test_escalera_con_refuerzo_el_pasteurizado_queda_arriba():
    s = pz.Supuestos()
    e = pz.escalera("X", 1030, 0.8, 0.2, 0.3, 0.1, 1.3, s, con_refuerzo=True)
    assert e.contrapresion - e.crudo_entrada >= s.diferencial_min - 1e-12
    assert e.succion == pytest.approx(s.succion_con_refuerzo)


def test_limites_por_defecto_no_cambian_la_base(cfg):
    assert cfg.lim_crudo == cfg.dp_max_placas and cfg.lim_agua == cfg.dp_max_placas
    eq = correr(cfg).equipo
    assert (eq.placas_regen, eq.placas_calent) == (9, 53)


def test_la_base_necesita_bomba_de_refuerzo(cfg, op):
    sin = o.evaluar(cfg, op, o.Caso(False, 1.0, 1.0, 0.0, 0.0, False))
    con = o.evaluar(cfg, op, o.Caso(True, 1.0, 1.0, 0.0, 0.0, False))
    assert con.factible and con.placas == 62
    # sin refuerzo, la regeneración tiene que bajar el Δp del crudo: pide muchas más placas
    assert sin.placas_regen > 2 * con.placas_regen


def test_el_optimo_robusto_no_lleva_refuerzo(cfg, op):
    c = o.evaluar(cfg, op, o.Caso(False, 1.0, 1.0, 0.3, 1.0, True))
    base = o.evaluar(cfg, op, o.Caso(True, 1.0, 1.0, 0.0, 0.0, False))
    assert c.factible, c.motivo
    assert c.margen_real >= op.margen_min
    assert c.costo_anual < base.costo_anual


def test_el_margen_de_regeneracion_agrega_area(cfg, op):
    a = o.evaluar(cfg, op, o.Caso(False, 1.0, 1.0, 0.3, 0.0, True))
    b = o.evaluar(cfg, op, o.Caso(False, 1.0, 1.0, 0.3, 3.0, True))
    assert b.placas_regen >= a.placas_regen
