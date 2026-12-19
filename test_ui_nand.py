"""The matrix's legend and its cells say the same thing.

The legend under the table shows a dash for "неизвестно", and every cell no source states was
drawn empty: the same state, two drawings, and the empty one is indistinguishable from a column
the page failed to fill. This is the ratchet: a cell with no code takes the legend's own symbol.
"""
import re
import unittest

import core as c


def page():
    return (c.BASE / 'ui.html').read_text(encoding='utf-8')


def function(html, name):
    start = html.find('function ' + name + '(')
    if start < 0:
        return ''
    depth, index = 0, html.find('{', start)
    for position in range(index, len(html)):
        if html[position] == '{':
            depth += 1
        elif html[position] == '}':
            depth -= 1
            if depth == 0:
                return html[start:position + 1]
    return html[start:]


class TestUnknownCells(unittest.TestCase):
    def test_a_cell_no_source_states_draws_the_legend_symbol(self):
        body = function(page(), 'nmRenderBody')
        self.assertIn('if(code)td.append(nmCell(code))', body)
        self.assertRegex(body, r"else\{[^}]*dash\.textContent='—'",
                         'a cell with no code must draw the dash the legend promises, not nothing')
        self.assertIn("dash.title=T('неизвестно')", body)

    def test_the_legend_draws_the_same_symbol(self):
        legend = function(page(), 'nmLegend')
        self.assertIn("dash.textContent='—'", legend)
        self.assertIn("T('неизвестно')", legend)


if __name__ == '__main__':
    unittest.main()
