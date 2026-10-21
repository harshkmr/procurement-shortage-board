"""Domain exceptions for the procurement shortage board."""


class ProcurementBoardError(Exception):
    """Base exception for all procurement board errors."""


class FixtureLoadError(ProcurementBoardError):
    """Raised when ERP fixture files cannot be loaded or parsed."""

    def __init__(self, filepath: str, reason: str) -> None:
        self.filepath = filepath
        self.reason = reason
        super().__init__(f"Failed to load fixture '{filepath}': {reason}")


class LockfileViolation(ProcurementBoardError):
    """Raised when a procurement action violates the supply dependency lockfile."""

    def __init__(self, sku: str, violation_type: str, details: str) -> None:
        self.sku = sku
        self.violation_type = violation_type
        self.details = details
        super().__init__(
            f"Lockfile violation for SKU '{sku}' [{violation_type}]: {details}"
        )


class LockfileIntegrityError(ProcurementBoardError):
    """Raised when the lockfile itself is malformed or fails integrity checks."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Lockfile integrity error: {reason}")


class ShortageCalculationError(ProcurementBoardError):
    """Raised when shortage calculation encounters invalid data."""


class RendererError(ProcurementBoardError):
    """Raised when ImageMagick rendering fails."""
