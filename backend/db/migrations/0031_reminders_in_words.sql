-- A reminder can be about anything the person said, such as "buy medicine", and not only about
-- calling someone. It can also have no time, and then it stays on their list until it is done.

alter table reminders
  alter column person_id drop not null,
  alter column person_name drop not null,
  add column what text check (char_length(what) between 1 and 200),
  drop constraint reminders_condition_check,
  add constraint reminders_condition_check
    check (condition in ('next_free', 'at_time', 'whenever')),
  drop constraint reminders_state_check,
  add constraint reminders_state_check
    check (state in ('pending', 'fired', 'done', 'cancelled')),
  add constraint reminders_about_something check (what is not null or person_name is not null);

-- The server looks for these every few seconds, for everyone at once.
create index reminders_due on reminders (at) where state = 'pending' and condition = 'at_time';
