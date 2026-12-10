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
        (1, "pa", "Pa", 1.0),          # not "PA": that is peta-ampere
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


# ------------------------------------------------------------------
# Additional unit types
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,from_u,to_u,expected",
    [
        # power
        (0, "dBm", "mW", 1.0),
        (30, "dBm", "W", 1.0),
        (0, "dBW", "dBm", 30.0),
        (1, "kW", "W", 1000.0),
        (1, "hp", "W", 745.6998715822702),
        (1, "PS", "W", 735.49875),
        (1, "Pferdestärke", "kW", 0.73549875),
        (1, "BTU/h", "W", 0.29307107017222),
        # frequency
        (1, "GHz", "MHz", 1000.0),
        (60, "rpm", "Hz", 1.0),
        (2*3.141592653589793, "rad/s", "Hz", 1.0),
        # temperature
        (0, "degC", "K", 273.15),
        (212, "°F", "°C", 100.0),
        (-40, "degF", "degC", -40.0),
        (0, "K", "degR", 0.0),
        (491.67, "degR", "degF", 32.0),
        (1, "K", "mK", 1000.0),
        # time
        (1, "h", "s", 3600.0),
        (90, "min", "h", 1.5),
        (1, "ms", "us", 1000.0),
        (1, "week", "day", 7.0),
        (1, "Gyr", "yr", 1e9),
        # electrical
        (1, "mA", "uA", 1000.0),
        (1, "kΩ", "ohm", 1000.0),
        (1, "kiloohm", "Ω", 1000.0),
        (1, "uH", "nH", 1000.0),
        (1, "mAh", "C", 3.6),
        # energy
        (1, "kWh", "MJ", 3.6),
        (1, "kcal", "J", 4184.0),
        (1, "MeV", "eV", 1e6),
        (1, "BTU", "J", 1055.05585262),
        # mass
        (1, "kg", "g", 1000.0),
        (1000, "mg", "g", 1.0),
        (1, "lb", "oz", 16.0),
        (1, "lb", "kg", 0.45359237),
        # angle
        (180, "deg", "rad", 3.141592653589793),
        (1, "deg", "arcmin", 60.0),
        (1, "arcmin", "arcsec", 60.0),
        (1, "arcsec", "marcsec", 1000.0),
        (100, "grad", "deg", 90.0),
        # length
        (1, "yd", "ft", 3.0),
        (1, "nmi", "m", 1852.0),
        (1, "Å", "nm", 0.1),
        (1, "pc", "AU", 206264.80624709636),
        (1, "Mpc", "pc", 1e6),
        (1, "in", "mm", 25.4),
    ],
)
def test_convert_new_units(converter, value, from_u, to_u, expected):
    assert converter.convert(value, from_u, to_u) == pytest.approx(expected, rel=1e-9)


def test_inch_roundtrip_is_exact(converter):
    assert converter.convert(converter.convert(1, "in", "m"), "m", "in") == pytest.approx(1.0, rel=1e-15)


def test_min_is_minutes_not_milli_inches(converter):
    assert converter.convert(1, "min", "s") == pytest.approx(60.0)


def test_longest_unit_name_wins_over_longer_prefix(converter):
    # "dah" could be deci-"Ah" or deca-"H"; the shorter prefix wins
    assert converter.find_unit("dah").unit_type == "charge"


# ------------------------------------------------------------------
# Overloaded names (F: farad / Fahrenheit, C: coulomb / Celsius)
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,from_u,to_u,expected",
    [
        (32, "F", "K", 273.15),      # other side is a temperature
        (100, "C", "degF", 212.0),
        (1, "F", "mF", 1000.0),      # other side is a capacitance
        (1, "uF", "F", 1e-6),
        (1, "C", "mAh", 1/3.6),      # other side is a charge
        (212, "F", "C", 100.0),      # both overloaded: temperature is the shared type
        (0, "c", "f", 32.0),         # same, via the case-insensitive fallback
    ],
)
def test_overloaded_resolved_by_other_unit(converter, value, from_u, to_u, expected):
    assert converter.convert(value, from_u, to_u) == pytest.approx(expected, rel=1e-9)


