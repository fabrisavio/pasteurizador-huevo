"""Tests de v2: el perfil reproduce ε-NTU y la letalidad tiene sentido físico."""

from pathlib import Path

import numpy as np
import pytest

from pasteurizador import config, perfil as pf
from pasteurizador.pasteurizador import correr

RAIZ = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def caso():
    cfg = config.cargar(RAIZ / "config" / "base.yaml")
    return cfg, correr(cfg)


def test_el_perfil_reproduce_las_puntas_de_cada_seccion(caso):
    cfg, res = caso
    for k in cfg.productos:
        v = res.en_diseno(k)
        for sec in (v.regen, v.calent):
            if sec is None:
                continue
            P = pf.perfil_seccion(sec)
            assert P.T_fria[0] == pytest.approx(sec.Tf_in, abs=1e-9)
            assert P.T_fria[-1] == pytest.approx(sec.Tf_out, abs=1e-6)
            assert P.T_caliente[-1] == pytest.approx(sec.Tc_in, abs=1e-6)
            assert P.T_caliente[0] == pytest.approx(sec.Tc_out, abs=1e-9)
            # el frío nunca pasa al caliente en contracorriente
            assert np.all(P.T_caliente >= P.T_fria - 1e-9)


def test_la_superficie_esta_entre_el_producto_y_el_agua(caso):
    cfg, res = caso
    for rc in pf.recorridos(cfg, res).values():
        cal = next(t for t in rc.tramos if t.nombre == "calentamiento")
        assert np.all(cal.T_superficie >= cal.T - 1e-9)


def test_factor_canal_newtoniano():
    assert pf.factor_canal(1.0) == pytest.approx(1.5)


def test_el_recorrido_mata_mas_que_el_tubo_a_la_T_legal(caso):
    cfg, res = caso
    for rc in pf.recorridos(cfg, res).values():
        assert rc.logs > rc.logs_legal
        # cada tramo suma algo no negativo
        assert all(t.F >= 0 for t in rc.tramos)


def test_tubo_a_T_constante_es_el_calculo_legal(caso):
    cfg, res = caso
    p = cfg.productos["HP"]
    T = np.full(10, p.T_holding)
    r = res.equipo.tubo.elegido.productos["HP"]
    F = pf._letalidad(T, r.t_rapida_min, p)
    assert F / p.cinetica.D_ref_min == pytest.approx(r.logs_min, rel=1e-6)
