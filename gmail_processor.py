import os
import base64
import json
from datetime import datetime
from email.mime.text import MIMEText
import re
from typing import Dict, Optional, Tuple
from dotenv import load_dotenv

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# ----------------------------
# AUTHENTICATION
# ----------------------------
def get_service(service_name, version, scopes):
    """Generic Google API service authentication."""
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', scopes)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', scopes)
            creds = flow.run_local_server(port=0)

        with open('token.json', 'w') as token:
            token.write(creds.to_json())

    return build(service_name, version, credentials=creds)


def get_gmail_service():
    # Include both Gmail and Sheets scopes since we need both
    SCOPES = [
        'https://www.googleapis.com/auth/gmail.modify',
        'https://www.googleapis.com/auth/spreadsheets'
    ]
    return get_service('gmail', 'v1', SCOPES)


def get_sheets_service():
    # Include both Gmail and Sheets scopes since we need both
    SCOPES = [
        'https://www.googleapis.com/auth/gmail.modify',
        'https://www.googleapis.com/auth/spreadsheets'
    ]
    return get_service('sheets', 'v4', SCOPES)


# ----------------------------
# EMAIL HANDLING
# ----------------------------
def get_emails_with_label(service, label_name='TEST'):
    try:
        labels = service.users().labels().list(userId='me').execute().get('labels', [])
        label_id = next((l['id'] for l in labels if l['name'].lower() == label_name.lower()), None)
        if not label_id:
            print(f"Label '{label_name}' not found.")
            return []
        messages = service.users().messages().list(userId='me', labelIds=[label_id], maxResults=10).execute().get('messages', [])
        return messages or []
    except Exception as e:
        print(f"Error fetching emails: {e}")
        return []


def get_email_details(service, msg_id):
    """Get email details including subject, from, and body."""
    try:
        message = service.users().messages().get(userId='me', id=msg_id, format='full').execute()
        headers = message['payload'].get('headers', [])
        email_data = {'id': msg_id, 'subject': '', 'from': '', 'body': ''}

        for h in headers:
            name = h.get('name', '').lower()
            if name == 'from':
                email_data['from'] = h.get('value', '')
            elif name == 'subject':
                email_data['subject'] = h.get('value', '')

        # Extract text body
        body = ''
        if 'parts' in message['payload']:
            for part in message['payload']['parts']:
                if part['mimeType'] == 'text/plain':
                    data = part['body'].get('data')
                    if data:
                        body = base64.urlsafe_b64decode(data).decode('utf-8')
                        break
        else:
            data = message['payload'].get('body', {}).get('data')
            if data:
                body = base64.urlsafe_b64decode(data).decode('utf-8')

        email_data['body'] = body.strip()
        return email_data
    except Exception as e:
        print(f"Error reading email {msg_id}: {e}")
        return None


