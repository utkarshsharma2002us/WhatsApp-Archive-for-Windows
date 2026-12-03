import os
import sys
from pathlib import Path
import streamlit as st
from sqlalchemy import select, desc, func, or_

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

Base.metadata.create_all(engine)
st.set_page_config(page_title="WhatsApp Local Archive", layout="wide")
st.title("WhatsApp Local Archive")
st.caption("Local-only archive. Data is stored in your PostgreSQL volume and local media folder.")

with SessionLocal() as session:
    chat_count = session.scalar(select(func.count(Chat.id))) or 0
    msg_count = session.scalar(select(func.count(Message.id))) or 0
    file_count = session.scalar(select(func.count(Attachment.id))) or 0
    c1, c2, c3 = st.columns(3)
    c1.metric("Chats", chat_count); c2.metric("Messages", msg_count); c3.metric("Media files", file_count)

    chats = session.scalars(select(Chat).order_by(Chat.chat_name)).all()
    labels = {f"{c.chat_name} (#{c.id})": c.id for c in chats}
    selected = st.selectbox("Conversation", ["All conversations"] + list(labels))
    query = st.text_input("Search message text")
    limit = st.slider("Maximum results", 25, 500, 100, 25)

    stmt = select(Message, Chat.chat_name).join(Chat, Message.chat_id == Chat.id).order_by(desc(Message.sent_at)).limit(limit)
    if selected != "All conversations":
        stmt = stmt.where(Message.chat_id == labels[selected])
    if query.strip():
        stmt = stmt.where(Message.body.ilike(f"%{query.strip()}%"))
    rows = session.execute(stmt).all()
    st.subheader("Messages")
    if rows:
        for msg, chat_name in rows:
            with st.container(border=True):
                st.caption(f"{chat_name} · {msg.sent_at} · {msg.sender or 'WhatsApp'}")
                st.write(msg.body)
    else:
        st.info("No messages found yet. Export a WhatsApp chat into the inbox folder to begin.")

    with st.expander("Recent import activity"):
        runs = session.scalars(select(ImportRun).order_by(desc(ImportRun.id)).limit(20)).all()
        for run in runs:
            st.write(f"{run.status.upper()} · {run.source_file} · {run.imported_count} messages · {run.error}")
