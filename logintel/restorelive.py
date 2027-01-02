"""The restore log, read while the engine is still writing it.

The app already writes the log itself (core.launch_restore) and already tails it in
app._run_restore. This module is the reading of that same file while it grows, so the panel
can say where the restore is now instead of where it ended.

Three rules, and each one exists because the alternative is a panel that lies:

  * every line the panel shows about the log is a claim from `claim.py`, with the log line
    number it came from. There is no place in this module that prints log text directly.
  * the reader says when it is behind. A file that grows faster than the reading is a real
    state during a restore (the engine writes in bursts), and a panel showing old lines as
    if they were current is worse than one that says it has not caught up. When the reader
    falls further behind than LIMIT it jumps to the last WINDOW bytes, keeps the count of
    what it skipped, and marks the card `windowed` - so the reading is over a window and the
    card says so.
  * nothing here stops, pauses or signals the restore. It reads a file.

What a card carries: the claims (readings, links, hypotheses), the counts of each, and the
reader's own state (state, path, size, offset, lag, dropped, windowed, read_at). The state is
the program's own fact about itself, like "not read" in the forensic report; it is not a
claim about the log, so it is not dressed as one.
"""
import time
from pathlib import Path

import logcheck
from . import claim as C
from . import links as L

# How far the reader may fall behind before it jumps to the end of the file and says so.
LIMIT = 512 * 1024
# What it keeps when it does. Large enough to hold a whole restore on any phone we support.
WINDOW = 384 * 1024
# The most lines it keeps in memory; older lines fall off the front, and that is recorded.
MAX_LINES = 6000

# The sentence a hypothesis carries as what would kill it, for a row whose own step is the
# thing to do. One sentence for every row, because it is a property of a step, not of a fault.
KILLS_KEY = 'Отменит: журнал проходит этот шаг без ошибки.'

LIVE = 'live'
BEHIND = 'behind'
MISSING = 'missing'
EMPTY = 'empty'
STARTING = 'starting'
STOPPED = 'stopped'