# ----------------------------
# CLASSIFICATION (Inquiry detection)
# ----------------------------
def call_minimax_api(email_data: Dict) -> Dict:
    """Analyze email and decide if it’s an inquiry, extract phone number."""
    body = email_data.get('body', '').lower()
    subject = email_data.get('subject', '').lower()

    inquiry_indicators = [
        'price', 'pricing', 'quote', 'inquire', 'details', 'information',
        'meeting', 'schedule', 'call', 'demo', 'trial', 'interested', 'partnership'
    ]
    non_inquiry_indicators = [
        'thank', 'appreciate', 'follow up', 'update', 'confirmation', 'receipt', 'invoice'
    ]

    text = f"{subject} {body}"
    score = 0
    if any(word in text for word in inquiry_indicators):
        score += 2
    if '?' in text:
        score += 1
    if any(phrase in text for phrase in ['could you', 'can you', 'would you', 'please send']):
        score += 2
    if any(word in text for word in non_inquiry_indicators):
        score -= 2

    # --- PHONE EXTRACTION ---
    phone_number = None
    phone_patterns = [
        # International format with country code
        r'\+[\d\s\-\(\)]{8,}\d',
        # Common formats with country code
        r'\+?\d{1,3}[\s\-]?\(?\d{1,4}\)?[\s\-]?\d{2,4}[\s\-]?\d{2,4}[\s\-]?\d{2,4}',
        # Standard formats
        r'(?:\+?\d{1,3}[\s\-]?)?(?:\(\d{1,4}\)[\s\-]?)?\d{2,4}[\s\-]?\d{2,4}[\s\-]?\d{2,4}',
        # Common US/Canada format
        r'\b(?:\+?1[\s\-\.]?)?\(?\d{3}\)?[\s\-\.]?\d{3}[\s\-\.]?\d{4}\b',
        # Common European format
        r'\b(?:\+?[1-9]\d{0,3}[\s\-\.]?)?(?:\d[\s\-\.]?){8,}\b',
        # Phone numbers with words like 'tel:', 'phone:', 'mobil:' etc.
        r'(?:phone|tel|mob(?:ile)?|fax)[\s\-:]+([+\d\s\-\(\)]{8,})',
        # Just numbers with common separators
        r'\b\d{2,4}[\s\-\.]?\d{3}[\s\-\.]?\d{3,4}\b'
    ]
    
    # First, try to find phone numbers in signature or contact info sections
    body_parts = [
        email_data.get('body', ''),  # Full body
        '\n'.join(email_data.get('body', '').split('\n')[-10:]),  # Last 10 lines (signature)
        '\n'.join(email_data.get('body', '').split('\n')[:10])    # First 10 lines
    ]
    
    for content in body_parts:
        if not content:
            continue
            
        # Look for common phone number indicators
        phone_indicators = [
            'phone', 'tel', 'mobile', 'mobil', 'fax', 'telefon',
            'contact', 'reach me at', 'call me at', 'number', 'telephone'
        ]
        
        # Check for phone numbers near indicators
        for indicator in phone_indicators:
            if indicator in content.lower():
                # Look for numbers near indicators
                indicator_pos = content.lower().find(indicator)
                if indicator_pos >= 0:
                    # Get text around the indicator
                    start = max(0, indicator_pos - 100)
                    end = min(len(content), indicator_pos + len(indicator) + 100)
                    context = content[start:end]
                    
                    # Search for phone numbers in this context
                    for pattern in phone_patterns:
                        matches = re.findall(pattern, context, re.IGNORECASE)
                        if matches:
                            # If the pattern has groups, take the first group (for patterns like "tel: (123) 456-7890")
                            phone_match = matches[0] if isinstance(matches[0], str) else next((m for m in matches if m), None)
                            if phone_match:
                                # Clean up the phone number
                                phone_number = re.sub(r'[^\d+]', '', str(phone_match))
                                if len(phone_number) >= 8:  # Minimum length for a valid phone number
                                    return {
                                        "is_inquiry": score >= 2,
                                        "reason": "likely inquiry" if score >= 2 else "appears informational or follow-up",
                                        "message_preview": f"{subject[:50]}..." if len(subject) > 50 else subject,
                                        "phone": phone_number.strip()
                                    }
        
        # If no phone found near indicators, try general search
        for pattern in phone_patterns:
            matches = re.findall(pattern, content, re.IGNORECASE)
            if matches:
                # If the pattern has groups, take the first group
                phone_match = matches[0] if isinstance(matches[0], str) else next((m for m in matches if m), None)
                if phone_match:
                    # Clean up the phone number
                    phone_number = re.sub(r'[^\d+]', '', str(phone_match))
                    if len(phone_number) >= 8:  # Minimum length for a valid phone number
                        break
        
        if phone_number:
            break

    return {
        "is_inquiry": score >= 2,
        "reason": "Likely inquiry" if score >= 2 else "Not an inquiry",
        "message_preview": body[:200] + ('...' if len(body) > 200 else ''),
        "phone_number": phone_number or ""
    }

