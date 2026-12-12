from django.db import migrations, models
from django.utils import timezone


def backfill_promo_until(apps, schema_editor):
    Tenant = apps.get_model('tenants_api', 'Tenant')
    PromotionalCredit = apps.get_model('subscriptions_api', 'PromotionalCredit')
    today = timezone.now().date()
    # Tenants con créditos promocionales usados y trial_end futuro: mover a promo_until
    tenant_ids = list(
        PromotionalCredit.objects.filter(used_at__isnull=False)
        .values_list('tenant_id', flat=True)
        .distinct()
    )
    for tenant in Tenant.objects.filter(id__in=tenant_ids):
        if tenant.trial_end_date and tenant.trial_end_date >= today and not tenant.promo_until:
            tenant.promo_until = tenant.trial_end_date
            tenant.trial_end_date = None
            if tenant.subscription_status == 'trial':
                tenant.subscription_status = 'active'
            tenant.save(update_fields=['promo_until', 'trial_end_date', 'subscription_status', 'updated_at'])


class Migration(migrations.Migration):

    dependencies = [
        ('tenants_api', '0014_rls_runtime_hardening'),
        ('subscriptions_api', '0014_add_promotional_credit'),
    ]

    operations = [
        migrations.AddField(
            model_name='tenant',
            name='promo_until',
            field=models.DateField(blank=True, help_text='Fecha límite de acceso por bono/crédito promocional', null=True),
        ),
        migrations.RunPython(backfill_promo_until, migrations.RunPython.noop),
    ]
