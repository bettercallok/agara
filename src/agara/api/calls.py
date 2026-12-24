import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from agara.agent import ai
from agara.api.deps import DB, Me, mine
from agara.api.people import call_out, nudge_out
from agara.api.schemas import CallOut, NoteIn, NoteOut, OutcomeIn
from agara.models import Call, Note, Nudge, Person, User, now
from agara.security import decrypt, encrypt

router = APIRouter(prefix="/api", tags=["calls and notes"])
NUDGE_AT = time(18)  # on the day, in the user's evening


@router.post("/calls/{call_id}/outcome")
async def outcome(call_id: uuid.UUID, body: OutcomeIn, me: Me, db: DB) -> CallOut:
    """The answer to "Did you two get to talk?". This is the number that matters."""
    call = await mine(db, Call, call_id, me)
    if call.starts_at > now():
        raise HTTPException(409, "This call has not happened yet.")
    call.talked = body.talked
    person = await db.get_one(Person, call.person_id)
    if body.talked and (person.last_talked_at is None or person.last_talked_at < call.starts_at):
        person.last_talked_at = call.starts_at
    await db.commit()
    return call_out(call, person)


@router.post("/people/{person_id}/notes", status_code=201)
async def add_note(person_id: uuid.UUID, body: NoteIn, me: Me, db: DB) -> NoteOut:
    person = await mine(db, Person, person_id, me)
    if body.call_id:
        call = await mine(db, Call, body.call_id, me)
        if call.person_id != person.id:
            raise HTTPException(422, "That call was with someone else.")
        if await db.scalar(select(Note.id).where(Note.call_id == call.id)):
            raise HTTPException(409, "This call already has a note.")
    note = Note(owner_id=me.id, person_id=person.id, call_id=body.call_id, text_enc=encrypt(body.text))
    db.add(note)
    await db.commit()  # the note is safe even if reading it for a reminder fails

    day, text = body.remind_on, body.remind_text or body.text[:300]
    if day is None:
        try:
            found = await ai.find_follow_up(body.text, person.name, me.timezone, now())
        except ai.AIUnavailable:
            found = None
        if found and found.has_follow_up and found.day and found.reminder:
            day, text = found.day, found.reminder[:300]
    nudge = None
    if day and (due := _due(day, me)):
        nudge = Nudge(
            owner_id=me.id, person_id=person.id, note_id=note.id, text_enc=encrypt(text), due_at=due
        )
        db.add(nudge)
        await db.commit()
    elif body.remind_on:
        raise HTTPException(422, "The note is saved, but the reminder day has to be within a year from now.")
    return _note_out(note, nudge)


def _due(day: date, me: User) -> datetime | None:
    due = datetime.combine(day, NUDGE_AT, ZoneInfo(me.timezone)).astimezone(UTC)
    return due if now() < due < now() + timedelta(days=366) else None


def _note_out(note: Note, nudge: Nudge | None) -> NoteOut:
    return NoteOut(
        id=note.id,
        person_id=note.person_id,
        text=decrypt(note.text_enc),
        created_at=note.created_at,
        nudge=nudge_out(nudge) if nudge else None,
    )


@router.get("/people/{person_id}/notes")
async def list_notes(person_id: uuid.UUID, me: Me, db: DB) -> list[NoteOut]:
    await mine(db, Person, person_id, me)
    rows = await db.execute(
        select(Note, Nudge)
        .outerjoin(Nudge, Nudge.note_id == Note.id)
        .where(Note.person_id == person_id)
        .order_by(Note.created_at.desc())
    )
    return [_note_out(n, g) for n, g in rows]


@router.delete("/notes/{note_id}", status_code=204)
async def delete_note(note_id: uuid.UUID, me: Me, db: DB) -> None:
    """Also deletes the reminder made from it."""
    await db.delete(await mine(db, Note, note_id, me))
    await db.commit()


@router.post("/nudges/{nudge_id}/dismiss", status_code=204)
async def dismiss_nudge(nudge_id: uuid.UUID, me: Me, db: DB) -> None:
    nudge = await mine(db, Nudge, nudge_id, me)
    nudge.state = "ignored"
    await db.commit()
