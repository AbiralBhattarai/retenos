"""Exceptions raised by Retenos with messages meant for the user or agent."""


class RetenosError(Exception):
    """Base error. Its message is shown to the agent as-is."""


class NotFoundError(RetenosError):
    """A document, card or summary does not exist."""


class UnsupportedFormatError(RetenosError):
    """The file type or conversion is not supported."""


class ConversionError(RetenosError):
    """A document conversion failed."""
