# WhatsApp Local Archive (Windows 10)

A local PostgreSQL archive for WhatsApp chat exports. It imports Android WhatsApp `.txt` exports, copies accompanying media files, and periodically rescans the inbox. The dashboard is available only on localhost.

https://www.youtube.com/watch?v=h-frEgmsp38

## Important limitation

This does **not** connect to or continuously mirror a personal WhatsApp account. WhatsApp does not provide an official general-purpose API for reading all personal-account chats or receiving every future message. The periodic worker automatically imports files you place in `inbox`; you must export chats from WhatsApp when you want to add newer history. The official WhatsApp Business Platform is a separate product and is not a drop-in personal-chat backup API.

WhatsApp's export feature is generally per conversation. You may need to export chats one by one. Group exports and media availability depend on WhatsApp's export options and size limits.

## Requirements

- Windows 10 64-bit, preferably a supported, up-to-date Windows 10 release.
- Docker Desktop with its WSL 2 backend enabled.
- At least several GB free disk space, depending on media.
- Do not expose PostgreSQL or the dashboard to the public internet.

## 1. Start the archive

1. Install Docker Desktop for Windows and enable the WSL 2 backend.
2. Extract this project to a folder such as `C:\WhatsAppArchive`.
3. Copy `.env.example` to `.env`.
4. Edit `.env` and replace the sample password with a long, unique password. Do not share it.
5. Open PowerShell in the project folder and run:

   ```powershell
   docker compose up -d --build
   ```

6. Open the dashboard at http://localhost:8501.

PostgreSQL is bound to `127.0.0.1` only, and the dashboard is also bound to localhost.

## 2. Export chats from Android

For each conversation you want to archive:

1. Open WhatsApp on Android.
2. Open the conversation.
3. Use the conversation menu > More > Export chat.
4. Choose **Include media** if you want available photos, videos and documents.
5. Save or transfer the exported ZIP to your Windows computer.
6. Extract the ZIP into a separate folder under this project's `inbox` directory. Keep the `.txt` and accompanying media together.

Example:

```text
inbox/
  Family/
    WhatsApp Chat with Family.txt
    IMG-20261201-WA0001.jpg
    VID-20261201-WA0002.mp4
  Alex/
    WhatsApp Chat with Alex.txt
```

The worker scans every 30 seconds and imports `.txt` files. Keep each exported conversation in its own folder. The filename (without `.txt`) becomes the chat label.

## 3. Verify

Refresh http://localhost:8501. You should see chat and message counts, then be able to select a conversation and search message text.

## 4. Useful commands

```powershell
# View service status
docker compose ps

# View logs
docker compose logs -f app

# Stop services (database data is retained)
docker compose down

# Start again
docker compose up -d
```

To back up the database:

```powershell
docker compose exec -T db pg_dump -U wa_archive whatsapp_archive > whatsapp_archive_backup.sql
```

Keep a separate backup of the `media` and `inbox` folders. Protect backups because chats can contain sensitive personal information.

## Data notes and current limitations

- Imports are de-duplicated using a hash of timestamp, sender and message body.
- Multi-line messages are supported.
- WhatsApp export date formats vary by app language and Android version. If your export format is not parsed correctly, preserve a sample with personal details redacted and adapt the parser.
- Attachments are copied and catalogued at the chat level. WhatsApp's text export does not always provide a reliable message-to-file mapping.
- This starter implementation stores imported message timestamps as UTC based on the parsed local clock. If exact local timezone handling matters, configure the parser for your timezone before importing.
- This is a starter project, not a forensic-grade archive. Validate with a small test export before importing everything.
- The app does not send messages, modify WhatsApp, bypass encryption, or request your OTP/password.

# WhatsApp Archive for Windows + PostgreSQL 18 — Complete Feature & Architecture Guide

**WhatsApp Archive** is a local Windows desktop application built with Python (`tkinter` + `psycopg`) and Node.js (`whatsapp-web.js` + Puppeteer) that archives WhatsApp chats and media into a local **PostgreSQL 18** database.

It supports two complementary workflows:
1. **Direct WhatsApp Web Sync**: Links to your WhatsApp account via QR code, exports chat history and media automatically, and captures new and edited messages in real time.
2. **Manual File Import**: Parses exported `.txt` / `.zip` chat files and indexes local WhatsApp media folders in place.

