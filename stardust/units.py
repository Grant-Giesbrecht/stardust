import numpy as np
from colorama import Fore, Style
import copy
import enum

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

	def __init__(self, unit_type:str, name:str, to_SI, from_SI, is_SI:bool=False, aliases:list=None, allow_prefixes:PrefixMode=PrefixMode.NONE, overloaded:bool=False, prefix_power:int=1):
		'''
		Args:
			unit_type (str): Group of mutually convertible units, ex: "distance".
			name (str): Primary name, ex: "m".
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
		'''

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

	def names(self):
		''' Returns every (name, PrefixMode) pair this unit matches, primary name first.'''
		return [(self.name, self.allow_prefixes)] + self.alias_prefixes

	def matches(self, name:str) -> bool:
		''' Does `name` match the primary name or an alias exactly (no prefix)?'''
		return name == self.name or name in self.aliases

	def with_prefix(self, prefix:Prefix, prefix_text:str, base_name:str):
		''' Returns a new UnitDefinition for this unit scaled by `prefix`.'''

		factor = prefix.factor ** self.prefix_power
		to_SI = self.conversion_to_SI
		from_SI = self.conversion_from_SI
		return UnitDefinition(self.unit_type, prefix_text + base_name, lambda x: to_SI(x*factor), lambda x: from_SI(x)/factor, overloaded=self.overloaded, prefix_power=self.prefix_power)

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

