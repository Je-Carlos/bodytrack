"""Estimativas corporais a partir de equações publicadas (docs/BODY_COMPOSITION.md).

Funções puras: quem persiste é o Store. Nada aqui ajusta coeficiente ou
limita resultado artificialmente — entrada fora do domínio devolve
`unavailable` com motivo, nunca um número inventado. Wu é experimental e
fica desligado até a compatibilidade elétrica com esta balança ser avaliada.
"""

import math
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class EstimateResult:
    metric_key: str
    model_id: str
    model_version: str
    value: float | None
    unit: str
    status: str  # ok | unavailable | experimental
    reason: str | None
    inputs: dict


def age_at(birth_date: date, on: date) -> int:
    """Anos completos entre o nascimento e a data (dia local da medição)."""
    years = on.year - birth_date.year
    if (on.month, on.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def _positive(value: float | int | None) -> bool:
    return value is not None and math.isfinite(value) and value > 0


def _unavailable(
    metric_key: str,
    model_id: str,
    unit: str,
    reason: str,
    inputs: dict,
    *,
    version: str = "V1",
) -> EstimateResult:
    return EstimateResult(
        metric_key=metric_key,
        model_id=model_id,
        model_version=version,
        value=None,
        unit=unit,
        status="unavailable",
        reason=reason,
        inputs=inputs,
    )


def compute_estimates(
    *,
    weight_kg: float,
    height_cm: float | None = None,
    age_years: int | None = None,
    sex_parameter: str | None = None,
    impedance_ohm: int | None = None,
    enable_wu: bool = False,
) -> list[EstimateResult]:
    results: list[EstimateResult] = []

    # BMI_V1
    bmi_inputs = {"weight_kg": weight_kg, "height_cm": height_cm}
    bmi_value: float | None = None
    if height_cm is None:
        results.append(_unavailable("bmi", "BMI", "kg/m2", "missing_height", bmi_inputs))
    elif not _positive(weight_kg) or not _positive(height_cm):
        results.append(_unavailable("bmi", "BMI", "kg/m2", "invalid_inputs", bmi_inputs))
    else:
        bmi_value = weight_kg / (height_cm / 100) ** 2
        results.append(
            EstimateResult("bmi", "BMI", "V1", bmi_value, "kg/m2", "ok", None, bmi_inputs)
        )

    # MIFFLIN_ST_JEOR_1990_V1 (população original: 19–78 anos)
    ree_inputs = {
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "age_years": age_years,
        "sex_parameter": sex_parameter,
    }
    ree_model = "MIFFLIN_ST_JEOR_1990"
    if height_cm is None:
        results.append(_unavailable("ree", ree_model, "kcal/day", "missing_height", ree_inputs))
    elif age_years is None:
        results.append(_unavailable("ree", ree_model, "kcal/day", "missing_birth_date", ree_inputs))
    elif sex_parameter is None:
        results.append(_unavailable("ree", ree_model, "kcal/day", "missing_sex_parameter", ree_inputs))
    elif (
        not _positive(weight_kg)
        or not _positive(height_cm)
        or sex_parameter not in ("male", "female")
    ):
        results.append(_unavailable("ree", ree_model, "kcal/day", "invalid_inputs", ree_inputs))
    elif age_years < 19 or age_years > 78:
        results.append(_unavailable("ree", ree_model, "kcal/day", "out_of_domain", ree_inputs))
    else:
        const = 5 if sex_parameter == "male" else -161
        ree = 10 * weight_kg + 6.25 * height_cm - 5 * age_years + const
        if not math.isfinite(ree) or ree <= 0:
            results.append(_unavailable("ree", ree_model, "kcal/day", "invalid_result", ree_inputs))
        else:
            results.append(
                EstimateResult("ree", ree_model, "V1", ree, "kcal/day", "ok", None, ree_inputs)
            )

    # WU_FOOT_TO_FOOT_2015_V1 (experimental, opt-in)
    wu_inputs = {
        "weight_kg": weight_kg,
        "height_cm": height_cm,
        "age_years": age_years,
        "sex_parameter": sex_parameter,
        "impedance_ohm": impedance_ohm,
    }
    wu_model = "WU_FOOT_TO_FOOT_2015"
    wu_metrics = [
        ("fat_free_mass_kg", "kg"),
        ("fat_mass_kg", "kg"),
        ("body_fat_pct", "%"),
    ]

    def wu_unavailable(reason: str) -> None:
        for metric_key, unit in wu_metrics:
            results.append(
                _unavailable(metric_key, wu_model, unit, reason, dict(wu_inputs))
            )

    if not enable_wu:
        wu_unavailable("experimental_disabled")
    elif height_cm is None:
        wu_unavailable("missing_height")
    elif age_years is None:
        wu_unavailable("missing_birth_date")
    elif sex_parameter is None:
        wu_unavailable("missing_sex_parameter")
    elif impedance_ohm is None:
        wu_unavailable("missing_impedance")
    elif (
        not _positive(weight_kg)
        or not _positive(height_cm)
        or not _positive(impedance_ohm)
        or sex_parameter not in ("male", "female")
    ):
        wu_unavailable("invalid_inputs")
    elif age_years < 18 or age_years > 75 or bmi_value is None or not (15.8 <= bmi_value <= 43.1):
        wu_unavailable("out_of_domain")
    else:
        s = 1 if sex_parameter == "male" else 0
        ffm = (
            13.055
            + 0.204 * weight_kg
            + 0.394 * height_cm**2 / impedance_ohm
            - 0.136 * age_years
            + 8.125 * s
        )
        fm = weight_kg - ffm
        bf_pct = 100 * fm / weight_kg
        if (
            not all(math.isfinite(v) for v in (ffm, fm, bf_pct))
            or not (0 < ffm < weight_kg)
            or not (0 < bf_pct < 100)
        ):
            wu_unavailable("invalid_result")
        else:
            for (metric_key, unit), value in zip(wu_metrics, (ffm, fm, bf_pct)):
                results.append(
                    EstimateResult(
                        metric_key, wu_model, "V1", value, unit,
                        "experimental", None, dict(wu_inputs),
                    )
                )
    return results
