"""Optional source of normalized ranked match information."""

try:
    import aoestats_provider as provider
except ModuleNotFoundError as exc:
    if exc.name != "aoestats_provider":
        raise
    provider = None


def require_provider():
    if provider is None:
        raise RuntimeError(
            "Match provider unavailable. See README.md for collector setup."
        )
    if getattr(provider, "API_VERSION", None) != 1 or not all(
        callable(getattr(provider, name, None))
        for name in ("settings", "lobby_page", "community")
    ):
        raise RuntimeError("Expected match provider API version 1")
    return provider


def match_settings(match: dict) -> tuple[float, str | None]:
    source = require_provider()
    try:
        return source.settings(match)
    except (ValueError, KeyError, IndexError, TypeError, OverflowError):
        raise ValueError("Invalid match settings") from None
    except Exception:  # noqa: BLE001 - includes provider-specific exceptions
        # Fail the job on provider faults without retaining private diagnostics.
        raise RuntimeError("Match settings provider failed") from None


if __name__ == "__main__":
    require_provider()
    print("Match provider API v1 available")
