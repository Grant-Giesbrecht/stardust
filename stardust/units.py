import numpy as np
from colorama import Fore, Style
import copy
import enum
import sys

def lin_to_dB(x_lin:float, use10:bool=False) -> float:
	''' Converts a linear parameter to decibels. Will raise a warning if
	negative numbers are provided.
	
	Args:
		x_lin (float): Linear value to convert to decibels
		use10 (bool): Use 10*log(X) definition instead of 20*log(X) definition. Default is false.
	
	Returns:
		(float): Value converted to dB
	'''
	
	if use10:
		return 10*np.log10(x_lin)
	else:
		return 20*np.log10(x_lin)

def dB_to_lin(x_dB:float, use10:bool=False) -> float:
	''' Converts a linear parameter to decibels. Will raise a warning if
	negative numbers are provided.
	
	Args:
		x_dB (float): Value in dB to convert to linear units.
		use10 (bool): Use 10*log(X) definition instead of 20*log(X) definition. Default is false.
	
	Returns:
		(float): Value converted to dB
	'''
	
	if use10:
		return np.power(10, x_dB/10)
	else:
		return np.power(10, x_dB/20)

class PrefixMode(enum.Flag):
	''' Which scientific prefixes a unit name accepts.

	NONE: no prefix (ex: `dBu` - "mdBu" is not a thing).
	ABBREVIATED: symbol prefixes only (ex: `mV`, `kV`; not `milliV`).
	EXPANDED: spelled-out prefixes only (ex: `millimeter`; not `mmeter`).

	A name that is both a symbol and a word (ex: `bar`) can take both with
	`ABBREVIATED | EXPANDED`.
	'''
	NONE = 0
	ABBREVIATED = enum.auto()
	EXPANDED = enum.auto()

class Prefix:
	''' One scientific prefix, ex: Prefix("k", "kilo", 1e3).'''

	def __init__(self, symbols, name:str, factor:float, alt_names:tuple=()):
		# `symbols` may be a tuple to accept more than one spelling (ex: micro as "u" or "µ")
		self.symbols = (symbols,) if isinstance(symbols, str) else tuple(symbols)
		self.names = (name,) + tuple(alt_names)
		self.factor = factor

# SI prefixes. Symbols are case-sensitive (`m` is milli, `M` is mega).
PREFIXES = [
	Prefix("q", "quecto", 1e-30),
	Prefix("r", "ronto", 1e-27),
	Prefix("y", "yocto", 1e-24),
	Prefix("z", "zepto", 1e-21),
	Prefix("a", "atto", 1e-18),
	Prefix("f", "femto", 1e-15),
	Prefix("p", "pico", 1e-12),
	Prefix("n", "nano", 1e-9),
	Prefix(("u", "µ", "μ"), "micro", 1e-6), # u, micro sign, greek mu
	Prefix("m", "milli", 1e-3),
	Prefix("c", "centi", 1e-2),
	Prefix("d", "deci", 1e-1),
	Prefix("da", "deca", 1e1, alt_names=("deka",)),
	Prefix("h", "hecto", 1e2),
	Prefix("k", "kilo", 1e3),
	Prefix("M", "mega", 1e6),
	Prefix("G", "giga", 1e9),
	Prefix("T", "tera", 1e12),
	Prefix("P", "peta", 1e15),
	Prefix("E", "exa", 1e18),
	Prefix("Z", "zetta", 1e21),
	Prefix("Y", "yotta", 1e24),
	Prefix("R", "ronna", 1e27),
	Prefix("Q", "quetta", 1e30),
]

class UnitDefinition:

	# Shorthands so definitions can read `UnitDefinition.EXPANDED_PREFIX`
	NO_PREFIX = PrefixMode.NONE
	ABBREVIATED_PREFIX = PrefixMode.ABBREVIATED
	EXPANDED_PREFIX = PrefixMode.EXPANDED

	def __init__(self, unit_type:str, name:str, to_SI, from_SI, is_SI:bool=False, aliases:list=None, allow_prefixes:PrefixMode=PrefixMode.NONE, overloaded:bool=False, prefix_power:int=1, uid:str=None):
		'''
		Args:
			unit_type (str): Group of mutually convertible units, ex: "distance".
			name (str): Primary name, ex: "m". Keep it ASCII, so it prints on any console; put
				symbols such as the ohm sign in `aliases`.
			to_SI, from_SI (callable): Conversions to and from the type's base unit.
			is_SI (bool): Is this the unit its type converts through.
			aliases (list): Other names for the unit. Each entry is either a string, which
				accepts no prefixes, or a tuple `(name, PrefixMode)`, ex: `("meter", UnitDefinition.EXPANDED_PREFIX)`.
			allow_prefixes (PrefixMode): Which prefixes the primary name accepts.
			prefix_power (int): Power the prefix factor is raised to. A prefix applies before
				the exponent, so `km2` is (1e3 m)^2 = 1e6 m^2: area units set 2, volume units 3.
				Units that are not written as a power (ex: `L`) keep the default of 1.
			overloaded (bool): This unit knowingly shares a name with a unit of another type
				(ex: `F` is both farads and degrees Fahrenheit). When every unit a name matches is
				overloaded, the lookup is resolved instead of raising: first by the type of the other
				unit in a conversion, then by preferring the unit with `is_SI` set. A collision
				involving any unit not marked overloaded still raises, so accidental clashes are caught.
			uid (str): Fixed ID, a `UNITS` constant. Required for units in `make_units`.
		'''

		self.uid = uid
		self.name = name #ex: "Vrms"
		self.conversion_to_SI = to_SI # Equation to convert to SI
		self.conversion_from_SI = from_SI # Equation to convert to SI
		
		# Is this the unit its type converts through? Note this is looser than "is an SI unit":
		# `Vrms` is flagged because it is what `elec-potential-ac` converts via, not because
		# volts-RMS is an SI unit. Nothing reads this yet; it previously ignored the argument and
		# was hard-coded to False, so no caller can have depended on the old behaviour.
		self.is_SI = is_SI

		self.allow_prefixes = allow_prefixes # Prefixes accepted by the primary name

		# Other names matchable other than the primary name, as (name, PrefixMode) pairs
		self.alias_prefixes = []
		for alias in (aliases or []):
			if isinstance(alias, str):
				self.alias_prefixes.append((alias, PrefixMode.NONE))
			else:
				alias_name, alias_mode = alias
				self.alias_prefixes.append((alias_name, alias_mode))

		self.aliases = [a for a, _ in self.alias_prefixes] # Alias names alone

		self.unit_type = unit_type # Ex: "elec-potential"

		self.overloaded = overloaded # Shares a name with a unit of another type; see __init__ docstring

		self.prefix_power = prefix_power # Prefix factor is raised to this power, ex: 2 for m2

	def accepts_prefixes(self) -> bool:
		''' Does any name of this unit take a prefix?'''
		return any(mode for _, mode in self.names())

	def names(self):
		''' Returns every (name, PrefixMode) pair this unit matches, primary name first.'''
		return [(self.name, self.allow_prefixes)] + self.alias_prefixes

	def matches(self, name:str) -> bool:
		''' Does `name` match the primary name or an alias exactly (no prefix)?'''
		return name == self.name or name in self.aliases

	def with_prefix(self, prefix:Prefix):
		''' Returns a new UnitDefinition for this unit scaled by `prefix`.

		It is named by the prefix's first symbol and the primary name however it was typed,
		and its ID is this unit's ID plus the prefix's name, ex: "distance:meter:kilo".'''

		factor = prefix.factor ** self.prefix_power
		to_SI = self.conversion_to_SI
		from_SI = self.conversion_from_SI
		return UnitDefinition(self.unit_type, prefix.symbols[0] + self.name, lambda x: to_SI(x*factor), lambda x: from_SI(x)/factor, overloaded=self.overloaded, prefix_power=self.prefix_power,
			uid=None if self.uid is None else f"{self.uid}:{prefix.names[0]}")

