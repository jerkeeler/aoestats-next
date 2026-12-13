"""Recover unprojected Redux Relic matches without changing the archive."""

from collections import Counter

import sqlalchemy as sa

from aoestats.db.connection import engine
from aoestats.matches.ingest import ingest

query = sa.text("""
select m.match_id id,m.match_type_id matchtype_id,m.start_game_time startgametime,
m.completion_time completiontime,to_jsonb(m) original,m.map_name mapname,
to_jsonb(m)->>'description' as description, players.matchhistorymember, players.matchhistoryreportresults
from legacy.web_rawrelicmatch m
join (
    select p.match_id,
    jsonb_agg(jsonb_build_object('profile_id',p.profile_id,'oldrating',p.old_rating)) matchhistorymember,
    jsonb_agg(jsonb_build_object('profile_id',p.profile_id,'civilization_id',p.civ_id,
    'teamid',p.team_id,'resulttype',p.result_type)) matchhistoryreportresults
    from legacy.web_rawrelicmatchplayer p
    join legacy.web_rawrelicmatch m on m.id=p.match_id
    where m.processed_match_id is null and not m.duplicate
      and not exists(select from game g where g.id='r:'||m.match_id)
    group by p.match_id
) players on players.match_id=m.id
""")


def recover(db):
    from aoestats.integrations.relic.provider import require_provider

    require_provider()
    counts = Counter()
    with db.connect() as source:
        for batch in (
            source.execution_options(yield_per=500)
            .execute(query)
            .mappings()
            .partitions(500)
        ):
            with db.begin() as dest:
                for row in batch:
                    counts[ingest(dest, dict(row))] += 1
    from aoestats.db.summary import refresh

    with db.begin() as c:
        refresh(c)
    return counts


if __name__ == "__main__":
    print(recover(engine()))
