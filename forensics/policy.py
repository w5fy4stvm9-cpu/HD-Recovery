"""What this module is allowed to ask a phone, and what it must be told before it asks.

Two gates, both in front of every read.

The first is the ownership gate. Stage one runs only on a device its operator owns and is
holding, connected over USB, and the operator has to say so before the first byte is read.
`require_ownership` is that gate: an operator with a name and a confirmed statement, or nothing
happens. The confirmation is not decoration - the statement and the time it was given go into
the report, so the document carries who said what and when.

The second is the command gate. Every engine call goes through `check`, which matches the tool
and its arguments against the table below and refuses anything else. It is an allowlist and not
a denylist on purpose: a denylist fails open on the verb nobody thought of, and the verbs that
would matter here - restore, erase, update, pair, install, restart, enter recovery - are exactly
the ones a future edit might reach for while adding a "convenience" step.

What the table allows is read-only by construction:

  idevice_id -l                     list the devices on USB
  ideviceinfo ...                   read lockdown keys and domains
  idevicepair ... validate          read whether this computer is paired, never pair
  ideviceinstaller ... -l           list installed applications
  idevicediagnostics ... ioregentry read one IORegistry entry (the battery's own numbers)
  irecovery -q                      read the identifiers a bootloader prints

Nothing in this list writes to the device, changes its state, or starts a service on it. A
capability that only exists behind a write - pairing a fresh phone, entering recovery, reading
a backup that has to be made first - is not in stage one, and the report says so rather than
the module reaching for the write.
"""
import re

# The exact words the operator confirms. Kept here, printed in the report, so the document and
# the gate cannot drift into two different statements.
OWNERSHIP_STATEMENT = (
    'I own this device, or I am authorised in writing by its owner to examine it. It is '
    'connected to this computer over USB and it is in my hands. I understand that this '
    'snapshot reads the device and writes nothing to it.'
)

# Argument shapes. `<udid>`, `<key>`, `<domain>` and `<node>` are placeholders, and each one is
# validated by the pattern below before it is allowed anywhere near a command line: a value that
# came from a device or from a caller is data, and data is never passed as if it were syntax.
ALLOWED = {
    'idevice_id': (('-l',),),
    'ideviceinfo': (('-u', '<udid>'),
                    ('-u', '<udid>', '-k', '<key>'),
                    ('-u', '<udid>', '-q', '<domain>'),
                    ('-u', '<udid>', '-q', '<domain>', '-k', '<key>')),
    'idevicepair': (('-u', '<udid>', 'validate'),),
    'ideviceinstaller': (('-u', '<udid>', '-l'),),
    'idevicediagnostics': (('-u', '<udid>', 'ioregentry', '<node>'),
                           ('-u', '<udid>', 'diagnostics', '<node>')),
    'irecovery': (('-q',),),
}

PATTERNS = {
    'udid': re.compile(r'[0-9a-fA-F][0-9a-fA-F-]{19,49}'),
    'key': re.compile(r'[A-Za-z0-9_.]{1,64}'),
    'domain': re.compile(r'[A-Za-z0-9_.]{1,64}'),
    'node': re.compile(r'[A-Za-z0-9_.]{1,64}'),
}

# Verbs that must never appear as an argument, whatever the shape above says. The table is the
# real gate; this is the second lock, and it is the one that catches a shape somebody widened by
# mistake.
FORBIDDEN = ('restore', 'erase', 'update', 'upgrade', 'pair', 'unpair', 'install', 'uninstall',
             'remove', 'delete', 'restart', 'shutdown', 'sleep', 'sync', 'backup', 'setenv',
             'saveenv', 'reboot', 'enterrecovery', 'activation', 'activate', 'mount', 'format')


class PolicyError(RuntimeError):
    """A read that this module is not allowed to make."""


class ConsentError(RuntimeError):
    """A collection attempted without the operator's ownership confirmation."""


def _matches(tool, args):
    for shape in ALLOWED.get(tool, ()):
        if len(shape) != len(args):
            continue
        ok = True
        for expected, actual in zip(shape, args):
            if expected.startswith('<'):
                text = str(actual)
                # A value is data, never syntax: one that starts with a dash would read as a
                # flag, and one that walks up a path would read as a path.
                if text.startswith('-') or '..' in text or not PATTERNS[expected[1:-1]].fullmatch(text):
                    ok = False
                    break
            elif expected != actual:
                ok = False
                break
        if ok:
            return True
    return False


def check(tool, args):
    """The arguments for one allowed read, or PolicyError.

    Returns the arguments unchanged when they pass, so a caller can write
    `runner.read(tool, policy.check(tool, args))` and be unable to run anything else.
    """
    tool = str(tool or '')
    args = tuple(str(a) for a in (args or ()))
    if tool not in ALLOWED:
        raise PolicyError('tool not allowed by the read-only table: %s' % (tool or '<empty>'))
    lowered = [a.lower() for a in args]
    for verb in FORBIDDEN:
        if verb in lowered:
            raise PolicyError('%s: the verb %r is not a read' % (tool, verb))
    if not _matches(tool, args):
        raise PolicyError('%s: this argument shape is not in the read-only table: %r'
                          % (tool, ' '.join(args)))
    return args


def confirm_ownership(operator, statement=OWNERSHIP_STATEMENT, when=None):
    """The operator record, with the confirmation stamped on it.

    `when` exists for the tests and for a caller that already has the moment; the default is
    the clock, and the timestamp is what the report prints beside the statement.
    """
    import forensics.model as model
    operator.statement = statement
    operator.confirmed_at = when or model.now()
    return operator


def require_ownership(operator):
    """Refuse a collection the operator has not confirmed they may make."""
    if operator is None:
        raise ConsentError('no operator was given, so there is nobody who confirmed ownership')
    if not str(getattr(operator, 'name', '') or '').strip():
        raise ConsentError('the operator has no name')
    if not str(getattr(operator, 'statement', '') or '').strip():
        raise ConsentError('the operator did not confirm ownership of the device')
    if str(operator.statement).strip() != OWNERSHIP_STATEMENT:
        raise ConsentError('the confirmation is not the ownership statement this build records')
    if not str(getattr(operator, 'confirmed_at', '') or '').strip():
        raise ConsentError('the ownership confirmation carries no time')
    return operator
