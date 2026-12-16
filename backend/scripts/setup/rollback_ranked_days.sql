-- Only before rolling back to a release with patch-only blocks.
-- Stop all AoE clients first. See docs/AGENT-ROLLOUT.md.
do $$
begin
    perform pg_advisory_xact_lock(491725);
    perform pg_advisory_xact_lock(491721);
    -- Previous bootstrap scripts cannot remove columns using CREATE OR REPLACE.
    -- They recreate these two views and grants during the rollback deployment.
    drop view published.ranked_block, published.stats_state;
    alter table public.ranked_block drop column day;
    alter table public.stats_state drop column ranked_days;
end
$$;
