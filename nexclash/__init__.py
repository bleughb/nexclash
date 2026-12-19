"""nexclash package. SkoolKit is found the same way for every entry point (nexclash.py, selftest.py,
`python -m nexclash.<engine>`): installed, or an unpacked copy in C:\\skoolkit-10.2 or ~/skoolkit.
Dependencies: requirements.txt. SkoolKit 10.2 only: another version stops here, before any build or replay."""
import os as _os
import sys as _sys

try:
    import skoolkit  # noqa: F401
except ImportError:
    for _p in (r'C:\skoolkit-10.2', _os.path.expanduser('~/skoolkit')):
        if _os.path.isdir(_p) and _p not in _sys.path:
            _sys.path.insert(0, _p)
    try:
        import skoolkit  # noqa: F401
    except ImportError:
        skoolkit = None
    # still missing: modules that need it say so (build.rom48); records/views work without it

if skoolkit is not None and str(getattr(skoolkit, 'VERSION', '')).split('.')[:2] != ['10', '2']:
    raise SystemExit('nexclash needs SkoolKit 10.2, this Python has %s: pip install -r requirements.txt'
                     % getattr(skoolkit, 'VERSION', 'an unknown version'))

if _os.environ.get('NEXCLASH_INPUT_AUDIT'):          # selftest: declared inputs only (nexclash/inputaudit.py)
    from . import inputaudit as _inputaudit
    _inputaudit.install(_os.environ['NEXCLASH_INPUT_AUDIT'])
