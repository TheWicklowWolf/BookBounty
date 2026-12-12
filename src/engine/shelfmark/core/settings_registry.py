import os

_written: set[str] = set()


def get_settings_field_map() -> dict:
    return {}


def is_process_written_env(name: str) -> bool:
    return name in _written


def set_process_env(name: str, value: str | None, deployment: str | None = None) -> None:
    if value:
        os.environ[name] = value
        _written.add(name)
        return
    if deployment is not None:
        os.environ[name] = deployment
    else:
        os.environ.pop(name, None)
    _written.discard(name)