---

## 1. Project Structure

```text
whatsapp_archive_app/
├── app.py                  # Python Tkinter GUI, DB schema, manual importer, & IPC coordinator
├── install_and_run.bat     # Windows setup & launcher script (pip + npm + app.py)
├── requirements.txt        # Python dependency: psycopg[binary]>=3.2,<4
├── README.md               # Quick-start guide
├── DOCUMENTATION.md        # This detailed feature & architecture reference
├── imports/                # Optional directory for manual .txt / .zip exports
├── media/                  # Local media storage (WhatsApp Web downloads go to media/whatsapp_web/)
├── .wwebjs_auth/           # (Generated at runtime) LocalAuth session data for WhatsApp Web
└── wa_bridge/
    ├── bridge.js           # Node.js WhatsApp Web automation bridge
    ├── package.json        # Node dependencies: whatsapp-web.js, qrcode
    └── .wwebjs_cache/      # (Generated at runtime) WhatsApp Web client cache
```

---

## 2. How the System Works (Architecture & Data Flow)

The application uses a **multi-process, multi-threaded architecture** to keep the desktop UI responsive while handling browser automation and database writes concurrently:

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                        Python Desktop App (app.py)                      │
│                                                                         │
│  ┌───────────────────────┐   db_queue    ┌───────────────────────────┐  │
│  │  Tkinter UI Thread    │──────────────▶│  Background DB Writer     │  │
│  │  (ArchiveApp)         │               │  (_db_writer_loop)        │  │
│  └──────────▲────────────┘               └─────────────┬─────────────┘  │
│             │ stdout (NDJSON events)                   │ psycopg        │
│             │ stdin  (NDJSON commands)                 ▼                │
└─────────────┼──────────────────────────────────  PostgreSQL 18 DB       │
              │                                    (whatsapp_archive)     │
┌─────────────▼───────────────────────────────────────────────────────────┐
│                   Node.js Bridge (wa_bridge/bridge.js)                  │
│                                                                         │
│  whatsapp-web.js (LocalAuth) ──▶ Puppeteer ──▶ Chrome / Edge (headless) │
└─────────────────────────────────────────────────────────────────────────┘
```

1. **GUI & Coordinator (`app.py`)**:
   - Manages PostgreSQL connection settings, schema initialization, and user controls.
   - Spawns `node wa_bridge/bridge.js` as a hidden background subprocess (`CREATE_NO_WINDOW` on Windows).
   - Communicates with `bridge.js` using **newline-delimited JSON (NDJSON)** over `stdin` and `stdout`.
2. **Background Database Writer (`_db_writer_loop`)**:
   - A dedicated daemon thread reads queued events (`sync_started`, `chat_batch`, `sync_complete`, `realtime_message`, `message_edit`) from `self.db_queue` and persists them to PostgreSQL using a persistent connection (with automatic reconnect on failure).
3. **Node.js WhatsApp Web Bridge (`wa_bridge/bridge.js`)**:
   - Automatically locates an installed **Google Chrome** or **Microsoft Edge** executable (`findBrowserExecutable()`, or `PUPPETEER_EXECUTABLE_PATH` if set) so Puppeteer does not need to download Chromium (`PUPPETEER_SKIP_DOWNLOAD=true`).
   - Drives WhatsApp Web via `whatsapp-web.js` and emits structured JSON events back to Python.

### Bridge IPC Protocol

- **Commands (`app.py` → `bridge.js` via `stdin`)**:
  - `start`: Initializes the `whatsapp-web.js` client with `LocalAuth`, headless preference, media settings, `autoSyncOnReady`, and `limit`.
  - `sync_all`: Triggers a full chat history export across all chats.
  - `set_options`: Dynamically updates `downloadMedia`, `mediaDir`, and `limit` while connected.
  - `logout`: Calls `client.logout()` to unlink the saved WhatsApp Web session.
  - `stop`: Gracefully destroys the WhatsApp client and exits the Node process.
- **Events (`bridge.js` → `app.py` via `stdout`)**:
  - Lifecycle: `log`, `qr` (base64 PNG), `loading` (percentage + message), `authenticated`, `auth_failure`, `ready`, `logged_out`, `disconnected`, `error`.
  - Sync & Live Data: `sync_started`, `sync_progress`, `chat_batch` (up to 150 messages per batch), `sync_complete`, `realtime_message`, `message_edit`.

---

## 3. Core Features in Detail

### A. PostgreSQL 18 Connection & Schema Management
- **Runtime-Only Credentials**: Connection fields default to `localhost`, port `5432`, database `whatsapp_archive`, and user `postgres`. The password is **never saved to disk** and is requested at runtime.
- **Test Connection**: Runs `SELECT 1` to verify connectivity and credentials.
- **Init DB Schema**: Executes `SCHEMA_SQL` idempotently (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`, `CREATE OR REPLACE VIEW`). Schema verification is also run automatically when clicking **Connect WhatsApp Web**.

