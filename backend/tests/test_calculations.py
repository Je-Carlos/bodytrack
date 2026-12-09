from datetime import date

import pytest

from app.calculations import age_at, compute_estimates
from app.config import get_settings

FIXTURE = dict(
    weight_kg=80.0,
    height_cm=175.0,
    age_years=25,
    sex_parameter="male",
    impedance_ohm=410,
)


def by_key(results, key):
    return next(r for r in results if r.metric_key == key)


def compute(**overrides):
    kwargs = dict(FIXTURE, enable_wu=True)
    kwargs.update(overrides)
    return compute_estimates(**kwargs)


def test_fixture_vectors():
    results = compute()
    assert by_key(results, "bmi").value == pytest.approx(26.122448979591837)
    assert by_key(results, "bmi").status == "ok"
    assert by_key(results, "bmi").unit == "kg/m2"
    assert by_key(results, "bmi").model_id == "BMI"
    assert by_key(results, "ree").value == pytest.approx(1773.75)
    assert by_key(results, "ree").model_id == "MIFFLIN_ST_JEOR_1990"
    assert by_key(results, "ree").unit == "kcal/day"

    ffm = by_key(results, "fat_free_mass_kg")
    fm = by_key(results, "fat_mass_kg")
    bf = by_key(results, "body_fat_pct")
    assert ffm.value == pytest.approx(63.52987804878049)
    assert fm.value == pytest.approx(16.47012195121951)
    assert bf.value == pytest.approx(20.58765243902439)
    assert ffm.status == fm.status == bf.status == "experimental"
    assert ffm.model_id == "WU_FOOT_TO_FOOT_2015"
    assert bf.unit == "%"


def test_missing_impedance_keeps_bmi_and_ree():
    results = compute(impedance_ohm=None)
    assert by_key(results, "bmi").status == "ok"
    assert by_key(results, "ree").status == "ok"
    for key in ("fat_free_mass_kg", "fat_mass_kg", "body_fat_pct"):
        r = by_key(results, key)
        assert r.value is None
        assert r.status == "unavailable"
        assert r.reason == "missing_impedance"


def test_wu_disabled_by_default():
    results = compute_estimates(**FIXTURE)  # enable_wu defaults False
    r = by_key(results, "fat_free_mass_kg")
    assert r.status == "unavailable"
    assert r.reason == "experimental_disabled"
    # Desligado tem precedência até sobre impedância ausente.
    results = compute_estimates(**{**FIXTURE, "impedance_ohm": None})
    assert by_key(results, "body_fat_pct").reason == "experimental_disabled"


def test_bmi_missing_height():
    r = by_key(compute(height_cm=None), "bmi")
    assert r.value is None
    assert r.reason == "missing_height"


def test_ree_missing_inputs_and_domain():
    assert by_key(compute(age_years=None), "ree").reason == "missing_birth_date"
    assert by_key(compute(sex_parameter=None), "ree").reason == "missing_sex_parameter"
    assert by_key(compute(age_years=18), "ree").reason == "out_of_domain"
    assert by_key(compute(age_years=79), "ree").reason == "out_of_domain"
    # IMC não depende de idade/sexo.
    assert by_key(compute(age_years=18), "bmi").status == "ok"
    # Limites do domínio são aceitos.
    assert by_key(compute(age_years=19), "ree").status == "ok"
    assert by_key(compute(age_years=78), "ree").status == "ok"


def test_wu_age_domain():
    assert by_key(compute(age_years=17), "fat_free_mass_kg").reason == "out_of_domain"
    assert by_key(compute(age_years=76), "fat_free_mass_kg").reason == "out_of_domain"
    assert by_key(compute(age_years=18), "fat_free_mass_kg").status == "experimental"
    assert by_key(compute(age_years=75), "fat_free_mass_kg").status == "experimental"


def test_wu_bmi_domain():
    # IMC = 120 / 1.6^2 = 46.875 > 43.1
    r = by_key(compute(weight_kg=120.0, height_cm=160.0), "fat_free_mass_kg")
    assert r.reason == "out_of_domain"


def test_wu_invalid_result_not_clamped():
    # Impedância irrealmente baixa -> FFM acima do peso: indisponível, sem clamp.
    r = by_key(compute(impedance_ohm=50), "fat_free_mass_kg")
    assert r.value is None
    assert r.reason == "invalid_result"
    assert by_key(compute(impedance_ohm=50), "body_fat_pct").reason == "invalid_result"


def test_invalid_height():
    assert by_key(compute(height_cm=0), "bmi").reason == "invalid_inputs"
    assert by_key(compute(height_cm=0), "ree").reason == "invalid_inputs"


def test_inputs_snapshots():
    results = compute()
    assert by_key(results, "bmi").inputs == {"weight_kg": 80.0, "height_cm": 175.0}
    ree_inputs = by_key(results, "ree").inputs
    assert ree_inputs["age_years"] == 25
    assert ree_inputs["sex_parameter"] == "male"
    assert by_key(results, "fat_free_mass_kg").inputs["impedance_ohm"] == 410


def test_age_at():
    assert age_at(date(2000, 6, 15), date(2026, 6, 14)) == 25
    assert age_at(date(2000, 6, 15), date(2026, 6, 15)) == 26
    assert age_at(date(2000, 2, 29), date(2026, 2, 28)) == 25
    assert age_at(date(2000, 2, 29), date(2026, 3, 1)) == 26


def test_enable_wu_config(monkeypatch):
    monkeypatch.delenv("BODYTRACK_ENABLE_WU_EXPERIMENTAL", raising=False)
    assert get_settings().enable_wu_experimental is False
    monkeypatch.setenv("BODYTRACK_ENABLE_WU_EXPERIMENTAL", "1")
    assert get_settings().enable_wu_experimental is True
    monkeypatch.setenv("BODYTRACK_ENABLE_WU_EXPERIMENTAL", "0")
    assert get_settings().enable_wu_experimental is False
