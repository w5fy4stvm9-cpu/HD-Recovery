"""The board pane's file: what it places, what it refuses to place, and why."""
import json
import tempfile
import unittest
from pathlib import Path

import schematic as s

PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 40


class TestTheSidecar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.image = self.dir / 'board.png'
        self.image.write_bytes(PNG)
        self.side = self.dir / 'board.json'

    def tearDown(self):
        self.tmp.cleanup()

    def sidecar(self, payload):
        self.side.write_text(json.dumps(payload), encoding='utf-8')

    def test_a_point_inside_the_picture_is_kept(self):
        self.sidecar({'points': {'display': [0.42, 0.31]}})
        self.assertEqual({'display': [0.42, 0.31]}, s.load(self.image)['points'])

    def test_a_point_outside_the_picture_is_rejected_not_clamped(self):
        self.sidecar({'points': {'display': [1.4, 0.3]}})
        result = s.load(self.image)
        self.assertEqual({}, result['points'])
        self.assertEqual([{'part': 'display', 'why': 'out-of-picture'}], result['rejected'])

    def test_a_part_with_no_row_is_rejected(self):
        self.sidecar({'points': {'camera_bump': [0.1, 0.1]}})
        self.assertEqual([{'part': 'camera_bump', 'why': 'unknown-part'}],
                         s.load(self.image)['rejected'])

    def test_a_point_that_is_not_two_numbers_is_rejected(self):
        self.sidecar({'points': {'display': [0.2], 'battery': ['a', 'b']}})
        self.assertEqual([{'part': 'display', 'why': 'not-a-point'},
                          {'part': 'battery', 'why': 'not-a-point'}],
                         s.load(self.image)['rejected'])

    def test_a_picture_without_a_sidecar_loads_and_says_so(self):
        result = s.load(self.image)
        self.assertTrue(result['ok'])
        self.assertEqual('no-sidecar', result['note'])
        self.assertEqual({}, result['points'])

    def test_a_sidecar_that_is_not_json_is_named_as_such(self):
        self.side.write_text('{not json', encoding='utf-8')
        result = s.load(self.image)
        self.assertTrue(result['ok'])
        self.assertEqual('sidecar-unreadable', result['note'])

    def test_picking_the_sidecar_finds_the_picture_named_inside_it(self):
        self.sidecar({'image': 'board.png', 'points': {'display': [0.2, 0.2]}})
        result = s.load(self.side)
        self.assertTrue(result['ok'])
        self.assertEqual('board.png', result['name'])

    def test_a_sidecar_pointing_at_a_picture_that_is_not_there_says_so(self):
        self.sidecar({'image': 'gone.png', 'points': {}})
        self.assertEqual('image-not-found', s.load(self.side)['error'])

    def test_the_picture_travels_as_a_data_uri_with_its_own_type(self):
        result = s.load(self.image)
        self.assertTrue(result['image'].startswith('data:image/png;base64,'))

    def test_a_file_that_is_not_a_picture_is_refused(self):
        other = self.dir / 'board.txt'
        other.write_text('hello', encoding='utf-8')
        self.assertEqual('not-an-image', s.load(other)['error'])


class TestTheMarkers(unittest.TestCase):
    def test_a_placed_part_carries_its_spot_and_a_missing_one_does_not(self):
        rows = [{'part': 'display'}, {'part': 'sim'}]
        marks = s.markers(rows, {'display': [0.4, 0.5]})
        self.assertEqual({'part': 'display', 'x': 0.4, 'y': 0.5, 'placed': True}, marks[0])
        self.assertEqual({'part': 'sim', 'placed': False}, marks[1])

    def test_no_point_at_all_places_nothing(self):
        marks = s.markers([{'part': 'display'}], {})
        self.assertEqual([{'part': 'display', 'placed': False}], marks)


class TestTheClickedPositions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.image = self.dir / 'board.png'
        self.image.write_bytes(PNG)
        self.store = s.Store(self.dir / 'store.json')
        self.key = s.key('board.png', len(PNG))

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_point_on_the_edge_counts_and_one_outside_does_not(self):
        self.assertEqual([0.0, 1.0], s.point(0, 1))
        self.assertIsNone(s.point(1.0001, 0.5))
        self.assertIsNone(s.point('a', 0.5))

    def test_nothing_stored_reads_as_nothing_stored(self):
        self.assertIsNone(self.store.get(self.key))

    def test_a_clicked_point_comes_back_on_the_next_run(self):
        self.store.put(self.key, 'display', 0.4, 0.3)
        self.assertEqual({'display': [0.4, 0.3]}, self.store.get(self.key))

    def test_a_click_on_a_name_with_no_row_is_refused(self):
        self.assertIsNone(self.store.put(self.key, 'camera_bump', 0.4, 0.3))

    def test_a_click_outside_the_picture_is_refused(self):
        self.assertIsNone(self.store.put(self.key, 'display', 1.4, 0.3))

    def test_a_cleared_picture_stays_cleared_even_with_a_sidecar_beside_it(self):
        side = self.dir / 'board.json'
        side.write_text(json.dumps({'points': {'display': [0.1, 0.1]}}), encoding='utf-8')
        self.store.put(self.key, 'battery', 0.5, 0.5)
        self.store.clear(self.key)
        result = s.load(self.image, store=self.store)
        self.assertEqual({}, result['points'])
        self.assertEqual('clicked', result['source'])

    def test_clicked_positions_win_over_a_sidecar(self):
        side = self.dir / 'board.json'
        side.write_text(json.dumps({'points': {'display': [0.1, 0.1], 'battery': [0.2, 0.2]}}), encoding='utf-8')
        self.store.put(self.key, 'display', 0.7, 0.7)
        result = s.load(self.image, store=self.store)
        self.assertEqual({'display': [0.7, 0.7]}, result['points'])
        self.assertEqual('clicked', result['source'])

    def test_the_same_name_at_another_size_is_another_picture(self):
        self.store.put(self.key, 'display', 0.4, 0.3)
        other = s.key('board.png', len(PNG) + 10)
        self.assertNotEqual(self.key, other)
        self.assertIsNone(self.store.get(other))

    def test_the_sidecar_is_the_source_when_nothing_was_clicked(self):
        side = self.dir / 'board.json'
        side.write_text(json.dumps({'points': {'display': [0.1, 0.1]}}), encoding='utf-8')
        result = s.load(self.image, store=self.store)
        self.assertEqual('sidecar', result['source'])


if __name__ == '__main__':
    unittest.main()