### B. Direct WhatsApp Web Sync (`WhatsApp Web (Auto Export + Real-Time)` Tab)
1. **QR Code Login & Session Persistence**:
   - On first connection, `bridge.js` renders the WhatsApp QR code as a `240×240` PNG (`qrcode` package) and embeds it directly inside the Tkinter **WhatsApp QR Login** panel.
   - `LocalAuth` saves the linked-device session in `.wwebjs_auth/` so subsequent launches reconnect automatically without re-scanning.
   - Optionally, checking **Show browser window** launches Chrome/Edge visibly instead of headless mode.
2. **Full Chat Export (`syncAllChats`)**:
   - Fetches all chats via `client.getChats()`, automatically excluding status broadcasts (`status@broadcast`) and WhatsApp Channels (`isChannel`).
   - Fetches up to `Max msgs/chat` (default `100000`) per chat. If a chat initially returns 0 messages, it invokes `chat.syncHistory()`, waits 800 ms, and retries.
   - Streams messages in batches of **150** (`BATCH_SIZE = 150`) with a polite **150 ms** delay between chats to keep WhatsApp Web responsive.
   - **Sender Resolution (`resolveSender`)**: Resolves display names and phone numbers via `client.getContactById()` (with a 3-second timeout and in-memory `contactCache`), falling back to `notifyName` or `+<phone>`.
   - **Message Type Mapping**: Maps WhatsApp types to normalized database types (`text`, `image`, `video`, `audio`, `voice_note`, `document`, `sticker`, `location`, `contact`, `system`, `unknown`) and generates readable text placeholders for locations, deleted/revoked messages, calls, and media captions.
3. **Real-Time Message & Edit Capture**:
   - **New Messages (`message_create`)**: Captures both incoming and outgoing messages in real time (ignoring status updates and channels) and writes them immediately to PostgreSQL, updating live UI counters and the activity log.
   - **Message Edits (`message_edit`)**: Listens for message edits and updates `messages.message_text` in PostgreSQL using `external_id`.
   - Can be toggled on/off at any time using **Enable automatic real-time chat updates**.
4. **Media Attachment Downloading (`maybeDownloadMedia`)**:
   - When **Download media attachments into local archive media folder** is enabled, attachments are downloaded (20-second timeout per item) and saved locally under:
     `media/whatsapp_web/<sanitized_chat_name>/<message_id>_<filename>`
   - Computes a **SHA-256** hash, file size, MIME type, and relative/absolute paths, storing only metadata in the `attachments` table (no binary blobs in PostgreSQL).
   - Deduplicates attachments by `(sha256, message_id)` and skips rewriting files that already exist on disk.
5. **Session Controls & Live Metrics**:
   - Buttons: **Connect WhatsApp Web**, **Export All Chats Now**, **Disconnect**, and **Logout Session**.
   - Live counters track: `Chats synced`, `Messages saved`, `Real-time updates`, and `Media saved`.

