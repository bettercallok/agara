-- The agreed time that was given up, when a call is moved or cancelled, so both people are told.
alter table moments add column moved_from timestamptz;
