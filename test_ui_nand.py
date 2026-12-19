"""The matrix's legend and its cells say the same thing.

The legend under the table shows a dash for "неизвестно", and every cell no source states was
drawn empty: the same state, two drawings, and the empty one is indistinguishable from a column
the page failed to fill. This is the ratchet: a cell with no code takes the legend's own symbol.
"""
import json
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


class TestTheDetailPanel(unittest.TestCase):
    """A row opens its own answer, and every column it has a mark for is named there.

    The header row can scroll away from a column, so the detail repeats the families by name:
    the ones the row fits, the ones it reads only, the ones it is not compatible with, and the
    ones no source states. A family left out of the detail is the same loss as a column with no
    header, so the four states are the four buckets and every family falls in exactly one.
    """

    def test_a_row_can_be_opened(self):
        body = function(page(), 'nmRenderBody')
        self.assertIn('tr.onclick=()=>nmShowDetail(row,generations,tr)', body)
        self.assertIn("tr.onkeydown=", body)
        self.assertIn('tr.tabIndex=0', body)

    def test_the_detail_covers_every_state_a_cell_can_be_in(self):
        detail = function(page(), 'nmShowDetail')
        for state in ("'rf'", "'r'", "'x'", "''"):
            self.assertIn(state, detail, state)
        self.assertIn("generations.filter(generation=>((row.gen||{})[generation.id]||'')===code)", detail,
                      'the detail must walk the columns the table draws, not a list of its own')
        self.assertIn('generation.devices', detail, 'a family is named, not just labelled')

    def test_every_code_in_the_sheet_is_one_the_page_knows(self):
        data = json.loads((c.BASE / 'data' / 'nand_matrix.json').read_text(encoding='utf-8'))
        pairs = set(re.findall(r'(\w+):\[\d,\d\]', page()))
        self.assertEqual(pairs, {'rf', 'r', 'x'})
        codes = {code for row in data['rows'] for code in (row.get('gen') or {}).values()}
        self.assertEqual(codes - pairs, set(), 'a code the sheet carries and the page cannot draw')

    def test_every_column_can_be_named(self):
        data = json.loads((c.BASE / 'data' / 'nand_matrix.json').read_text(encoding='utf-8'))
        unnamed = [g['id'] for g in data['generations'] if not (g.get('label') or g.get('devices'))]
        self.assertEqual(unnamed, [], 'a column with no name cannot be named in the detail either')
