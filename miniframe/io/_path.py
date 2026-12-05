import os


def text_path(path: str | os.PathLike[str]) -> str:
    """Return the text form of a path, rejecting bytes paths and file descriptors."""
    message = "path must be a str or an os.PathLike returning str"
    if not isinstance(path, (str, os.PathLike)):
        raise TypeError(message)
    filename = os.fspath(path)
    if not isinstance(filename, str):
        raise TypeError(message)
    return filename
