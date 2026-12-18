# Changelog

Notable changes to **stardust-tools**. This project follows
[Semantic Versioning](https://semver.org/).

Entries begin at 0.2.0; earlier releases predate this file.

## [Unreleased]

### Added

- **`write_tome_value`, `read_tome_value`** (formerly the private
  `_write_tome_value` / `_read_tome_value`) and **`require_tome_group`**, for
  writing into and reading part of a tome that is already open - e.g. appending a
  group to an existing file. `TYPE_ATTR` is public for code that creates nodes
  itself. See [Writing into an open file](docs/tome/python.md#writing-into-an-open-file).
- Additional units added to UnitConverter, as well as aliases for alternative unit
  names.
- **Scientific prefixes in `UnitConverter`**: each unit name and alias declares
  which prefixes it accepts (`PrefixMode.NONE`, `ABBREVIATED` as in `kV`, or
  `EXPANDED` as in `kilometer`), so prefixed units no longer need their own
  `UnitDefinition`. Aliases may be given as `(name, PrefixMode)` tuples. The full
  SI prefix table (quecto to quetta) is in `stardust.units.PREFIXES`.
- **New unit types in `UnitConverter`**: power (`W`, `dBm`, `dBW`, `hp`, `PS`,
  `BTU/h`), frequency (`Hz`, `rpm`, `rad/s`), temperature (`K`, `degC`, `degF`,
  `degR`; absolute temperatures only), time, current, resistance, capacitance,
  inductance, charge (`C`, `Ah`), energy, mass and angle, plus `yd`, `nmi`, `Å`,
  `AU`, `ly` and `pc` for length.
- **Area and volume in `UnitConverter`**: `m2`, `ft2`, `in2`, `yd2`, `mi2`,
  `acre`, `ha`; `m3`, `L`, `cc`, `ft3`, `in3`, `yd3`, `bbl`, US customary `gal`,
  `qt`, `pt`, `cup`, `fl oz`, `tbsp`, `tsp`, and imperial `imp gal`, `imp qt`,
  `imp pt`, `imp fl oz`. A new `UnitDefinition(..., prefix_power=n)` raises the
  prefix factor to a power, so `km2` is 1e6 m2 and `cm3` is 1e-6 m3.
- **Unit IDs**: every unit has a fixed, spelled-out `uid`, ex: `"distance:meter"`,
  with constants in `stardust.units.UNITS`. A prefixed unit appends the prefix
  name (`"distance:meter:kilo"`). `convert` and `find_unit` accept IDs, ignoring
  case. IDs are assigned by hand, so editing a unit's names never changes them.
- **Angular mils**: `mil_nato`, `mil_soviet` and `mil_swedish`. A bare `mil` is
  still the length unit.
- **Overloaded unit names**: `UnitDefinition(..., overloaded=True)` lets units of
  different types share a name, ex: `F` (farad / Fahrenheit) and `C` (coulomb /
  Celsius). `convert` picks the reading that matches the other unit's type, and
  otherwise the SI unit, then prints a warning;
  `UnitConverter(warn_on_ambiguity=False)` turns the warning off. `find_unit`
  takes an optional `context_type` for the same purpose.

### Changed

- **`UnitConverter`: `PA` is now peta-ampere, not pascal.** A case-sensitive
  prefixed reading has always beaten a case-insensitive exact one; adding `A`
  made `PA` such a reading. Use `Pa` or `pa`.
- When a prefixed name splits more than one way (ex: `dah`), the reading with the
  shortest prefix wins.
- `in` → `m` conversion now uses the exact factor (was rounded to `39.3701`).
- **`dict_to_tome` creates files with `libver="latest"`** (HDF5 superblock v3), so
  a tome can later be opened in SWMR mode to append a live recording. Files now
  need libhdf5 1.10+ to read, as the format specification already required; very
  old readers (libhdf5 1.8, including older MATLAB releases) cannot open them.

## [0.2.0]

### Fixed

- **`Packable.unpack` no longer discards data when a field is missing.**

  It previously abandoned the entire object on the first field it could not
  resolve, and returned normally — the caller got a partly populated object and
  no indication anything had gone wrong. Because population runs in manifest
  order (scalars, then nested objects, then lists, then dicts), a single missing
  scalar prevented every collection below it from loading at all.

  The practical effect was that **adding one field to a serialized class
  silently emptied every file written before that addition**. A file holding two
  data series loaded as an object with none, reported as success.

  `unpack` now keeps the value `__init__` gave a field when the data does not
  contain it, and carries on. Genuinely unusable values are recorded and also do
  not abort the load, so a partial recovery comes with an honest account of what
  was lost rather than silence.

  See [Unpacking behaviour](docs/serializer/unpacking.md) for the full rationale.

### Added

- **`UnpackReport`**, returned by `unpack` and stored as `obj.unpack_report`.
  Lists every absent field and every value that could not be used, with dotted
  paths through nested objects (`axes.Ax0.legend_on`). Falsey when the load was
  incomplete, so `if not obj.unpack(data):` reads naturally.
- **`unpack(data, strict=True)`**, which raises `UnpackError` when a load was
  incomplete. `UnpackError.report` carries the details. Note that strict mode
  still completes the load before raising — it is not a return to the old
  abort-early behaviour, which lost data.
- `tests/test_unpack_tolerance.py`, covering the above, including the exact
  shape of the original bug (a scalar declared ahead of a collection).
- `algorithm.closest_indices`: Function for translating a list of desired 
  targets into indices of available values in a larger list.

### Changed

- Adding a field to a serialized class is now **backward compatible by
  default**. Files written before the field existed continue to load; the new
  field takes its default and is listed in the report. This is the property a
  long-lived file format needs, and it did not hold before.

### Upgrading from 0.1.0

No API changes are required. `unpack` still accepts the same arguments and can
still be called for its side effects; it now also returns a report.

Behaviour differs only where 0.1.0 was losing data:

| Data | 0.1.0 | 0.2.0 |
|---|---|---|
| Complete | loads fully, returns `None` | loads fully, returns a report where `ok` is true |
| Missing a field | **stops there**, later fields and all collections left empty, returns `None` | field keeps its default, load completes, report lists it |
| Missing a field, `strict=True` | n/a | load completes, then raises `UnpackError` |

If your code depended on a partly populated object after a failed unpack, it was
depending on data loss. Use `strict=True` to turn incomplete loads into errors.
