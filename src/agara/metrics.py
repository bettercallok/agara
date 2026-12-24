"""The numbers from "How we know it works". Run: python -m agara.metrics"""

import asyncio

from sqlalchemy import text

from agara.db import sessionmaker

# Counted from the asker's row, so one call between two app users is one call.
QUERIES = {
    "Calls that happened, per pair per week (last 28 days)": """
        select round(count(*) / 4.0 / nullif(count(distinct person_id), 0), 2)
        from calls where talked and ask_id is not null and starts_at > now() - interval '28 days'""",
    "Asks that ended in a real call, %": """
        select round(100.0 * count(*) filter (where c.talked) / nullif(count(*), 0), 1)
        from asks a left join calls c on c.ask_id = a.id
        where a.state not in ('waiting', 'needs_you') and (c.id is null or c.starts_at < now())""",
    "Link asks answered by the other person, %": """
        select round(100.0 * count(*) filter (where state in ('booked', 'declined') or reply_text is not null)
          / nullif(count(*), 0), 1)
        from asks where channel = 'link' and state not in ('waiting', 'needs_you')""",
    "Nudges ignored, %": """
        select round(100.0 * count(*) filter (where state = 'ignored') / nullif(count(*), 0), 1)
        from nudges where state in ('acted', 'ignored')""",
}


async def main() -> None:
    async with sessionmaker()() as db:
        for name, query in QUERIES.items():
            value = await db.scalar(text(query))
            print(f"{name}: {'no data yet' if value is None else value}")


if __name__ == "__main__":
    asyncio.run(main())
