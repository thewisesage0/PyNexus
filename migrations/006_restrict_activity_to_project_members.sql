-- Keep the activity feed inside each project boundary. Legacy workspace-level
-- events are visible only to the legacy workspace admin; new events require a
-- project id and a matching project membership.
drop policy if exists pynexus_activity_read on public.pynexus_activity;
create policy pynexus_activity_read on public.pynexus_activity
for select to authenticated
using (
  (project_id is not null and pynexus_private.is_project_member(project_id))
  or (project_id is null and pynexus_private.is_admin(workspace_id))
);

drop policy if exists pynexus_activity_insert on public.pynexus_activity;
create policy pynexus_activity_insert on public.pynexus_activity
for insert to authenticated
with check (
  actor_id = (select auth.uid())
  and project_id is not null
  and pynexus_private.is_member(workspace_id)
  and pynexus_private.is_project_member(project_id)
);
