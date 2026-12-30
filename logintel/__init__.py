"""Log intelligence: the three kinds of line, and the table they point into.

This package is the only place in the app where a log line is turned into something a
technician reads about a part. It exists so that turning is not a matter of discipline.

Every line the family puts on screen is one Claim, and a Claim is exactly one of three
kinds (see claim.py). The kinds are not a style: each one carries different fields, each
one is built by a different constructor, and each constructor refuses to build the kind
without the fields that make it true. A reading cannot be built without the log's own text
and the place it came from; a link cannot be built without a row in the table that names
its source; a hypothesis cannot be built without a reading under it and a step that would
confirm or kill it.

What this package does not do: it does not read a device, spawn a tool, or decide whether
a phone is faulty. It reads the tables and the text the app already collected.
"""
from . import claim, links, render  # noqa: F401

__all__ = ['claim', 'links', 'render']
