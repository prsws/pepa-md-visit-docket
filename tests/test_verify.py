"""M2: the word-for-word check (spec section 7)."""
from md_visit_docket.verify import normalize, on_page

PAGE = (
    "        LABORATORIO CLINICO   DE PRUEBA\n"
    "  Paciente:   PERSONA DE PRUEBA        Fecha: 10/22/2026\n"
    "  Glucosa            104     mg/dL    70\u201399     H\n"
    "  Hemoglobina A1c    5,8     %        < 5.7      Alto\n"
    "  Bilirrubina        <0.5    mg/dL    0.1-1.2\n"
)


def test_normalize_collapses_whitespace_and_dashes():
    assert normalize("  a \t b\n c ") == "a b c"
    assert normalize("70\u201399") == "70-99"
    assert normalize("70\u221299") == "70-99"


def test_normalize_composes_accents():
    decomposed = "Cli\u0301nica"
    composed = "Cl\u00ednica"
    assert decomposed != composed
    assert normalize(decomposed) == composed
    assert on_page(decomposed, "Laboratorio Cl\u00ednica Central")


def test_found_across_extra_spaces_and_lines():
    assert on_page("PERSONA DE PRUEBA", PAGE)
    assert on_page("LABORATORIO CLINICO DE PRUEBA", PAGE)


def test_dash_variants_match():
    assert on_page("70-99", PAGE)
    assert on_page("0.1\u20131.2", PAGE)


def test_case_must_match():
    assert not on_page("glucosa", PAGE)
    assert not on_page("Persona de Prueba", PAGE)


def test_decimal_separator_must_match():
    assert on_page("5,8", PAGE)
    assert not on_page("5.8", PAGE)


def test_comparison_signs_must_match():
    assert on_page("<0.5", PAGE)
    assert not on_page(">0.5", PAGE)


def test_nothing_is_never_found():
    assert not on_page(None, PAGE)
    assert not on_page("", PAGE)
    assert not on_page("   ", PAGE)


def test_invented_value_is_not_found():
    assert not on_page("JOSE REYES", PAGE)
    assert not on_page("11/05/2026", PAGE)
