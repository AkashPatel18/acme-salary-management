"""What can go wrong in a service. app/routes/errors.py turns each into an answer."""


class NotFound(Exception):
    """The message says what is missing."""


class Conflict(Exception):
    """The request is valid, but not for the data as it is now."""


class InvalidFields(Exception):
    def __init__(self, messages: dict[str, str]) -> None:
        self.messages = messages  # by field name; never repeat the value itself
