"""Public entry point for the standalone user-session notification adapter."""


def run() -> int:
    """Start the foreground Bridge with the current Linux user's identity."""
    # Lazy loading also lets the entry point report a missing dependency
    # without printing an uncontrolled traceback or touching runtime paths.
    from .diagnostics import report

    try:
        from .runtime import run as run_runtime
    except ImportError as error:
        report("dependency", error)
        return 1
    return run_runtime()


__all__ = ["run"]
