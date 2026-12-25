"""Tests de la sensibilidad (v1.3): que no cambie la base y que los modos tengan sentido."""

from pathlib import Path

import pytest

from pasteurizador import config, propiedades as pr, sensibilidad as s
from pasteurizador.pasteurizador import correr

RAIZ = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def cfg():
    return config.cargar(RAIZ / "config" / "base.yaml")


@pytest.fixture(scope="module")
def base(cfg):
    res = correr(cfg)
    return s.medir(res), res.equipo


@pytest.mark.parametrize("clave", ["Rf_calent", "Rf_regen", "Rf_agua", "K_HP", "K_YP",
                                   "K_CP", "cp", "k", "caudal"])
def test_factor_uno_no_cambia_nada(cfg, base, clave):
    m = s.medir(correr(s.aplicar(cfg, clave, 1.0)))
    assert m == base[0]


def test_aplicar_no_toca_la_config_original(cfg):
    Rf, K = cfg.Rf_calent, cfg.productos["YP"].factor_K
    s.aplicar(cfg, "Rf_calent", 2.0)
    s.aplicar(cfg, "K_YP", 3.0)
    assert cfg.Rf_calent == Rf and cfg.productos["YP"].factor_K == K


def test_el_equipo_base_cumple_consigo_mismo(cfg, base):
    m, eq = base
    ch = s.chequear(cfg, eq)
    assert ch.cumple, ch.alertas
    assert ch.margen_agua == pytest.approx(m.margen_agua)
    assert ch.margen_tubo == pytest.approx(0.0, abs=1e-6)  # el tubo va justo


def test_mas_ensuciamiento_pide_mas_area(cfg, base):
    assert s.medir(correr(s.aplicar(cfg, "Rf_calent", 1.5))).A_calent > base[0].A_calent


def test_viscosidad_no_mueve_el_h_en_laminar_pero_si_el_dp(cfg, base):
    """Yema en el calentamiento (Re ~ 3): Nu ∝ Re^0,349·Pr^(1/3) y la viscosidad casi se cancela."""
    from pasteurizador.pasteurizador import verificar_producto
    eq = base[1]
    v1 = verificar_producto(cfg.productos["YP"], eq, cfg)
    c2 = s.aplicar(cfg, "K_YP", 2.0)
    v2 = verificar_producto(c2.productos["YP"], eq, c2)
    assert v2.det_calent.fria.h == pytest.approx(v1.det_calent.fria.h, rel=0.03)
    assert v2.det_regen.fria.dp == pytest.approx(2 * v1.det_regen.fria.dp, rel=0.05)


def test_quiebre_del_ensuciamiento_entre_uno_y_el_tope(cfg, base):
    eq = base[1]
    p = next(x for x in s.cargar(RAIZ / "config" / "sensibilidad.yaml") if x.clave == "Rf_calent")
    q = s.quiebre(cfg, eq, p)
    assert q.factor is not None and 1.0 < q.factor < p.quiebre_hasta
    assert s.chequear(s.aplicar(cfg, "Rf_calent", q.factor * 0.99), eq).cumple
    assert not s.chequear(s.aplicar(cfg, "Rf_calent", q.factor), eq).cumple


def test_atilgan_reproduce_su_tabla():
    for clave, (Ts, Ks, ns) in pr._ATILGAN.items():
        f = pr._atilgan(clave)
        for T, K, n in zip(Ts, Ks, ns):
            r = f(T)
            assert r.K == pytest.approx(K) and r.n == pytest.approx(n) and not r.avisos
    assert pr.reologia("atilgan2008_clara", 57.9).avisos  # fuera de la tabla: avisa


def test_la_config_de_sensibilidad_carga(cfg):
    params = s.cargar(RAIZ / "config" / "sensibilidad.yaml")
    for p in params:
        if p.tornado:
            s.aplicar(cfg, p.clave, p.bajo)
            s.aplicar(cfg, p.clave, p.alto)