ELEC_POTENTIAL = "elec-potential-dc"
ELEC_POTENTIAL_AC = "elec-potential-ac"
DISTANCE = "distance"
PRESSURE = "pressure"
POWER = "power"
FREQUENCY = "frequency"
TEMPERATURE = "temperature"
TIME = "time"
CURRENT = "current"
RESISTANCE = "resistance"
CAPACITANCE = "capacitance"
INDUCTANCE = "inductance"
CHARGE = "charge"
ENERGY = "energy"
MASS = "mass"
ANGLE = "angle"
AREA = "area"
VOLUME = "volume"

class UNITS:
	''' Unit IDs, for naming a unit unambiguously, ex: `convert(1, UNITS.DISTANCE_MIL, "in")`.

	An ID is `"<quantity>:<unit>"`, spelled out, and matched ignoring case. It is assigned by
	hand and independent of the unit's names, so editing those never changes it.

	A prefixed unit appends the spelled-out prefix: "distance:meter:kilo". The prefix applies
	before any exponent, so "area:square_meter:kilo" is a square kilometer.

	Every unit added to `make_units` needs a constant here, passed as its `uid`.
	'''
	
	ELECTRIC_POTENTIAL_DC_VOLT = "electric_potential_dc:volt"
	
	ELECTRIC_POTENTIAL_AC_VOLT_RMS = "electric_potential_ac:volt_rms"
	ELECTRIC_POTENTIAL_AC_VOLT_PEAK_TO_PEAK = "electric_potential_ac:volt_peak_to_peak"
	ELECTRIC_POTENTIAL_AC_DECIBEL_VOLT_UNLOADED = "electric_potential_ac:decibel_volt_unloaded"
	ELECTRIC_POTENTIAL_AC_DECIBEL_VOLT = "electric_potential_ac:decibel_volt"
	
	DISTANCE_METER = "distance:meter"
	DISTANCE_MILE = "distance:mile"
	DISTANCE_FOOT = "distance:foot"
	DISTANCE_INCH = "distance:inch"
	DISTANCE_MIL = "distance:mil"
	DISTANCE_YARD = "distance:yard"
	DISTANCE_NAUTICAL_MILE = "distance:nautical_mile"
	DISTANCE_ANGSTROM = "distance:angstrom"
	DISTANCE_ASTRONOMICAL_UNIT = "distance:astronomical_unit"
	DISTANCE_LIGHT_YEAR = "distance:light_year"
	DISTANCE_PARSEC = "distance:parsec"
	
	PRESSURE_PASCAL = "pressure:pascal"
	PRESSURE_BAR = "pressure:bar"
	PRESSURE_ATMOSPHERE = "pressure:atmosphere"
	PRESSURE_POUND_PER_SQUARE_INCH = "pressure:pound_per_square_inch"
	PRESSURE_TORR = "pressure:torr"
	PRESSURE_MILLIMETER_OF_MERCURY = "pressure:millimeter_of_mercury"
	
	POWER_WATT = "power:watt"
	POWER_DECIBEL_MILLIWATT = "power:decibel_milliwatt"
	POWER_DECIBEL_WATT = "power:decibel_watt"
	POWER_HORSEPOWER = "power:horsepower"
	POWER_HORSEPOWER_METRIC = "power:horsepower_metric"
	POWER_BTU_PER_HOUR = "power:btu_per_hour"
	
	FREQUENCY_HERTZ = "frequency:hertz"
	FREQUENCY_REVOLUTIONS_PER_MINUTE = "frequency:revolutions_per_minute"
	FREQUENCY_RADIANS_PER_SECOND = "frequency:radians_per_second"
	
	TEMPERATURE_KELVIN = "temperature:kelvin"
	TEMPERATURE_CELSIUS = "temperature:celsius"
	TEMPERATURE_FAHRENHEIT = "temperature:fahrenheit"
	TEMPERATURE_RANKINE = "temperature:rankine"
	
	TIME_SECOND = "time:second"
	TIME_MINUTE = "time:minute"
	TIME_HOUR = "time:hour"
	TIME_DAY = "time:day"
	TIME_WEEK = "time:week"
	TIME_YEAR = "time:year"
	
	CURRENT_AMPERE = "current:ampere"
	
	RESISTANCE_OHM = "resistance:ohm"
	
	CAPACITANCE_FARAD = "capacitance:farad"
	
	INDUCTANCE_HENRY = "inductance:henry"
	
	CHARGE_COULOMB = "charge:coulomb"
	CHARGE_AMPERE_HOUR = "charge:ampere_hour"
	
	ENERGY_JOULE = "energy:joule"
	ENERGY_ELECTRONVOLT = "energy:electronvolt"
	ENERGY_WATT_HOUR = "energy:watt_hour"
	ENERGY_CALORIE = "energy:calorie"
	ENERGY_BTU = "energy:btu"
	
	MASS_KILOGRAM = "mass:gram:kilo"
	MASS_GRAM = "mass:gram"
	MASS_POUND = "mass:pound"
	MASS_OUNCE = "mass:ounce"
	
	ANGLE_RADIAN = "angle:radian"
	ANGLE_DEGREE = "angle:degree"
	ANGLE_ARCMINUTE = "angle:arcminute"
	ANGLE_ARCSECOND = "angle:arcsecond"
	ANGLE_GRADIAN = "angle:gradian"
	ANGLE_MIL_NATO = "angle:mil_nato"
	ANGLE_MIL_SU = "angle:mil_soviet"
	ANGLE_MIL_SE = "angle:mil_swedish"
	
	AREA_SQUARE_METER = "area:square_meter"
	AREA_SQUARE_FOOT = "area:square_foot"
	AREA_SQUARE_INCH = "area:square_inch"
	AREA_SQUARE_YARD = "area:square_yard"
	AREA_SQUARE_MILE = "area:square_mile"
	AREA_ACRE = "area:acre"
	AREA_HECTARE = "area:hectare"
	
	VOLUME_CUBIC_METER = "volume:cubic_meter"
	VOLUME_LITER = "volume:liter"
	VOLUME_CUBIC_CENTIMETER = "volume:cubic_meter:centi"
	VOLUME_CUBIC_FOOT = "volume:cubic_foot"
	VOLUME_CUBIC_INCH = "volume:cubic_inch"
	VOLUME_CUBIC_YARD = "volume:cubic_yard"
	VOLUME_US_GALLON = "volume:us_gallon"
	VOLUME_US_QUART = "volume:us_quart"
	VOLUME_US_PINT = "volume:us_pint"
	VOLUME_US_CUP = "volume:us_cup"
	VOLUME_US_FLUID_OUNCE = "volume:us_fluid_ounce"
	VOLUME_US_TABLESPOON = "volume:us_tablespoon"
	VOLUME_US_TEASPOON = "volume:us_teaspoon"
	VOLUME_OIL_BARREL = "volume:oil_barrel"
	VOLUME_IMPERIAL_GALLON = "volume:imperial_gallon"
	VOLUME_IMPERIAL_QUART = "volume:imperial_quart"
	VOLUME_IMPERIAL_PINT = "volume:imperial_pint"
	VOLUME_IMPERIAL_FLUID_OUNCE = "volume:imperial_fluid_ounce"

