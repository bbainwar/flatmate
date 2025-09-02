# Flatmate App - Chores & Expense Tracker

A minimal web app for roommates to track chores and split expenses fairly.

## Features

- **Chores Management**: Create, assign, and track completion of household chores
- **Expense Splitting**: Add expenses and split them equally among selected roommates
- **Balance Tracking**: See who owes what to whom
- **Settlement Recording**: Record when people pay each other back
- **Dashboard**: Quick overview of balances, recent activities, and quick actions

## Setup

1. Create virtual environment and install dependencies:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

2. Activate virtual environment and run the app:
```bash
source venv/bin/activate
python app.py
```

3. Open your browser to `http://localhost:5001`

## Usage

### Getting Started
- The app creates a test flat with invite token when first run
- Check the console output for the invite token
- Use the invite token to join the flat with your name

### Adding Chores
- Go to Chores page or use Quick Add on Dashboard
- Set title, due date, and assignee
- Click the checkbox to mark chores as done

### Adding Expenses
- Go to Expenses page or use Quick Add on Dashboard
- Enter amount, who paid, description, and select participants
- Expenses are automatically split equally among selected participants

### Settling Up
- View balances on the Expenses page
- Use the Settle Up form to record payments between roommates
- Balances update automatically

## Tech Stack

- **Backend**: Flask (Python)
- **Database**: SQLite
- **Frontend**: HTML templates with Tailwind CSS
- **Interactivity**: HTMX for dynamic updates

## Data Model

- **Users**: Name and creation date
- **Flat**: Name and invite token
- **Memberships**: Links users to flats
- **Chores**: Title, due date, assignee, completion status
- **Expenses**: Amount, payer, description
- **Expense Shares**: Individual amounts owed per person
- **Settlements**: Record of payments between people

## Notes

- Money is stored in minor units (cents) to avoid floating point errors
- All amounts are in Indian Rupees (₹)
- The app is designed for single flat use (no multi-flat support)
- No authentication beyond session cookies
- Perfect for small groups of roommates (2-6 people)
