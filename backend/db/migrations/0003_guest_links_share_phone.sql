-- The sender may let the guest call them back. Off unless they choose it for this link.
-- The number itself stays in their profile, and is never copied here.
alter table guest_links add column share_phone boolean not null default false;
