"""Immutable blocks of ranked games, grouped by publication boundary."""

from struct import Struct

# Network order. Keep in sync with frontend/src/lib/server/aggregate.ts.
# Elo ceiling, duration, map index, mirror, seat count, followed by seats.
GAME = Struct(">idHBB")
SEAT = Struct(">HBB")  # civilization index, team within game, win
NO_ELO = -(2**31)


def refresh_modes(c):
    # Seek past each mode in rank_filter instead of scanning every game.
    c.exec_driver_sql("""update stats_state set ranked_modes=array(
        with recursive modes as (
          (select mode from game where event is null and
             (patch is null or patch in (select number from patch where published))
           order by mode limit 1)
          union all
          select (select mode from game where mode>m.mode and event is null and
             (patch is null or patch in (select number from patch where published))
             order by mode limit 1) from modes m where m.mode is not null
        ) select mode from modes where mode not in ('custom','unclassified','tournament')
        order by mode)""")


class Block:
    def __init__(self):
        self.maps = {}
        self.civs = {}
        self.data = bytearray()

    def add(self, elo, duration, name, mirror, civs, teams, wins):
        index = self.maps.setdefault(name, len(self.maps))
        self.data += GAME.pack(
            NO_ELO if elo is None else elo,
            duration,
            index,
            mirror if mirror is not None else 2,
            len(civs),
        )
        sides = {}
        for civ, team, won in zip(civs, teams, wins, strict=True):
            code = self.civs.setdefault(civ, len(self.civs))
            side = sides.setdefault(team, len(sides) + 1) if team is not None else 0
            self.data += SEAT.pack(code, side, bool(won))

    def save(self, c, mode, patch):
        c.exec_driver_sql(
            """insert into ranked_block(mode,patch,maps,civs,data)
               values(%s,%s,%s,%s,%s)""",
            (mode, patch, list(self.maps), list(self.civs), bytes(self.data)),
        )


def tail_block(c, mode, patch):
    # Lobby jobs add a handful of games at a time. Coalesce small writes
    # under the rollup lock, replacing the UUID so readers reload only this tail.
    block = Block()
    row = c.exec_driver_sql(
        """delete from ranked_block where id=(
           select id from ranked_block where mode=%s and patch is not distinct from %s
           and octet_length(data)<32768 limit 1) returning maps,civs,data""",
        (mode, patch),
    ).first()
    if row:
        block.maps = {name: i for i, name in enumerate(row.maps)}
        block.civs = {name: i for i, name in enumerate(row.civs)}
        block.data.extend(row.data)
    return block


def write_blocks(c, condition="true", params=(), *, append=False):
    """Keep civilization IDs so catalog edits do not require a rebuild."""
    # Bounded server cursor even for historical backfills. Arrays from the
    # same group use the same seat order. No identities enter the blocks.
    sql = f"""select g.mode,g.patch,ceil(g.elo)::int,g.seconds,g.map,g.mirror,
        array_agg(s.civ),array_agg(s.team),array_agg(s.won)
        from game g join seat s on s.game=g.id
        where g.mode not in ('custom','unclassified','tournament')
          and g.event is null and g.size>1 and g.seconds between 300 and 10800
          and {condition}
        group by g.id"""
    blocks = {}
    with c.connection.driver_connection.cursor(name="ranked_games", binary=True) as cur:
        cur.execute(sql, params)
        for mode, patch, *game in cur:
            key = mode, patch
            if key not in blocks:
                blocks[key] = tail_block(c, *key) if append else Block()
            block = blocks[key]
            block.add(*game)
            if len(block.data) >= 512 * 1024:
                blocks.pop(key).save(c, *key)
    for key, block in blocks.items():
        block.save(c, *key)


def install(c):
    """Backfill exactly once. Exclude not-yet-published pending games."""
    c.exec_driver_sql("select pg_advisory_xact_lock(491721)")
    if c.exec_driver_sql("select to_regclass('ranked_block')").scalar():
        return
    c.exec_driver_sql("""create table ranked_block(
        id uuid primary key default gen_random_uuid(),
        mode text not null, patch integer, maps text[] not null,
        civs text[] not null, data bytea not null)""")
    c.exec_driver_sql("create index ranked_block_filter on ranked_block(mode,patch)")
    if c.exec_driver_sql("select game_count from stats_state").scalar():
        write_blocks(c, "not exists(select from pending_game p where p.id=g.id)")
    c.exec_driver_sql("alter table stats_state add column ranked_modes text[]")
    refresh_modes(c)
