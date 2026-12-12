# Generated manually for the newsletter subscriber platform model.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('settings_api', '0017_alter_barbershopsettings_currency_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='NewsletterSubscriber',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('email', models.EmailField(db_index=True, max_length=254, unique=True)),
                ('name', models.CharField(blank=True, default='', max_length=150)),
                ('source', models.CharField(blank=True, default='landing', max_length=50)),
                ('is_active', models.BooleanField(default=True)),
                ('resend_contact_id', models.CharField(blank=True, default='', max_length=64)),
                ('metadata', models.JSONField(blank=True, default=dict)),
                ('unsubscribed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'verbose_name': 'Suscriptor del boletín',
                'verbose_name_plural': 'Suscriptores del boletín',
                'ordering': ['-created_at'],
            },
        ),
    ]
