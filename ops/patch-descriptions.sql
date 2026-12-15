-- One-time copy edit for the 2026 calendar. Preserve owner edits and assignments.
begin;
set local lock_timeout = '2s';
select pg_advisory_xact_lock(491725);

update public.patch p set description = labels.title
from (values
    (169123, 'Naval overhaul'),
    (170934, 'Champi nerfs'),
    (174992, 'Xbox diagnostics'),
    (177723, 'Villager pathfinding fixes'),
    (185872, 'Viking Sagas DLC'),
    (188329, 'Garrison survival fix')
) labels(number, title)
where p.number = labels.number
  and p.description = 'Age of Empires II: Definitive Edition – ' ||
      case when p.number = 174992 then 'Minor ' else '' end || 'Update ' || p.number
  and not exists (select from public.patch_edit where original_number = p.number)
returning p.number, p.description;
commit;
