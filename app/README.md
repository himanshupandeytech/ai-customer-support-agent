# Application Core

The main application logic for the AI customer support agent.

## Structure

- `ai/`: AI logic, including agent definitions, classifiers, and decision rules.
- `config.py`: Application configuration management.
- `db.py`: Database connection and helper functions.
- `gmail.py`: Gmail API integration for reading and sending emails.
- `guards.py`: Logic for validation and safety checks.
- `main.py`: Entry point for the application.
- `pipeline.py`: Core processing pipeline for handling incoming requests.
- `poller.py`: Background task for polling external sources (like Gmail).