def test_overloaded_defaults_to_SI(converter):
    assert converter.find_unit("F").unit_type == "capacitance"
    assert converter.find_unit("C").unit_type == "charge"
    assert converter.convert(1, "F", "F") == pytest.approx(1.0)


def test_overloaded_honours_context_type(converter):
    assert converter.find_unit("F", context_type="temperature").name == "degF"


def test_prefixed_overloaded_name_is_not_ambiguous(converter, capsys):
    # degF takes no prefixes, so "mF" can only be millifarads, and no warning is printed
    assert converter.find_unit("mF").unit_type == "capacitance"
    assert "WARNING" not in capsys.readouterr().out


def test_overload_warning_printed(converter, capsys):
    converter.convert(32, "F", "K")
    out = capsys.readouterr().out
    assert "WARNING" in out and "degF (temperature)" in out


def test_overload_warning_can_be_disabled(capsys):
    quiet = UnitConverter(warn_on_ambiguity=False)
    assert quiet.convert(32, "F", "K") == pytest.approx(273.15)
    assert capsys.readouterr().out == ""


def test_unmarked_collision_still_raises():
    from stardust.units import UnitDefinition
    c = UnitConverter()
    c.unit_list.append(UnitDefinition("other", "V", lambda x: x, lambda x: x))
    with pytest.raises(Exception, match="Ambiguous unit"):
        c.find_unit("V")


def test_unresolvable_overload_raises():
    from stardust.units import UnitDefinition
    c = UnitConverter()
    c.unit_list.append(UnitDefinition("t1", "Q", lambda x: x, lambda x: x, overloaded=True))
    c.unit_list.append(UnitDefinition("t2", "Q", lambda x: x, lambda x: x, overloaded=True))
    with pytest.raises(Exception, match="none could be chosen"):
        c.find_unit("Q")


# ------------------------------------------------------------------
# Area and volume
# ------------------------------------------------------------------

@pytest.mark.parametrize(
    "value,from_u,to_u,expected",
    [
        # area: prefixes are squared
        (1, "km2", "m2", 1e6),
        (1, "m^2", "cm^2", 1e4),
        (1, "mm²", "m²", 1e-6),
        (1, "ft2", "in2", 144.0),
        (1, "yd2", "sqft", 9.0),
        (1, "mi2", "acre", 640.0),
        (1, "ha", "m2", 1e4),
        (1, "km2", "ha", 100.0),
        (1, "square mile", "km2", 2.589988110336),
        # volume: m3 prefixes are cubed, litre prefixes are not
        (1, "m3", "L", 1000.0),
        (1, "cm3", "mL", 1.0),
        (1, "cc", "ml", 1.0),
        (1, "L", "dm3", 1.0),
        (1, "milliliter", "uL", 1000.0),
        (1, "gal", "qt", 4.0),
        (1, "qt", "pt", 2.0),
        (1, "pt", "cup", 2.0),
        (1, "cup", "fl oz", 8.0),
        (1, "fl oz", "tbsp", 2.0),
        (1, "tbsp", "tsp", 3.0),
        (1, "gal", "in3", 231.0),
        (1, "bbl", "gal", 42.0),
        (1, "imp gal", "imp pt", 8.0),
        (1, "imp pt", "imp fl oz", 20.0),
        (1, "imp gal", "L", 4.54609),
        (1, "ft3", "in3", 1728.0),
    ],
)
def test_convert_area_volume(converter, value, from_u, to_u, expected):
    assert converter.convert(value, from_u, to_u) == pytest.approx(expected, rel=1e-9)


def test_area_and_volume_are_not_interchangeable(converter):
    with pytest.raises(Exception, match="Incompatible units"):
        converter.convert(1, "m2", "m3")
    with pytest.raises(Exception, match="Incompatible units"):
        converter.convert(1, "m2", "m")
