"""Local examples for historical date filters and recent game activity."""

from datetime import UTC, date, datetime, timedelta
from random import Random

from aoestats.db.connection import engine
from aoestats.db.models import draft, event, game, news, patch, seat
from aoestats.db.schema import init

MONTHS = 9


def game_start(i, now):
    index, month = divmod(i, MONTHS)
    # Keep the historical examples for every month, including September.
    if month == MONTHS - 1 and index >= 1000:
        rng = Random(i)
        hour = int(rng.triangular(0, 24, 18))
        start = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        return start - timedelta(days=rng.randrange(int(start > now), 90))
    return datetime(2025, month + 1, 1 + index % 28, tzinfo=UTC)


def seed(c):
    rng = Random(10)
    profiles = Random(42)
    now = datetime.now(UTC)
    init(c)
    c.execute(
        event.insert().values(
            id="cup",
            name="Showcase Cup",
            published=True,
            main=True,
            starts=date(2025, 6, 16),
            location="Online",
            prize=5000,
        )
    )
    c.execute(
        news.insert().values(
            released=date(2025, 6, 16),
            changes={
                "changes": ["Custom Elo ranges and tournament results are available."]
            },
        )
    )
    for i in range(1, MONTHS + 1):
        c.execute(
            patch.insert().values(
                number=100000 + i, released=date(2025, i, 1), published=True
            )
        )
    c.execute(
        draft.insert().values(
            event="cup",
            stage="all",
            civs={
                "britons": {"picks": 4, "bans": 1, "first_picks": 2},
                "aztecs": {"picks": 1, "bans": 2, "first_picks": 0},
            },
            maps={},
        )
    )
    games = []
    seats = []
    ranked_games = MONTHS * 2000
    for i in range(ranked_games + 16):
        t = i >= ranked_games
        mode = "tournament" if t else "team_random_map" if i % 5 == 0 else "random_map"
        n = 4 if mode.startswith("team") else 2
        civs = rng.sample(
            [1, 2, 5, 8, 10, 11, 15, 19, 21, 22, 25, 30, 32, 38, 42, 999], n
        )
        mirror = mode == "random_map" and i % 17 == 0
        if mirror:
            civs[1] = civs[0]
        if t:
            civs[0] = 5
        m = rng.choice(
            [
                "arabia",
                "arabia",
                "arena",
                "acropolis",
                "nomad",
                "black_forest",
                "four_lakes",
            ]
        )
        if t and i % 2:
            m = "arabia"
        games.append(
            {
                "id": "demo" + str(i),
                "mode": mode,
                "patch": 100001 + i % MONTHS,
                "started": None if t else game_start(i, now),
                "seconds": rng.randrange(400, 4800),
                "map": m,
                "elo": None if t else rng.randint(550, 2300),
                "mirror": mirror,
                "size": n,
                "event": "cup" if t else None,
                "stage": (
                    ("group" if i < ranked_games + 11 else "knockout") if t else None
                ),
                "series": ("Round " + str((i - ranked_games) // 4 + 1)) if t else None,
            }
        )
        winner = rng.randrange(2)
        for j, v in enumerate(civs):
            # Mix single appearances and returning players without changing the game fixtures.
            profile = (
                1000 + 4 * i + j
                if profiles.random() < 0.25
                else 2 * profiles.randrange(40) + j + 1
            )
            seats.append(
                {
                    "profile_id": profile if mode == "random_map" else None,
                    "game": games[-1]["id"],
                    "civ": "redux:" + str(v),
                    "team": j % 2,
                    "won": j % 2 == winner,
                    "participant": (
                        ["Robin", "Alex" if i % 3 else "Kai"][j] if t else None
                    ),
                }
            )
    c.execute(game.insert(), games)
    c.execute(seat.insert(), seats)

    games, seats = [], []
    # Give each side 50 returning players with enough history for every mastery group.
    for i in range(3000):
        round_number, player = divmod(i, 50)
        mid = f"practice{i}"
        games.append(
            dict(
                id=mid,
                mode="random_map",
                seconds=1800,
                size=2,
                started=datetime(2025, 1, 1, tzinfo=UTC)
                + timedelta(hours=round_number * 10),
                patch=100001,
                mirror=False,
                map="arabia",
                elo=1250,
            )
        )
        winner = rng.randrange(2)
        for team, civ in enumerate((5, 15)):
            seats.append(
                dict(
                    game=mid,
                    civ=f"redux:{civ}",
                    profile_id=100_000 + 50 * team + player,
                    team=team,
                    won=team == winner,
                )
            )
    c.execute(game.insert(), games)
    c.execute(seat.insert(), seats)
    from aoestats.db.summary import refresh

    refresh(c, True)


if __name__ == "__main__":
    db = engine()
    if not db.url.database.endswith("_demo"):
        raise ValueError("Use a dedicated *_demo database")
    with db.begin() as c:
        seed(c)
