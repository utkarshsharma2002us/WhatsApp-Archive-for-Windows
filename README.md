# WhatsApp Local Archive (Windows 10)

A local PostgreSQL archive for WhatsApp chat exports. It imports Android WhatsApp `.txt` exports, copies accompanying media files, and periodically rescans the inbox. The dashboard is available only on localhost.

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
