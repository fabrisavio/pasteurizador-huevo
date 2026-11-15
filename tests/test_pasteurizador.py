"""Tests del modelo completo con la config base y la validación contra Gut.

El fixture `resultado` corre el diseño una sola vez y se lo pasa a cada test
que lo pide como argumento (scope="module": una vez por archivo).
"""

from pathlib import Path

import pytest

from pasteurizador import config
from pasteurizador.pasteurizador import correr
from pasteurizador.validacion import validar

RAIZ = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def resultado():
    return correr(config.cargar(RAIZ / "config" / "base.yaml"))


def test_validacion_gut2003_dentro_de_tolerancia():
    res = validar(RAIZ / "config" / "validacion_gut2003.yaml")
    assert res.ok, res.tabla()


def test_el_equipo_cubre_a_cada_producto(resultado):
    eq = resultado.equipo
    for d in eq.disenos.values():
        if d.regen:
            assert eq.A_regen >= d.regen.A
        assert eq.A_calent >= d.calent.A


def test_la_regeneracion_la_gobiernan_los_que_la_usan(resultado):
    # el huevo entero va por el bypass: no pide regeneración
    eq = resultado.equipo
    assert eq.disenos["HP"].regen is None
    assert eq.gobierna_regen in ("YP", "CP")


def test_todos_llegan_a_T_holding_sin_pasarse_del_tope_de_agua(resultado):
    cfg = resultado.cfg
    for k, vs in resultado.verificaciones.items():
        p = cfg.productos[k]
        for v in vs:
            assert v.calent is not None
            T_objetivo = cfg.T_operacion(p) + resultado.equipo.perdida_tubo[k]
            assert v.calent.Tf_out == pytest.approx(T_objetivo, abs=1e-3)
            assert v.T_agua_necesaria <= p.T_max_agua + 1e-6


def test_nadie_sale_mas_caliente_que_lo_pedido(resultado):
    cfg = resultado.cfg
    for k, vs in resultado.verificaciones.items():
        p = cfg.productos[k]
        for v in vs:
            if p.bypass_regen:   # sale del tubo directo al secador
                assert v.T_salida == pytest.approx(cfg.T_operacion(p))
            else:
                assert v.T_salida <= p.T_salida + 0.05


def test_ninguna_particula_pasa_menos_que_t_holding(resultado):
    for k, r in resultado.equipo.tubo.elegido.productos.items():
        t_min = resultado.cfg.productos[k].t_holding / 60
        assert r.t_rapida_min >= t_min - 1e-9


def test_corrida_base_cumple(resultado):
    assert resultado.cumple, resultado.alertas


def test_base_en_horquillas_con_DN50_fijado(resultado):
    # DN32 se pasa del Δp con el factor de seguridad sobre K; el más chico que
    # cumple sería DN40, pero la base fija DN50 (más corto: el largo es altura)
    tubo = resultado.equipo.tubo
    assert tubo.geometria.es_horquillas
    assert not next(op for op in tubo.opciones if op.DN == 32).factible
    assert next(op for op in tubo.opciones if op.DN == 40).factible
    assert tubo.elegido.DN == 50
    assert any("sería DN40" in a for a in tubo.avisos)


def test_horquillas_suben_el_dos_por_ciento_del_largo(resultado):
    t = resultado.equipo.tubo.elegido
    h = t.horquillas
    assert h.desnivel == pytest.approx(h.pendiente * t.L)
    assert h.pendiente >= resultado.cfg.geometria_tubo.pendiente - 1e-12
    assert h.tramos * h.largo_tramo + h.curvas * h.largo_curva == pytest.approx(t.L)


def test_curvas_al_aire_pierden_mas_que_todo_aislado(resultado):
    eq = resultado.equipo
    assert eq.aislacion_elegida == "tubo"   # base: coquilla también en las curvas
    d, t = eq.aislacion["tubo_curvas_desnudas"], eq.aislacion["tubo"]
    assert all(d.dT[k] > t.dT[k] for k in d.dT)
    assert eq.placas_calent_por_aislacion["tubo_curvas_desnudas"] >= eq.placas_calent_por_aislacion["tubo"]
    assert eq.placas_calent == eq.placas_calent_por_aislacion["tubo"]


def _sin_bypass_y_a_45(c):
    # hasta v1.1: todos por la regeneración y al secador a 45 °C
    for k in ("HP", "YP", "CP"):
        c["productos"][k]["bypass_regeneracion"] = False
        c["productos"][k]["T_salida_C"] = 45


