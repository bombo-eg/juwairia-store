-- Storefront production hardening + catalog merchandising fields
alter table public.products add column if not exists personality text not null default 'M';
alter table public.products add column if not exists is_new boolean not null default false;
alter table public.products add column if not exists best_seller boolean not null default false;
alter table public.products add column if not exists lookbook boolean not null default false;

-- Public checkout is only permitted through the trusted transactional RPC.
drop policy if exists "orders public create" on public.orders;
drop policy if exists "order items public create" on public.order_items;
revoke insert, update, delete on public.orders from anon, authenticated;
revoke insert, update, delete on public.order_items from anon, authenticated;
grant select on public.products to anon, authenticated;
grant select, insert, update, delete on public.products to authenticated;
grant select on public.orders, public.order_items to authenticated;

create or replace function public.place_order(
  p_customer_name text, p_phone text, p_address text,
  p_payment_method text, p_items jsonb, p_notes text default ''
) returns jsonb
language plpgsql security definer
set search_path = public, pg_temp
as $$
declare
  v_order_id uuid;
  v_order_number bigint;
  v_subtotal numeric(10,2) := 0;
  v_item jsonb;
  v_product public.products%rowtype;
  v_qty integer;
  v_name text := trim(coalesce(p_customer_name,''));
  v_phone text := regexp_replace(coalesce(p_phone,''), '\s', '', 'g');
  v_address text := trim(coalesce(p_address,''));
begin
  if length(v_name) not between 2 and 120 then raise exception 'Please enter a valid full name.'; end if;
  if v_phone !~ '^01[0-9]{9}$' then raise exception 'Please enter a valid Egyptian mobile number.'; end if;
  if length(v_address) not between 8 and 500 then raise exception 'Please enter a complete delivery address.'; end if;
  if p_payment_method is null or p_payment_method not in ('cod','instapay') then raise exception 'Invalid payment method.'; end if;
  if p_items is null or jsonb_typeof(p_items) is distinct from 'array' or jsonb_array_length(p_items) < 1 or jsonb_array_length(p_items) > 50 then
    raise exception 'Your bag is empty or contains too many items.';
  end if;

  if (select count(*) from jsonb_array_elements(p_items)) <>
     (select count(distinct value->>'id') from jsonb_array_elements(p_items)) then
    raise exception 'Duplicate products in checkout payload.';
  end if;

  for v_item in select value from jsonb_array_elements(p_items) order by (value->>'id')::bigint
  loop
    if coalesce(v_item->>'id','') !~ '^[0-9]+$' or coalesce(v_item->>'quantity','') !~ '^[0-9]+$' then
      raise exception 'Invalid item in your bag.';
    end if;
    v_qty := (v_item->>'quantity')::integer;
    if v_qty < 1 or v_qty > 20 then raise exception 'Invalid item quantity.'; end if;
    select * into v_product from public.products where id=(v_item->>'id')::bigint and active=true for update;
    if not found then raise exception 'A product in your bag is no longer available.'; end if;
    if v_product.stock < v_qty then raise exception 'Not enough stock for: %', v_product.name; end if;
    v_subtotal := v_subtotal + (v_product.price * v_qty);
  end loop;

  insert into public.orders(customer_name,phone,address,payment_method,status,subtotal,total,notes)
  values(v_name,v_phone,v_address,p_payment_method,'new',v_subtotal,v_subtotal,left(coalesce(p_notes,''),1000))
  returning id, order_number into v_order_id,v_order_number;

  for v_item in select value from jsonb_array_elements(p_items) order by (value->>'id')::bigint
  loop
    v_qty := (v_item->>'quantity')::integer;
    select * into v_product from public.products where id=(v_item->>'id')::bigint and active=true for update;
    update public.products set stock=stock-v_qty, updated_at=now() where id=v_product.id;
    insert into public.order_items(order_id,product_id,product_name,unit_price,quantity,line_total)
    values(v_order_id,v_product.id,v_product.name,v_product.price,v_qty,v_product.price*v_qty);
  end loop;

  return jsonb_build_object('order_id',v_order_id,'order_number',v_order_number,'total',v_subtotal);
end;
$$;

revoke all on function public.place_order(text,text,text,text,jsonb,text) from public;
grant execute on function public.place_order(text,text,text,text,jsonb,text) to anon, authenticated;

-- Explicit grants needed by the admin dashboard (RLS still restricts rows).
grant select on public.profiles to authenticated;
grant update on public.orders to authenticated;
grant select on public.order_items to authenticated;
grant execute on function public.is_admin() to anon, authenticated;
