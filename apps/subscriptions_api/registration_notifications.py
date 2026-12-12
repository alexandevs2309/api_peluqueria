"""Aviso interno al equipo cuando se registra un negocio nuevo.

Se envía después del commit del registro y nunca debe romper la respuesta al
usuario: cualquier fallo se registra en el log y se ignora.
"""
from __future__ import annotations

import logging

from django.conf import settings
from django.utils import timezone
from django.utils.html import escape

from apps.emails.service import EmailRenderer

logger = logging.getLogger(__name__)


def _format_trial_end(tenant) -> str:
    value = getattr(tenant, 'trial_end_date', None)
    if not value:
        return '—'
    try:
        return value.strftime('%d/%m/%Y')
    except Exception:  # pragma: no cover - defensivo
        return str(value)


def notify_new_registration(*, user, tenant, plan=None, billing_interval: str = 'month', request=None) -> bool:
    """Envía el aviso interno. Devuelve ``True`` si quedó encolado."""
    recipient = (
        getattr(settings, 'REGISTRATION_NOTIFICATION_EMAIL', '')
        or getattr(settings, 'SUPPORT_EMAIL', '')
        or ''
    ).strip()
    if not recipient:
        logger.info('Aviso de registro omitido: no hay correo configurado.')
        return False

    try:
        from apps.settings_api.models import SystemSettings

        if not SystemSettings.get_settings().email_notifications:
            logger.info('Aviso de registro omitido: notificaciones por correo desactivadas.')
            return False
    except Exception:  # pragma: no cover - la configuración nunca debe bloquear
        logger.debug('No se pudo leer email_notifications; se envía el aviso igualmente.')

    plan_name = ''
    if plan is not None:
        try:
            plan_name = plan.get_name_display()
        except Exception:  # pragma: no cover
            plan_name = str(plan)

    full_name = getattr(user, 'full_name', '') or getattr(user, 'email', '')
    business = getattr(tenant, 'name', '') or '—'
    phone = getattr(user, 'phone', '') or getattr(tenant, 'contact_phone', '') or '—'
    subdomain = getattr(tenant, 'subdomain', '') or '—'
    trial_end = _format_trial_end(tenant)
    created_at = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %I:%M %p')
    ip = ''
    if request is not None:
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
        ip = (forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR', '')) or '—'

    subject = f'Nuevo registro en Auron Suite: {business}'
    content = f"""
      <p style="margin:0 0 12px;">Se registró un negocio nuevo y ya recibió su correo de activación.</p>
      <table style="width:100%;border-collapse:collapse;font-size:14px;color:#374151;">
        <tr><td style="padding:6px 0;color:#6b7280;">Negocio</td><td style="padding:6px 0;font-weight:600;">{escape(str(business))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Propietario</td><td style="padding:6px 0;font-weight:600;">{escape(str(full_name))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Correo</td><td style="padding:6px 0;">{escape(str(getattr(user, 'email', '')))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Teléfono</td><td style="padding:6px 0;">{escape(str(phone))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Plan</td><td style="padding:6px 0;">{escape(str(plan_name))} ({'anual' if billing_interval == 'year' else 'mensual'})</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Subdominio</td><td style="padding:6px 0;">{escape(str(subdomain))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Fin de prueba</td><td style="padding:6px 0;">{escape(str(trial_end))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">Fecha</td><td style="padding:6px 0;">{escape(str(created_at))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">IP</td><td style="padding:6px 0;">{escape(str(ip))}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280;">IDs</td><td style="padding:6px 0;">usuario #{getattr(user, 'pk', '—')} · tenant #{getattr(tenant, 'pk', '—')}</td></tr>
      </table>
      <p style="margin:18px 0 0;color:#6b7280;font-size:13px;">Puedes contactarlo hoy mismo para ayudarlo con su configuración inicial.</p>
    """
    html_body = EmailRenderer.render(
        'new_registration.html',
        {
            'title': subject,
            'content': content,
            'business_name': 'Auron Suite',
            'cta_url': 'https://beauty.auronsuite.com/admin/tenants',
            'cta_label': 'Ver en el panel',
        },
    )
    text_body = (
        f'Nuevo registro en Auron Suite\n\n'
        f'Negocio: {business}\n'
        f'Propietario: {full_name}\n'
        f'Correo: {getattr(user, "email", "")}\n'
        f'Teléfono: {phone}\n'
        f'Plan: {plan_name} ({billing_interval})\n'
        f'Subdominio: {subdomain}\n'
        f'Fin de prueba: {trial_end}\n'
        f'Fecha: {created_at}\n'
    )

    try:
        from apps.auth_api.tasks import send_email_async

        send_email_async.delay(
            subject=subject,
            message=text_body,
            from_email='',
            recipient_list=[recipient],
            html_message=html_body,
        )
        logger.info(
            'Aviso de registro encolado tenant_id=%s user_id=%s to=%s',
            getattr(tenant, 'pk', None),
            getattr(user, 'pk', None),
            recipient,
        )
        return True
    except Exception:
        logger.exception(
            'No se pudo encolar el aviso de registro tenant_id=%s',
            getattr(tenant, 'pk', None),
        )
        return False
