import os

# Compose test stack reaches Mailpit by service name; CI runs it on localhost.
MAILPIT_HOST = os.environ.get("MAILPIT_HOST", "mailpit-test")