class Live:
    """One growing file, read from where it was left off, with the claims it supports."""

    def __init__(self, path, board=None, domain='restore'):
        self.path = Path(path)
        self.board = str(board or '') or None
        self.domain = domain
        self.offset = 0
        self.carry = ''
        # Lines that fell off the front of the buffer, so a line number stays the line's number
        # in the file and not its place in what happens to be in memory.
        self.line_offset = 0
        self.lines = []
        self.size = 0
        self.lag = 0
        self.dropped = 0
        self.windowed = False
        self.restarted = False
        self.state = STARTING
        self.read_at = ''
        self._card = None
        self._text = ''

    # ---- reading the file --------------------------------------------------

    def tick(self):
        """Read what is new, then answer with the card. Cheap when nothing was written."""
        try:
            self.size = self.path.stat().st_size
        except OSError:
            self.state = MISSING
            self._card = self._build([])
            return self._card
        if self.size == 0:
            self.state = EMPTY
            self._card = self._build([])
            return self._card
        if self.size < self.offset:
            # The engine started a new log under the same name, or the file was truncated.
            # Reading the old bytes as if they were this run's would be the worst answer.
            self.offset, self.carry, self.lines = 0, '', []
            self.line_offset = 0
            self.dropped, self.windowed, self.restarted = 0, False, True
        changed = self._read()
        if not changed and self._card is not None:
            self._card = dict(self._card)
            self._card.update(self._freshness())
            return self._card
        self._card = self._build(self._claims())
        return self._card

    def _read(self):
        behind = self.size - self.offset
        if behind > LIMIT:
            skip = self.size - WINDOW - self.offset
            if skip > 0:
                skipped = b''
                try:
                    with self.path.open('rb') as handle:
                        handle.seek(self.offset)
                        skipped = handle.read(skip)
                except OSError:
                    skipped = b''
                self.offset += skip
                self.dropped += skip
                self.windowed = True
                self.line_offset += skipped.count(b'\n')
                self.lines = []
                self.carry = ''
        try:
            with self.path.open('rb') as handle:
                handle.seek(self.offset)
                blob = handle.read(WINDOW)
        except OSError:
            self.state = MISSING
            return False
        if not blob:
            self.lag = self.size - self.offset
            return False
        self.offset += len(blob)
        text = self.carry + blob.decode('utf-8', errors='replace')
        *complete, self.carry = text.split('\n')
        self.lines.extend(complete)
        if len(self.lines) > MAX_LINES:
            self.line_offset += len(self.lines) - MAX_LINES
            self.lines = self.lines[-MAX_LINES:]
        self.lag = self.size - self.offset
        return bool(complete)

    def text(self):
        return '\n'.join(self.lines)

    def _freshness(self):
        return {'state': self.state, 'size': self.size, 'offset': self.offset,
                'lag': self.lag, 'dropped': self.dropped, 'windowed': self.windowed,
                'restarted': self.restarted, 'read_at': self.read_at,
                'lines': len(self.lines), 'carry': len(self.carry)}

    # ---- what the log says -------------------------------------------------

    def _claims(self):
        text = self.text()
        if not text.strip():
            self.state = EMPTY
            return []
        self.state = BEHIND if (self.lag or self.dropped) else LIVE
        self.read_at = time.strftime('%H:%M:%S')
        walk = logcheck.walk(text)
        claims = []
        links = []
        seen = set()

        seen_lines = set()

        def where(line):
            return str(int(line or 0) + self.line_offset)

        def reading(line, quote):
            quote = str(quote or '').strip()
            if not quote:
                return None
            # The same line arrives twice when the stop point is also the last stage; it is
            # one reading, not two, and a card that counts it twice overstates what it has.
            if (where(line), quote[:400]) in seen_lines:
                return next(item for item in claims
                            if item.where == where(line) and item.quote == quote[:400])
            seen_lines.add((where(line), quote[:400]))
            item = C.reading(quote[:400], where(line))
            claims.append(item)
            return item

        last = (walk.get('stages') or [None])[-1]
        if last:
            reading(last.get('line'), last.get('text'))

        stopped = walk.get('stopped') or None
        stop_reading = None
        if stopped:
            stop_reading = reading(stopped.get('line'), stopped.get('text'))

        for error in (walk.get('errors') or [])[:3]:
            reading(error.get('line'), error.get('text'))

        for line in (walk.get('baseband') or [])[:3]:
            reading(line.get('line'), line.get('text'))

        trap = logcheck.SUCCESS_LINE.search(text)
        if trap and (walk.get('traps') or []):
            start = text.rfind('\n', 0, trap.start()) + 1
            end = text.find('\n', trap.start())
            number = text[:trap.start()].count('\n') + 1
            reading(number, text[start:end if end >= 0 else len(text)])

        # The table: a row that names this line's code and a source. A row that matched but
        # never said which boards it covers is not used here, because the panel is about this
        # phone and that row does not claim it.
        for source, item in ((stopped, stop_reading),):
            if not source or item is None:
                continue
            for hit in L.table().find(self.domain, source.get('text') or '', board=self.board)['matched']:
                row = hit['row']
                if row['rule_id'] in seen:
                    continue
                # A row whose source put no word on it cannot stand as a link line: it is
                # read and undocumented, and it stays in the table with that status rather
                # than being deleted. What it can still do is stand as a hypothesis, when the
                # source gave a step that would confirm it - the tag stays true of the row, and
                # the hypothesis is what the row can feed.
                if row.get('link_status') != L.LINK_STATUS:
                    step = str(row.get('verification_step') or '').strip()
                    kind = row.get('verification_kind') or ('step' if step else '')
                    if (row.get('claim_tier') == 'CONDITIONAL_HINT'
                            and kind == 'step' and step):
                        try:
                            made = C.hypothesis(
                                'Это совпадает с правилом {rule} из таблицы',
                                {'rule': row['rule_id']}, [item],
                                step, KILLS_KEY)
                        except C.ClaimError:
                            made = None
                        if made is not None:
                            links.append(made)
                    continue
                seen.add(row['rule_id'])
                # The source's word about the row goes with the claim either way; it is
                # shown on the line only when the table says that word is a certainty, and
                # a provenance note stays in the tooltip where it belongs.
                label = row['source_ref'].get('label') or ''
                certainty = label if row['source_ref'].get('label_kind') == 'confidence' else ''
                try:
                    made = C.link(hit['matched'], row['mapped_target']['name'],
                                  row['mapped_target']['kind'], L.NAME, row['rule_id'],
                                  label, certainty, rests_on=[item])
                except C.ClaimError:
                    continue
                links.append(made)
                # A hypothesis needs a step that would CONFIRM the reading. The catalogue's
                # action is a repair step, not a check, so only a row whose tier says
                # 'conditional' - where a verification step is mandatory - can produce one.
                if row.get('claim_tier') == 'CONDITIONAL_HINT' and row.get('verification_step'):
                    try:
                        links.append(C.hypothesis(
                            'Это совпадает с правилом {rule} из таблицы', {'rule': row['rule_id']},
                            [item, made], row['verification_step'], KILLS_KEY))
                    except C.ClaimError:
                        pass
        claims.extend(links)
        return claims

    def _build(self, claims):
        from . import render as R
        card = {'claims': R.rows(claims), 'counts': R.kinds(claims)}
        card.update(self._freshness())
        return card
