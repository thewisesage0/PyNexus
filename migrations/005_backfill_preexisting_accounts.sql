-- Provision profiles for users created before the auth.users signup trigger.
-- New signups are handled automatically by pynexus_handle_new_user().

with default_workspace as (
  select id from public.pynexus_workspaces order by created_at asc limit 1
),
missing_accounts as (
  select
    u.id as user_id,
    coalesce(u.email, '') as email,
    left(coalesce(
      nullif(btrim(u.raw_user_meta_data ->> 'full_name'), ''),
      nullif(split_part(coalesce(u.email, ''), '@', 1), ''),
      'PyNexus student'
    ), 100) as full_name,
    upper(regexp_replace(
      coalesce(nullif(btrim(u.raw_user_meta_data ->> 'matric_number'), ''),
        ''),
      '\s+', '', 'g'
    )) as candidate_matric,
    row_number() over (
      partition by upper(regexp_replace(
        coalesce(nullif(btrim(u.raw_user_meta_data ->> 'matric_number'), ''),
          ''),
        '\s+', '', 'g'
      ))
      order by u.created_at asc, u.id
    ) as matric_rank
  from auth.users u
  where not exists (
    select 1 from public.pynexus_members m where m.user_id = u.id
  )
),
profile_values as (
  select
    a.*,
    case
      when a.candidate_matric ~ '^[A-Z0-9][A-Z0-9/.-]{4,29}$'
       and a.matric_rank = 1
       and not exists (
         select 1 from public.pynexus_members m
         where m.matric_number = a.candidate_matric
       )
      then a.candidate_matric
      else 'LEGACY-' || upper(substr(replace(a.user_id::text, '-', ''), 1, 12))
    end as matric_number
  from missing_accounts a
)
insert into public.pynexus_members(
  workspace_id, user_id, full_name, email, matric_number, role
)
select w.id, p.user_id, p.full_name, p.email, p.matric_number, 'member'
from profile_values p
cross join default_workspace w
on conflict (workspace_id, user_id) do nothing;