def extract_name_from_signature(body: str) -> str:
    """
    Extract sender's name from common signature patterns in the email body.
    Looks for patterns like 'Best regards,', 'Thanks,', etc. followed by a name.
    """
    if not body:
        return ""
    
    # First, try to find the last occurrence of common email endings
    email_endings = [
        r'(?i)(?:best\s*regards|kind\s*regards|regards|sincerely|thanks|thank you|cheers|best wishes|best)',
        r'(?i)(?:mit freundlichen|mit herzlichen|freundlichen|vielen)\s*gr[üu]\s*ß?en',
        r'(?i)Üdvözlettel',
        r'(?i)T[üu]k[öo]rmege'
    ]
    
    # Try to find the last occurrence of any ending
    last_pos = -1
    for pattern in email_endings:
        for match in re.finditer(pattern, body):
            if match.end() > last_pos:
                last_pos = match.end()
    
    # If we found an ending, look for the name after it
    if last_pos > 0:
        # Get text after the ending
        remaining_text = body[last_pos:]
        
        # Look for the first line that looks like a name
        # This pattern looks for lines that start with optional punctuation/whitespace,
        # followed by title-cased words (2-3 words typical for names)
        name_match = re.search(
            r'^[^\w]*(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\s*$',
            remaining_text,
            re.MULTILINE
        )
        
        if name_match:
            name = name_match.group(0).strip()
            # Clean up the name
            name = re.sub(r'^[^\w\-\s]+|[^\w\-\s]+$', '', name)
            if 1 <= len(name.split()) <= 4:  # Likely a name if 1-4 words
                return name
    
    # If no name found after endings, try to find a name in the last few lines
    last_lines = body.split('\n')[-5:]  # Last 5 lines
    for line in reversed(last_lines):
        line = line.strip()
        # Look for lines that look like names (title case, 2-3 words)
        if re.match(r'^[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}$', line):
            return line
    
    # If still no name, try to find a name in the first few lines
    first_lines = '\n'.join(body.split('\n')[:5])
    name_match = re.search(
        r'^[^\w]*(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\s*$',
        first_lines,
        re.MULTILINE
    )
    if name_match:
        return name_match.group(0).strip()
    
    return ""

def parse_sender(sender: str, body: str = "") -> tuple[str, str]:
    """
    Parse the 'From' header to extract sender name and email.
    Prioritizes name from email signature, then 'From' header, then email username.
    
    Args:
        sender: The 'From' header string
        body: Email body content (used for signature extraction)
        
    Returns:
        tuple: (name, email)
    """
    # First extract email from the 'From' header
    if '<' in sender and '>' in sender:
        email = sender.split('<')[1].split('>')[0].strip()
        header_name = sender.split('<')[0].strip().strip('"\'')
    else:
        email = sender.strip()
        header_name = ""
    
    # Try to get name from email signature first
    name = extract_name_from_signature(body)
    
    # If no name found in signature, try the 'From' header name
    if not name and header_name:
        name = header_name
    
    # If still no name, use email username as last resort
    if not name:
        name = email.split('@')[0].replace('.', ' ').title()
    
    # Clean up the name
    name = clean_name(name)
    
    return name, email

def clean_name(name: str) -> str:
    """Clean and format a name string."""
    if not name:
        return ""
    
    # Remove email addresses, URLs, and special characters
    name = re.sub(r'\S+@\S+', '', name)  # Remove emails
    name = re.sub(r'https?://\S+', '', name)  # Remove URLs
    name = re.sub(r'[^\w\s\-\']', ' ', name)  # Keep letters, numbers, spaces, hyphens, apostrophes
    
    # Clean up whitespace and title case
    name = ' '.join(part for part in name.split() if part)
    name = name.strip()
    
    # Title case each part of the name, handling hyphenated names
    name_parts = []
    for part in name.split():
        if '-' in part:
            # Handle hyphenated names like "Smith-Jones"
            hyphenated = '-'.join([n.capitalize() for n in part.split('-')])
            name_parts.append(hyphenated)
        else:
            name_parts.append(part.capitalize())
    
    return ' '.join(name_parts)

# ----------------------------
# ADD TO SHEET
# ----------------------------
def check_and_create_headers(service, spreadsheet_id: str) -> bool:
    """Check if headers exist, if not create them."""
    try:
        # Define the header row with essential columns only
        headers = [
            'Name', 'Email', 'Phone', 'Subject', 'Message', 'Timestamp'
        ]
        
        # Check if first row is empty
        result = service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range='A1:Z1',
            majorDimension='ROWS'
        ).execute()
        
        values = result.get('values', [])
        
        # If no values or first row is empty, add headers
        if not values or not any(values[0]):
            body = {
                'values': [headers]
            }
            service.spreadsheets().values().update(
                spreadsheetId=spreadsheet_id,
                range='A1',
                valueInputOption='USER_ENTERED',
                body=body
            ).execute()
            print("✅ Added headers to the sheet")
            
        return True
        
    except Exception as e:
        print(f"❌ Error checking/creating headers: {str(e)}")
        return False

