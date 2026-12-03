-- Migration 004: scope any pre-existing open invites to a project.
-- This workspace had one existing project; preserve the outstanding invite but
-- prevent it from granting blanket access to future projects.
update public.pynexus_invites i
set project_id = (
  select p.id from public.pynexus_projects p
  where p.workspace_id = i.workspace_id
  order by p.created_at asc limit 1
)
where i.project_id is null
  and exists (
    select 1 from public.pynexus_projects p
    where p.workspace_id = i.workspace_id
  );