def make_units():
	unit_list = []

	ABBR = PrefixMode.ABBREVIATED
	EXPD = PrefixMode.EXPANDED

	# Electric potential, DC
	unit_list.append(UnitDefinition(ELEC_POTENTIAL, "V", lambda x: x, lambda x: x, True, aliases=[("volt", EXPD), ("volts", EXPD)], allow_prefixes=ABBR))

	# Electric potential, AC
	#
	# WARNING: the Vpp <-> Vrms factor below is 2*sqrt(2), which is correct ONLY FOR A SINE WAVE.
	# A square wave is 2x, a pulse depends on its duty cycle, and noise has no fixed relationship
	# at all. Do not reuse this factor for an arbitrary signal: peak-to-peak and RMS are really
	# measurement conventions on the same unit (volts) rather than two units, and converting
	# between them needs to know the waveform. See docs/units_design.md section 3.2(f).
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "Vrms", lambda x: x, lambda x: x, True, allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "Vpp", lambda x: x/1.4142135623730951/2, lambda x: x*1.4142135623730951*2, allow_prefixes=ABBR)) # 1.41... = sqrt(2)
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "dBu", lambda x: dB_to_lin(x)*0.7745966692414834, lambda x: lin_to_dB(x/0.7745966692414834) )) # 0.7745 = sqrt(0.6)
	unit_list.append(UnitDefinition(ELEC_POTENTIAL_AC, "dBV", lambda x: dB_to_lin(x), lambda x: lin_to_dB(x) ))
	
	# Length
	unit_list.append(UnitDefinition(DISTANCE, "m", lambda x: x, lambda x: x, True, aliases=[("meter", EXPD), ("meters", EXPD), ("metre", EXPD), ("metres", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(DISTANCE, "mi", lambda x: x*1609.344, lambda x: x/1609.344, aliases=["mile", "miles"]))
	unit_list.append(UnitDefinition(DISTANCE, "ft", lambda x: x*0.3048, lambda x: x/0.3048, aliases=["foot", "feet"]))
	unit_list.append(UnitDefinition(DISTANCE, "in", lambda x: x*0.0254, lambda x: x/0.0254, aliases=["inch", "inches"]))
	unit_list.append(UnitDefinition(DISTANCE, "mil", lambda x: x*2.54e-5, lambda x: x/2.54e-5 ))
	unit_list.append(UnitDefinition(DISTANCE, "yd", lambda x: x*0.9144, lambda x: x/0.9144, aliases=["yard", "yards"]))
	unit_list.append(UnitDefinition(DISTANCE, "nmi", lambda x: x*1852, lambda x: x/1852, aliases=["nautical mile", "nautical miles"]))
	unit_list.append(UnitDefinition(DISTANCE, "Å", lambda x: x*1e-10, lambda x: x/1e-10, aliases=["Å", "angstrom", "angstroms"])) # Latin A-ring, then the Angstrom sign
	unit_list.append(UnitDefinition(DISTANCE, "AU", lambda x: x*149597870700, lambda x: x/149597870700, aliases=["au", "astronomical unit", "astronomical units"])) # exact, IAU 2012
	unit_list.append(UnitDefinition(DISTANCE, "ly", lambda x: x*9460730472580800, lambda x: x/9460730472580800, aliases=["light-year", "light-years", "lightyear", "lightyears"])) # Julian year
	unit_list.append(UnitDefinition(DISTANCE, "pc", lambda x: x*3.0856775814913673e16, lambda x: x/3.0856775814913673e16, aliases=[("parsec", EXPD), ("parsecs", EXPD)], allow_prefixes=ABBR)) # kpc, Mpc
	
	# Pressure
	unit_list.append(UnitDefinition(PRESSURE, "Pa", lambda x: x, lambda x: x, True, aliases=[("pascal", EXPD), ("pascals", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(PRESSURE, "bar", lambda x: x*1e5, lambda x: x/1e5, aliases=[("bars", EXPD)], allow_prefixes=ABBR|EXPD)) # "bar" is both symbol and word: mbar, millibar
	unit_list.append(UnitDefinition(PRESSURE, "atm", lambda x: x*101325, lambda x: x/101325, aliases=["atmosphere", "atmospheres"]))
	unit_list.append(UnitDefinition(PRESSURE, "psi", lambda x: x*6894.757293168361, lambda x: x/6894.757293168361, aliases=["lbf/in2"], allow_prefixes=ABBR)) # kpsi
	unit_list.append(UnitDefinition(PRESSURE, "Torr", lambda x: x*(101325/760), lambda x: x/(101325 / 760), aliases=[("torr", EXPD)], allow_prefixes=ABBR)) # mTorr, millitorr
	unit_list.append(UnitDefinition(PRESSURE, "mmHg", lambda x: x*133.322387415, lambda x: x/133.322387415))
	
	# Power
	unit_list.append(UnitDefinition(POWER, "W", lambda x: x, lambda x: x, True, aliases=[("watt", EXPD), ("watts", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(POWER, "dBm", lambda x: dB_to_lin(x, use10=True)*1e-3, lambda x: lin_to_dB(x/1e-3, use10=True)))
	unit_list.append(UnitDefinition(POWER, "dBW", lambda x: dB_to_lin(x, use10=True), lambda x: lin_to_dB(x, use10=True)))
	unit_list.append(UnitDefinition(POWER, "hp", lambda x: x*745.6998715822702, lambda x: x/745.6998715822702, aliases=["horsepower"])) # mechanical (imperial) horsepower
	unit_list.append(UnitDefinition(POWER, "PS", lambda x: x*735.49875, lambda x: x/735.49875, aliases=["pferdestarke", "Pferdestärke", "pferdestärke", "metric horsepower"])) # metric horsepower: 75 kgf·m/s
	unit_list.append(UnitDefinition(POWER, "BTU/h", lambda x: x*0.29307107017222, lambda x: x/0.29307107017222, aliases=["BTU/hr"])) # International Table BTU

	# Frequency
	unit_list.append(UnitDefinition(FREQUENCY, "Hz", lambda x: x, lambda x: x, True, aliases=[("hertz", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(FREQUENCY, "rpm", lambda x: x/60, lambda x: x*60, aliases=["RPM"]))
	# Angular frequency is kept with frequency for convenience: 1 Hz = 2*pi rad/s.
	unit_list.append(UnitDefinition(FREQUENCY, "rad/s", lambda x: x/(2*np.pi), lambda x: x*(2*np.pi)))

	# Temperature
	#
	# These convert ABSOLUTE temperatures. Celsius and Fahrenheit have an offset, so a temperature
	# DIFFERENCE (ex: "a rise of 10 degC") converts differently (10 degC rise = 18 degF rise, not
	# 50 degF). Differences are not supported yet. The offset is also why degC and degF take no
	# prefixes: `with_prefix` would scale the offset along with the value.
	#
	# "C" and "F" are accepted because the degree sign is hard to type. They collide with coulombs
	# and farads, so all four are marked `overloaded`; see UnitDefinition.
	unit_list.append(UnitDefinition(TEMPERATURE, "K", lambda x: x, lambda x: x, True, aliases=[("kelvin", EXPD)], allow_prefixes=ABBR)) # mK, millikelvin
	unit_list.append(UnitDefinition(TEMPERATURE, "degC", lambda x: x+273.15, lambda x: x-273.15, aliases=["°C", "℃", "C", "celsius", "Celsius"], overloaded=True))
	unit_list.append(UnitDefinition(TEMPERATURE, "degF", lambda x: (x-32)*5/9+273.15, lambda x: (x-273.15)*9/5+32, aliases=["°F", "℉", "F", "fahrenheit", "Fahrenheit"], overloaded=True))
	unit_list.append(UnitDefinition(TEMPERATURE, "degR", lambda x: x*5/9, lambda x: x*9/5, aliases=["°R", "rankine", "Rankine"]))

	# Time
	unit_list.append(UnitDefinition(TIME, "s", lambda x: x, lambda x: x, True, aliases=[("sec", ABBR), ("second", EXPD), ("seconds", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(TIME, "min", lambda x: x*60, lambda x: x/60, aliases=["minute", "minutes"])) # exact match beats milli-"in"
	unit_list.append(UnitDefinition(TIME, "h", lambda x: x*3600, lambda x: x/3600, aliases=["hr", "hour", "hours"]))
	unit_list.append(UnitDefinition(TIME, "day", lambda x: x*86400, lambda x: x/86400, aliases=["days"]))
	unit_list.append(UnitDefinition(TIME, "week", lambda x: x*604800, lambda x: x/604800, aliases=["wk", "weeks"]))
	unit_list.append(UnitDefinition(TIME, "yr", lambda x: x*31557600, lambda x: x/31557600, aliases=["year", "years"], allow_prefixes=ABBR)) # Julian year (365.25 d); kyr, Myr, Gyr

	# Electric current
	unit_list.append(UnitDefinition(CURRENT, "A", lambda x: x, lambda x: x, True, aliases=[("amp", EXPD), ("amps", EXPD), ("ampere", EXPD), ("amperes", EXPD)], allow_prefixes=ABBR))

	# Resistance
	unit_list.append(UnitDefinition(RESISTANCE, "Ω", lambda x: x, lambda x: x, True, aliases=[("Ω", ABBR), ("ohm", ABBR|EXPD), ("ohms", EXPD)], allow_prefixes=ABBR)) # Greek omega, then the ohm sign; kohm, kiloohm

	# Capacitance
	unit_list.append(UnitDefinition(CAPACITANCE, "F", lambda x: x, lambda x: x, True, aliases=[("farad", EXPD), ("farads", EXPD)], allow_prefixes=ABBR, overloaded=True)) # "F" is also Fahrenheit

	# Inductance
	unit_list.append(UnitDefinition(INDUCTANCE, "H", lambda x: x, lambda x: x, True, aliases=[("henry", EXPD), ("henries", EXPD), ("henrys", EXPD)], allow_prefixes=ABBR))

	# Electric charge
	unit_list.append(UnitDefinition(CHARGE, "C", lambda x: x, lambda x: x, True, aliases=[("coulomb", EXPD), ("coulombs", EXPD)], allow_prefixes=ABBR, overloaded=True)) # "C" is also Celsius
	unit_list.append(UnitDefinition(CHARGE, "Ah", lambda x: x*3600, lambda x: x/3600, aliases=["amp-hour", "amp-hours"], allow_prefixes=ABBR)) # mAh

	# Energy
	unit_list.append(UnitDefinition(ENERGY, "J", lambda x: x, lambda x: x, True, aliases=[("joule", EXPD), ("joules", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(ENERGY, "eV", lambda x: x*1.602176634e-19, lambda x: x/1.602176634e-19, aliases=[("electronvolt", EXPD), ("electronvolts", EXPD)], allow_prefixes=ABBR)) # exact since 2019 SI
	unit_list.append(UnitDefinition(ENERGY, "Wh", lambda x: x*3600, lambda x: x/3600, aliases=[("watt-hour", EXPD), ("watt-hours", EXPD)], allow_prefixes=ABBR)) # kWh
	unit_list.append(UnitDefinition(ENERGY, "cal", lambda x: x*4.184, lambda x: x/4.184, aliases=[("calorie", EXPD), ("calories", EXPD)], allow_prefixes=ABBR)) # thermochemical calorie; kcal
	unit_list.append(UnitDefinition(ENERGY, "BTU", lambda x: x*1055.05585262, lambda x: x/1055.05585262, aliases=["Btu"])) # International Table BTU

	# Mass
	# The SI unit is the kilogram, so `kg` is listed on its own as the base. `g` takes the prefixes;
	# "kg" still finds the `kg` entry because an exact name wins over a prefixed reading.
	unit_list.append(UnitDefinition(MASS, "kg", lambda x: x, lambda x: x, True, aliases=["kilogram", "kilograms"]))
	unit_list.append(UnitDefinition(MASS, "g", lambda x: x*1e-3, lambda x: x/1e-3, aliases=[("gram", EXPD), ("grams", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(MASS, "lb", lambda x: x*0.45359237, lambda x: x/0.45359237, aliases=["lbs", "pound", "pounds"]))
	unit_list.append(UnitDefinition(MASS, "oz", lambda x: x*0.028349523125, lambda x: x/0.028349523125, aliases=["ounce", "ounces"])) # avoirdupois

	# Angle
	unit_list.append(UnitDefinition(ANGLE, "rad", lambda x: x, lambda x: x, True, aliases=[("radian", EXPD), ("radians", EXPD)], allow_prefixes=ABBR)) # mrad
	unit_list.append(UnitDefinition(ANGLE, "deg", lambda x: x*np.pi/180, lambda x: x*180/np.pi, aliases=["°", "degree", "degrees"]))
	unit_list.append(UnitDefinition(ANGLE, "arcmin", lambda x: x*np.pi/10800, lambda x: x*10800/np.pi, aliases=["arcminute", "arcminutes"]))
	unit_list.append(UnitDefinition(ANGLE, "arcsec", lambda x: x*np.pi/648000, lambda x: x*648000/np.pi, aliases=[("arcsecond", EXPD), ("arcseconds", EXPD)], allow_prefixes=ABBR)) # marcsec, milliarcsecond
	unit_list.append(UnitDefinition(ANGLE, "grad", lambda x: x*np.pi/200, lambda x: x*200/np.pi, aliases=["gon", "gradian", "gradians"]))

	# Area
	# Prefixes apply before the exponent (km2 = 1e6 m2), hence prefix_power=2.
	unit_list.append(UnitDefinition(AREA, "m2", lambda x: x, lambda x: x, True, aliases=[("m^2", ABBR), ("m²", ABBR), "square meter", "square meters", "square metre", "square metres", "sq m"], allow_prefixes=ABBR, prefix_power=2)) # km2, cm^2, mm²
	unit_list.append(UnitDefinition(AREA, "ft2", lambda x: x*0.09290304, lambda x: x/0.09290304, aliases=["ft^2", "ft²", "sqft", "sq ft", "square foot", "square feet"]))
	unit_list.append(UnitDefinition(AREA, "in2", lambda x: x*6.4516e-4, lambda x: x/6.4516e-4, aliases=["in^2", "in²", "sqin", "sq in", "square inch", "square inches"]))
	unit_list.append(UnitDefinition(AREA, "yd2", lambda x: x*0.83612736, lambda x: x/0.83612736, aliases=["yd^2", "yd²", "sq yd", "square yard", "square yards"]))
	unit_list.append(UnitDefinition(AREA, "mi2", lambda x: x*2589988.110336, lambda x: x/2589988.110336, aliases=["mi^2", "mi²", "sq mi", "square mile", "square miles"]))
	unit_list.append(UnitDefinition(AREA, "acre", lambda x: x*4046.8564224, lambda x: x/4046.8564224, aliases=["acres", "ac"])) # international acre
	unit_list.append(UnitDefinition(AREA, "ha", lambda x: x*1e4, lambda x: x/1e4, aliases=["hectare", "hectares"])) # exact name beats hecto-"a"

	# Volume
	# US customary is the default for gal/qt/pt/cup/fl oz; imperial variants carry an "imp" name.
	unit_list.append(UnitDefinition(VOLUME, "m3", lambda x: x, lambda x: x, True, aliases=[("m^3", ABBR), ("m³", ABBR), "cubic meter", "cubic meters", "cubic metre", "cubic metres"], allow_prefixes=ABBR, prefix_power=3)) # cm3, mm^3
	unit_list.append(UnitDefinition(VOLUME, "L", lambda x: x*1e-3, lambda x: x/1e-3, aliases=[("l", ABBR), ("liter", EXPD), ("liters", EXPD), ("litre", EXPD), ("litres", EXPD)], allow_prefixes=ABBR)) # mL, ml, milliliter
	unit_list.append(UnitDefinition(VOLUME, "cc", lambda x: x*1e-6, lambda x: x/1e-6)) # = cm3
	unit_list.append(UnitDefinition(VOLUME, "ft3", lambda x: x*0.028316846592, lambda x: x/0.028316846592, aliases=["ft^3", "ft³", "cuft", "cu ft", "cubic foot", "cubic feet"]))
	unit_list.append(UnitDefinition(VOLUME, "in3", lambda x: x*1.6387064e-5, lambda x: x/1.6387064e-5, aliases=["in^3", "in³", "cuin", "cu in", "cubic inch", "cubic inches"]))
	unit_list.append(UnitDefinition(VOLUME, "yd3", lambda x: x*0.764554857984, lambda x: x/0.764554857984, aliases=["yd^3", "yd³", "cu yd", "cubic yard", "cubic yards"]))
	unit_list.append(UnitDefinition(VOLUME, "gal", lambda x: x*3.785411784e-3, lambda x: x/3.785411784e-3, aliases=["gallon", "gallons", "US gal", "gal_US"]))
	unit_list.append(UnitDefinition(VOLUME, "qt", lambda x: x*9.46352946e-4, lambda x: x/9.46352946e-4, aliases=["quart", "quarts", "US qt", "qt_US"])) # US liquid quart
	unit_list.append(UnitDefinition(VOLUME, "pt", lambda x: x*4.73176473e-4, lambda x: x/4.73176473e-4, aliases=["pint", "pints", "US pt", "pt_US"])) # US liquid pint
	unit_list.append(UnitDefinition(VOLUME, "cup", lambda x: x*2.365882365e-4, lambda x: x/2.365882365e-4, aliases=["cups"])) # US customary cup (1/2 pint)
	unit_list.append(UnitDefinition(VOLUME, "fl oz", lambda x: x*2.95735295625e-5, lambda x: x/2.95735295625e-5, aliases=["floz", "fluid ounce", "fluid ounces", "US fl oz", "floz_US"]))
	unit_list.append(UnitDefinition(VOLUME, "tbsp", lambda x: x*1.478676478125e-5, lambda x: x/1.478676478125e-5, aliases=["tablespoon", "tablespoons"])) # US
	unit_list.append(UnitDefinition(VOLUME, "tsp", lambda x: x*4.92892159375e-6, lambda x: x/4.92892159375e-6, aliases=["teaspoon", "teaspoons"])) # US
	unit_list.append(UnitDefinition(VOLUME, "bbl", lambda x: x*0.158987294928, lambda x: x/0.158987294928, aliases=["barrel", "barrels"])) # oil barrel, 42 US gal
	unit_list.append(UnitDefinition(VOLUME, "imp gal", lambda x: x*4.54609e-3, lambda x: x/4.54609e-3, aliases=["gal_imp", "UK gal", "imperial gallon", "imperial gallons"]))
	unit_list.append(UnitDefinition(VOLUME, "imp qt", lambda x: x*1.1365225e-3, lambda x: x/1.1365225e-3, aliases=["qt_imp", "UK qt", "imperial quart", "imperial quarts"]))
	unit_list.append(UnitDefinition(VOLUME, "imp pt", lambda x: x*5.6826125e-4, lambda x: x/5.6826125e-4, aliases=["pt_imp", "UK pt", "imperial pint", "imperial pints"]))
	unit_list.append(UnitDefinition(VOLUME, "imp fl oz", lambda x: x*2.84130625e-5, lambda x: x/2.84130625e-5, aliases=["floz_imp", "UK fl oz", "imperial fluid ounce", "imperial fluid ounces"]))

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
		
		for unit_ in self.unit_list:
			
			print(f"{Fore.GREEN}UNIT: {Fore.WHITE}{unit_.name}{Style.RESET_ALL}")
			print(f"{Fore.GREEN}    UNIT TYPE: {Fore.YELLOW}{unit_.unit_type}{Style.RESET_ALL}")
			for name_, mode_ in unit_.names():
				print(f"{Fore.GREEN}    NAME: {Fore.WHITE}{name_} {Fore.CYAN}(prefixes: {mode_.name}){Style.RESET_ALL}")

	def find_unit(self, unit_name:str, context_type:str=None):
		''' Looks up a unit by name, including scientific prefixes the unit allows.
		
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
		anything. Raises if that is several units not all marked `overloaded`.'''

		for ignore_case in (False, True):
			for search in (self._find_exact, self._find_prefixed):
				candidates = search(unit_name, ignore_case)
				if len(candidates) > 1 and not all(c.overloaded for c in candidates):
					raise Exception(f"Ambiguous unit: {unit_name} could be any of {[c.name + ' (' + c.unit_type + ')' for c in candidates]}")
				if candidates:
					return candidates

		return []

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
								found.setdefault((idx, prefix_text), unit_.with_prefix(prefix, prefix_text, name_))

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
