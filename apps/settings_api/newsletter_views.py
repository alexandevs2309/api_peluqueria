"""Vistas del boletín: alta pública y administración desde el panel SaaS."""
from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.core.paginator import Paginator
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.core.permissions import IsSuperAdmin

from .models import NewsletterSubscriber
from . import newsletter_service

logger = logging.getLogger(__name__)


def _normalize_email(value: str) -> str:
    email = (value or '').strip().lower()
    try:
        validate_email(email)
    except DjangoValidationError:
        return ''
    return email


@api_view(['POST'])
@permission_classes([AllowAny])
def newsletter_signup(request):
    """Alta pública desde el landing. Idempotente por correo."""
    email = _normalize_email(request.data.get('email', ''))
    if not email:
        return Response(
            {'error': 'Ingresa un correo electrónico válido.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    name = (request.data.get('name') or '').strip()[:150]
    source = (request.data.get('source') or 'landing').strip()[:50] or 'landing'

    subscriber, created = NewsletterSubscriber.objects.get_or_create(
        email=email,
        defaults={'name': name, 'source': source, 'is_active': True},
    )

    changed = []
    if not created:
        if name and subscriber.name != name:
            subscriber.name = name
            changed.append('name')
        if not subscriber.is_active:
            subscriber.is_active = True
            subscriber.unsubscribed_at = None
            changed.append('is_active')
        if changed:
            changed.append('updated_at')
            subscriber.save(update_fields=changed)

    resend_synced = False
    if subscriber.is_active:
        try:
            contact_id = newsletter_service.upsert_contact(email, subscriber.name)
            if contact_id and contact_id != subscriber.resend_contact_id:
                subscriber.resend_contact_id = contact_id
                subscriber.save(update_fields=['resend_contact_id'])
            resend_synced = True
        except newsletter_service.ResendError as exc:
            # El alta no debe fallar para el visitante si Resend está caído.
            logger.warning('No se pudo sincronizar %s con Resend: %s', email, exc)

    # Correo de bienvenida (solo en alta nueva o reactivación)
    if created or 'is_active' in changed:
        try:
            from django.utils.html import escape
            from apps.settings_api.integration_service import IntegrationService
            subject = 'Ya estás suscrito al boletín de Auron Suite'
            first_name = escape((subscriber.name or '').split()[0]) if (subscriber.name or '').strip() else ''
            greeting = f'Hola {first_name},' if first_name else 'Hola,'
            html = f"""<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'></head>
<body style='margin:0;padding:24px;background:#f5f5f4;font-family:Arial,Helvetica,sans-serif;color:#1c1917;'>
  <div style='max-width:620px;margin:0 auto;background:#fff;border:1px solid #e7e5e4;border-radius:16px;overflow:hidden;'>
    <div style='padding:24px;border-bottom:1px solid #e7e5e4;text-align:center;'>
      <div style='font-size:22px;font-weight:700;'>Auron<span style='color:#0d9488;'>.</span> Beauty</div>
      <div style='font-size:11px;letter-spacing:0.22em;text-transform:uppercase;color:#0d9488;margin-top:4px;'>Suite para barberías y salones</div>
    </div>
    <div style='padding:28px;'>
      <h1 style='margin:0 0 16px;font-size:22px;color:#1c1917;'>¡Gracias por suscribirte!</h1>
      <p style='margin:0 0 14px;line-height:1.65;color:#44403c;'>{greeting} ya quedaste suscrito al boletín de <strong>Auron Suite</strong>.</p>
      <p style='margin:0 0 14px;line-height:1.65;color:#44403c;'>De vez en cuando te enviaremos consejos de gestión, novedades del producto y ofertas para tu negocio. Sin spam.</p>
      <a href='https://beauty.auronsuite.com' style='display:inline-block;background:#0d9488;color:#fff;text-decoration:none;padding:12px 20px;border-radius:10px;font-weight:700;font-size:14px;'>Visitar Auron Suite</a>
    </div>
    <div style='padding:16px 28px;background:#fafaf9;border-top:1px solid #e7e5e4;font-size:12px;color:#78716c;'>© Auron Suite · Santo Domingo, RD</div>
  </div>
</body></html>"""
            IntegrationService.send_email(email, subject, html, f'{greeting} ya quedaste suscrito al boletín de Auron Suite.')
        except Exception as exc:
            logger.warning('No se pudo enviar bienvenida de boletín a %s: %s', email, exc)

    return Response(
        {
            'status': 'success',
            'message': '¡Listo! Ya estás suscrito al boletín de Auron Suite.',
            'created': created,
            'resend_synced': resend_synced,
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(['GET'])
@permission_classes([IsSuperAdmin])
def newsletter_subscribers(request):
    """Lista paginada de suscriptores para el panel SuperAdmin."""
    search = (request.GET.get('search') or '').strip()
    queryset = NewsletterSubscriber.objects.all()
    if search:
        queryset = queryset.filter(Q(email__icontains=search) | Q(name__icontains=search))

    try:
        page_size = min(max(int(request.GET.get('page_size', 25)), 1), 100)
    except (TypeError, ValueError):
        page_size = 25
    try:
        page_number = max(int(request.GET.get('page', 1)), 1)
    except (TypeError, ValueError):
        page_number = 1

    paginator = Paginator(queryset, page_size)
    page = paginator.get_page(page_number)
    thirty_days_ago = timezone.now() - timedelta(days=30)

    results = [
        {
            'id': item.id,
            'email': item.email,
            'name': item.name,
            'source': item.source,
            'is_active': item.is_active,
            'resend_contact_id': item.resend_contact_id,
            'created_at': item.created_at.isoformat() if item.created_at else None,
        }
        for item in page.object_list
    ]

    return Response(
        {
            'count': paginator.count,
            'page': page.number,
            'page_size': page_size,
            'total_pages': paginator.num_pages,
            'stats': {
                'total': paginator.count if not search else NewsletterSubscriber.objects.count(),
                'active': NewsletterSubscriber.objects.filter(is_active=True).count(),
                'last_30_days': NewsletterSubscriber.objects.filter(
                    created_at__gte=thirty_days_ago
                ).count(),
            },
            'results': results,
        }
    )


@api_view(['DELETE'])
@permission_classes([IsSuperAdmin])
def newsletter_subscriber_detail(request, pk: int):
    subscriber = NewsletterSubscriber.objects.filter(pk=pk).first()
    if not subscriber:
        return Response({'error': 'Suscriptor no encontrado.'}, status=status.HTTP_404_NOT_FOUND)

    email = subscriber.email
    subscriber.delete()
    try:
        newsletter_service.delete_contact(email)
    except newsletter_service.ResendError as exc:
        logger.warning('Suscriptor %s borrado localmente; Resend falló: %s', email, exc)
        return Response(
            {
                'status': 'success',
                'message': 'Suscriptor eliminado localmente; Resend no confirmó la baja.',
                'resend_synced': False,
            }
        )
    return Response({'status': 'success', 'message': 'Suscriptor eliminado.', 'resend_synced': True})


@api_view(['POST'])
@permission_classes([IsSuperAdmin])
def newsletter_sync(request):
    """Reintenta sincronizar todos los suscriptores activos con Resend."""
    synced = 0
    errors = []
    for subscriber in NewsletterSubscriber.objects.filter(is_active=True).iterator():
        try:
            contact_id = newsletter_service.upsert_contact(subscriber.email, subscriber.name)
            if contact_id and contact_id != subscriber.resend_contact_id:
                subscriber.resend_contact_id = contact_id
                subscriber.save(update_fields=['resend_contact_id'])
            synced += 1
        except newsletter_service.ResendError as exc:
            errors.append({'email': subscriber.email, 'error': str(exc)})

    return Response(
        {
            'status': 'success' if not errors else 'partial',
            'synced': synced,
            'failed': len(errors),
            'errors': errors[:20],
        },
        status=status.HTTP_200_OK if not errors else status.HTTP_207_MULTI_STATUS,
    )


@api_view(['POST'])
@permission_classes([IsSuperAdmin])
def newsletter_send(request):
    """Envía una prueba o una campaña real al segmento de Resend."""
    subject = (request.data.get('subject') or '').strip()
    message = (request.data.get('message') or '').strip()
    html_body = (request.data.get('html') or '').strip()
    test_email = _normalize_email(request.data.get('test_email', ''))

    if not subject:
        return Response({'error': 'El asunto es obligatorio.'}, status=status.HTTP_400_BAD_REQUEST)
    if not message and not html_body:
        return Response(
            {'error': 'Escribe el contenido del boletín.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if test_email:
        try:
            message_id = newsletter_service.send_test_email(
                test_email, subject, message, html_body
            )
        except Exception as exc:  # incluye ResendError y errores SMTP
            logger.exception('Error enviando prueba de boletín a %s', test_email)
            return Response(
                {'error': f'No pudimos enviar la prueba: {exc}'},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            {
                'status': 'success',
                'mode': 'test',
                'recipient': test_email,
                'message_id': message_id,
            }
        )

    active_count = NewsletterSubscriber.objects.filter(is_active=True).count()
    if active_count == 0:
        return Response(
            {'error': 'Aún no hay suscriptores activos para enviar la campaña.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        result = newsletter_service.send_campaign(subject, message, html_body)
    except newsletter_service.ResendError as exc:
        logger.warning('Error creando/enviando campaña: %s', exc)
        return Response({'error': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

    logger.info(
        'Campaña de boletín enviada broadcast_id=%s resend_id=%s destinatarios_locales=%s',
        result.get('broadcast_id'),
        result.get('resend_id'),
        active_count,
    )
    return Response(
        {
            'status': 'success',
            'mode': 'campaign',
            'broadcast_id': result.get('broadcast_id'),
            'resend_id': result.get('resend_id'),
            'recipients': active_count,
            'from': getattr(settings, 'NEWSLETTER_FROM_EMAIL', ''),
        }
    )
