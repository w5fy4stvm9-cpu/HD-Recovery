"""The kernel's own hardware lines, picked out of the live system log.

The live log is thousands of lines a minute and almost all of it is the userland: SpringBoard,
backboardd, assertion bookkeeping. The dozen lines that matter when a flex is intermittent or an
IC goes bad when it warms up are the kernel's, written by a driver as it talks to its hardware,
and they scroll past long before anyone can read them. This module keeps those and counts the
rest.

What a line has to be to stay, and nothing else:

  * its process is the kernel - `kernel[0]` or `kernel`, which is how os_trace_relay tags the
    lines the kernel itself wrote;
  * its text names one of the driver families below, matched as the driver spells it.

The line is then returned exactly as it arrived, with the driver name that matched beside it.
Nothing is rewritten, no cause is added, and no line is called a fault: a driver that prints its
name is a driver doing something, and whether that something is a failing flex is a judgement
this module does not make and the panel does not show.

The names below are the kernel's own class prefixes, kept as they are written rather than
translated into a part name: `AppleTristar` is what the log says, and turning it into "the
charging IC" would be this program naming a part from a string. A family that is missing here is
missing from the panel, which is why the list is a table and not a chain of guesses.

Nothing here writes, sends or decides anything. It takes text and returns the lines whose own
text says they came from a driver.
"""
import re

# The process tag the kernel's lines carry, at the head of the line after the timestamp.
KERNEL = re.compile(r'(?:^|\s)kernel(?:\[\d+\])?\s*(?:<\w+>)?\s*:', re.I)

# The driver families the kernel names in its own classes. Each entry is (pattern, label) and
# the label is the string that matched, never a part name: the panel prints what the log printed.
FAMILIES = (
    (re.compile(r'\bAppleS5L\w*'), 'AppleS5L'),
    (re.compile(r'\bAppleARMPMU\w*'), 'AppleARMPMU'),
    (re.compile(r'\bAppleH\d\w*'), 'AppleH'),
    (re.compile(r'\bAppleUSB\w*'), 'AppleUSB'),
    (re.compile(r'\bAppleTristar\w*'), 'AppleTristar'),
    (re.compile(r'\bAppleHydra\w*'), 'AppleHydra'),
    (re.compile(r'\bAppleAce\w*'), 'AppleAce'),
    (re.compile(r'\bAppleANS\w*'), 'AppleANS'),
    (re.compile(r'\bAppleNAND\w*'), 'AppleNAND'),
    (re.compile(r'\bAppleDisplay\w*'), 'AppleDisplay'),
    (re.compile(r'\bAppleMipi\w*'), 'AppleMipi'),
    (re.compile(r'\bAppleSPU\w*'), 'AppleSPU'),
    (re.compile(r'\bAppleSMC\w*'), 'AppleSMC'),
    (re.compile(r'\bApplePMGR\w*'), 'ApplePMGR'),
    (re.compile(r'\bAppleI2C\w*'), 'AppleI2C'),
    (re.compile(r'\bAppleSPI\w*'), 'AppleSPI'),
    (re.compile(r'\bAppleUART\w*'), 'AppleUART'),
    (re.compile(r'\bAppleThermal\w*'), 'AppleThermal'),
    (re.compile(r'\bAppleT8030\w*|\bAppleT81\w*|\bAppleT80\w*'), 'AppleT'),
    (re.compile(r'\bIOP\w+'), 'IOP'),
    (re.compile(r'\bPMU\b'), 'PMU'),
)


def hardware(line):
    """(label, text) when the line is the kernel writing about a driver, else None.

    The text is the line as it arrived. The label is the driver string that matched, so the
    panel can say which driver wrote it without this module interpreting the sentence.
    """
    text = str(line).rstrip('\r\n')
    if not text.strip():
        return None
    if not KERNEL.search(text):
        return None
    for pattern, label in FAMILIES:
        found = pattern.search(text)
        if found:
            return found.group(0), text
    return None


class Filter:
    """The lines kept, the lines held back, and the count of each - the count is not optional.

    A pane that shows only the lines it likes without saying how many it dropped reads as a log
    with nothing in it. `snapshot()` carries both numbers so the panel can print them.
    """

    def __init__(self, keep=200):
        self.keep = int(keep)
        self.lines = []
        self.kept = 0
        self.dropped = 0
        self.last = ''

    def feed(self, line):
        """One line in. Returns the (label, text) pair when it was kept, else None."""
        found = hardware(line)
        if not found:
            self.dropped += 1
            return None
        self.kept += 1
        self.last = found[1]
        self.lines.append({'driver': found[0], 'text': found[1]})
        if len(self.lines) > self.keep:
            del self.lines[:len(self.lines) - self.keep]
        return found

    def snapshot(self):
        return {'lines': list(self.lines), 'kept': self.kept, 'dropped': self.dropped,
                'showing': len(self.lines)}

    def clear(self):
        self.lines = []
        self.kept = 0
        self.dropped = 0
        self.last = ''
