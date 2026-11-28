import base64
from email.message import EmailMessage

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import settings

# Permissions needed to read, label, and send emails
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
PROCESSED_LABEL = "ai-processed"
ESCALATED_LABEL = "needs-human"


class Gmail:
    def __init__(self) -> None:
        # Build OAuth2 credentials using the stored refresh token (auto-renews access token)
        creds = Credentials(
            token=None,
            refresh_token=settings.google_refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            scopes=SCOPES,
        )
        # Initialize the Gmail API client
        self.service = build("gmail", "v1", credentials=creds, cache_discovery=False)
        self.users = self.service.users()
        # Fetch the authenticated account's email address
        self.address = self.users.getProfile(userId="me").execute()["emailAddress"]
        # Ensure required tracking labels exist in Gmail on startup
        self.label_ids = self._ensure_labels()

    def _ensure_labels(self) -> dict[str, str]:
        # Fetch existing labels and map label name -> Gmail internal label ID
        labels = self.users.labels().list(userId="me").execute().get("labels", [])
        ids = {label["name"]: label["id"] for label in labels}
        # Create any missing tracking labels so the app never crashes on a fresh account
        for name in (PROCESSED_LABEL, ESCALATED_LABEL):
            if name not in ids:
                label = self.users.labels().create(userId="me", body={"name": name}).execute()
                ids[name] = label["id"]
        return ids

    def list_new_message_ids(self, max_results: int = 10) -> list[str]:
        # Fetch unread/unprocessed inbox emails in batches, skipping already processed ones
        response = self.users.messages().list(
            userId="me",
            q=f"in:inbox -label:{PROCESSED_LABEL}",
            maxResults=max_results,
        ).execute()
        return [message["id"] for message in response.get("messages", [])]

    def get_message(self, message_id: str) -> dict:
        # Fetch the full email payload (headers + body parts) for a single message
        return self.users.messages().get(userId="me", id=message_id, format="full").execute()

    def get_thread(self, thread_id: str) -> dict:
        # Fetch all messages in a conversation thread for full context
        return self.users.threads().get(userId="me", id=thread_id, format="full").execute()

    def add_label(self, message_id: str, name: str) -> None:
        # Attach a Gmail label (e.g., 'ai-processed' or 'needs-human') to a message
        self.users.messages().modify(
            userId="me", id=message_id, body={"addLabelIds": [self.label_ids[name]]}
        ).execute()

    def is_escalated(self, thread: dict) -> bool:
        # Check if any message in the thread was already handed off to a human
        label_id = self.label_ids[ESCALATED_LABEL]
        return any(label_id in m.get("labelIds", []) for m in thread["messages"])

    def send_reply(self, message: dict, body: str) -> dict:
        headers = get_headers(message)
        subject = headers.get("subject", "")

        # Construct a standard email reply that stays inside the same Gmail thread
        reply = EmailMessage()
        reply["To"] = headers.get("reply-to") or headers["from"]
        reply["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
        # Threading headers required by email clients to group replies together
        reply["In-Reply-To"] = headers["message-id"]
        reply["References"] = f"{headers.get('references', '')} {headers['message-id']}".strip()
        reply.set_content(body)

        # Gmail API requires raw email bytes to be URL-safe base64 encoded
        raw = base64.urlsafe_b64encode(reply.as_bytes()).decode()
        return self.users.messages().send(
            userId="me", body={"raw": raw, "threadId": message["threadId"]}
        ).execute()


def get_headers(message: dict) -> dict[str, str]:
    # Convert Gmail's list of header objects into a lowercase dict for easy lookup
    return {h["name"].lower(): h["value"] for h in message["payload"].get("headers", [])}


def get_body(message: dict) -> str:
    # Recursively search MIME parts to extract and decode the plain-text email body
    def find_text(part: dict) -> str:
        data = part.get("body", {}).get("data")
        if part.get("mimeType") == "text/plain" and data:
            return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")
        for child in part.get("parts", []):
            if text := find_text(child):
                return text
        return ""

    # Fall back to Gmail's short snippet if no plain-text part is found
    return find_text(message["payload"]) or message.get("snippet", "")


def has_attachments(message: dict) -> bool:
    # Recursively check if any MIME part contains an attached file
    def walk(part: dict) -> bool:
        return bool(part.get("filename")) or any(walk(p) for p in part.get("parts", []))

    return walk(message["payload"])


def strip_quoted(text: str) -> str:
    """Drop the quoted earlier messages that mail clients add below a reply."""
    lines = []
    for line in text.splitlines():
        # Stop reading once the quoted reply header ("On ... wrote:") begins
        if line.startswith("On ") and line.rstrip().endswith("wrote:"):
            break
        # Skip lines prefixed with '>' (quoted text from previous emails)
        if not line.startswith(">"):
            lines.append(line)
    return "\n".join(lines).strip()


def format_thread(thread: dict, own_address: str) -> str:
    """Render a Gmail thread as plain text, oldest message first."""
    first = get_headers(thread["messages"][0])
    parts = [f"Subject: {first.get('subject', '')}"]

    # Label each message as Support or Customer to give the LLM a clean chat transcript
    for message in thread["messages"]:
        sender = get_headers(message).get("from", "")
        role = "Harbor & Pine support" if own_address.lower() in sender.lower() else "Customer"
        parts.append(f"{role} ({sender}):\n{strip_quoted(get_body(message))}")

    return "\n\n".join(parts)
# Handle Gmail API integration and messaging

# Handle Gmail API integration and messaging
