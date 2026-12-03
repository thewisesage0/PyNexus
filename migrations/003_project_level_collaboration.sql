-- PyNexus migration 003: account-first onboarding and project-level collaboration.
-- Workspaces remain as an internal compatibility boundary; they are no longer
-- part of the student-facing onboarding or collaboration model.

create table if not exists public.pynexus_project_members (
  project_id uuid not null references public.pynexus_projects(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null default 'member' check (role in ('admin','member')),
  invited_by uuid references auth.users(id) on delete set null,
  created_at timestamptz not null default now(),
  primary key (project_id, user_id)
);
create index if not exists pynexus_project_members_user_idx
  on public.pynexus_project_members(user_id, project_id);

alter table public.pynexus_invites
  add column if not exists project_id uuid references public.pynexus_projects(id) on delete cascade;
alter table public.pynexus_invites alter column expires_at drop not null;
alter table public.pynexus_invites alter column expires_at drop default;
update public.pynexus_invites set expires_at = null;

-- Keep every existing collaborator's access to existing projects.
insert into public.pynexus_project_members(project_id, user_id, role, invited_by)
select p.id, m.user_id, m.role, p.created_by
from public.pynexus_projects p
join public.pynexus_members m on m.workspace_id = p.workspace_id
on conflict (project_id, user_id) do nothing;

create or replace function pynexus_private.is_project_member(p_project_id uuid)
returns boolean language sql stable security definer
set search_path = '' as $$
  select auth.uid() is not null and exists (
    select 1 from public.pynexus_project_members pm
    where pm.project_id = p_project_id and pm.user_id = auth.uid()
  );
$$;

create or replace function pynexus_private.is_project_admin(p_project_id uuid)
returns boolean language sql stable security definer
set search_path = '' as $$
  select auth.uid() is not null and exists (
    select 1 from public.pynexus_project_members pm
    where pm.project_id = p_project_id and pm.user_id = auth.uid()
      and pm.role = 'admin'
  );
$$;

create or replace function pynexus_private.can_view_member_profile(p_user_id uuid)
returns boolean language sql stable security definer
set search_path = '' as $$
  select auth.uid() = p_user_id or exists (
    select 1 from public.pynexus_project_members viewer
    join public.pynexus_project_members target on target.project_id = viewer.project_id
    where viewer.user_id = auth.uid() and target.user_id = p_user_id
  );
$$;

-- Provision a minimal account profile on each auth signup. New users join no
-- projects until they create one or accept a project invitation.
create or replace function public.pynexus_handle_new_user()
returns trigger language plpgsql security definer set search_path = '' as $$
declare
  v_workspace_id uuid;
  v_name text;
  v_email text;
  v_matric text;
begin
  perform pg_advisory_xact_lock(hashtext('pynexus_default_workspace'));

  select w.id into v_workspace_id
  from public.pynexus_workspaces w order by w.created_at asc limit 1;

  if v_workspace_id is null then
    insert into public.pynexus_workspaces(name, slug, created_by)
    values ('PyNexus', 'pynexus', new.id)
    returning id into v_workspace_id;
  end if;

  v_email := coalesce(new.email, '');
  v_name := coalesce(
    nullif(btrim(new.raw_user_meta_data ->> 'full_name'), ''),
    nullif(split_part(coalesce(new.email, ''), '@', 1), ''),
    'PyNexus student'
  );
  v_matric := upper(regexp_replace(
    coalesce(nullif(btrim(new.raw_user_meta_data ->> 'matric_number'), ''),
      'LEGACY-' || upper(substr(replace(new.id::text, '-', ''), 1, 12))),
    '\s+', '', 'g'
  ));

  insert into public.pynexus_members(
    workspace_id, user_id, full_name, email, matric_number, role
  )
  values (v_workspace_id, new.id, v_name, v_email, v_matric, 'member')
  on conflict (workspace_id, user_id) do update
  set full_name = excluded.full_name,
      email = excluded.email,
      matric_number = excluded.matric_number;

  return new;
end;
$$;

drop trigger if exists pynexus_on_auth_user_created on auth.users;
create trigger pynexus_on_auth_user_created
after insert on auth.users
for each row execute function public.pynexus_handle_new_user();

-- Project creators are automatically administrators of their own project.
create or replace function public.pynexus_add_project_owner()
returns trigger language plpgsql security definer set search_path = '' as $$
begin
  insert into public.pynexus_project_members(project_id, user_id, role, invited_by)
  values (new.id, new.created_by, 'admin', new.created_by)
  on conflict (project_id, user_id) do update set role = 'admin';
  return new;
end;
$$;

drop trigger if exists pynexus_project_owner_after_insert on public.pynexus_projects;
create trigger pynexus_project_owner_after_insert
after insert on public.pynexus_projects
for each row execute function public.pynexus_add_project_owner();

-- Replace the setup-code bootstrap flow and one-time invitation acceptance.
drop function if exists public.pynexus_bootstrap_workspace(text,text,text,text);
drop function if exists public.pynexus_bootstrap_workspace(text,text,text);
drop function if exists public.pynexus_accept_invite(text,text,text);
drop function if exists public.pynexus_accept_invite(text,text);

create or replace function public.pynexus_accept_invite(p_token_hash text)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  v_user uuid := auth.uid();
  v_email text;
  v_name text;
  v_matric text;
  v_invite public.pynexus_invites%rowtype;
  v_project_workspace uuid;
  v_joined integer := 0;
begin
  if v_user is null then
    raise exception 'Sign in or create an account before accepting this invite';
  end if;

  select u.email,
         coalesce(nullif(btrim(u.raw_user_meta_data ->> 'full_name'), ''),
                  nullif(split_part(coalesce(u.email, ''), '@', 1), ''),
                  'PyNexus student'),
         upper(regexp_replace(
           coalesce(nullif(btrim(u.raw_user_meta_data ->> 'matric_number'), ''),
             'LEGACY-' || upper(substr(replace(u.id::text, '-', ''), 1, 12))),
           '\s+', '', 'g'
         ))
  into v_email, v_name, v_matric
  from auth.users u where u.id = v_user;

  select * into v_invite
  from public.pynexus_invites
  where token_hash = p_token_hash and revoked_at is null
  for update;

  if v_invite.id is null then
    raise exception 'This invitation link is invalid or has been revoked';
  end if;

  if v_invite.email is not null and lower(v_invite.email) <> lower(v_email) then
    raise exception 'This invitation was created for a different email address';
  end if;

  if v_invite.project_id is null then
    -- Compatibility for any older team-wide invite that was not mapped to a
    -- project: grant access to the projects in its original workspace.
    insert into public.pynexus_members(
      workspace_id, user_id, full_name, email, matric_number, role
    )
    values (v_invite.workspace_id, v_user, v_name, v_email, v_matric, 'member')
    on conflict (workspace_id, user_id) do update
      set full_name = excluded.full_name,
          email = excluded.email,
          matric_number = excluded.matric_number;

    insert into public.pynexus_project_members(project_id, user_id, role, invited_by)
    select p.id, v_user, 'member', v_invite.created_by
    from public.pynexus_projects p
    where p.workspace_id = v_invite.workspace_id
    on conflict (project_id, user_id) do nothing;
    get diagnostics v_joined = row_count;
  else
    select p.workspace_id into v_project_workspace
    from public.pynexus_projects p where p.id = v_invite.project_id;

    if v_project_workspace is null or v_project_workspace <> v_invite.workspace_id then
      raise exception 'The project connected to this invitation no longer exists';
    end if;

    insert into public.pynexus_project_members(project_id, user_id, role, invited_by)
    values (v_invite.project_id, v_user, 'member', v_invite.created_by)
    on conflict (project_id, user_id) do nothing;
    get diagnostics v_joined = row_count;
  end if;

  update public.pynexus_invites
  set accepted_at = coalesce(accepted_at, now())
  where id = v_invite.id;

  insert into public.pynexus_activity(workspace_id, project_id, actor_id, event_type, details)
  values (
    v_invite.workspace_id, v_invite.project_id, v_user, 'member_joined',
    jsonb_build_object('full_name', v_name, 'project_id', v_invite.project_id)
  );

  return jsonb_build_object(
    'ok', true,
    'project_id', v_invite.project_id,
    'projects_joined', v_joined
  );
end;
$$;

-- Enforce task editing against project membership, not a workspace-wide role.
create or replace function public.pynexus_update_task(p_task_id uuid, p_updates jsonb)
returns jsonb language plpgsql security definer set search_path = '' as $$
declare
  v_task public.pynexus_tasks%rowtype;
  v_role text;
  v_key text;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;

  select * into v_task from public.pynexus_tasks where id = p_task_id for update;
  if v_task.id is null then raise exception 'Task not found'; end if;

  select pm.role into v_role
  from public.pynexus_project_members pm
  where pm.project_id = v_task.project_id and pm.user_id = auth.uid();

  if v_role is null then raise exception 'You do not have access to this project'; end if;

  if v_role <> 'admin' then
    if v_task.assignee_id is distinct from auth.uid() then
      raise exception 'Only the task assignee or a project admin can update this task';
    end if;
    for v_key in select jsonb_object_keys(coalesce(p_updates, '{}'::jsonb)) loop
      if v_key not in ('status', 'description') then
        raise exception 'Members may only update task status and description';
      end if;
    end loop;
  else
    if p_updates ? 'assignee_id'
      and nullif(p_updates ->> 'assignee_id', '') is not null
      and not exists (
        select 1 from public.pynexus_project_members pm
        where pm.project_id = v_task.project_id
          and pm.user_id = (p_updates ->> 'assignee_id')::uuid
      ) then
      raise exception 'Assignee must be a member of this project';
    end if;
  end if;

  update public.pynexus_tasks
  set title = coalesce(p_updates ->> 'title', title),
      description = case when p_updates ? 'description'
        then coalesce(p_updates ->> 'description', '') else description end,
      status = coalesce(p_updates ->> 'status', status),
      priority = coalesce(p_updates ->> 'priority', priority),
      assignee_id = case when p_updates ? 'assignee_id'
        then nullif(p_updates ->> 'assignee_id', '')::uuid else assignee_id end,
      due_date = case when p_updates ? 'due_date'
        then nullif(p_updates ->> 'due_date', '')::date else due_date end
  where id = p_task_id returning * into v_task;

  insert into public.pynexus_activity(
    workspace_id, project_id, task_id, actor_id, event_type, details
  )
  values (
    v_task.workspace_id, v_task.project_id, v_task.id, auth.uid(),
    'task_updated',
    jsonb_build_object('status', v_task.status, 'title', v_task.title)
  );
  return to_jsonb(v_task);
end;
$$;

-- Project-scoped RLS policies.
drop policy if exists pynexus_members_read on public.pynexus_members;
create policy pynexus_members_read on public.pynexus_members
for select to authenticated
using (pynexus_private.can_view_member_profile(user_id));
drop policy if exists pynexus_members_admin_update on public.pynexus_members;
drop policy if exists pynexus_members_admin_delete on public.pynexus_members;

alter table public.pynexus_project_members enable row level security;
drop policy if exists pynexus_project_members_read on public.pynexus_project_members;
create policy pynexus_project_members_read on public.pynexus_project_members
for select to authenticated using (pynexus_private.is_project_member(project_id));
drop policy if exists pynexus_project_members_admin_insert on public.pynexus_project_members;
create policy pynexus_project_members_admin_insert on public.pynexus_project_members
for insert to authenticated
with check (pynexus_private.is_project_admin(project_id) and invited_by = (select auth.uid()));
drop policy if exists pynexus_project_members_admin_update on public.pynexus_project_members;
create policy pynexus_project_members_admin_update on public.pynexus_project_members
for update to authenticated
using (pynexus_private.is_project_admin(project_id))
with check (pynexus_private.is_project_admin(project_id));
drop policy if exists pynexus_project_members_admin_delete on public.pynexus_project_members;
create policy pynexus_project_members_admin_delete on public.pynexus_project_members
for delete to authenticated using (pynexus_private.is_project_admin(project_id));

drop policy if exists pynexus_projects_read on public.pynexus_projects;
create policy pynexus_projects_read on public.pynexus_projects
for select to authenticated using (pynexus_private.is_project_member(id));
drop policy if exists pynexus_projects_admin_insert on public.pynexus_projects;
create policy pynexus_projects_create on public.pynexus_projects
for insert to authenticated
with check (pynexus_private.is_member(workspace_id) and created_by = (select auth.uid()));
drop policy if exists pynexus_projects_admin_update on public.pynexus_projects;
create policy pynexus_projects_admin_update on public.pynexus_projects
for update to authenticated
using (pynexus_private.is_project_admin(id))
with check (pynexus_private.is_project_admin(id));
drop policy if exists pynexus_projects_admin_delete on public.pynexus_projects;
create policy pynexus_projects_admin_delete on public.pynexus_projects
for delete to authenticated using (pynexus_private.is_project_admin(id));

drop policy if exists pynexus_tasks_read on public.pynexus_tasks;
create policy pynexus_tasks_read on public.pynexus_tasks
for select to authenticated using (pynexus_private.is_project_member(project_id));
drop policy if exists pynexus_tasks_admin_insert on public.pynexus_tasks;
create policy pynexus_tasks_admin_insert on public.pynexus_tasks
for insert to authenticated
with check (
  pynexus_private.is_project_admin(project_id)
  and created_by = (select auth.uid())
  and exists (
    select 1 from public.pynexus_projects p
    where p.id = pynexus_tasks.project_id and p.workspace_id = pynexus_tasks.workspace_id
  )
  and (
    assignee_id is null or exists (
      select 1 from public.pynexus_project_members pm
      where pm.project_id = pynexus_tasks.project_id and pm.user_id = pynexus_tasks.assignee_id
    )
  )
);
drop policy if exists pynexus_tasks_admin_delete on public.pynexus_tasks;
create policy pynexus_tasks_admin_delete on public.pynexus_tasks
for delete to authenticated using (pynexus_private.is_project_admin(project_id));

drop policy if exists pynexus_invites_admin_read on public.pynexus_invites;
create policy pynexus_invites_admin_read on public.pynexus_invites
for select to authenticated
using (
  (project_id is not null and pynexus_private.is_project_admin(project_id))
  or (project_id is null and pynexus_private.is_admin(workspace_id))
);
drop policy if exists pynexus_invites_admin_insert on public.pynexus_invites;
create policy pynexus_invites_admin_insert on public.pynexus_invites
for insert to authenticated
with check (
  created_by = (select auth.uid())
  and (
    (project_id is not null and pynexus_private.is_project_admin(project_id))
    or (project_id is null and pynexus_private.is_admin(workspace_id))
  )
);
drop policy if exists pynexus_invites_admin_update on public.pynexus_invites;
create policy pynexus_invites_admin_update on public.pynexus_invites
for update to authenticated
using (
  (project_id is not null and pynexus_private.is_project_admin(project_id))
  or (project_id is null and pynexus_private.is_admin(workspace_id))
)
with check (
  (project_id is not null and pynexus_private.is_project_admin(project_id))
  or (project_id is null and pynexus_private.is_admin(workspace_id))
);

drop policy if exists pynexus_share_admin_read on public.pynexus_share_links;
create policy pynexus_share_admin_read on public.pynexus_share_links
for select to authenticated using (pynexus_private.is_project_admin(project_id));
drop policy if exists pynexus_share_admin_insert on public.pynexus_share_links;
create policy pynexus_share_admin_insert on public.pynexus_share_links
for insert to authenticated
with check (
  pynexus_private.is_project_admin(project_id)
  and created_by = (select auth.uid())
  and exists (
    select 1 from public.pynexus_projects p
    where p.id = pynexus_share_links.project_id
      and p.workspace_id = pynexus_share_links.workspace_id
  )
);
drop policy if exists pynexus_share_admin_update on public.pynexus_share_links;
create policy pynexus_share_admin_update on public.pynexus_share_links
for update to authenticated
using (pynexus_private.is_project_admin(project_id))
with check (pynexus_private.is_project_admin(project_id));

drop policy if exists pynexus_activity_read on public.pynexus_activity;
create policy pynexus_activity_read on public.pynexus_activity
for select to authenticated
using (
  (project_id is not null and pynexus_private.is_project_member(project_id))
  or (project_id is null and pynexus_private.is_member(workspace_id))
);
drop policy if exists pynexus_activity_insert on public.pynexus_activity;
create policy pynexus_activity_insert on public.pynexus_activity
for insert to authenticated
with check (
  actor_id = (select auth.uid())
  and pynexus_private.is_member(workspace_id)
  and (project_id is null or pynexus_private.is_project_member(project_id))
);

grant select, insert, update, delete on public.pynexus_project_members to authenticated;
grant select on public.pynexus_members to authenticated;
grant select, insert, update, delete on public.pynexus_projects to authenticated;
grant select, insert, delete on public.pynexus_tasks to authenticated;
grant select, insert, update on public.pynexus_invites to authenticated;
grant select, insert, update on public.pynexus_share_links to authenticated;
grant select, insert on public.pynexus_activity to authenticated;

update public.pynexus_system_config
set bootstrap_hash = null, bootstrapped_at = coalesce(bootstrapped_at, now())
where singleton = true;

revoke all on function public.pynexus_handle_new_user() from public, anon, authenticated;
revoke all on function public.pynexus_add_project_owner() from public, anon, authenticated;
revoke all on function public.pynexus_accept_invite(text) from public, anon;
grant execute on function public.pynexus_accept_invite(text) to authenticated;
revoke all on function public.pynexus_update_task(uuid,jsonb) from public, anon;
grant execute on function public.pynexus_update_task(uuid,jsonb) to authenticated;

revoke all on function pynexus_private.is_project_member(uuid) from public, anon;
revoke all on function pynexus_private.is_project_admin(uuid) from public, anon;
revoke all on function pynexus_private.can_view_member_profile(uuid) from public, anon;
grant execute on function pynexus_private.is_project_member(uuid) to authenticated;
grant execute on function pynexus_private.is_project_admin(uuid) to authenticated;
grant execute on function pynexus_private.can_view_member_profile(uuid) to authenticated;