def add_to_sheet(service, spreadsheet_id: str, data: Dict):
    try:
        if not spreadsheet_id:
            print("❌ Error: No spreadsheet_id provided in config.json")
            return False
        
        # First, ensure headers exist
        if not check_and_create_headers(service, spreadsheet_id):
            print("❌ Failed to verify/initialize sheet headers")
            return False
            
        # Prepare the row data with essential fields only
        row_data = [
            data.get('name', ''),          # A: Name
            data.get('email', ''),         # B: Email
            data.get('phone_number', ''),  # C: Phone
            data.get('subject', ''),       # D: Subject
            data.get('summary', ''),       # E: Message
            datetime.now().strftime('%Y-%m-%d %H:%M:%S')  # F: Timestamp
        ]
        
        body = {
            'values': [row_data]
        }
        
        # Make the API request to append the new row
        result = service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range='A2:F',  # Append starting from row 2 (after headers), up to column F
            valueInputOption='USER_ENTERED',
            insertDataOption='INSERT_ROWS',
            body=body
        ).execute()
        
        # Check if the update was successful
        updates = result.get('updates', {})
        if updates.get('updatedRows', 0) > 0:
            print(f"✅ Successfully added to row {updates.get('updatedRange', '')}")
            return True
        else:
            print("❌ Failed to add row to sheet")
            print(f"API Response: {result}")
            return False
            
    except Exception as e:
        print(f"❌ Error adding to sheet: {str(e)}")
        return False


# ----------------------------
# REPLY
# ----------------------------
def send_reply(service, email_data: Dict, config: Dict):
    try:
        match = re.search(r'<(.+?)>', email_data['from'])
        email = match.group(1) if match else email_data['from']
        
        # Get the template from config
        template = config.get('email_template', {})
        
        # Extract name from email data or use a default
        name = email_data.get('name', 'there')
        
        # Format the subject and body with the sender's name
        subject = template.get('subject', 'Thank you for your inquiry').format(name=name)
        body = template.get('body', 'Thank you for your message.').format(name=name)
        
        # Create and send the email
        msg = MIMEText(body)
        msg['to'] = email
        msg['subject'] = subject
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        service.users().messages().send(userId='me', body={'raw': raw}).execute()
        print(f"📩 Reply sent to {email}")
    except Exception as e:
        print(f"Error sending reply: {e}")


# ----------------------------
# MAIN LOGIC
# ----------------------------
def main():
    # Load environment variables from .env file
    load_dotenv()
    
    # Load configuration
    try:
        with open('config.json') as f:
            config = json.load(f)
    except FileNotFoundError:
        print("⚠️ config.json missing.")
        return
        
    # Get sensitive data from environment variables
    config['minimax_api_key'] = os.getenv('MINIMAX_API_KEY')
    config['spreadsheet_id'] = os.getenv('SPREADSHEET_ID')
    
    # Validate required environment variables
    if not config['minimax_api_key'] or not config['spreadsheet_id']:
        print("⚠️ Missing required environment variables. Please check your .env file.")
        return

    gmail = get_gmail_service()
    sheets = get_sheets_service()

    # Get the label from config or use 'TEST' as default
    email_label = config.get('email_label', 'TEST')
    messages = get_emails_with_label(gmail, email_label)
    if not messages:
        print("No TEST emails found.")
        return

    for msg in messages:
        email_data = get_email_details(gmail, msg['id'])
        if not email_data:
            continue

        print(f"\n📧 Processing: {email_data['subject']}")

        # --- MiniMax AI analysis ---
        result = call_minimax_api(email_data)

        # --- Extract name and email from the From header ---
        from_header = email_data.get('from', '')
        name, email = parse_sender(from_header, email_data.get('body', ''))

        # --- Extract phone number from the AI result ---
        phone_number = result.get('phone', '')

        # --- If inquiry type email ---
        if result.get('is_inquiry', False):
            print(f"✅ Inquiry detected ({result['reason']})")

            data = {
                "name": name,
                "email": email,
                "phone_number": phone_number,
                "subject": email_data.get('subject', ''),
                "summary": result.get('message_preview', '')
            }

            add_to_sheet(sheets, config.get('spreadsheet_id', ''), data)
            # Pass the config to send_reply for template access
            send_reply(gmail, {**email_data, 'name': name}, config)

        else:
            print(f"❌ Skipping non-inquiry ({result['reason']})")

    print("\nAll emails processed ✅")

if __name__ == "__main__":
    main()
