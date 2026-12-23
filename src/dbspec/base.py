"""DBSpec base classes."""


class DBSpecModel:
    """Base class for DBSpec models.

    All models representing any component of a DBSpec file should
    inherit from this class.
    """


class DBSpecFileModel(DBSpecModel):
    """Base class for DBSpec file type models.

    Models representing the main component of a DBSpec file, such as
    `Table`, should inherit from this class.
    """


class DBSpecError(Exception):
    """Base class for all DBSpec exceptions."""
