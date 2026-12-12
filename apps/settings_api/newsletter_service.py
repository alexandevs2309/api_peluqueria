"""Integración mínima con Resend para el boletín de Auron Suite.

- Alta/actualización de contactos en el segmento configurado.
- Envío de una campaña (broadcast) a todos los suscriptores del segmento.
- Envío de una prueba a una sola dirección.

La API de Resend es la fuente de verdad del envío; la tabla local
``NewsletterSubscriber`` sirve para listar, auditar y reintentar la
sincronización sin depender del panel de Resend.
"""
from __future__ import annotations

import html as html_lib
import logging
import os
from datetime import datetime

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

RESEND_BASE_URL = 'https://api.resend.com'
DEFAULT_TIMEOUT = 20


class ResendError(RuntimeError):
    """Error controlado al comunicarse con Resend."""


def _api_key() -> str:
    key = (os.getenv('RESEND_API_KEY') or '').strip()
    if not key:
        raise ResendError('RESEND_API_KEY no está configurada en el servidor.')
    return key


def segment_id() -> str:
    value = getattr(settings, 'RESEND_NEWSLETTER_SEGMENT_ID', '') or os.getenv(
        'RESEND_NEWSLETTER_SEGMENT_ID', ''
    )
    value = (value or '').strip()
    if not value:
        raise ResendError('RESEND_NEWSLETTER_SEGMENT_ID no está configurado.')
    return value


def _from_email() -> str:
    return (
        getattr(settings, 'NEWSLETTER_FROM_EMAIL', '')
        or os.getenv('NEWSLETTER_FROM_EMAIL', '')
        or 'Auron Suite <soporte@auronsuite.com>'
    )


def _request(method: str, path: str, *, payload: dict | None = None) -> dict:
    url = f'{RESEND_BASE_URL}{path}'
    headers = {
        'Authorization': f'Bearer {_api_key()}',
        'Content-Type': 'application/json',
        'User-Agent': 'AuronSuite/1.0',
    }
    try:
        response = requests.request(
            method, url, headers=headers, json=payload, timeout=DEFAULT_TIMEOUT
        )
    except requests.RequestException as exc:
        logger.warning('Resend %s %s falló: %s', method, path, exc)
        raise ResendError('No pudimos conectar con Resend. Intenta nuevamente.') from exc

    if response.status_code >= 400:
        detail = (response.text or '')[:500]
        logger.warning(
            'Resend %s %s HTTP %s: %s', method, path, response.status_code, detail
        )
        raise ResendError(
            f'Resend respondió {response.status_code}. {detail}'.strip()
        )

    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError:
        return {}


def upsert_contact(email: str, name: str = '') -> str:
    """Crea o actualiza el contacto en el segmento. Devuelve su id de Resend."""
    email = (email or '').strip().lower()
    if not email:
        return ''

    first_name, last_name = '', ''
    cleaned_name = (name or '').strip()
    if cleaned_name:
        parts = cleaned_name.split()
        first_name = parts[0][:100]
        last_name = ' '.join(parts[1:])[:100]

    data = _request(
        'POST',
        f'/segments/{segment_id()}/contacts',
        payload={
            'email': email,
            'first_name': first_name,
            'last_name': last_name,
            'unsubscribed': False,
        },
    )
    return str(data.get('id') or '')


def delete_contact(email: str) -> None:
    """Elimina el contacto del segmento si existe (best-effort)."""
    email = (email or '').strip().lower()
    if not email:
        return
    contacts = list_contacts()
    match = next((c for c in contacts if (c.get('email') or '').lower() == email), None)
    if not match:
        return
    _request('DELETE', f'/segments/{segment_id()}/contacts/{match["id"]}')


def list_contacts() -> list[dict]:
    """Lista los contactos del segmento (paginado de Resend)."""
    contacts: list[dict] = []
    after: str | None = None
    for _ in range(20):  # tope defensivo: 20 páginas
        params = '?limit=100'
        if after:
            params += f'&after={after}'
        data = _request('GET', f'/segments/{segment_id()}/contacts{params}')
        batch = data.get('data') or []
        contacts.extend(batch)
        if not data.get('has_more') or not batch:
            break
        after = batch[-1].get('id')
    return contacts


