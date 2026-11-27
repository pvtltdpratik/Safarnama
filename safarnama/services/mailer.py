"""Outgoing e-mail over SMTP. When mail is not configured, nothing is sent and callers are told so."""
import logging
import smtplib
from email.message import EmailMessage

from flask import current_app

log = logging.getLogger(__name__)


def mail_configured():
    cfg = current_app.config
    password = cfg.get('MAIL_PASSWORD') or ''
    return bool(cfg.get('MAIL_USERNAME') and password and not password.lower().startswith(('paste_', 'your-')))


def send_mail(to, subject, body):
    """Returns True only if the SMTP server accepted the message."""
    if not mail_configured():
        log.warning('Mail not configured; message "%s" was not sent.', subject)
        return False
    cfg = current_app.config
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = cfg.get('MAIL_DEFAULT_SENDER') or cfg['MAIL_USERNAME']
    msg['To'] = to
    msg.set_content(body)
    try:
        if cfg.get('MAIL_USE_SSL'):
            with smtplib.SMTP_SSL(cfg['MAIL_SERVER'], cfg['MAIL_PORT'], timeout=15) as smtp:
                smtp.login(cfg['MAIL_USERNAME'], cfg['MAIL_PASSWORD'])
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(cfg['MAIL_SERVER'], cfg['MAIL_PORT'], timeout=15) as smtp:
                if cfg.get('MAIL_USE_TLS'):
                    smtp.starttls()
                smtp.login(cfg['MAIL_USERNAME'], cfg['MAIL_PASSWORD'])
                smtp.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as error:
        log.error('Could not send "%s": %s', subject, error)
        return False
