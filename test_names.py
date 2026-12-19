"""No name is used before it exists.

`extensions.verified_latest_sums` built a URL from `repo`, a name that function never had, and
every engine download died on it while every test passed because the tests patched that function
out. The same shape turned up twice more: a diagnostics action called `extensions.` in a module
that imports it as `x`, and the panic dialog read a path variable that was bound three lines
below it.

This module is the ratchet: it walks every scope in every shipped module and fails on a name that
is referenced as a global but exists neither at module level nor among the builtins. It cannot see
a name that exists at module level with the wrong value, but it catches the class that reached a
technician as "name 'repo' is not defined".
"""
import builtins
import pathlib
import symtable
import unittest

BUILTINS = set(dir(builtins))
# A module's own file path is a global the import machinery binds, not one the module defines.
ALLOWED = {'__file__', '__name__', '__doc__', '__package__', '__spec__', '__loader__', '__builtins__'}


def undefined(path):
    try:
        top = symtable.symtable(path.read_text(encoding='utf-8'), str(path), 'exec')
    except SyntaxError:
        return []
    module = {symbol.get_name() for symbol in top.get_symbols()} | ALLOWED
    found = []

    def walk(table):
        for child in table.get_children():
            if child.get_type() in ('function', 'class'):
                for symbol in child.get_symbols():
                    name = symbol.get_name()
                    if symbol.is_global() and symbol.is_referenced() and name not in module and name not in BUILTINS:
                        found.append((path.name, child.get_name(), name, child.get_lineno()))
            walk(child)

    walk(top)
    return found


class TestEveryNameExists(unittest.TestCase):
    def test_no_module_uses_a_name_it_does_not_have(self):
        root = pathlib.Path(__file__).resolve().parent
        offenders = []
        for path in sorted(root.glob('*.py')):
            offenders.extend(undefined(path))
        self.assertEqual(offenders, [], f'names used but never bound: {offenders}')


if __name__ == '__main__':
    unittest.main()
