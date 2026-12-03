-- PyNexus schema migration — SEN GROUP 06
-- Apply using the Supabase SQL editor or migration tooling.
-- All application objects are prefixed pynexus_ to avoid colliding with other apps.
-- Before first-use bootstrap, provision a SHA-256 hash for a one-time setup code
-- into pynexus_system_config.bootstrap_hash. Never store the plaintext code here.

create table if not exists public.pynexus_workspaces (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(btrim(name)) between 2 and 80),
  slug text not null unique,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now()
);

create table if not exists public.pynexus_members (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.pynexus_workspaces(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  full_name text not null check (length(btrim(full_name)) between 2 and 100),
  email text not null,
  role text not null default 'member' check (role in ('admin','member')),
  created_at timestamptz not null default now(),
  unique (workspace_id, user_id)
);

create table if not exists public.pynexus_projects (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.pynexus_workspaces(id) on delete cascade,
  name text not null check (length(btrim(name)) between 2 and 100),
  description text not null default '',
  accent text not null default 'green' check (accent in ('green','blue','amber','violet')),
  is_archived boolean not null default false,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.pynexus_tasks (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.pynexus_workspaces(id) on delete cascade,
  project_id uuid not null references public.pynexus_projects(id) on delete cascade,
  title text not null check (length(btrim(title)) between 2 and 160),
  description text not null default '',
  status text not null default 'todo' check (status in ('todo','in_progress','review','done')),
  priority text not null default 'medium' check (priority in ('low','medium','high','urgent')),
  assignee_id uuid references auth.users(id) on delete set null,
  due_date date,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.pynexus_invites (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.pynexus_workspaces(id) on delete cascade,
  token_hash text not null unique,
  email text,
  role text not null default 'member' check (role = 'member'),
  expires_at timestamptz not null default (now() + interval '7 days'),
  accepted_at timestamptz,
  revoked_at timestamptz,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now()
);

create table if not exists public.pynexus_share_links (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.pynexus_workspaces(id) on delete cascade,
  project_id uuid not null references public.pynexus_projects(id) on delete cascade,
  token_hash text not null unique,
  password_hash text,
  expires_at timestamptz,
  revoked_at timestamptz,
  created_by uuid not null references auth.users(id),
  created_at timestamptz not null default now(),
  last_accessed_at timestamptz
);

create table if not exists public.pynexus_activity (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.pynexus_workspaces(id) on delete cascade,
  project_id uuid references public.pynexus_projects(id) on delete cascade,
  task_id uuid references public.pynexus_tasks(id) on delete set null,
  actor_id uuid not null references auth.users(id),
  event_type text not null,
  details jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.pynexus_system_config (
  singleton boolean primary key default true check (singleton),
  bootstrap_hash text,
  bootstrapped_at timestamptz
);
insert into public.pynexus_system_config(singleton, bootstrap_hash)
values (true, null) on conflict (singleton) do nothing;

create table if not exists public.pynexus_share_attempts (
  token_hash text primary key,
  failed_attempts integer not null default 0 check (failed_attempts >= 0),
  locked_until timestamptz,
  updated_at timestamptz not null default now()
);

-- Query and foreign-key indexes.
create index if not exists pynexus_workspaces_created_by_idx on public.pynexus_workspaces(created_by);
create index if not exists pynexus_members_user_idx on public.pynexus_members(user_id);
create index if not exists pynexus_projects_workspace_idx on public.pynexus_projects(workspace_id, created_at desc);
create index if not exists pynexus_projects_created_by_idx on public.pynexus_projects(created_by);
create index if not exists pynexus_tasks_project_idx on public.pynexus_tasks(project_id, status, created_at desc);
create index if not exists pynexus_tasks_assignee_idx on public.pynexus_tasks(assignee_id);
create index if not exists pynexus_tasks_workspace_idx on public.pynexus_tasks(workspace_id);
create index if not exists pynexus_tasks_created_by_idx on public.pynexus_tasks(created_by);
create index if not exists pynexus_invites_workspace_idx on public.pynexus_invites(workspace_id, created_at desc);
create index if not exists pynexus_invites_created_by_idx on public.pynexus_invites(created_by);
create index if not exists pynexus_share_links_project_idx on public.pynexus_share_links(project_id);
create index if not exists pynexus_share_links_workspace_idx on public.pynexus_share_links(workspace_id);
create index if not exists pynexus_share_links_created_by_idx on public.pynexus_share_links(created_by);
create index if not exists pynexus_activity_workspace_idx on public.pynexus_activity(workspace_id, created_at desc);
create index if not exists pynexus_activity_project_idx on public.pynexus_activity(project_id);
create index if not exists pynexus_activity_task_idx on public.pynexus_activity(task_id);
create index if not exists pynexus_activity_actor_idx on public.pynexus_activity(actor_id);

create or replace function public.pynexus_set_updated_at()
returns trigger language plpgsql set search_path=public,pg_temp as $$
begin new.updated_at=now(); return new; end; $$;

drop trigger if exists pynexus_projects_updated_at on public.pynexus_projects;
create trigger pynexus_projects_updated_at before update on public.pynexus_projects
for each row execute function public.pynexus_set_updated_at();
drop trigger if exists pynexus_tasks_updated_at on public.pynexus_tasks;
create trigger pynexus_tasks_updated_at before update on public.pynexus_tasks
for each row execute function public.pynexus_set_updated_at();

-- These narrow SECURITY DEFINER helpers avoid recursive membership-table RLS.
create schema if not exists pynexus_private;
revoke all on schema pynexus_private from public,anon;
grant usage on schema pynexus_private to authenticated;

create or replace function pynexus_private.current_role(p_workspace_id uuid)
returns text language sql stable security definer set search_path=public,pg_temp as $$
 select m.role from public.pynexus_members m
 where m.workspace_id=p_workspace_id and m.user_id=auth.uid() limit 1
$$;
create or replace function pynexus_private.is_member(p_workspace_id uuid)
returns boolean language sql stable security definer set search_path=public,pg_temp as $$
 select auth.uid() is not null and exists(
  select 1 from public.pynexus_members m
  where m.workspace_id=p_workspace_id and m.user_id=auth.uid()
 )
$$;
create or replace function pynexus_private.is_admin(p_workspace_id uuid)
returns boolean language sql stable security definer set search_path=public,pg_temp as $$
 select pynexus_private.current_role(p_workspace_id)='admin'
$$;

create or replace function public.pynexus_bootstrap_workspace(
 p_workspace_name text, p_admin_name text, p_code_hash text
) returns jsonb language plpgsql security definer set search_path=public,auth,pg_temp as $$
declare
 v_user uuid:=auth.uid(); v_email text; v_workspace uuid; v_project uuid; v_slug text;
begin
 if v_user is null then raise exception 'Sign in before creating the workspace'; end if;
 if length(btrim(coalesce(p_workspace_name,'')))<2 then raise exception 'Workspace name is required'; end if;
 if length(btrim(coalesce(p_admin_name,'')))<2 then raise exception 'Your name is required'; end if;
 select email into v_email from auth.users where id=v_user;
 if v_email is null then raise exception 'Account email is unavailable'; end if;
 perform 1 from public.pynexus_system_config where singleton=true for update;
 if not exists(select 1 from public.pynexus_system_config
  where singleton=true and bootstrap_hash=p_code_hash and bootstrapped_at is null) then
  raise exception 'Setup code is invalid or has already been used';
 end if;
 if exists(select 1 from public.pynexus_workspaces) then raise exception 'Workspace already exists'; end if;
 v_slug:=trim(both '-' from regexp_replace(lower(p_workspace_name),'[^a-z0-9]+','-','g'));
 if v_slug='' then v_slug:='sen-group-06'; end if;
 insert into public.pynexus_workspaces(name,slug,created_by)
 values(btrim(p_workspace_name),v_slug,v_user) returning id into v_workspace;
 insert into public.pynexus_members(workspace_id,user_id,full_name,email,role)
 values(v_workspace,v_user,btrim(p_admin_name),v_email,'admin');
 insert into public.pynexus_projects(workspace_id,name,description,accent,created_by)
 values(v_workspace,'PyNexus Board',
 'The shared workspace for SEN GROUP 06. Plan, assign and track your work here.','green',v_user)
 returning id into v_project;
 insert into public.pynexus_activity(workspace_id,project_id,actor_id,event_type,details)
 values(v_workspace,v_project,v_user,'workspace_created',
 jsonb_build_object('workspace_name',btrim(p_workspace_name)));
 update public.pynexus_system_config set bootstrap_hash=null,bootstrapped_at=now()
 where singleton=true;
 return jsonb_build_object('workspace_id',v_workspace,'project_id',v_project);
end; $$;

create or replace function public.pynexus_accept_invite(p_token_hash text,p_full_name text)
returns jsonb language plpgsql security definer set search_path=public,auth,pg_temp as $$
declare
 v_user uuid:=auth.uid(); v_email text; v_invite public.pynexus_invites%rowtype; v_member uuid;
begin
 if v_user is null then raise exception 'Sign in before accepting an invite'; end if;
 if length(btrim(coalesce(p_full_name,'')))<2 then raise exception 'Your name is required'; end if;
 select email into v_email from auth.users where id=v_user;
 select * into v_invite from public.pynexus_invites where token_hash=p_token_hash
 and accepted_at is null and revoked_at is null and expires_at>now() for update;
 if v_invite.id is null then raise exception 'Invite is invalid, expired or already used'; end if;
 if v_invite.email is not null and lower(v_invite.email)<>lower(v_email) then
  raise exception 'This invite was issued for a different email address';
 end if;
 insert into public.pynexus_members(workspace_id,user_id,full_name,email,role)
 values(v_invite.workspace_id,v_user,btrim(p_full_name),v_email,'member')
 on conflict(workspace_id,user_id) do update set full_name=excluded.full_name
 returning id into v_member;
 update public.pynexus_invites set accepted_at=now() where id=v_invite.id;
 insert into public.pynexus_activity(workspace_id,actor_id,event_type,details)
 values(v_invite.workspace_id,v_user,'member_joined',jsonb_build_object('full_name',btrim(p_full_name)));
 return jsonb_build_object('workspace_id',v_invite.workspace_id,'member_id',v_member);
end; $$;

create or replace function public.pynexus_update_task(p_task_id uuid,p_updates jsonb)
returns jsonb language plpgsql security definer set search_path=public,pg_temp as $$
declare
 v_task public.pynexus_tasks%rowtype; v_role text; v_key text;
begin
 if auth.uid() is null then raise exception 'Authentication required'; end if;
 select * into v_task from public.pynexus_tasks where id=p_task_id for update;
 if v_task.id is null then raise exception 'Task not found'; end if;
 v_role:=pynexus_private.current_role(v_task.workspace_id);
 if v_role is null then raise exception 'You are not a workspace member'; end if;
 if v_role<>'admin' then
  if v_task.assignee_id is distinct from auth.uid() then raise exception 'Only the assignee or an admin can update this task'; end if;
  for v_key in select jsonb_object_keys(coalesce(p_updates,'{}'::jsonb)) loop
   if v_key not in ('status','description') then
    raise exception 'Members may only update task status and description';
   end if;
  end loop;
 else
  if p_updates ? 'assignee_id' and nullif(p_updates->>'assignee_id','') is not null
   and not exists(select 1 from public.pynexus_members m
    where m.workspace_id=v_task.workspace_id and m.user_id=(p_updates->>'assignee_id')::uuid) then
    raise exception 'Assignee must be a member of this workspace';
  end if;
 end if;
 update public.pynexus_tasks set
  title=coalesce(p_updates->>'title',title),
  description=case when p_updates?'description' then coalesce(p_updates->>'description','') else description end,
  status=coalesce(p_updates->>'status',status),
  priority=coalesce(p_updates->>'priority',priority),
  assignee_id=case when p_updates?'assignee_id' then nullif(p_updates->>'assignee_id','')::uuid else assignee_id end,
  due_date=case when p_updates?'due_date' then nullif(p_updates->>'due_date','')::date else due_date end
 where id=p_task_id returning * into v_task;
 insert into public.pynexus_activity(workspace_id,project_id,task_id,actor_id,event_type,details)
 values(v_task.workspace_id,v_task.project_id,v_task.id,auth.uid(),'task_updated',
 jsonb_build_object('status',v_task.status,'title',v_task.title));
 return to_jsonb(v_task);
end; $$;

create or replace function public.pynexus_get_shared_project(p_token_hash text,p_password_hash text default null)
returns jsonb language plpgsql security definer set search_path=public,pg_temp as $$
declare
 v_link public.pynexus_share_links%rowtype;
 v_project public.pynexus_projects%rowtype;
 v_tasks jsonb;
 v_attempt public.pynexus_share_attempts%rowtype;
begin
 select * into v_link from public.pynexus_share_links
 where token_hash=p_token_hash and revoked_at is null
 and (expires_at is null or expires_at>now()) limit 1;
 if v_link.id is null then return jsonb_build_object('error','This share link is invalid or has expired'); end if;

 if v_link.password_hash is not null then
  insert into public.pynexus_share_attempts(token_hash) values(p_token_hash)
  on conflict(token_hash) do nothing;
  select * into v_attempt from public.pynexus_share_attempts
  where token_hash=p_token_hash for update;
  if v_attempt.locked_until is not null and v_attempt.locked_until>now() then
   return jsonb_build_object('locked',true,'retry_at',v_attempt.locked_until);
  elsif v_attempt.locked_until is not null then
   update public.pynexus_share_attempts set failed_attempts=0,locked_until=null,updated_at=now()
   where token_hash=p_token_hash;
  end if;
  if p_password_hash is null then return jsonb_build_object('needs_password',true); end if;
  if v_link.password_hash is distinct from p_password_hash then
   update public.pynexus_share_attempts
   set failed_attempts=failed_attempts+1,
       locked_until=case when failed_attempts+1>=5 then now()+interval '15 minutes' else null end,
       updated_at=now()
   where token_hash=p_token_hash;
   return jsonb_build_object('needs_password',true);
  end if;
  update public.pynexus_share_attempts set failed_attempts=0,locked_until=null,updated_at=now()
  where token_hash=p_token_hash;
 end if;

 select * into v_project from public.pynexus_projects where id=v_link.project_id;
 if v_project.id is null then return jsonb_build_object('error','Project not found'); end if;
 update public.pynexus_share_links set last_accessed_at=now() where id=v_link.id;
 select coalesce(jsonb_agg(item order by sort_order,created_at),'[]'::jsonb) into v_tasks from (
  select jsonb_build_object('id',t.id,'title',t.title,'description',t.description,
   'status',t.status,'priority',t.priority,'due_date',t.due_date,'assignee_name',m.full_name) item,
   case t.status when 'todo' then 1 when 'in_progress' then 2 when 'review' then 3 else 4 end sort_order,
   t.created_at
  from public.pynexus_tasks t left join public.pynexus_members m
   on m.workspace_id=t.workspace_id and m.user_id=t.assignee_id
  where t.project_id=v_project.id
 ) q;
 return jsonb_build_object('needs_password',false,
  'project',jsonb_build_object('id',v_project.id,'name',v_project.name,'description',v_project.description),
  'tasks',v_tasks);
end; $$;

-- Enable RLS for every application table.
alter table public.pynexus_workspaces enable row level security;
alter table public.pynexus_members enable row level security;
alter table public.pynexus_projects enable row level security;
alter table public.pynexus_tasks enable row level security;
alter table public.pynexus_invites enable row level security;
alter table public.pynexus_share_links enable row level security;
alter table public.pynexus_activity enable row level security;
alter table public.pynexus_system_config enable row level security;
alter table public.pynexus_share_attempts enable row level security;

-- Private state has explicit deny policies and no table grants.
drop policy if exists pynexus_system_config_deny on public.pynexus_system_config;
create policy pynexus_system_config_deny on public.pynexus_system_config
for all to anon,authenticated using(false) with check(false);
drop policy if exists pynexus_share_attempts_deny on public.pynexus_share_attempts;
create policy pynexus_share_attempts_deny on public.pynexus_share_attempts
for all to anon,authenticated using(false) with check(false);

drop policy if exists pynexus_workspaces_read on public.pynexus_workspaces;
create policy pynexus_workspaces_read on public.pynexus_workspaces for select to authenticated
 using(pynexus_private.is_member(id));

drop policy if exists pynexus_members_read on public.pynexus_members;
create policy pynexus_members_read on public.pynexus_members for select to authenticated
 using(user_id=(select auth.uid()) or pynexus_private.is_member(workspace_id));
drop policy if exists pynexus_members_admin_update on public.pynexus_members;
create policy pynexus_members_admin_update on public.pynexus_members for update to authenticated
 using(pynexus_private.is_admin(workspace_id)) with check(pynexus_private.is_admin(workspace_id));
drop policy if exists pynexus_members_admin_delete on public.pynexus_members;
create policy pynexus_members_admin_delete on public.pynexus_members for delete to authenticated
 using(pynexus_private.is_admin(workspace_id));

drop policy if exists pynexus_projects_read on public.pynexus_projects;
create policy pynexus_projects_read on public.pynexus_projects for select to authenticated
 using(pynexus_private.is_member(workspace_id));
drop policy if exists pynexus_projects_admin_insert on public.pynexus_projects;
create policy pynexus_projects_admin_insert on public.pynexus_projects for insert to authenticated
 with check(pynexus_private.is_admin(workspace_id) and created_by=(select auth.uid()));
drop policy if exists pynexus_projects_admin_update on public.pynexus_projects;
create policy pynexus_projects_admin_update on public.pynexus_projects for update to authenticated
 using(pynexus_private.is_admin(workspace_id)) with check(pynexus_private.is_admin(workspace_id));
drop policy if exists pynexus_projects_admin_delete on public.pynexus_projects;
create policy pynexus_projects_admin_delete on public.pynexus_projects for delete to authenticated
 using(pynexus_private.is_admin(workspace_id));

drop policy if exists pynexus_tasks_read on public.pynexus_tasks;
create policy pynexus_tasks_read on public.pynexus_tasks for select to authenticated
 using(pynexus_private.is_member(workspace_id));
drop policy if exists pynexus_tasks_admin_insert on public.pynexus_tasks;
create policy pynexus_tasks_admin_insert on public.pynexus_tasks for insert to authenticated
 with check(pynexus_private.is_admin(pynexus_tasks.workspace_id)
 and pynexus_tasks.created_by=(select auth.uid())
 and exists(select 1 from public.pynexus_projects p where p.id=pynexus_tasks.project_id
  and p.workspace_id=pynexus_tasks.workspace_id)
 and (pynexus_tasks.assignee_id is null or exists(select 1 from public.pynexus_members m
  where m.workspace_id=pynexus_tasks.workspace_id and m.user_id=pynexus_tasks.assignee_id)));
drop policy if exists pynexus_tasks_admin_delete on public.pynexus_tasks;
create policy pynexus_tasks_admin_delete on public.pynexus_tasks for delete to authenticated
 using(pynexus_private.is_admin(workspace_id));

drop policy if exists pynexus_invites_admin_read on public.pynexus_invites;
create policy pynexus_invites_admin_read on public.pynexus_invites for select to authenticated
 using(pynexus_private.is_admin(workspace_id));
drop policy if exists pynexus_invites_admin_insert on public.pynexus_invites;
create policy pynexus_invites_admin_insert on public.pynexus_invites for insert to authenticated
 with check(pynexus_private.is_admin(workspace_id) and created_by=(select auth.uid()));
drop policy if exists pynexus_invites_admin_update on public.pynexus_invites;
create policy pynexus_invites_admin_update on public.pynexus_invites for update to authenticated
 using(pynexus_private.is_admin(workspace_id)) with check(pynexus_private.is_admin(workspace_id));

drop policy if exists pynexus_share_admin_read on public.pynexus_share_links;
create policy pynexus_share_admin_read on public.pynexus_share_links for select to authenticated
 using(pynexus_private.is_admin(workspace_id));
drop policy if exists pynexus_share_admin_insert on public.pynexus_share_links;
create policy pynexus_share_admin_insert on public.pynexus_share_links for insert to authenticated
 with check(pynexus_private.is_admin(pynexus_share_links.workspace_id)
 and pynexus_share_links.created_by=(select auth.uid())
 and exists(select 1 from public.pynexus_projects p where p.id=pynexus_share_links.project_id
  and p.workspace_id=pynexus_share_links.workspace_id));
drop policy if exists pynexus_share_admin_update on public.pynexus_share_links;
create policy pynexus_share_admin_update on public.pynexus_share_links for update to authenticated
 using(pynexus_private.is_admin(workspace_id)) with check(pynexus_private.is_admin(workspace_id));

drop policy if exists pynexus_activity_read on public.pynexus_activity;
create policy pynexus_activity_read on public.pynexus_activity for select to authenticated
 using(pynexus_private.is_member(workspace_id));
drop policy if exists pynexus_activity_insert on public.pynexus_activity;
create policy pynexus_activity_insert on public.pynexus_activity for insert to authenticated
 with check(pynexus_private.is_member(workspace_id) and actor_id=(select auth.uid()));

-- Least-privilege grants.
grant usage on schema public to anon,authenticated;
grant usage on schema pynexus_private to authenticated;
grant select on public.pynexus_workspaces,public.pynexus_members,public.pynexus_projects,
 public.pynexus_tasks,public.pynexus_invites,public.pynexus_share_links,public.pynexus_activity
 to authenticated;
grant update,delete on public.pynexus_members to authenticated;
grant insert,update,delete on public.pynexus_projects to authenticated;
grant insert,delete on public.pynexus_tasks to authenticated;
grant insert,update on public.pynexus_invites to authenticated;
grant insert,update on public.pynexus_share_links to authenticated;
grant insert on public.pynexus_activity to authenticated;
revoke all on public.pynexus_system_config from anon,authenticated;
revoke all on public.pynexus_share_attempts from anon,authenticated;

revoke all on function pynexus_private.current_role(uuid) from public,anon;
revoke all on function pynexus_private.is_member(uuid) from public,anon;
revoke all on function pynexus_private.is_admin(uuid) from public,anon;
grant execute on function pynexus_private.current_role(uuid) to authenticated;
grant execute on function pynexus_private.is_member(uuid) to authenticated;
grant execute on function pynexus_private.is_admin(uuid) to authenticated;

revoke all on function public.pynexus_bootstrap_workspace(text,text,text) from public,anon;
grant execute on function public.pynexus_bootstrap_workspace(text,text,text) to authenticated;
revoke all on function public.pynexus_accept_invite(text,text) from public,anon;
grant execute on function public.pynexus_accept_invite(text,text) to authenticated;
revoke all on function public.pynexus_update_task(uuid,jsonb) from public,anon;
grant execute on function public.pynexus_update_task(uuid,jsonb) to authenticated;
revoke all on function public.pynexus_get_shared_project(text,text) from public;
grant execute on function public.pynexus_get_shared_project(text,text) to anon,authenticated;