def _en_espiral(c):
    # la geometría de v0.2–v1.0: espiral con camisa en bloque y DN automático
    c["equipo"]["holding"]["geometria"]["tipo"] = "espiral"
    c["equipo"]["holding"]["aislacion"]["forma"] = "bloque"
    c["equipo"]["holding"]["DN_fijo"] = None


def test_temperaturas_del_recorrido_en_orden(resultado):
    # entra < sale de regeneración < entra al tubo, y al secador más frío que el tubo
    for k, p in resultado.cfg.productos.items():
        v = resultado.en_diseno(k)
        if p.bypass_regen:
            assert v.T_entrada == v.T_regen_salida < v.T_calent_salida
        else:
            assert v.T_entrada < v.T_regen_salida < v.T_calent_salida
            assert v.T_salida < p.T_holding


def test_config_de_validacion_no_se_confunde_con_una_de_diseno():
    with pytest.raises(config.ConfigInvalida):
        config.cargar(RAIZ / "config" / "validacion_gut2003.yaml")


def test_en_espiral_el_bloque_pierde_menos_que_la_coquilla(tmp_path):
    eq = _correr_con(tmp_path, _en_espiral).equipo
    assert eq.aislacion["bloque"].E_MWh_anio < eq.aislacion["tubo"].E_MWh_anio
    assert eq.placas_calent_por_aislacion["bloque"] <= eq.placas_calent_por_aislacion["tubo"]
    assert eq.placas_calent == eq.placas_calent_por_aislacion["bloque"]


def test_la_espiral_de_v1_sube_menos_que_lo_que_pide_CFIA(tmp_path):
    r = _correr_con(tmp_path, _en_espiral)
    assert any("menos que el 2%" in a for a in r.avisos)


def test_la_clara_como_agua_pediria_menos_regeneracion(tmp_path, resultado):
    # térmicamente es casi agua, pero es ~10 veces más viscosa: con μ de agua
    # transfiere mucho mejor y en el tubo pasaría a turbulento
    def como_agua(c):
        c["productos"]["CP"]["termicas"] = "agua"
        c["productos"]["CP"]["reologia"] = "agua"
    r = _correr_con(tmp_path, como_agua)
    assert r.equipo.disenos["CP"].regen.A < resultado.equipo.disenos["CP"].regen.A
    assert r.equipo.tubo.elegido.productos["CP"].flujo.regimen == "turbulento"


def test_el_tubo_sale_a_la_T_legal_mas_el_margen(resultado):
    cfg = resultado.cfg
    for p in cfg.productos.values():
        assert cfg.T_operacion(p) == pytest.approx(p.T_holding + cfg.margen_control)
        assert cfg.T_operacion(p) >= p.T_holding


def test_sin_seccion_de_aislacion_usa_la_perdida_fija(tmp_path):
    # tmp_path: carpeta temporal que pytest crea y borra solo
    import yaml
    with open(RAIZ / "config" / "base.yaml", encoding="utf-8") as f:
        c = yaml.safe_load(f)
    del c["equipo"]["holding"]["aislacion"]
    c["equipo"]["holding"]["perdida_T_C"] = 0.5
    ruta = tmp_path / "fija.yaml"
    ruta.write_text(yaml.safe_dump(c, allow_unicode=True), encoding="utf-8")
    r = correr(config.cargar(ruta))
    assert all(d == 0.5 for d in r.equipo.perdida_tubo.values())
    assert r.equipo.aislacion == {}


def test_clara_por_la_ruta_de_la_soda(resultado):
    # pH 9,3 y el par de FSIS Tabla III.A: 56,7 °C × 4,96 min
    cp = resultado.cfg.productos["CP"]
    assert cp.pH == pytest.approx(9.3)
    assert cp.T_holding == pytest.approx(56.7)
    assert cp.t_holding == pytest.approx(4.96 * 60)
    # la partícula más rápida logra al menos los 5,7 log de la tabla
    assert resultado.equipo.tubo.elegido.productos["CP"].logs_min >= 5.7 - 0.1


def test_agua_de_la_clara_bajo_59(resultado):
    for v in resultado.verificaciones["CP"]:
        assert v.T_agua_necesaria <= 59.0


def test_aviso_de_espesamiento_solo_donde_corresponde(resultado):
    espesa = [a for a in resultado.avisos if "empieza a espesar" in a]
    claves = {a.split(":")[0] for a in espesa}
    assert claves == {"HP", "CP"}   # la yema recién espesa a 65 °C


# --- v1: U por correlación ----------------------------------------------------
def _correr_con(tmp_path, cambio):
    import yaml
    with open(RAIZ / "config" / "base.yaml", encoding="utf-8") as f:
        c = yaml.safe_load(f)
    cambio(c)
    ruta = tmp_path / "caso.yaml"
    ruta.write_text(yaml.safe_dump(c, allow_unicode=True), encoding="utf-8")
    return correr(config.cargar(ruta))


