-- JUWAIRIA website catalog fields.
-- Run after supabase/accessories-app-compat.sql in the Supabase SQL Editor.
-- This keeps one product record shared by the manager and the storefront.

alter table public.products add column if not exists website_category text;
alter table public.products add column if not exists image_url text;
alter table public.products add column if not exists website_description text;
alter table public.products add column if not exists is_new_arrival boolean not null default false;
alter table public.products add column if not exists is_featured boolean not null default false;
alter table public.products add column if not exists website_visible boolean not null default false;

-- Extend the manager compatibility view without changing its existing column order.
create or replace view abm.products as
select p.id,p.name,p.category,m.supplier_id,p.price as selling_price,
       coalesce(m.opening_stock,0) as opening_stock,
       coalesce(m.opening_stock_cost,0) as opening_stock_cost,
       coalesce(m.reorder_level,0) as reorder_level,
       case when p.active then 'Active' else 'Discontinued' end as status,
       p.stock,
       p.website_category,p.image_url,p.website_description,
       p.is_new_arrival,p.is_featured,p.website_visible
from public.products p left join abm.product_meta m on m.product_id=p.id;

create or replace function abm.products_view_write() returns trigger language plpgsql as $$
declare v_id bigint;
begin
  if tg_op='INSERT' then
    insert into public.products(
      name,category,price,stock,active,description,website_category,image_url,
      website_description,is_new_arrival,is_featured,website_visible
    )
    values(
      new.name,coalesce(new.category,'Other'),coalesce(new.selling_price,0),
      coalesce(new.opening_stock,0)::integer,coalesce(new.status,'Active') <> 'Discontinued',
      coalesce(new.website_description,''),new.website_category,new.image_url,
      new.website_description,coalesce(new.is_new_arrival,false),
      coalesce(new.is_featured,false),coalesce(new.website_visible,false)
    ) returning id into v_id;
    insert into abm.product_meta(product_id,supplier_id,opening_stock,opening_stock_cost,reorder_level)
    values(v_id,new.supplier_id,coalesce(new.opening_stock,0),coalesce(new.opening_stock_cost,0),coalesce(new.reorder_level,0));
    new.id:=v_id;
    return new;
  elsif tg_op='UPDATE' then
    if new.opening_stock is distinct from old.opening_stock then
      update public.products
      set stock=greatest(0,stock+(coalesce(new.opening_stock,0)-coalesce(old.opening_stock,0))::integer)
      where id=old.id;
    end if;
    update public.products set
      name=new.name,category=new.category,price=coalesce(new.selling_price,0),
      active=(coalesce(new.status,'Active') <> 'Discontinued'),
      website_category=new.website_category,image_url=new.image_url,
      website_description=new.website_description,
      description=coalesce(new.website_description,''),is_new_arrival=coalesce(new.is_new_arrival,false),
      is_featured=coalesce(new.is_featured,false),website_visible=coalesce(new.website_visible,false),
      updated_at=now()
    where id=old.id;
    insert into abm.product_meta(product_id,supplier_id,opening_stock,opening_stock_cost,reorder_level)
    values(old.id,new.supplier_id,coalesce(new.opening_stock,0),coalesce(new.opening_stock_cost,0),coalesce(new.reorder_level,0))
    on conflict(product_id) do update set supplier_id=excluded.supplier_id,
      opening_stock=excluded.opening_stock,opening_stock_cost=excluded.opening_stock_cost,
      reorder_level=excluded.reorder_level;
    return new;
  elsif tg_op='DELETE' then
    delete from public.products where id=old.id;
    return old;
  end if;
  return null;
end $$;

-- A narrow, read-only public catalog view: hidden and inactive products are never exposed.
create or replace view public.storefront_products
with (security_barrier=true) as
select id,name,coalesce(website_category,category) as category,price,
       coalesce(nullif(website_description,''),description,'') as description,
       image_url,stock,is_new_arrival,is_featured
from public.products
where active=true and website_visible=true;

grant select on public.storefront_products to anon, authenticated;

-- Public delivery for catalog images. Uploads are performed only by the local Flask
-- server using SUPABASE_SERVICE_ROLE_KEY from its uncommitted .env file.
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values ('product-images','product-images',true,5242880,array['image/jpeg','image/png','image/webp'])
on conflict (id) do update set
  public=true,
  file_size_limit=excluded.file_size_limit,
  allowed_mime_types=excluded.allowed_mime_types;

drop policy if exists "Public read JUWAIRIA product images" on storage.objects;
create policy "Public read JUWAIRIA product images"
on storage.objects for select to anon, authenticated
using (bucket_id='product-images');
