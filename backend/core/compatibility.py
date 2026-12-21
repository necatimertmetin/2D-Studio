"""Compatibility for callers using historical Python keyword arguments."""

from functools import wraps
from inspect import iscoroutinefunction


def legacy_parameters(**aliases):
    def decorate(function):
        def normalize(kwargs):
            for old, new in aliases.items():
                if old in kwargs:
                    if new in kwargs:
                        raise TypeError(f"Both {old} and {new} were provided")
                    kwargs[new] = kwargs.pop(old)
            return kwargs

        if iscoroutinefunction(function):
            @wraps(function)
            async def async_wrapper(*args, **kwargs):
                return await function(*args, **normalize(kwargs))
            return async_wrapper

        @wraps(function)
        def wrapper(*args, **kwargs):
            return function(*args, **normalize(kwargs))
        return wrapper

    return decorate