def test_base_usa_U_por_correlacion(resultado):
    assert resultado.cfg.con_correlacion
    assert resultado.equipo.arreglo_regen is not None
    assert resultado.equipo.placas_regen == resultado.equipo.arreglo_regen.placas


def test_modo_fijo_reproduce_v05(tmp_path):
    def fijo(c):
        _en_espiral(c)   # v0.5 tenía el tubo en espiral con camisa en bloque
        _sin_bypass_y_a_45(c)
        c["equipo"]["modelo_U"] = "fijo"
    r = _correr_con(tmp_path, fijo)
    assert (r.equipo.placas_regen, r.equipo.placas_calent) == (10, 24)
    assert r.equipo.arreglo_regen is None


def test_ningun_lado_pasa_el_dp_maximo(resultado):
    dp_max = resultado.cfg.dp_max_placas
    for vs in resultado.verificaciones.values():
        for v in vs:
            for det in (v.det_regen, v.det_calent):
                if det is None:   # bypass: no pasa por la regeneración
                    continue
                assert det.caliente.dp <= dp_max * (1 + 1e-6)
                assert det.fria.dp <= dp_max * (1 + 1e-6)


def test_el_arreglo_elegido_es_el_de_menos_placas_que_cumple(resultado):
    eq = resultado.equipo
    for ops, elegido in ((eq.opciones_regen, eq.arreglo_regen), (eq.opciones_calent, eq.arreglo_calent)):
        factibles = [o for o in ops if o.factible]
        assert min(o.placas for o in factibles) == elegido.placas


def test_cada_producto_tiene_su_U(resultado):
    # la yema, más viscosa, transfiere peor que el huevo entero y la clara
    U = {k: resultado.en_diseno(k).calent.U for k in resultado.cfg.productos}
    assert U["YP"] < U["CP"] < U["HP"]


def test_sin_ensuciamiento_hacen_falta_menos_placas(tmp_path, resultado):
    def limpio(c):
        c["equipo"]["ensuciamiento_m2K_W"] = {"producto_regeneracion": 0.0,
                                              "producto_calentamiento": 0.0, "agua_caliente": 0.0}
    r = _correr_con(tmp_path, limpio)
    assert r.equipo.placas_calent < resultado.equipo.placas_calent
    # la regeneración chica la fija el Δp de la yema, no el área
    assert r.equipo.placas_regen <= resultado.equipo.placas_regen


def test_U_de_gut_no_sale_de_sus_datos():
    from pasteurizador.validacion import chequear_U_gut
    filas = chequear_U_gut(RAIZ / "config" / "validacion_gut2003.yaml")
    assert {f.seccion for f in filas} == {"regeneracion", "calentamiento", "enfriamiento"}
    assert all(f.relacion > 2 for f in filas)


# --- v1.2: bypass del huevo entero y llegada al secador -------------------------
def test_huevo_entero_por_el_bypass(resultado):
    cfg = resultado.cfg
    p = cfg.productos["HP"]
    assert p.bypass_regen
    for v in resultado.verificaciones["HP"]:
        assert v.bypass and v.regen is None and v.Q_regen_kW == 0.0
        assert v.T_agua_necesaria <= p.T_max_agua   # el calentamiento le alcanza sin regenerar


def test_la_linea_suma_tratamiento_con_la_z_del_producto(resultado):
    cfg = resultado.cfg
    p, v = cfg.productos["CP"], resultado.en_diseno("CP")
    esperado = cfg.t_linea_secador * 10 ** ((v.T_salida - p.T_holding) / p.cinetica.z_C) / p.t_holding
    assert v.tratamiento_linea == pytest.approx(esperado)
    assert v.tratamiento_linea < 0.02            # la clara a ~47–50 °C: casi nada
    assert any(a.startswith("HP: llega al secador") for a in resultado.avisos)   # sobre 56 °C


def test_regeneracion_con_mas_canales_para_cumplir_el_dp(resultado):
    # con la regeneración chica, los canales mínimos pasan 1 bar en la yema
    eq = resultado.equipo
    minimos = max(d.arreglo_regen.canales for d in eq.disenos.values() if d.arreglo_regen)
    assert eq.arreglo_regen.canales > minimos
    assert next(o for o in eq.opciones_regen if o.arreglo == eq.arreglo_regen).factible


def test_sin_bypass_y_a_45_vuelve_a_v11(tmp_path):
    r = _correr_con(tmp_path, _sin_bypass_y_a_45)
    assert (r.equipo.placas_regen, r.equipo.placas_calent) == (15, 47)
