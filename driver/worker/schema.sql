create table if not exists instances(instance_id text primary key, cls text, data text);
create table if not exists runs(run_id text primary key, token text unique, group_id text, parent_id text, instance_id text, arm text, role text, mode text,
  model text, budget real, spent real default 0, config text, status text, created integer, finished integer, result text);
create index if not exists runs_group on runs(group_id);
create table if not exists calls(id integer primary key autoincrement, run_id text, provider text, model text, in_tok integer, cached_tok integer, out_tok integer, cost real, ts integer);
create index if not exists calls_run on calls(run_id);
create table if not exists caps(provider text primary key, cap real, spent real default 0);
create table if not exists board(seq integer primary key autoincrement, group_id text, run_id text, author text, body text, ts integer);
create index if not exists board_group on board(group_id, seq);
create table if not exists traj(run_id text, seq integer, body text, primary key(run_id, seq));
