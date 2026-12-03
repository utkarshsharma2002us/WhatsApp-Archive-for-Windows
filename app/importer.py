import hashlib, mimetypes, os, re, shutil, sys
from datetime import datetime, timezone
from pathlib import Path
from dateutil import parser as date_parser
from sqlalchemy import select

# Ensure project root is in sys.path for direct script execution
project_root = str(Path(__file__).resolve().parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    from app.db import Base, engine, SessionLocal
    from app.models import Chat, Message, Attachment, ImportRun
except ImportError:
    from .db import Base, engine, SessionLocal
    from .models import Chat, Message, Attachment, ImportRun

INBOX = Path(os.getenv("INBOX_DIR", "inbox"))
MEDIA = Path(os.getenv("MEDIA_DIR", "media"))

# Common Android WhatsApp export line:
# 12/31/25, 9:41 PM - Sender: message
# Also accepts 31/12/25, 21:41 - Sender: message
LINE_RE = re.compile(r"^(?P<date>\d{1,2}[/-]\d{1,2}[/-]\d{2,4}),?\s+(?P<time>\d{1,2}:\d{2}(?:\s?[APap][Mm])?)\s+-\s+(?P<rest>.*)$")

def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest()

def parse_export(path: Path):
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    messages, current = [], None
    for line in text.splitlines():
        match = LINE_RE.match(line)
        if match:
            if current:
                messages.append(current)
            raw_dt = f"{match.group('date')} {match.group('time')}"
            try:
                dt = date_parser.parse(raw_dt, dayfirst=False)
            except Exception:
                try:
                    dt = date_parser.parse(raw_dt, dayfirst=True)
                except Exception:
                    current = None
                    continue
            rest = match.group("rest")
            if ": " in rest:
                sender, body = rest.split(": ", 1)
                current = {"sent_at": dt.replace(tzinfo=timezone.utc), "sender": sender, "body": body, "system": False}
            else:
                current = {"sent_at": dt.replace(tzinfo=timezone.utc), "sender": "", "body": rest, "system": True}
        elif current:
            current["body"] += "\n" + line
    if current:
        messages.append(current)
    return messages

def import_file(path: Path):
    Base.metadata.create_all(engine)
    started = datetime.now(timezone.utc)
    with SessionLocal() as session:
        run = ImportRun(source_file=str(path), status="running", started_at=started)
        session.add(run); session.commit()
        try:
            chat_name = path.stem.replace("_", " ")
            chat = session.scalar(select(Chat).where(Chat.chat_name == chat_name))
            if not chat:
                chat = Chat(chat_name=chat_name, chat_type="unknown", imported_at=started)
                session.add(chat); session.flush()

            parsed = parse_export(path)
            count = 0
            occurrence_map = {}
            seen_keys_in_run = set()
            for item in parsed:
                sig = "|".join([item["sent_at"].isoformat(), item["sender"], item["body"]])
                occ = occurrence_map.get(sig, 0)
                occurrence_map[sig] = occ + 1
                key = digest(f"{sig}|{occ}") if occ > 0 else digest(sig)
                if key in seen_keys_in_run:
                    continue
                seen_keys_in_run.add(key)
                exists = session.scalar(select(Message.id).where(Message.chat_id == chat.id, Message.source_key == key))
                if exists:
                    continue
                session.add(Message(chat_id=chat.id, sent_at=item["sent_at"], sender=item["sender"],
                                    body=item["body"], system_message=item["system"], source_key=key))
                count += 1

            # Copy any media files in the same export folder; exports commonly include
            # the .txt and attachments together. Attachment-to-message matching is not
            # guaranteed by WhatsApp's text export, so these are stored as chat-level files.
            seen_attachments_in_run = set()
            for media_file in path.parent.iterdir():
                if media_file.is_file() and media_file != path:
                    target_dir = MEDIA / str(chat.id)
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target = target_dir / media_file.name
                    if not target.exists():
                        shutil.copy2(media_file, target)
                    file_key = digest(f"{chat.id}|{media_file.name}|{media_file.stat().st_size}")
                    if file_key in seen_attachments_in_run:
                        continue
                    seen_attachments_in_run.add(file_key)
                    if not session.scalar(select(Attachment.id).where(Attachment.source_key == file_key)):
                        session.add(Attachment(chat_id=chat.id, filename=media_file.name,
                            stored_path=str(target), mime_type=mimetypes.guess_type(media_file.name)[0] or "application/octet-stream",
                            size_bytes=media_file.stat().st_size, source_key=file_key))
            run.status = "success"
            run.imported_count = count
            session.commit()
            return count
        except Exception as exc:
            session.rollback()
            run.status = "error"; run.error = str(exc)
            session.add(run); session.commit()
            raise

def scan_inbox():
    INBOX.mkdir(parents=True, exist_ok=True)
    total = 0
    for path in INBOX.rglob("*.txt"):
        # Ignore partial copies; WhatsApp exports should be placed here once complete.
        try:
            total += import_file(path)
        except Exception as exc:
            print(f"Import failed for {path}: {exc}", flush=True)
    return total
