-- PyNexus migration 002: matric numbers and deterministic identity onboarding.
-- Stores the student identifier in the workspace membership profile, not in
-- authorization claims. Uniqueness is enforced per workspace.

alter table public.pynexus_members
  add column if not exists matric_number text;

-- Preserve any pre-existing member rows with an explicit legacy marker.
update public.pynexus_members
set matric_number = 'LEGACY-' || upper(substr(replace(user_id::text, '-', ''), 1, 12))
where matric_number is null;

alter table public.pynexus_members
  alter column matric_number set not null;

do $$
begin
  if not exists (
    select 1 from pg_constraint
    where conname = 'pynexus_members_matric_format_check'
      and conrelid = 'public.pynexus_members'::regclass
  ) then
    alter table public.pynexus_members
      add constraint pynexus_members_matric_format_check
      check (matric_number ~ '^[A-Z0-9][A-Z0-9/.-]{4,29}$');
  end if;
end $$;

create unique index if not exists pynexus_members_workspace_matric_unique
  on public.pynexus_members(workspace_id, matric_number);

-- The function signatures change so the matric number is required by the
-- database, not merely checked in the browser or Flask controller.
drop function if exists public.pynexus_bootstrap_workspace(text,text,text);
drop function if exists public.pynexus_accept_invite(text,text);

create function public.pynexus_bootstrap_workspace(
  p_workspace_name text,
  p_admin_name text,
  p_admin_matric_number text,
  p_code_hash text
) returns jsonb
language plpgsql
security definer
set search_path = public, auth, pg_temp
as $$
declare
  v_user uuid := auth.uid();
  v_email text;
  v_workspace uuid;
  v_project uuid;
  v_slug text;
  v_matric text;
begin
  if v_user is null then
    raise exception 'Sign in before creating the workspace';
  end if;
  if length(btrim(coalesce(p_workspace_name, ''))) < 2 then
    raise exception 'Workspace name is required';
  end if;
  if length(btrim(coalesce(p_admin_name, ''))) < 2 then
    raise exception 'Your name is required';
  end if;

  v_matric := regexp_replace(upper(btrim(coalesce(p_admin_matric_number, ''))), '\s+', '', 'g');
  if v_matric !~ '^[A-Z0-9][A-Z0-9/.-]{4,29}$' then
    raise exception 'Enter a valid matric number (5–30 letters, numbers, /, . or -)';
  end if;

  select email into v_email from auth.users where id = v_user;
  if v_email is null then
    raise exception 'Account email is unavailable';
  end if;

  perform 1 from public.pynexus_system_config where singleton = true for update;
  if not exists (
    select 1 from public.pynexus_system_config
    where singleton = true
      and bootstrap_hash = p_code_hash
      and bootstrapped_at is null
  ) then
    raise exception 'Setup code is invalid or has already been used';
  end if;
  if exists(select 1 from public.pynexus_workspaces) then
    raise exception 'Workspace already exists';
  end if;

  v_slug := trim(both '-' from regexp_replace(lower(p_workspace_name), '[^a-z0-9]+', '-', 'g'));
  if v_slug = '' then v_slug := 'sen-group-06'; end if;

  insert into public.pynexus_workspaces(name, slug, created_by)
  values(btrim(p_workspace_name), v_slug, v_user)
  returning id into v_workspace;

  insert into public.pynexus_members(workspace_id, user_id, full_name, email, matric_number, role)
  values(v_workspace, v_user, btrim(p_admin_name), v_email, v_matric, 'admin');

  insert into public.pynexus_projects(workspace_id, name, description, accent, created_by)
  values(v_workspace, 'PyNexus Board',
    'The shared workspace for SEN GROUP 06. Plan, assign and track your work here.',
    'green', v_user)
  returning id into v_project;

  insert into public.pynexus_activity(workspace_id, project_id, actor_id, event_type, details)
  values(v_workspace, v_project, v_user, 'workspace_created',
    jsonb_build_object('workspace_name', btrim(p_workspace_name)));

  update public.pynexus_system_config
  set bootstrap_hash = null, bootstrapped_at = now()
  where singleton = true;

  return jsonb_build_object('workspace_id', v_workspace, 'project_id', v_project);
end;
$$;

create function public.pynexus_accept_invite(
  p_token_hash text,
  p_full_name text,
  p_matric_number text
) returns jsonb
language plpgsql
security definer
set search_path = public, auth, pg_temp
as $$
declare
  v_user uuid := auth.uid();
  v_email text;
  v_invite public.pynexus_invites%rowtype;
  v_member uuid;
  v_matric text;
begin
  if v_user is null then
    raise exception 'Sign in before accepting an invite';
  end if;
  if length(btrim(coalesce(p_full_name, ''))) < 2 then
    raise exception 'Your name is required';
  end if;

  v_matric := regexp_replace(upper(btrim(coalesce(p_matric_number, ''))), '\s+', '', 'g');
  if v_matric !~ '^[A-Z0-9][A-Z0-9/.-]{4,29}$' then
    raise exception 'Enter a valid matric number (5–30 letters, numbers, /, . or -)';
  end if;

  select email into v_email from auth.users where id = v_user;
  select * into v_invite
  from public.pynexus_invites
  where token_hash = p_token_hash
    and accepted_at is null
    and revoked_at is null
    and expires_at > now()
  for update;

  if v_invite.id is null then
    raise exception 'Invite is invalid, expired or already used';
  end if;
  if v_invite.email is not null and lower(v_invite.email) <> lower(v_email) then
    raise exception 'This invite was issued for a different email address';
  end if;
  if exists (
    select 1 from public.pynexus_members
    where workspace_id = v_invite.workspace_id
      and matric_number = v_matric
      and user_id <> v_user
  ) then
    raise exception 'That matric number is already registered in this workspace';
  end if;

  insert into public.pynexus_members(workspace_id, user_id, full_name, email, matric_number, role)
  values(v_invite.workspace_id, v_user, btrim(p_full_name), v_email, v_matric, 'member')
  on conflict(workspace_id, user_id) do update
    set full_name = excluded.full_name,
        matric_number = excluded.matric_number
  returning id into v_member;

  update public.pynexus_invites set accepted_at = now() where id = v_invite.id;
  insert into public.pynexus_activity(workspace_id, actor_id, event_type, details)
  values(v_invite.workspace_id, v_user, 'member_joined',
    jsonb_build_object('full_name', btrim(p_full_name), 'matric_number', v_matric));

  return jsonb_build_object('workspace_id', v_invite.workspace_id, 'member_id', v_member);
end;
$$;

revoke all on function public.pynexus_bootstrap_workspace(text,text,text,text) from public, anon;
grant execute on function public.pynexus_bootstrap_workspace(text,text,text,text) to authenticated;
revoke all on function public.pynexus_accept_invite(text,text,text) from public, anon;
grant execute on function public.pynexus_accept_invite(text,text,text) to authenticated;