### C. Manual File Import (`Manual File Import (.txt / .zip / Media)` Tab)
1. **Chat Export Importer (`.txt` and `.zip`)**:
   - Accepts multiple `.txt` files or `.zip` archives (automatically extracting all `.txt` files inside each ZIP).
   - **Duplicate Export Prevention**: Computes the raw file `SHA-256` and checks `import_history.source_sha256` so the same export file is never imported twice.
   - **Multi-Format Timestamp & Line Parsing (`parse_export`)**:
     - Supports common Android and iOS WhatsApp export formats (e.g., `12/01/25, 9:41 pm - Alex: Hello`, `[12/01/25, 21:41:02] Alex: Hello`, `2025-01-12, 21:41 - Alex: Hello`) across 14 `strptime` formats plus an ISO `fromisoformat` fallback.
     - Properly appends multi-line message continuations to the preceding message.
     - Distinguishes sender messages (`Sender: text`) from system notifications (no `: ` separator).
   - **Idempotent Message Deduplication**: Computes a per-message fingerprint (`SHA-256` of `sent_at`, `sender`, and `text`) and inserts with `ON CONFLICT (chat_id, fingerprint) DO NOTHING`.
2. **Local Media Folder Indexer (`_index_media`)**:
   - Recursively scans any user-selected media folder (`folder.rglob("*")`) without moving or copying files.
   - Streams files in 1 MB chunks to compute `SHA-256`, classifies `media_type` by extension (`image`, `video`, `audio`, `document`, `other`), and inserts new entries into `attachments` (skipping duplicates by `sha256`).
3. **Archive Folder Shortcut**: **Open archive folder** opens `whatsapp_archive_app/` directly in Windows File Explorer.

---

## 4. PostgreSQL Database Schema

All tables, indexes, and views are defined in `SCHEMA_SQL` inside `app.py`:

| Object | Type | Purpose |
| :--- | :--- | :--- |
| `contacts` | Table | Stores contact phone numbers (unique partial index), display names, normalized names, and group flags. |
| `chats` | Table | Stores chats keyed by `whatsapp_chat_key` (unique partial index), `chat_name`, `chat_type` (`individual`/`group`/`unknown`), and `first_message_at` / `last_message_at` bounds. |
| `import_history` | Table | Tracks manual `.txt`/`.zip` imports and WhatsApp Web auto-sync runs (`status`, `chats_seen`, `messages_added`, `media_seen`, `source_sha256`). |
| `messages` | Table | Stores messages linked to `chats` and `import_history`, deduplicated by `(chat_id, fingerprint)`. Includes `external_id` (for WhatsApp Web edits/lookups) and a generated `TSVECTOR` `search_vector` column with a **GIN index** for full-text search over `message_text` and `sender_name`. |
| `attachments` | Table | Stores metadata (`original_name`, `stored_path`, `relative_path`, `media_type`, `mime_type`, `file_size`, `sha256`) for both downloaded WhatsApp Web media and manually indexed media folders. |
| `sync_status` | Table | Tracks the latest WhatsApp Web sync status (`last_scan_at`, `last_success_at`, `last_status`, `details`) keyed by `(source_kind, source_location)`. |
| `v_chat_summary` | View | Aggregates message counts and first/last message timestamps per chat. |
| `v_recent_messages` | View | Joins `messages` with `chats` for quick inspection of recent message activity. |

---

## 5. Setup, Requirements & Security Notes

### Requirements
- **OS**: Windows 10 / 11
- **Python**: 3.10 or newer (`psycopg[binary]>=3.2,<4`)
- **Node.js**: 18 or newer (`whatsapp-web.js@^1.34.2`, `qrcode@^1.5.4`)
- **Browser**: Google Chrome or Microsoft Edge
- **Database**: PostgreSQL 18 running locally

### Installation & Launch
Double-click `install_and_run.bat` (or run its steps manually):
1. Installs Python dependencies from `requirements.txt`.
2. Installs Node.js dependencies in `wa_bridge/` with `PUPPETEER_SKIP_DOWNLOAD=true` (reusing local Chrome/Edge).
3. Launches `py app.py`.

### Security & Limitations
- **Credentials & Session Files**: Never share your PostgreSQL password, `.wwebjs_auth/` directory, or QR code.
- **Unofficial Automation**: WhatsApp Web sync relies on `whatsapp-web.js` browser automation rather than an official personal-account API.
- **History Depth**: WhatsApp Web only syncs history available in the linked Web session (up to `Max msgs/chat`). Very old messages not synced to Web can still be archived using the **Manual File Import** tab with WhatsApp's per-chat `.txt`/`.zip` exports.