def _paragraphs(message: str) -> str:
    blocks = [block.strip() for block in (message or '').replace('\r\n', '\n').split('\n\n')]
    rendered = []
    for block in blocks:
        if not block:
            continue
        safe = html_lib.escape(block).replace('\n', '<br>')
        rendered.append(f'<p style="margin:0 0 16px;line-height:1.65;">{safe}</p>')
    return ''.join(rendered)


def build_campaign_html(subject: str, message: str, *, html_body: str = '') -> str:
    """Envuelve el contenido en una plantilla de marca y añade la baja."""
    content = html_body or _paragraphs(message)
    year = datetime.now().year
    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;padding:24px;background:#f5f5f4;font-family:Arial,Helvetica,sans-serif;color:#1c1917;">
  <div style="max-width:620px;margin:0 auto;background:#ffffff;border:1px solid #e7e5e4;border-radius:16px;overflow:hidden;">
    <div style="padding:24px;border-bottom:1px solid #e7e5e4;text-align:center;">
      <div style="font-size:22px;font-weight:700;letter-spacing:-0.02em;">Auron<span style="color:#0d9488;">.</span> Beauty</div>
      <div style="font-size:11px;letter-spacing:0.22em;text-transform:uppercase;color:#0d9488;margin-top:4px;">Suite para barberías y salones</div>
    </div>
    <div style="padding:28px 28px 8px;">
      <h1 style="margin:0 0 20px;font-size:22px;line-height:1.3;color:#1c1917;">{html_lib.escape(subject)}</h1>
      <div style="font-size:15px;color:#44403c;">{content}</div>
    </div>
    <div style="padding:20px 28px 28px;">
      <a href="https://beauty.auronsuite.com/signup" style="display:inline-block;background:#0d9488;color:#ffffff;text-decoration:none;padding:12px 20px;border-radius:10px;font-weight:700;font-size:14px;">Probar Auron Beauty</a>
    </div>
    <div style="padding:18px 28px;background:#fafaf9;border-top:1px solid #e7e5e4;font-size:12px;color:#78716c;line-height:1.6;">
      Recibes este correo porque te suscribiste al boletín de Auron Suite.<br>
      <a href="{{{{{{RESEND_UNSUBSCRIBE_URL}}}}}}" style="color:#0f766e;">Cancelar suscripción</a>
      &nbsp;·&nbsp; © {year} Auron Suite
    </div>
  </div>
</body>
</html>"""


def send_test_email(to_email: str, subject: str, message: str = '', html_body: str = '') -> str:
    from apps.settings_api.integration_service import IntegrationService

    full_html = build_campaign_html(subject, message, html_body=html_body)
    result = IntegrationService.send_email(to_email, subject, full_html, message or None)
    return str(result or '')


def send_campaign(subject: str, message: str = '', html_body: str = '') -> dict:
    """Crea y envía un broadcast al segmento. Devuelve ids de Resend."""
    subject = (subject or '').strip()
    if not subject:
        raise ResendError('El asunto es obligatorio.')
    if not (message or '').strip() and not (html_body or '').strip():
        raise ResendError('El contenido del boletín es obligatorio.')

    full_html = build_campaign_html(subject, message, html_body=html_body)
    from_value = _from_email()
    if '<' not in from_value:
        from_value = f'Auron Suite <{from_value}>'
    payload = {
        'segment_id': segment_id(),
        'from': from_value,
        'subject': subject,
        'html': full_html,
        'name': f'Auron Suite {datetime.now():%Y-%m-%d %H:%M}',
    }
    if (message or '').strip():
        payload['text'] = message.strip()
    created = _request('POST', '/broadcasts', payload=payload)
    broadcast_id = str(created.get('id') or '')
    if not broadcast_id:
        raise ResendError('Resend no devolvió el id del broadcast.')

    sent = _request('POST', f'/broadcasts/{broadcast_id}/send', payload={})
    return {
        'broadcast_id': broadcast_id,
        'resend_id': str(sent.get('id') or ''),
    }