def make_units():
	unit_list = []

	ABBR = PrefixMode.ABBREVIATED
	EXPD = PrefixMode.EXPANDED

	# Electric potential, DC
	unit_list.append(UnitDefinition(ELEC_POTENTIAL, "V", lambda x: x, lambda x: x, True, aliases=[("volt", EXPD), ("volts", EXPD)], allow_prefixes=ABBR, uid=UNITS.ELECTRIC_POTENTIAL_DC_VOLT))

	# Electric potential, AC
	#
	# WARNING: the Vpp <-> Vrms factor below is 2*sqrt(2), which is correct ONLY FOR A SINE WAVE.
	# A square wave is 2x, a pulse depends on its duty cycle, and noise has no fixed relationship
	# at all. Do not reuse this factor for an arbitrary signal: peak-to-peak and RMS are really
	# measurement conventions on the same unit (volts) rather than two units, and converting
	# between them needs to know the waveform. See docs/units_design.md section 3.2(f).
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "Vrms", lambda x: x, lambda x: x, True, allow_prefixes=ABBR, uid=UNITS.ELECTRIC_POTENTIAL_AC_VOLT_RMS))
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "Vpp", lambda x: x/1.4142135623730951/2, lambda x: x*1.4142135623730951*2, allow_prefixes=ABBR, uid=UNITS.ELECTRIC_POTENTIAL_AC_VOLT_PEAK_TO_PEAK)) # 1.41... = sqrt(2)
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "dBu", lambda x: dB_to_lin(x)*0.7745966692414834, lambda x: lin_to_dB(x/0.7745966692414834) , uid=UNITS.ELECTRIC_POTENTIAL_AC_DECIBEL_VOLT_UNLOADED)) # 0.7745 = sqrt(0.6)
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "dBV", lambda x: dB_to_lin(x), lambda x: lin_to_dB(x) , uid=UNITS.ELECTRIC_POTENTIAL_AC_DECIBEL_VOLT))
	
	# Length
	unit_list.append(UnitDefinition(DISTANCE, "m", lambda x: x, lambda x: x, True, aliases=[("meter", EXPD), ("meters", EXPD), ("metre", EXPD), ("metres", EXPD)], allow_prefixes=ABBR, uid=UNITS.DISTANCE_METER))
	unit_list.append(UnitDefinition(DISTANCE, "mi", lambda x: x*1609.344, lambda x: x/1609.344, aliases=["mile", "miles"], uid=UNITS.DISTANCE_MILE))
	unit_list.append(UnitDefinition(DISTANCE, "ft", lambda x: x*0.3048, lambda x: x/0.3048, aliases=["foot", "feet"], uid=UNITS.DISTANCE_FOOT))
	unit_list.append(UnitDefinition(DISTANCE, "in", lambda x: x*0.0254, lambda x: x/0.0254, aliases=["inch", "inches"], uid=UNITS.DISTANCE_INCH))
	unit_list.append(UnitDefinition(DISTANCE, "mil", lambda x: x*2.54e-5, lambda x: x/2.54e-5 , uid=UNITS.DISTANCE_MIL))
	unit_list.append(UnitDefinition(DISTANCE, "yd", lambda x: x*0.9144, lambda x: x/0.9144, aliases=["yard", "yards"], uid=UNITS.DISTANCE_YARD))
	unit_list.append(UnitDefinition(DISTANCE, "nmi", lambda x: x*1852, lambda x: x/1852, aliases=["nautical mile", "nautical miles"], uid=UNITS.DISTANCE_NAUTICAL_MILE))
	unit_list.append(UnitDefinition(DISTANCE, "angstrom", lambda x: x*1e-10, lambda x: x/1e-10, aliases=["Å", "Å", "angstroms"], uid=UNITS.DISTANCE_ANGSTROM)) # Latin A-ring, then the Angstrom sign
	unit_list.append(UnitDefinition(DISTANCE, "AU", lambda x: x*149597870700, lambda x: x/149597870700, aliases=["au", "astronomical unit", "astronomical units"], uid=UNITS.DISTANCE_ASTRONOMICAL_UNIT)) # exact, IAU 2012
	unit_list.append(UnitDefinition(DISTANCE, "ly", lambda x: x*9460730472580800, lambda x: x/9460730472580800, aliases=["light-year", "light-years", "lightyear", "lightyears"], uid=UNITS.DISTANCE_LIGHT_YEAR)) # Julian year
	unit_list.append(UnitDefinition(DISTANCE, "pc", lambda x: x*3.0856775814913673e16, lambda x: x/3.0856775814913673e16, aliases=[("parsec", EXPD), ("parsecs", EXPD)], allow_prefixes=ABBR, uid=UNITS.DISTANCE_PARSEC)) # kpc, Mpc
	
	# Pressure
	unit_list.append(UnitDefinition(PRESSURE, "Pa", lambda x: x, lambda x: x, True, aliases=[("pascal", EXPD), ("pascals", EXPD)], allow_prefixes=ABBR, uid=UNITS.PRESSURE_PASCAL))
	unit_list.append(UnitDefinition(PRESSURE, "bar", lambda x: x*1e5, lambda x: x/1e5, aliases=[("bars", EXPD)], allow_prefixes=ABBR|EXPD, uid=UNITS.PRESSURE_BAR)) # "bar" is both symbol and word: mbar, millibar
	unit_list.append(UnitDefinition(PRESSURE, "atm", lambda x: x*101325, lambda x: x/101325, aliases=["atmosphere", "atmospheres"], uid=UNITS.PRESSURE_ATMOSPHERE))
	unit_list.append(UnitDefinition(PRESSURE, "psi", lambda x: x*6894.757293168361, lambda x: x/6894.757293168361, aliases=["lbf/in2"], allow_prefixes=ABBR, uid=UNITS.PRESSURE_POUND_PER_SQUARE_INCH)) # kpsi
	unit_list.append(UnitDefinition(PRESSURE, "Torr", lambda x: x*(101325/760), lambda x: x/(101325 / 760), aliases=[("torr", EXPD)], allow_prefixes=ABBR, uid=UNITS.PRESSURE_TORR)) # mTorr, millitorr
	unit_list.append(UnitDefinition(PRESSURE, "mmHg", lambda x: x*133.322387415, lambda x: x/133.322387415, uid=UNITS.PRESSURE_MILLIMETER_OF_MERCURY))
	
	# Power
	unit_list.append(UnitDefinition(POWER, "W", lambda x: x, lambda x: x, True, aliases=[("watt", EXPD), ("watts", EXPD)], allow_prefixes=ABBR, uid=UNITS.POWER_WATT))
	unit_list.append(UnitDefinition(POWER, "dBm", lambda x: dB_to_lin(x, use10=True)*1e-3, lambda x: lin_to_dB(x/1e-3, use10=True), uid=UNITS.POWER_DECIBEL_MILLIWATT))
	unit_list.append(UnitDefinition(POWER, "dBW", lambda x: dB_to_lin(x, use10=True), lambda x: lin_to_dB(x, use10=True), uid=UNITS.POWER_DECIBEL_WATT))
	unit_list.append(UnitDefinition(POWER, "hp", lambda x: x*745.6998715822702, lambda x: x/745.6998715822702, aliases=["horsepower"], uid=UNITS.POWER_HORSEPOWER)) # mechanical (imperial) horsepower
	unit_list.append(UnitDefinition(POWER, "PS", lambda x: x*735.49875, lambda x: x/735.49875, aliases=["pferdestarke", "Pferdestärke", "pferdestärke", "metric horsepower"], uid=UNITS.POWER_HORSEPOWER_METRIC)) # metric horsepower: 75 kgf·m/s
	unit_list.append(UnitDefinition(POWER, "BTU/h", lambda x: x*0.29307107017222, lambda x: x/0.29307107017222, aliases=["BTU/hr"], uid=UNITS.POWER_BTU_PER_HOUR)) # International Table BTU

	# Frequency
	unit_list.append(UnitDefinition(FREQUENCY, "Hz", lambda x: x, lambda x: x, True, aliases=[("hertz", EXPD)], allow_prefixes=ABBR, uid=UNITS.FREQUENCY_HERTZ))
	unit_list.append(UnitDefinition(FREQUENCY, "rpm", lambda x: x/60, lambda x: x*60, aliases=["RPM"], uid=UNITS.FREQUENCY_REVOLUTIONS_PER_MINUTE))
	# Angular frequency is kept with frequency for convenience: 1 Hz = 2*pi rad/s.
	unit_list.append(UnitDefinition(FREQUENCY, "rad/s", lambda x: x/(2*np.pi), lambda x: x*(2*np.pi), uid=UNITS.FREQUENCY_RADIANS_PER_SECOND))

	# Temperature
	#
	# These convert ABSOLUTE temperatures. Celsius and Fahrenheit have an offset, so a temperature
	# DIFFERENCE (ex: "a rise of 10 degC") converts differently (10 degC rise = 18 degF rise, not
	# 50 degF). Differences are not supported yet. The offset is also why degC and degF take no
	# prefixes: `with_prefix` would scale the offset along with the value.
	#
	# "C" and "F" are accepted because the degree sign is hard to type. They collide with coulombs
	# and farads, so all four are marked `overloaded`; see UnitDefinition.
	unit_list.append(UnitDefinition(TEMPERATURE, "K", lambda x: x, lambda x: x, True, aliases=[("kelvin", EXPD)], allow_prefixes=ABBR, uid=UNITS.TEMPERATURE_KELVIN)) # mK, millikelvin
	unit_list.append(UnitDefinition(TEMPERATURE, "degC", lambda x: x+273.15, lambda x: x-273.15, aliases=["°C", "℃", "C", "celsius", "Celsius"], overloaded=True, uid=UNITS.TEMPERATURE_CELSIUS))
	unit_list.append(UnitDefinition(TEMPERATURE, "degF", lambda x: (x-32)*5/9+273.15, lambda x: (x-273.15)*9/5+32, aliases=["°F", "℉", "F", "fahrenheit", "Fahrenheit"], overloaded=True, uid=UNITS.TEMPERATURE_FAHRENHEIT))
	unit_list.append(UnitDefinition(TEMPERATURE, "degR", lambda x: x*5/9, lambda x: x*9/5, aliases=["°R", "rankine", "Rankine"], uid=UNITS.TEMPERATURE_RANKINE))

	# Time
	unit_list.append(UnitDefinition(TIME, "s", lambda x: x, lambda x: x, True, aliases=[("sec", ABBR), ("second", EXPD), ("seconds", EXPD)], allow_prefixes=ABBR, uid=UNITS.TIME_SECOND))
	unit_list.append(UnitDefinition(TIME, "min", lambda x: x*60, lambda x: x/60, aliases=["minute", "minutes"], uid=UNITS.TIME_MINUTE)) # exact match beats milli-"in"
	unit_list.append(UnitDefinition(TIME, "h", lambda x: x*3600, lambda x: x/3600, aliases=["hr", "hour", "hours"], uid=UNITS.TIME_HOUR))
	unit_list.append(UnitDefinition(TIME, "day", lambda x: x*86400, lambda x: x/86400, aliases=["days"], uid=UNITS.TIME_DAY))
	unit_list.append(UnitDefinition(TIME, "week", lambda x: x*604800, lambda x: x/604800, aliases=["wk", "weeks"], uid=UNITS.TIME_WEEK))
	unit_list.append(UnitDefinition(TIME, "yr", lambda x: x*31557600, lambda x: x/31557600, aliases=["year", "years"], allow_prefixes=ABBR, uid=UNITS.TIME_YEAR)) # Julian year (365.25 d); kyr, Myr, Gyr

	# Electric current
	unit_list.append(UnitDefinition(CURRENT, "A", lambda x: x, lambda x: x, True, aliases=[("amp", EXPD), ("amps", EXPD), ("ampere", EXPD), ("amperes", EXPD)], allow_prefixes=ABBR, uid=UNITS.CURRENT_AMPERE))

	# Resistance
	unit_list.append(UnitDefinition(RESISTANCE, "ohm", lambda x: x, lambda x: x, True, aliases=[("Ω", ABBR), ("Ω", ABBR), ("ohms", EXPD)], allow_prefixes=ABBR|EXPD, uid=UNITS.RESISTANCE_OHM)) # Greek omega, then the ohm sign; kohm, kiloohm

	# Capacitance
	unit_list.append(UnitDefinition(CAPACITANCE, "F", lambda x: x, lambda x: x, True, aliases=[("farad", EXPD), ("farads", EXPD)], allow_prefixes=ABBR, overloaded=True, uid=UNITS.CAPACITANCE_FARAD)) # "F" is also Fahrenheit

	# Inductance
	unit_list.append(UnitDefinition(INDUCTANCE, "H", lambda x: x, lambda x: x, True, aliases=[("henry", EXPD), ("henries", EXPD), ("henrys", EXPD)], allow_prefixes=ABBR, uid=UNITS.INDUCTANCE_HENRY))

	# Electric charge
	unit_list.append(UnitDefinition(CHARGE, "C", lambda x: x, lambda x: x, True, aliases=[("coulomb", EXPD), ("coulombs", EXPD)], allow_prefixes=ABBR, overloaded=True, uid=UNITS.CHARGE_COULOMB)) # "C" is also Celsius
	unit_list.append(UnitDefinition(CHARGE, "Ah", lambda x: x*3600, lambda x: x/3600, aliases=["amp-hour", "amp-hours"], allow_prefixes=ABBR, uid=UNITS.CHARGE_AMPERE_HOUR)) # mAh

	# Energy
	unit_list.append(UnitDefinition(ENERGY, "J", lambda x: x, lambda x: x, True, aliases=[("joule", EXPD), ("joules", EXPD)], allow_prefixes=ABBR, uid=UNITS.ENERGY_JOULE))
	unit_list.append(UnitDefinition(ENERGY, "eV", lambda x: x*1.602176634e-19, lambda x: x/1.602176634e-19, aliases=[("electronvolt", EXPD), ("electronvolts", EXPD)], allow_prefixes=ABBR, uid=UNITS.ENERGY_ELECTRONVOLT)) # exact since 2019 SI
	unit_list.append(UnitDefinition(ENERGY, "Wh", lambda x: x*3600, lambda x: x/3600, aliases=[("watt-hour", EXPD), ("watt-hours", EXPD)], allow_prefixes=ABBR, uid=UNITS.ENERGY_WATT_HOUR)) # kWh
	unit_list.append(UnitDefinition(ENERGY, "cal", lambda x: x*4.184, lambda x: x/4.184, aliases=[("calorie", EXPD), ("calories", EXPD)], allow_prefixes=ABBR, uid=UNITS.ENERGY_CALORIE)) # thermochemical calorie; kcal
	unit_list.append(UnitDefinition(ENERGY, "BTU", lambda x: x*1055.05585262, lambda x: x/1055.05585262, aliases=["Btu"], uid=UNITS.ENERGY_BTU)) # International Table BTU

	# Mass
	# The SI unit is the kilogram, so `kg` is listed on its own as the base. `g` takes the prefixes;
	# "kg" still finds the `kg` entry because an exact name wins over a prefixed reading.
	unit_list.append(UnitDefinition(MASS, "kg", lambda x: x, lambda x: x, True, aliases=["kilogram", "kilograms"], uid=UNITS.MASS_KILOGRAM))
	unit_list.append(UnitDefinition(MASS, "g", lambda x: x*1e-3, lambda x: x/1e-3, aliases=[("gram", EXPD), ("grams", EXPD)], allow_prefixes=ABBR, uid=UNITS.MASS_GRAM))
	unit_list.append(UnitDefinition(MASS, "lb", lambda x: x*0.45359237, lambda x: x/0.45359237, aliases=["lbs", "pound", "pounds"], uid=UNITS.MASS_POUND))
	unit_list.append(UnitDefinition(MASS, "oz", lambda x: x*0.028349523125, lambda x: x/0.028349523125, aliases=["ounce", "ounces"], uid=UNITS.MASS_OUNCE)) # avoirdupois

	# Angle
	unit_list.append(UnitDefinition(ANGLE, "rad", lambda x: x, lambda x: x, True, aliases=[("radian", EXPD), ("radians", EXPD)], allow_prefixes=ABBR, uid=UNITS.ANGLE_RADIAN)) # mrad
	unit_list.append(UnitDefinition(ANGLE, "deg", lambda x: x*np.pi/180, lambda x: x*180/np.pi, aliases=["°", "degree", "degrees"], uid=UNITS.ANGLE_DEGREE))
	unit_list.append(UnitDefinition(ANGLE, "arcmin", lambda x: x*np.pi/10800, lambda x: x*10800/np.pi, aliases=["arcminute", "arcminutes"], uid=UNITS.ANGLE_ARCMINUTE))
	unit_list.append(UnitDefinition(ANGLE, "arcsec", lambda x: x*np.pi/648000, lambda x: x*648000/np.pi, aliases=[("arcsecond", EXPD), ("arcseconds", EXPD)], allow_prefixes=ABBR, uid=UNITS.ANGLE_ARCSECOND)) # marcsec, milliarcsecond
	unit_list.append(UnitDefinition(ANGLE, "grad", lambda x: x*np.pi/200, lambda x: x*200/np.pi, aliases=["gon", "gradian", "gradians"], uid=UNITS.ANGLE_GRADIAN))
	# Angular mils. The definitions differ, so none of them answers to a bare "mil" (that is the
	# length unit). The true milliradian is "mrad".
	unit_list.append(UnitDefinition(ANGLE, "mil_nato", lambda x: x*2*np.pi/6400, lambda x: x*6400/(2*np.pi), uid=UNITS.ANGLE_MIL_NATO)) # 6400 per circle
	unit_list.append(UnitDefinition(ANGLE, "mil_soviet", lambda x: x*2*np.pi/6000, lambda x: x*6000/(2*np.pi), uid=UNITS.ANGLE_MIL_SU)) # 6000 per circle
	unit_list.append(UnitDefinition(ANGLE, "mil_swedish", lambda x: x*2*np.pi/6300, lambda x: x*6300/(2*np.pi), aliases=["streck"], uid=UNITS.ANGLE_MIL_SE)) # 6300 per circle

	# Area
	# Prefixes apply before the exponent (km2 = 1e6 m2), hence prefix_power=2.
	unit_list.append(UnitDefinition(AREA, "m2", lambda x: x, lambda x: x, True, aliases=[("m^2", ABBR), ("m²", ABBR), "square meter", "square meters", "square metre", "square metres", "sq m"], allow_prefixes=ABBR, prefix_power=2, uid=UNITS.AREA_SQUARE_METER)) # km2, cm^2, mm²
	unit_list.append(UnitDefinition(AREA, "ft2", lambda x: x*0.09290304, lambda x: x/0.09290304, aliases=["ft^2", "ft²", "sqft", "sq ft", "square foot", "square feet"], uid=UNITS.AREA_SQUARE_FOOT))
	unit_list.append(UnitDefinition(AREA, "in2", lambda x: x*6.4516e-4, lambda x: x/6.4516e-4, aliases=["in^2", "in²", "sqin", "sq in", "square inch", "square inches"], uid=UNITS.AREA_SQUARE_INCH))
	unit_list.append(UnitDefinition(AREA, "yd2", lambda x: x*0.83612736, lambda x: x/0.83612736, aliases=["yd^2", "yd²", "sq yd", "square yard", "square yards"], uid=UNITS.AREA_SQUARE_YARD))
	unit_list.append(UnitDefinition(AREA, "mi2", lambda x: x*2589988.110336, lambda x: x/2589988.110336, aliases=["mi^2", "mi²", "sq mi", "square mile", "square miles"], uid=UNITS.AREA_SQUARE_MILE))
	unit_list.append(UnitDefinition(AREA, "acre", lambda x: x*4046.8564224, lambda x: x/4046.8564224, aliases=["acres", "ac"], uid=UNITS.AREA_ACRE)) # international acre
	unit_list.append(UnitDefinition(AREA, "ha", lambda x: x*1e4, lambda x: x/1e4, aliases=["hectare", "hectares"], uid=UNITS.AREA_HECTARE)) # exact name beats hecto-"a"

	# Volume
	# US customary is the default for gal/qt/pt/cup/fl oz; imperial variants carry an "imp" name.
	unit_list.append(UnitDefinition(VOLUME, "m3", lambda x: x, lambda x: x, True, aliases=[("m^3", ABBR), ("m³", ABBR), "cubic meter", "cubic meters", "cubic metre", "cubic metres"], allow_prefixes=ABBR, prefix_power=3, uid=UNITS.VOLUME_CUBIC_METER)) # cm3, mm^3
	unit_list.append(UnitDefinition(VOLUME, "L", lambda x: x*1e-3, lambda x: x/1e-3, aliases=[("l", ABBR), ("liter", EXPD), ("liters", EXPD), ("litre", EXPD), ("litres", EXPD)], allow_prefixes=ABBR, uid=UNITS.VOLUME_LITER)) # mL, ml, milliliter
	unit_list.append(UnitDefinition(VOLUME, "cc", lambda x: x*1e-6, lambda x: x/1e-6, uid=UNITS.VOLUME_CUBIC_CENTIMETER)) # = cm3
	unit_list.append(UnitDefinition(VOLUME, "ft3", lambda x: x*0.028316846592, lambda x: x/0.028316846592, aliases=["ft^3", "ft³", "cuft", "cu ft", "cubic foot", "cubic feet"], uid=UNITS.VOLUME_CUBIC_FOOT))
	unit_list.append(UnitDefinition(VOLUME, "in3", lambda x: x*1.6387064e-5, lambda x: x/1.6387064e-5, aliases=["in^3", "in³", "cuin", "cu in", "cubic inch", "cubic inches"], uid=UNITS.VOLUME_CUBIC_INCH))
	unit_list.append(UnitDefinition(VOLUME, "yd3", lambda x: x*0.764554857984, lambda x: x/0.764554857984, aliases=["yd^3", "yd³", "cu yd", "cubic yard", "cubic yards"], uid=UNITS.VOLUME_CUBIC_YARD))
	unit_list.append(UnitDefinition(VOLUME, "gal", lambda x: x*3.785411784e-3, lambda x: x/3.785411784e-3, aliases=["gallon", "gallons", "US gal", "gal_US"], uid=UNITS.VOLUME_US_GALLON))
	unit_list.append(UnitDefinition(VOLUME, "qt", lambda x: x*9.46352946e-4, lambda x: x/9.46352946e-4, aliases=["quart", "quarts", "US qt", "qt_US"], uid=UNITS.VOLUME_US_QUART)) # US liquid quart
	unit_list.append(UnitDefinition(VOLUME, "pt", lambda x: x*4.73176473e-4, lambda x: x/4.73176473e-4, aliases=["pint", "pints", "US pt", "pt_US"], uid=UNITS.VOLUME_US_PINT)) # US liquid pint
	unit_list.append(UnitDefinition(VOLUME, "cup", lambda x: x*2.365882365e-4, lambda x: x/2.365882365e-4, aliases=["cups"], uid=UNITS.VOLUME_US_CUP)) # US customary cup (1/2 pint)
	unit_list.append(UnitDefinition(VOLUME, "fl oz", lambda x: x*2.95735295625e-5, lambda x: x/2.95735295625e-5, aliases=["floz", "fluid ounce", "fluid ounces", "US fl oz", "floz_US"], uid=UNITS.VOLUME_US_FLUID_OUNCE))
	unit_list.append(UnitDefinition(VOLUME, "tbsp", lambda x: x*1.478676478125e-5, lambda x: x/1.478676478125e-5, aliases=["tablespoon", "tablespoons"], uid=UNITS.VOLUME_US_TABLESPOON)) # US
	unit_list.append(UnitDefinition(VOLUME, "tsp", lambda x: x*4.92892159375e-6, lambda x: x/4.92892159375e-6, aliases=["teaspoon", "teaspoons"], uid=UNITS.VOLUME_US_TEASPOON)) # US
	unit_list.append(UnitDefinition(VOLUME, "bbl", lambda x: x*0.158987294928, lambda x: x/0.158987294928, aliases=["barrel", "barrels"], uid=UNITS.VOLUME_OIL_BARREL)) # oil barrel, 42 US gal
	unit_list.append(UnitDefinition(VOLUME, "imp gal", lambda x: x*4.54609e-3, lambda x: x/4.54609e-3, aliases=["gal_imp", "UK gal", "imperial gallon", "imperial gallons"], uid=UNITS.VOLUME_IMPERIAL_GALLON))
	unit_list.append(UnitDefinition(VOLUME, "imp qt", lambda x: x*1.1365225e-3, lambda x: x/1.1365225e-3, aliases=["qt_imp", "UK qt", "imperial quart", "imperial quarts"], uid=UNITS.VOLUME_IMPERIAL_QUART))
	unit_list.append(UnitDefinition(VOLUME, "imp pt", lambda x: x*5.6826125e-4, lambda x: x/5.6826125e-4, aliases=["pt_imp", "UK pt", "imperial pint", "imperial pints"], uid=UNITS.VOLUME_IMPERIAL_PINT))
	unit_list.append(UnitDefinition(VOLUME, "imp fl oz", lambda x: x*2.84130625e-5, lambda x: x/2.84130625e-5, aliases=["floz_imp", "UK fl oz", "imperial fluid ounce", "imperial fluid ounces"], uid=UNITS.VOLUME_IMPERIAL_FLUID_OUNCE))

	return unit_list

