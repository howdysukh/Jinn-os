"""Jinn OS installer core.

Jinn OS is free software licensed under GPL-3.0-or-later. The full LICENSE
text is maintained in the repository root by the documentation agent; this
package intentionally does not create or replace it.

Safety rule for this package: every external command is executed from an
argv list with shell=False. User-provided package names are validated as
Debian package data only and are never interpreted as shell commands.
"""

__version__ = "0.1.0"
