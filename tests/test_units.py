import pytest

from stardust.units import lin_to_dB, dB_to_lin, UnitConverter


# ------------------------------------------------------------------
# lin_to_dB / dB_to_lin
# ------------------------------------------------------------------

def test_lin_to_dB_default_20log():
    assert lin_to_dB(10) == pytest.approx(20.0)


def test_lin_to_dB_use10():
    assert lin_to_dB(10, use10=True) == pytest.approx(10.0)


def test_dB_to_lin_default_roundtrips_with_lin_to_dB():
    x = 3.5
    assert dB_to_lin(lin_to_dB(x)) == pytest.approx(x)


def test_dB_to_lin_default_20log():
    assert dB_to_lin(20) == pytest.approx(10.0)


def test_dB_to_lin_use10():
    assert dB_to_lin(20, use10=True) == pytest.approx(100.0)


def test_dB_to_lin_use10_roundtrips_with_lin_to_dB_use10():
    x = 7.5
    assert dB_to_lin(lin_to_dB(x, use10=True), use10=True) == pytest.approx(x)


# ------------------------------------------------------------------
# UnitConverter
# ------------------------------------------------------------------

@pytest.fixture
def converter():
    return UnitConverter()


def test_convert_identity(converter):
    assert converter.convert(5, "V", "V") == pytest.approx(5)


@pytest.mark.parametrize(
    "value,from_u,to_u,expected",
    [
        (1, "V", "mV", 1000.0),
        (1000, "mV", "V", 1.0),
        (1, "V", "uV", 1_000_000.0),
        (1, "km", "m", 1000.0),
        (1, "mi", "ft", 5280.0),
        (3.28084, "ft", "m", 1.0),
    ],
)
def test_convert_known_pairs(converter, value, from_u, to_u, expected):
    assert converter.convert(value, from_u, to_u) == pytest.approx(expected, rel=1e-3)


def test_convert_ac_potential_dbv_roundtrip(converter):
    # 1 Vrms == 0 dBV by definition
    assert converter.convert(1, "Vrms", "dBV") == pytest.approx(0.0, abs=1e-9)
    assert converter.convert(0, "dBV", "Vrms") == pytest.approx(1.0, rel=1e-6)


def test_convert_unknown_from_unit_raises(converter):
    with pytest.raises(Exception, match="Unrecognized unit type"):
        converter.convert(1, "bogus", "V")


def test_convert_unknown_to_unit_raises(converter):
    with pytest.raises(Exception, match="Unrecognized unit type"):
        converter.convert(1, "V", "bogus")


def test_view_unit_list_does_not_crash(converter, capsys):
    converter.view_unit_list()
    captured = capsys.readouterr()
    assert "UNIT" in captured.out


# ------------------------------------------------------------------
# Scientific prefixes
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,from_u,to_u,expected",
    [
        (1, "kV", "mV", 1e6),          # abbreviated prefixes, both sides
        (1, "GV", "V", 1e9),
        (1, "µV", "uV", 1.0),     # micro sign == u
        (1, "km", "m", 1000.0),
        (1, "kilometer", "millimeter", 1e6),  # expanded prefixes
        (1, "kilometre", "m", 1000.0),
        (1, "dam", "m", 10.0),         # two-letter prefix
        (1, "decameter", "m", 10.0),
        (1, "kPa", "Pa", 1000.0),
        (1, "hPa", "mbar", 1.0),
        (1, "millibar", "Pa", 100.0),  # "bar" takes both kinds
        (1, "mbar", "Pa", 100.0),
        (1, "mTorr", "torr", 1e-3),
        (1, "kpsi", "psi", 1000.0),
        (1, "mVrms", "Vrms", 1e-3),
    ],
)
def test_convert_prefixed(converter, value, from_u, to_u, expected):
    assert converter.convert(value, from_u, to_u) == pytest.approx(expected, rel=1e-9)


@pytest.mark.parametrize(
    "name",
    [
        "kmeter",    # abbreviated prefix on an expanded-only name
        "kilom",     # expanded prefix on an abbreviated-only name
        "mdBu",      # unit allows no prefixes
        "kft",
        "kiloatmosphere",
        "Kilometer", # prefixes are case-sensitive
    ],
)
def test_disallowed_prefixes_are_unrecognized(converter, name):
    with pytest.raises(Exception, match="Unrecognized unit type"):
        converter.convert(1, name, "m")


def test_exact_name_beats_prefixed_reading(converter):
    # "mi" is miles, not milli-"i"; "mil" is a thousandth of an inch
    assert converter.convert(1, "mi", "ft") == pytest.approx(5280.0)
    assert converter.convert(1000, "mil", "in") == pytest.approx(1.0)


def test_no_name_in_table_is_ambiguous(converter):
    from stardust.units import PREFIXES
    for unit_ in converter.unit_list:
        for name, _ in unit_.names():
            for prefix in PREFIXES:
                for text in prefix.symbols + prefix.names:
                    converter.find_unit(text + name)  # raises if ambiguous


def test_alias_tuples_and_strings():
    from stardust.units import UnitDefinition, PrefixMode
    u = UnitDefinition("t", "X", lambda x: x, lambda x: x, aliases=["ex", ("exes", UnitDefinition.EXPANDED_PREFIX)])
    assert u.aliases == ["ex", "exes"]
    assert u.names() == [("X", PrefixMode.NONE), ("ex", PrefixMode.NONE), ("exes", PrefixMode.EXPANDED)]


# ------------------------------------------------------------------
# Unit-type check
# ------------------------------------------------------------------

@pytest.mark.parametrize("from_u,to_u", [("Vpp", "V"), ("m", "Pa"), ("kV", "km")])
def test_convert_between_unit_types_raises(converter, from_u, to_u):
    with pytest.raises(Exception, match="Incompatible units"):
        converter.convert(1, from_u, to_u)


# ------------------------------------------------------------------
# Case-insensitive fallback
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,from_u,to_u,expected",
    [
        (1, "v", "mV", 1000.0),        # base unit, wrong case
        (1, "PA", "Pa", 1.0),
        (1, "PSI", "psi", 1.0),
        (1, "kpa", "Pa", 1000.0),      # correct prefix, base name wrong case
        (1, "mv", "V", 1e-3),
        (1, "Mv", "V", 1e6),           # prefix case still decides: M is mega
        (1, "kiloMETER", "m", 1000.0),
        (1, "mtorr", "Torr", 1e-3),
        (1, "MILE", "ft", 5280.0),
        (1, "dbv", "dBV", 1.0),
    ],
)
def test_case_insensitive_base_name(converter, value, from_u, to_u, expected):
    assert converter.convert(value, from_u, to_u) == pytest.approx(expected, rel=1e-9)


def test_case_sensitive_match_wins(converter):
    # "mV" must stay millivolts, not fall through to anything case-folded
    assert converter.convert(1, "mV", "V") == pytest.approx(1e-3)
    # "Mm" is megameters, not millimeters
    assert converter.convert(1, "Mm", "m") == pytest.approx(1e6)


@pytest.mark.parametrize("name", ["Kpa", "KILOmeter", "MILLIbar"])
def test_prefix_is_not_case_insensitive(converter, name):
    assert converter.find_unit(name) is None


def test_no_name_in_table_is_ambiguous_ignoring_case(converter):
    from stardust.units import PREFIXES
    for unit_ in converter.unit_list:
        for name, _ in unit_.names():
            for variant in (name.lower(), name.upper()):
                converter.find_unit(variant)  # raises if ambiguous
                for prefix in PREFIXES:
                    for text in prefix.symbols + prefix.names:
                        converter.find_unit(text + variant)
