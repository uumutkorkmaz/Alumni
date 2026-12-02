"""Service layer: work that talks to the outside world (README, Architecture: layers and outbound services).

- mailer.py: sends an email over SMTP (Mailtrap), in the background, never failing the request.
- notifications.py: which email goes to whom when something happens (registration, decision, application...).
"""
