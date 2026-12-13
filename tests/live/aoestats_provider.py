"""Synthetic provider for the offline test environment."""

API_VERSION = 1


def settings(match):
    if match.get("original", match).get("fixture") != "ranked":
        raise ValueError("Unexpected fixture")
    return 1.7, "Arabia"


def lobby_page(client, start, count, binary, data_sum):
    response = client.get(
        "https://fixture.invalid/games",
        params=dict(start=start, count=count, binary=binary, data=data_sum),
    )
    response.raise_for_status()
    return response.json()


def community(client, path, params):
    return client.get(path, params=params)
