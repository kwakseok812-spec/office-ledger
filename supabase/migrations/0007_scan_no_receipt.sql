-- 0007: 「영수증 없이 말로 지시받아 사무소가 넣은 건」을 영수증 스캔 건과 구분한다 (O-0979)
-- 서버에 이미 있는 건·기능은 건드리지 않고, 칸 하나와 작은 함수 하나와 보호 트리거 하나만 더한다.
--   * ex_tx.no_receipt : true 면 영수증 없이 넣은 건. 기본 false(지금까지의 모든 건·옛 호출은 그대로 영수증 스캔 건).
--   * ex_scan_mark_no_receipt(scan_id) : ex-scan 의 register 가 no_receipt:true 를 받았을 때만 부른다.
--   * 보호 트리거 : 로그인한 사람(앱)은 이 칸을 못 바꾼다(출처 source 를 못 바꾸는 것과 같은 이유).
-- 정정·취소(ex_scan_fix·ex_scan_cancel)와 하루 등록 상한은 source='scan' 기준이라 그대로 적용된다(바꾸지 않음).
-- 적용 순서: 이 SQL → 그 다음 Edge 함수 ex-scan. (Edge 를 먼저 올리면 no_receipt 등록이 「표시 실패」를 돌려줌 — 등록 자체는 됨)
begin;

alter table public.ex_tx add column if not exists no_receipt boolean not null default false;

-- 주의: 이 트리거 이름(ex_tx_keep_no_receipt)을 바꾸지 말 것. 같은 표의 ex_tx_before 트리거(updated_at 을 now() 로 바꿈)가 먼저 돌고 이 트리거가 나중에 돌아야
--       「표시만 바뀐 서버측 수정은 updated_at 유지」가 성립한다(같은 시점의 트리거는 이름 순서로 돈다: ex_tx_before < ex_tx_keep_no_receipt).
create or replace function public.ex_tx_keep_no_receipt() returns trigger
language plpgsql set search_path = public as $$
begin
  if tg_op = 'UPDATE' then
    if auth.uid() is not null then                                     -- 앱(로그인한 사람)이 보낸 수정이면 이 칸은 그대로
      new.no_receipt := old.no_receipt;
    elsif new.no_receipt is distinct from old.no_receipt then          -- 서버 쪽(함수·SQL 편집기)이 표시만 바꾼 경우:
      new.updated_at := old.updated_at;                                -- 수정 시각은 그대로 둔다(바뀌면 「대표님이 손댔다」로 보여 24시간 정정이 막힘)
    end if;
  end if;
  return new;
end $$;
drop trigger if exists ex_tx_keep_no_receipt on public.ex_tx;
create trigger ex_tx_keep_no_receipt before update on public.ex_tx for each row execute function public.ex_tx_keep_no_receipt();

create or replace function public.ex_scan_mark_no_receipt(p_scan_id text) returns jsonb
language plpgsql security definer set search_path = public as $$
declare uid uuid; r ex_tx%rowtype;
begin
  select user_id into uid from ex_auth_state where slot = 1;
  if uid is null then raise exception 'not_ready'; end if;
  if p_scan_id is null or p_scan_id !~ '^[0-9a-f]{8}$' then raise exception 'bad_scan_id'; end if;
  select * into r from ex_tx where user_id = uid and scan_id = p_scan_id for update;
  if not found then raise exception 'not_found'; end if;
  if r.source <> 'scan' then raise exception 'not_scan'; end if;
  if not r.no_receipt then
    update ex_tx set no_receipt = true where id = r.id;   -- 수정 시각은 위 보호 트리거가 그대로 둔다
  end if;
  return jsonb_build_object('id', r.id, 'no_receipt', true);
end $$;

revoke all on function public.ex_scan_mark_no_receipt(text) from public, anon, authenticated;
grant execute on function public.ex_scan_mark_no_receipt(text) to service_role;

commit;
