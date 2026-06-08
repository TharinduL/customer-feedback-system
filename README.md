# Customer Feedback System

A complete customer feedback web app using only Python standard library and SQLite.

## Features

- Customer feedback form with ticket ID
- SQLite database with users, customers, feedback, replies, and sessions
- Admin login
- Admin dashboard with statistics
- Search and status filtering
- Reply to customer feedback
- Update feedback status

## Run

```powershell
python app.py
```

Open:

- Customer form: `http://127.0.0.1:8000`
- Admin dashboard: `http://127.0.0.1:8000/admin`

Default admin:

- Email: `admin@example.com`
- Password: `admin123`

You can change these before first run:

```powershell
$env:ADMIN_EMAIL="owner@example.com"
$env:ADMIN_PASSWORD="change-this-password"
python app.py
```

## Project Structure

```text
customer-feedback-system/
├── app.py
├── database/
│   └── schema.sql
├── static/
│   ├── admin.html
│   ├── admin.js
│   ├── index.html
│   ├── main.js
│   └── styles.css
└── README.md
```

The database file is created automatically at `database/feedback.db` when the app starts.
