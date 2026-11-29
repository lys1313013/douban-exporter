class ExporterError(Exception):
    """Base exception shown to the command-line user."""


class CookieInvalidError(ExporterError):
    """The supplied cookie does not represent a valid Douban login."""


class AccessBlockedError(ExporterError):
    """Douban refused the request or returned an anti-bot challenge."""


class PageParseError(ExporterError):
    """The returned page no longer matches the expected structure."""


class CheckpointError(ExporterError):
    """A local resume checkpoint is invalid."""

