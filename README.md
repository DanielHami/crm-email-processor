# Gmail to Google Sheets CRM

This script processes emails from a Gmail label, extracts contact information using AI, and stores the results in a Google Sheet. It can automatically respond to inquiries and track communications.

## 🚀 Quick Start

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Set up Google Cloud Project**:
   - Go to the [Google Cloud Console](https://console.cloud.google.com/)
   - Create a new project
   - Enable the Gmail API and Google Sheets API
   - Create OAuth 2.0 credentials (Desktop application)
   - Download the credentials and save as `credentials.json` in the project directory

3. **Configure the application**:
   - Copy `.env.example` to `.env` and fill in your credentials:
     ```bash
     cp .env.example .env
     ```
   - Edit `.env` and add your MiniMax API key and Google Sheet ID
   - Configure `config.json` to customize email processing:
     ```json
     {
       "email_label": "TEST",
       "email_template": {
         "subject": "Thank you for your inquiry - {name}",
         "body": "Dear {name},\n\nThank you for reaching out to us. We have received your message and one of our team members will get back to you within 24-48 hours.\n\nBest regards,\nYour Company Team"
       }
     }
     ```

4. **Set up Gmail Label**:
   - Create a label in Gmail (default is "TEST")
   - Apply this label to emails you want to process

## 🛠️ Usage

1. **Run the script**:
   ```bash
   python gmail_processor.py
   ```

2. **First Run**:
   - A browser window will open for Google OAuth authentication
   - Approve the permissions for Gmail and Google Sheets access
   - A `token.json` file will be created automatically

3. **What the script does**:
   - Processes all emails with the configured label (default: "TEST")
   - Extracts and analyzes email content using AI
   - For each inquiry email:
     - Extracts contact information (name, email, phone)
     - Adds the data to your Google Sheet
     - Sends a personalized auto-reply
     - Removes the processing label

## ⚙️ Configuration

### Environment Variables (`.env`)
- `MINIMAX_API_KEY`: Your MiniMax API key
- `SPREADSHEET_ID`: ID of your Google Sheet

### Config File (`config.json`)
- `email_label`: Gmail label to process (default: "TEST")
- `email_template`: Customize auto-reply emails
  - `subject`: Email subject (supports `{name}` placeholder)
  - `body`: Email body (supports `{name}` placeholder)

## 📋 Features

- **Smart Email Processing**:
  - Extracts names from email signatures
  - Identifies phone numbers in various formats
  - Analyzes email content to detect inquiries

- **Google Sheets Integration**:
  - Automatically creates headers if missing
  - Appends new entries with timestamps
  - Structured data storage for easy CRM integration

- **Auto-Reply System**:
  - Customizable email templates
  - Personalization with sender's name
  - Professional response handling

## 🚨 Error Handling & Troubleshooting

### Common Issues
1. **Authentication Errors**:
   - Delete `token.json` and restart the script to re-authenticate
   - Ensure your Google Cloud Project has both Gmail and Sheets APIs enabled

2. **Missing Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Environment Variables**:
   - Verify `.env` file exists and contains all required variables
   - Ensure variable names match exactly (case-sensitive)

4. **Rate Limiting**:
   - The script includes delays between API calls
   - If you hit rate limits, wait a few minutes and try again

### Logging
- All operations are logged to the console
- Errors include detailed messages for debugging
- Success/failure messages are clearly indicated

## 🔒 Security

- Sensitive data is stored in `.env` (excluded from version control)
- OAuth tokens are stored securely in `token.json`
- Never share your `credentials.json` or `.env` files

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙋‍♂️ Support

For support, please open an issue in the repository or contact the maintainers.
# crm-email-processor
