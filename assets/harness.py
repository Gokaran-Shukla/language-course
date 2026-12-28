"""Test harness for the course's auto-graded Python exercises (used in the browser and by tools/check.py).

Every check records a result line; nothing raises, so all checks run and you see every failure.
"""
_RESULTS = []


def _record(ok, label, msg=""):
    _RESULTS.append({"ok": bool(ok), "label": str(label), "msg": "" if ok else str(msg)})
    return bool(ok)


def check(cond, label, msg="the condition is False"):
    """check(expression, 'description')"""
    try:
        return _record(bool(cond), label, msg)
    except Exception as e:  # e.g. an ambiguous truth value of an array
        return _record(False, label, f"{type(e).__name__}: {e}")


def _flat(x):
    return [y for v in x for y in _flat(v)] if isinstance(x, (list, tuple)) else [x]


def check_close(actual, expected, label, tol=1e-7):
    """Numbers or (nested) lists of numbers equal within tol (absolute)."""
    try:
        a, b = _flat(actual), _flat(expected)
        ok = len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))
        return _record(ok, label, "" if ok else f"got {repr(actual)[:200]}, expected {repr(expected)[:200]}")
    except Exception as e:
        return _record(False, label, f"{type(e).__name__}: {e}")


def check_raises(fn, exc, label):
    try:
        fn()
    except exc:
        return _record(True, label)
    except Exception as e:
        return _record(False, label, f"raised {type(e).__name__} instead of {exc.__name__}")
    return _record(False, label, f"did not raise {exc.__name__}")


def _results():
    return list(_RESULTS)
