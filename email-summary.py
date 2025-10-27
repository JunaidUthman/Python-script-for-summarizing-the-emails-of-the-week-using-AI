import os
import base64
import datetime
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from email.mime.text import MIMEText

from google import genai  # Gemini SDK

# Load environment variables
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")  # Gemini API key
EMAIL_TO_SEND = os.getenv("EMAIL_TO_SEND")    # Recipient email

# Initialize Gemini client
client = genai.Client(api_key=GOOGLE_API_KEY)

# Gmail API scope
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly', 'https://www.googleapis.com/auth/gmail.send']

# ----- Gmail Authentication -----
def gmail_auth():
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
        creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token_file:
            token_file.write(creds.to_json())
    service = build('gmail', 'v1', credentials=creds)
    return service

# ----- Fetch Emails -----
def fetch_emails(service, sender_email, days=7):
    since_date = (datetime.date.today() - datetime.timedelta(days=days)).strftime("%Y/%m/%d")
    query = f"from:{sender_email} after:{since_date}"
    results = service.users().messages().list(userId='me', q=query).execute()
    messages = results.get('messages', [])
    email_contents = []
    for msg in messages:
        message = service.users().messages().get(userId='me', id=msg['id'], format='full').execute()
        parts = message['payload'].get('parts', [])
        body = ""
        for part in parts:
            if part['mimeType'] == 'text/plain':
                data = part['body']['data']
                body += base64.urlsafe_b64decode(data).decode()
        subject_header = next((h['value'] for h in message['payload']['headers'] if h['name'] == 'Subject'), "")
        email_contents.append({
            "subject": subject_header,
            "body": body
        })
    return email_contents

# ----- Summarize Emails with Gemini 2.5 Flash -----
def summarize_emails_gemini(messages):
    if not messages:
        return "No emails found for this period."
    
    combined_text = "\n\n".join([f"{m['subject']}: {m['body']}" for m in messages])
    prompt = (
        "You are an assistant that reads multiple emails and produces a concise weekly summary. "
        "Provide a 3-sentence summary and bullet points with any action items or important info. "
        "Here are the emails:\n\n" + combined_text
    )
    
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return response.text

# ----- Send Summary Email -----
def send_email_via_gmail(service, subject, body):
    message = MIMEText(body)
    message['to'] = EMAIL_TO_SEND
    message['from'] = EMAIL_TO_SEND
    message['subject'] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    message_obj = {'raw': raw}
    service.users().messages().send(userId='me', body=message_obj).execute()

# ----- Main -----
def main():
    service = gmail_auth()
    emails = fetch_emails(service, sender_email="specific.sender@example.com", days=7)
    summary = summarize_emails_gemini(emails)
    send_email_via_gmail(service, subject="Weekly Email Summary", body=summary)
    print("Summary sent!")

if __name__ == "__main__":
    main()
