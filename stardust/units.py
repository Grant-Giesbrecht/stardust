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

	def __init__(self, unit_type:str, name:str, to_SI, from_SI, is_SI:bool=False, aliases:list=None, allow_prefixes:PrefixMode=PrefixMode.NONE):
		'''
		Args:
			unit_type (str): Group of mutually convertible units, ex: "distance".
			name (str): Primary name, ex: "m".
			to_SI, from_SI (callable): Conversions to and from the type's base unit.
			is_SI (bool): Is this the unit its type converts through.
			aliases (list): Other names for the unit. Each entry is either a string, which
				accepts no prefixes, or a tuple `(name, PrefixMode)`, ex: `("meter", UnitDefinition.EXPANDED_PREFIX)`.
			allow_prefixes (PrefixMode): Which prefixes the primary name accepts.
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

	def names(self):
		''' Returns every (name, PrefixMode) pair this unit matches, primary name first.'''
		return [(self.name, self.allow_prefixes)] + self.alias_prefixes

	def matches(self, name:str) -> bool:
		''' Does `name` match the primary name or an alias exactly (no prefix)?'''
		return name == self.name or name in self.aliases

	def with_prefix(self, prefix:Prefix, prefix_text:str, base_name:str):
		''' Returns a new UnitDefinition for this unit scaled by `prefix`.'''

		factor = prefix.factor
		to_SI = self.conversion_to_SI
		from_SI = self.conversion_from_SI
		return UnitDefinition(self.unit_type, prefix_text + base_name, lambda x: to_SI(x*factor), lambda x: from_SI(x)/factor)

ELEC_POTENTIAL = "elec-potential-dc"
ELEC_POTENTIAL_AC = "elec-potential-ac"
DISTANCE = "distance"
PRESSURE = "pressure"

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
	unit_list.append(UnitDefinition(DISTANCE, "in", lambda x: x*0.0254, lambda x: x*39.3701, aliases=["inch", "inches"]))
	unit_list.append(UnitDefinition(DISTANCE, "mil", lambda x: x*2.54e-5, lambda x: x/2.54e-5 ))
	
	# Pressure
	unit_list.append(UnitDefinition(PRESSURE, "Pa", lambda x: x, lambda x: x, True, aliases=[("pascal", EXPD), ("pascals", EXPD)], allow_prefixes=ABBR))
	unit_list.append(UnitDefinition(PRESSURE, "bar", lambda x: x*1e5, lambda x: x/1e5, aliases=[("bars", EXPD)], allow_prefixes=ABBR|EXPD)) # "bar" is both symbol and word: mbar, millibar
	unit_list.append(UnitDefinition(PRESSURE, "atm", lambda x: x*101325, lambda x: x/101325, aliases=["atmosphere", "atmospheres"]))
	unit_list.append(UnitDefinition(PRESSURE, "psi", lambda x: x*6894.757293168361, lambda x: x/6894.757293168361, aliases=["lbf/in2"], allow_prefixes=ABBR)) # kpsi
	unit_list.append(UnitDefinition(PRESSURE, "Torr", lambda x: x*(101325/760), lambda x: x/(101325 / 760), aliases=[("torr", EXPD)], allow_prefixes=ABBR)) # mTorr, millitorr
	unit_list.append(UnitDefinition(PRESSURE, "mmHg", lambda x: x*133.322387415, lambda x: x/133.322387415))
	
	return unit_list

class UnitConverter:
	
	def __init__(self):
		
		self.unit_list = []
		self.unit_list = make_units()
	
	def view_unit_list(self):
		
		for unit_ in self.unit_list:
			
			print(f"{Fore.GREEN}UNIT: {Fore.WHITE}{unit_.name}{Style.RESET_ALL}")
			print(f"{Fore.GREEN}    UNIT TYPE: {Fore.YELLOW}{unit_.unit_type}{Style.RESET_ALL}")
			for name_, mode_ in unit_.names():
				print(f"{Fore.GREEN}    NAME: {Fore.WHITE}{name_} {Fore.CYAN}(prefixes: {mode_.name}){Style.RESET_ALL}")

	def find_unit(self, unit_name:str):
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
		
		Returns:
			(UnitDefinition): The unit, or None if not found. Prefixed units are
				returned as a new, scaled UnitDefinition.
		
		Raises:
			Exception: If a stage finds more than one different unit.
		'''
		
		for ignore_case in (False, True):
			for search in (self._find_exact, self._find_prefixed):
				candidates = search(unit_name, ignore_case)
				if len(candidates) > 1:
					raise Exception(f"Ambiguous unit: {unit_name} could be any of {[c.name + ' (' + c.unit_type + ')' for c in candidates]}")
				if candidates:
					return candidates[0]
		
		return None
	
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
		only to the name after it.'''
		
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
		
		return list(found.values())
	
	def convert(self, value:float, from_unit:str, to_unit:str):
		
		from_obj = self.find_unit(from_unit)
		to_obj = self.find_unit(to_unit)
		
		if from_obj is None:
			raise Exception(f"Unrecognized unit type: {from_unit}")
		
		if to_obj is None:
			raise Exception(f"Unrecognized unit type: {to_unit}")
		
		if from_obj.unit_type != to_obj.unit_type:
			raise Exception(f"Incompatible units: cannot convert {from_unit} ({from_obj.unit_type}) to {to_unit} ({to_obj.unit_type})")
		
		si_val = from_obj.conversion_to_SI(value)
		return to_obj.conversion_from_SI(si_val)
