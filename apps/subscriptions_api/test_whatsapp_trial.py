import pytest
from datetime import timedelta
from django.utils import timezone
from apps.tenants_api.models import Tenant
from apps.subscriptions_api.models import SubscriptionPlan
from apps.subscriptions_api.plan_consistency import tenant_has_feature


@pytest.mark.django_db
def test_whatsapp_enabled_during_active_trial_even_if_plan_has_no_whatsapp():
    """Opción A: WhatsApp se habilita durante trial aunque el plan no lo incluya."""
    plan = SubscriptionPlan.objects.create(
        name='basic', price=29.99, is_active=True, is_public=True,
        features={'whatsapp_notifications': False, 'appointments': True}
    )
    tenant = Tenant.objects.create(
        name='Trial Tenant', subdomain='trial-wa', subscription_plan=plan,
        subscription_status='trial', trial_end_date=timezone.now().date() + timedelta(days=7),
        is_active=True,
    )
    assert tenant_has_feature(tenant, 'whatsapp_notifications') is True


@pytest.mark.django_db
def test_whatsapp_not_enabled_after_trial_if_plan_has_no_whatsapp():
    """Al terminar trial, WhatsApp queda según plan (sin override)."""
    plan = SubscriptionPlan.objects.create(
        name='basic', price=29.99, is_active=True, is_public=True,
        features={'whatsapp_notifications': False, 'appointments': True}
    )
    tenant = Tenant.objects.create(
        name='Expired Trial Tenant', subdomain='trial-wa-exp', subscription_plan=plan,
        subscription_status='trial', is_active=True,
    )
    # Forzar estado de trial expirado (save() puede recalcular trial_end_date en creación).
    Tenant.objects.filter(pk=tenant.pk).update(
        subscription_status='trial',
        trial_end_date=timezone.now().date() - timedelta(days=1),
    )
    tenant.refresh_from_db()
    assert tenant_has_feature(tenant, 'whatsapp_notifications') is False