class UnitConverter:
	
	def __init__(self, warn_on_ambiguity:bool=True):
		'''
		Args:
			warn_on_ambiguity (bool): Print a warning when a unit name matches more than one
				overloaded unit (ex: `F`, farads or Fahrenheit) and one had to be chosen.
		'''

		self.warn_on_ambiguity = warn_on_ambiguity
		self.unit_list = []
		self.unit_list = make_units()
	
	def view_unit_list(self):
		
		# Some aliases (ex: the ohm sign) cannot be encoded by every console, notably
		# redirected output on Windows (cp1252). Escape those rather than crash.
		encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
		def printable(text:str) -> str:
			return text.encode(encoding, "backslashreplace").decode(encoding)
		
		for unit_ in self.unit_list:
			
			print(f"{Fore.GREEN}UNIT: {Fore.WHITE}{unit_.name}{Style.RESET_ALL}")
			print(f"{Fore.GREEN}    UNIT TYPE: {Fore.YELLOW}{unit_.unit_type}{Style.RESET_ALL}")
			print(f"{Fore.GREEN}    UID: {Fore.YELLOW}{unit_.uid}{Style.RESET_ALL}")
			for name_, mode_ in unit_.names():
				print(f"{Fore.GREEN}    NAME: {Fore.WHITE}{printable(name_)} {Fore.CYAN}(prefixes: {mode_.name}){Style.RESET_ALL}")

	def find_unit(self, unit_name:str, context_type:str=None):
		''' Looks up a unit by name, including scientific prefixes the unit allows.
		
		A `unit_name` containing ":" is instead an ID (see `UNITS`), matched whole
		and ignoring case, ex: "distance:meter:kilo".
		
		The search runs in this order, stopping at the first stage that finds anything:
			1. Exact name or alias, case-sensitive.
			2. Prefix + name, case-sensitive.
			3. Exact name or alias, ignoring case (ex: `v` finds `V`).
			4. Prefix + name, with the prefix still case-sensitive but the name
				ignoring case (ex: `kpa` finds kilo-`Pa`, but `Kpa` finds nothing,
				and `MV` is megavolts, not millivolts).
		
		An exact name or alias always wins over a prefixed reading, so `mi` is
		miles, not milli-`i`.

		If a stage finds several units and all of them are marked `overloaded`
		(ex: `F`, farads or Fahrenheit), one is chosen: the one whose type is
		`context_type` if there is exactly one, otherwise the one marked `is_SI`.
		A warning is printed unless `warn_on_ambiguity` is False.

		Args:
			unit_name (str): Name to look up.
			context_type (str): Preferred unit type when the name is overloaded,
				ex: the type of the other unit in a conversion.

		Returns:
			(UnitDefinition): The unit, or None if not found. Prefixed units are
				returned as a new, scaled UnitDefinition.

		Raises:
			Exception: If a stage finds more than one different unit and they
				cannot be resolved as described above.
		'''

		candidates = self._find_candidates(unit_name)
		if not candidates:
			return None
		return self._resolve(unit_name, candidates, context_type)

	def _find_candidates(self, unit_name:str) -> list:
		''' Every unit found by the first lookup stage (see `find_unit`) that finds
		anything. Raises if that is several units not all marked `overloaded`.
		A string containing ":" is looked up as an ID only.'''
		
		if ":" in unit_name:
			unit_ = self._find_by_id(unit_name)
			return [] if unit_ is None else [unit_]
		
		for ignore_case in (False, True):
			for search in (self._find_exact, self._find_prefixed):
				candidates = search(unit_name, ignore_case)
				if len(candidates) > 1 and not all(c.overloaded for c in candidates):
					raise Exception(f"Ambiguous unit: {unit_name} could be any of {[c.name + ' (' + c.unit_type + ')' for c in candidates]}")
				if candidates:
					return candidates

		return []

	def _find_by_id(self, uid:str):
		''' The unit whose ID is `uid`, or whose ID plus ":<prefix name>" is `uid`,
		ignoring case. None if there is no such unit.'''
		
		ids = {unit_.uid.casefold(): unit_ for unit_ in self.unit_list if unit_.uid is not None}
		
		wanted = uid.casefold()
		if wanted in ids:
			return copy.copy(ids[wanted])
		
		base_id, _, prefix_name = wanted.rpartition(":")
		unit_ = ids.get(base_id)
		if unit_ is not None and unit_.accepts_prefixes():
			for prefix in PREFIXES:
				if prefix_name in prefix.names:
					return unit_.with_prefix(prefix)
		
		return None
	
	def _resolve(self, unit_name:str, candidates:list, context_type:str=None):
		''' Picks one unit from `candidates` (all overloaded if more than one): by
		`context_type` first, then by `is_SI`. Warns when a choice was made.'''

		if len(candidates) == 1:
			return candidates[0]

		chosen, reason = None, None
		if context_type is not None:
			matching = [c for c in candidates if c.unit_type == context_type]
			if len(matching) == 1:
				chosen, reason = matching[0], f"matched the other unit's type ({context_type})"
		if chosen is None:
			si_units = [c for c in candidates if c.is_SI]
			if len(si_units) == 1:
				chosen, reason = si_units[0], "defaulted to the SI unit"
		if chosen is None:
			raise Exception(f"Ambiguous unit: {unit_name} could be any of {[c.name + ' (' + c.unit_type + ')' for c in candidates]}, and none could be chosen")

		if self.warn_on_ambiguity:
			options = ", ".join(f"{c.name} ({c.unit_type})" for c in candidates)
			print(f"{Fore.YELLOW}WARNING: Unit '{unit_name}' is ambiguous ({options}). Using {chosen.name} ({chosen.unit_type}): {reason}.{Style.RESET_ALL}")

		return chosen

	@staticmethod
	def _names_equal(a:str, b:str, ignore_case:bool) -> bool:
		return a.casefold() == b.casefold() if ignore_case else a == b
	
	def _find_exact(self, unit_name:str, ignore_case:bool) -> list:
		''' Units whose name or an alias is `unit_name`, with no prefix.'''
		
		return [copy.copy(unit_) for unit_ in self.unit_list
				if any(self._names_equal(name_, unit_name, ignore_case) for name_, _ in unit_.names())]
	
	def _find_prefixed(self, unit_name:str, ignore_case:bool) -> list:
		''' Units matching `unit_name` as a prefix plus a name that allows that kind of
		prefix. The prefix is always matched case-sensitively; `ignore_case` applies
		only to the name after it.

		When the string splits more than one way (ex: `dah` as deci-`Ah` or
		deca-`H`), only the readings with the shortest prefix, i.e. the longest unit
		name, are kept.'''

		found = {} # (unit index, prefix text) -> UnitDefinition, so one unit matched via two names counts once
		for prefix in PREFIXES:
			for mode, prefix_texts in ((PrefixMode.ABBREVIATED, prefix.symbols), (PrefixMode.EXPANDED, prefix.names)):
				for prefix_text in prefix_texts:
					if not unit_name.startswith(prefix_text) or len(unit_name) == len(prefix_text):
						continue
					base_name = unit_name[len(prefix_text):]
					for idx, unit_ in enumerate(self.unit_list):
						for name_, allowed in unit_.names():
							if (mode & allowed) and self._names_equal(name_, base_name, ignore_case):
								found.setdefault((idx, prefix_text), unit_.with_prefix(prefix))
		
		if not found:
			return []
		shortest = min(len(prefix_text) for _, prefix_text in found)
		return [unit_ for (_, prefix_text), unit_ in found.items() if len(prefix_text) == shortest]
	
	def convert(self, value:float, from_unit:str, to_unit:str):
		''' Converts `value` from `from_unit` to `to_unit`.

		An overloaded name (ex: `F`) is resolved using the other unit's type, so
		`F` -> `K` is Fahrenheit and `F` -> `uF` is farads. If both names are
		overloaded, the one unit type they share is used (`F` -> `C` is a
		temperature conversion). See `find_unit`.
		'''

		from_cands = self._find_candidates(from_unit)
		to_cands = self._find_candidates(to_unit)

		if not from_cands:
			raise Exception(f"Unrecognized unit type: {from_unit}")

		if not to_cands:
			raise Exception(f"Unrecognized unit type: {to_unit}")

		if len(from_cands) == 1:
			from_obj = from_cands[0]
			to_obj = self._resolve(to_unit, to_cands, from_obj.unit_type)
		elif len(to_cands) == 1:
			to_obj = to_cands[0]
			from_obj = self._resolve(from_unit, from_cands, to_obj.unit_type)
		else:
			shared = {c.unit_type for c in from_cands} & {c.unit_type for c in to_cands}
			context_type = shared.pop() if len(shared) == 1 else None
			from_obj = self._resolve(from_unit, from_cands, context_type)
			to_obj = self._resolve(to_unit, to_cands, context_type)

		if from_obj.unit_type != to_obj.unit_type:
			raise Exception(f"Incompatible units: cannot convert {from_unit} ({from_obj.unit_type}) to {to_unit} ({to_obj.unit_type})")
		
		si_val = from_obj.conversion_to_SI(value)
		return to_obj.conversion_from_SI(si_val)
