"""Domain errors. The API layer maps these to HTTP status codes."""


class DomainError(Exception):
    """Base class for every expected, user-facing error."""


class NotFoundError(DomainError):
    pass


class InvalidStateError(DomainError):
    """The request is valid but not allowed in the entity's current state."""


class StageFailure(DomainError):
    """A pipeline stage could not complete. Stops the job and is shown to the user."""


class StageSkipped(DomainError):
    """A stage has nothing to do for this job. The job carries on with the next stage."""


class ModelError(StageFailure):
    """The relight model failed or returned an unusable answer."""
