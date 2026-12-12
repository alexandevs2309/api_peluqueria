from datetime import timedelta
import os
import sys
import environ
import dj_database_url
from pathlib import Path
import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.redis import RedisIntegration

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


env = environ.Env(
    DEBUG=(bool, False),
)
configured_env_file = os.getenv('DJANGO_ENV_FILE')
env_path = None

# En contenedores/producción, tomar variables de entorno como fuente principal.
# Solo cargar archivo .env cuando DEBUG no viene definido en el entorno o se
# especifica explícitamente DJANGO_ENV_FILE.
if configured_env_file:
    env_path = Path(configured_env_file)
    if not env_path.is_absolute():
        env_path = BASE_DIR / configured_env_file
elif 'DEBUG' not in os.environ:
    env_path = BASE_DIR / '.env'

if env_path and env_path.exists():
    environ.Env.read_env(env_path)
SECRET_KEY = env('SECRET_KEY')

# Fernet key for encrypting sensitive payment credentials per-tenant
FERNET_KEY = env('FERNET_KEY', default='')

# Sentry configuration
SENTRY_DSN = env('SENTRY_DSN', default=None)
if SENTRY_DSN and not env.bool('DISABLE_SENTRY', default=False):
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[
            DjangoIntegration(transaction_style='url'),
            CeleryIntegration(),
            RedisIntegration(),
        ],
        traces_sample_rate=0.1,
        send_default_pii=False,
        environment=env('SENTRY_ENVIRONMENT', default='development'),
        release=env('SENTRY_RELEASE', default='1.0.0'),
    )

SUPPORT_EMAIL = env('SUPPORT_EMAIL', default='soporte@auronsuite.com')
SUPPORT_URL = env('SUPPORT_URL', default='https://auronsuite.com/soporte')
# Aviso interno cada vez que se registra un negocio nuevo (una sola dirección).
REGISTRATION_NOTIFICATION_EMAIL = env(
    'REGISTRATION_NOTIFICATION_EMAIL', default=SUPPORT_EMAIL
)
# Boletín: remitente y segmento de Resend usados por la campaña del panel admin.
NEWSLETTER_FROM_EMAIL = env('NEWSLETTER_FROM_EMAIL', default=SUPPORT_EMAIL)
RESEND_NEWSLETTER_SEGMENT_ID = env(
    'RESEND_NEWSLETTER_SEGMENT_ID',
    default='74052edb-80ec-4ff2-ba3b-79fdc20e195d',
)

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env('DEBUG', default=False)

ALLOWED_HOSTS = env.list(
    'ALLOWED_HOSTS',
    default=['127.0.0.1', 'localhost']
)
if DEBUG:
    ALLOWED_HOSTS.extend(['web', 'api_peluqueria-web-1', 'testserver'])
else:
    # Render asigna subdominios *.onrender.com que no están en ALLOWED_HOSTS
    # (health checks y +1 domain). Los sufijos con punto cubren subdomínios en Django.
    if '.onrender.com' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append('.onrender.com')

FRONTEND_URL = env(
    'FRONTEND_URL',
    default=''
).strip()

ADMIN_FRONTEND_URL = env(
    'ADMIN_FRONTEND_URL',
    default=''
).strip()

# URL publica de la API (usada, por ejemplo, para el webhook de Evolution/WhatsApp)
PLATFORM_DOMAIN = env(
    'PLATFORM_DOMAIN',
    default=''
).strip()


def _frontend_origin_defaults():
    if not FRONTEND_URL:
        return []
    return [FRONTEND_URL]


LOCAL_DEV_ORIGIN_DEFAULTS = [
    'http://localhost:4200',
    'http://127.0.0.1:4200',
    'http://localhost:4201',
    'http://127.0.0.1:4201',
]

PUBLIC_FRONTEND_ORIGIN_DEFAULTS = [
    'https://auron-suite.netlify.app',
    'https://auronsuite.com',
    'https://www.auronsuite.com',
    'https://auron-suite.com',
    'https://www.auron-suite.com',
    'https://frontend-app.auron-suites.workers.dev',
    'https://app.auronsuite.com',
    'https://www.app.auronsuite.com',
    'https://beauty.auronsuite.com',
]


def _merge_origin_lists(*origin_lists):
    merged = []
    seen = set()
    for origin_list in origin_lists:
        for origin in origin_list:
            normalized = (origin or '').strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            merged.append(normalized)
    return merged

# Application definition

INSTALLED_APPS = [
    'django_prometheus',  # Métricas Prometheus
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

# librerias de terceros
    'rest_framework.authtoken',
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    'django_filters',
    'drf_spectacular',
    'rest_framework_simplejwt.token_blacklist',    
    'celery',
    'django_celery_beat',
    "cloudinary",
    "cloudinary_storage",


# Apps personalizadas (auth_api PRIMERO)
    'apps.auth_api',
    'apps.tenants_api',
    'apps.roles_api.apps.RolesApiConfig',
    'apps.appointments_api',
    'apps.clients_api',
    'apps.employees_api',
    'apps.services_api',
    'apps.inventory_api',
    'apps.pos_api',
    'apps.billing_api',
    'apps.reports_api',
    'apps.settings_api',
    'apps.subscriptions_api',
    'apps.audit_api',
    'apps.payments_api',
    'apps.notifications_api',
    'apps.support_api',
    'apps.tutorials_api',
    'apps.booking_api',
    'apps.chatbot_api',
    'apps.telemetry_api',
    'apps.mcp_api',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django_prometheus.middleware.PrometheusBeforeMiddleware',  # Primera
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.locale.LocaleMiddleware',  # Soporte multiidiomas
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'apps.auth_api.middleware.CSRFProtectionMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    # BE-11/V-05: fija el contexto RLS antes de cualquier consulta de negocio.
    'apps.core.tenant_rls.TenantRLSMiddleware',
    'apps.settings_api.middleware.MaintenanceModeMiddleware',
    'apps.tenants_api.middleware.TenantMiddleware',
    'apps.subscriptions_api.middleware.SubscriptionValidationMiddleware',
    'apps.subscriptions_api.middleware.APIRateLimitMiddleware',  # Rate limiting por plan
    'apps.utils.middleware.ErrorContextMiddleware',
    'apps.utils.middleware.StructuredLoggingMiddleware',  # Logging con tenant_id/user_id
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'apps.audit_api.middleware.AuditLogMiddleware',
    'django_prometheus.middleware.PrometheusAfterMiddleware',  # Última
]


# Rate limiting configuration by environment
if DEBUG:
    THROTTLE_RATES = {
        'user': '100000/hour',
        'anon': '10000/hour', 
        'login': '1000/min',
        'register': '100/hour',
        'password_reset': '50/hour',
        'public_booking': '500/hour',
        'mfa_verify': '100/min',
        'chatbot': '200/hour',
    }
else:
    # Production: Strict security limits
    THROTTLE_RATES = {
        # 5000/h para usuarios autenticados: un POS activo supera 500 req/hora
        # (cada venta genera varias llamadas). anon/login/auth siguen estrictos.
        'user': '5000/hour',
        'anon': '50/hour',
        'login': '5/min',
        'register': '5/day',  # 5 registros por IP/día en producción (NAT compartido)
        'password_reset': '3/hour',
        'public_booking': '100/hour',
        'mfa_verify': '5/min',
        'chatbot': '20/hour',
    }

REST_FRAMEWORK = {
    # BE-17: una única clase fija el tenant desde el JWT (header o cookie).
    # El antiguo fallback JWT plano no asignaba request.tenant y permitía vistas
    # sin tenant; DualJWTAuthentication queda deprecado y fuera del default.
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'apps.auth_api.authentication.CookieJWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'apps.core.pagination.BoundedLimitOffsetPagination',
    'PAGE_SIZE': 25,
    'MAX_PAGE_SIZE': 200,  # BE-15: alineado con BoundedLimitOffsetPagination.max_limit
    'EXCEPTION_HANDLER': 'apps.core.exceptions_handler.exception_handler',
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.AnonRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': THROTTLE_RATES,
}

# Stripe configuration
STRIPE_SECRET_KEY = env('STRIPE_SECRET_KEY', default='')
STRIPE_PUBLISHABLE_KEY = env('STRIPE_PUBLISHABLE_KEY', default='')
PAYPAL_CLIENT_ID = env('PAYPAL_CLIENT_ID', default='')
PAYPAL_SECRET = env('PAYPAL_SECRET', default='')
if not DEBUG:
    PAYPAL_SANDBOX = env.bool('PAYPAL_SANDBOX', default=False)
else:
    PAYPAL_SANDBOX = env.bool('PAYPAL_SANDBOX', default=True)
PAYPAL_WEBHOOK_ID = env('PAYPAL_WEBHOOK_ID', default='')

GEO_LOCK_ENABLED = env.bool('GEO_LOCK_ENABLED', default=False)

JWT_SIGNING_KEY = env('JWT_SIGNING_KEY', default=SECRET_KEY)

# PA-07: clave DEDICADA para los JWT efímeros del agente de impresión.
# No reutilizar SECRET_KEY: el agente corre en el puesto del cliente y un
# compromiso suyo no debe exponer la clave raíz de Django. El agente verifica
# con la misma variable AURON_PRINT_JWT_SECRET inyectada por install.ps1.
AURON_PRINT_JWT_SECRET = env('AURON_PRINT_JWT_SECRET', default='')

# CR-08: endpoint WebSocket del agente de impresión. El puerto debe coincidir
# con `ws_port` en C:\AuronPrintAgent\config.yaml. Se puede fijar un URL
# completo con AURON_PRINT_AGENT_WS_ENDPOINT o derivarlo de host/puerto/ruta.
AURON_PRINT_AGENT_WS_ENDPOINT = env('AURON_PRINT_AGENT_WS_ENDPOINT', default='')
AURON_PRINT_AGENT_HOST = env('AURON_PRINT_AGENT_HOST', default='localhost')
AURON_PRINT_AGENT_WS_PORT = env.int('AURON_PRINT_AGENT_WS_PORT', default=8081)
AURON_PRINT_AGENT_WS_PATH = env('AURON_PRINT_AGENT_WS_PATH', default='/ws')

SIMPLE_JWT = {
    'AUTH_HEADER_TYPES': ('Bearer',),
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),  # Reducido de 8 horas a 30 min
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),     # Reducido de 30 días a 7 días
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': JWT_SIGNING_KEY,
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_BLACKLIST_ENABLED': True,
    'TOKEN_OBTAIN_SERIALIZER': 'apps.auth_api.serializers.CustomTokenObtainPairSerializer',
}

CORS_ALLOWED_ORIGINS = _merge_origin_lists(
    PUBLIC_FRONTEND_ORIGIN_DEFAULTS,
    env.list(
        'CORS_ALLOWED_ORIGINS',
        default=_merge_origin_lists(
            LOCAL_DEV_ORIGIN_DEFAULTS,
            _frontend_origin_defaults(),
        )
    )
)
CSRF_TRUSTED_ORIGINS = _merge_origin_lists(
    PUBLIC_FRONTEND_ORIGIN_DEFAULTS,
    env.list(
        'CSRF_TRUSTED_ORIGINS',
        default=_merge_origin_lists(
            LOCAL_DEV_ORIGIN_DEFAULTS,
            _frontend_origin_defaults(),
        )
    )
)

CORS_ALLOW_CREDENTIALS = True

CORS_ALLOWED_ORIGIN_REGEXES = env.list(
    'CORS_ALLOWED_ORIGIN_REGEXES',
    default=[],
)
SPECTACULAR_SETTINGS = {
    'TITLE': 'Sistema de Gestión de Peluquería API',
    'DESCRIPTION': 'API para la gestión de citas, clientes, empleados y servicios de peluquería',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
USE_X_FORWARDED_HOST = True

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]
ROOT_URLCONF = 'backend.urls'
WSGI_APPLICATION = 'backend.wsgi.application'



# Database — soporta DATABASE_URL (Render) y variables individuales (Docker local)
# DB_SCHEMA — separar tablas por schema (útil para staging en misma DB)
_db_schema = env('DB_SCHEMA', default='')
_pgbouncer_enabled = env.bool('PGBOUNCER_ENABLED', default=False)
# BE-11/V-05: el middleware RLS necesita saber si la conexión es transaction-pooled.
PGBOUNCER_ENABLED = _pgbouncer_enabled

# Con PgBouncer en modo transaction: CONN_MAX_AGE=0 para no dejar conexiones abiertas
_conn_max_age = 0 if _pgbouncer_enabled else env.int('CONN_MAX_AGE', default=600)

_database_url = env('DATABASE_URL', default=None)
if _database_url:
    _db_config = dj_database_url.parse(
        _database_url,
        conn_max_age=_conn_max_age,
        engine='django_prometheus.db.backends.postgresql',
    )
    _db_config.setdefault('OPTIONS', {})
    _db_schema_opts = f'-c search_path={_db_schema},public -c statement_timeout=30000' if _db_schema else '-c statement_timeout=30000'
    _db_config['OPTIONS'].update({
        'connect_timeout': 10,
        'options': _db_schema_opts,
    })
    DATABASES = {'default': _db_config}
else:
    _db_schema_opts = f'-c search_path={_db_schema},public -c statement_timeout=30000' if _db_schema else '-c statement_timeout=30000'
    _db_options = {
        'connect_timeout': 10,
        'options': _db_schema_opts,
    }
    _sslmode = env('DB_SSLMODE', default=None)
    if _sslmode:
        _db_options['sslmode'] = _sslmode
    DATABASES = {
        'default': {
            'ENGINE': 'django_prometheus.db.backends.postgresql',
            'NAME': env('DB_NAME', default='barbershop_db'),
            'USER': env('DB_USER', default='postgres'),
            'PASSWORD': env('DB_PASSWORD', default='postgres'),
            'HOST': env('DB_HOST', default='db'),
            'PORT': env('DB_PORT', default='5432'),
            'CONN_MAX_AGE': _conn_max_age,
            'OPTIONS': _db_options,
        }
    }

# Cache configuration: Redis cuando esté disponible, LocMem solo para desarrollo local.
_redis_url = env('REDIS_URL', default='redis://localhost:6379/0')
_redis_is_local = bool(_redis_url) and any(
    marker in _redis_url for marker in ('localhost', '127.0.0.1', '::1')
)
_redis_available = bool(_redis_url) and not _redis_is_local
# Evita que un Redis lento bloquee todos los requests que pasan por los middleware.
_redis_cache_timeout = env.float('REDIS_CACHE_TIMEOUT', default=0.5)
if _redis_available:
    CACHES = {
        'default': {
            'BACKEND': 'django_redis.cache.RedisCache',
            'LOCATION': _redis_url,
            'TIMEOUT': _redis_cache_timeout,
            'OPTIONS': {
                'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                'socket_connect_timeout': _redis_cache_timeout,
                'socket_timeout': _redis_cache_timeout,
            },
        }
    }
    SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
    SESSION_CACHE_ALIAS = 'default'
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }
    SESSION_ENGINE = 'django.contrib.sessions.backends.db'

# Celery — usa REDIS_URL como fuente única si no se definen explícitamente
# ⚠️  RENDER FREE PLAN: CELERY_TASK_ALWAYS_EAGER=True en env vars de Render.
# Las tareas corren síncronas dentro del web service (sin workers separados).
# Para producción real: crear Background Workers en Render ($7/mes c/u) y
# setear CELERY_TASK_ALWAYS_EAGER=False.
CELERY_TASK_ALWAYS_EAGER = env.bool('CELERY_TASK_ALWAYS_EAGER', default=False)
CELERY_BROKER_URL = env('CELERY_BROKER_URL', default=_redis_url)
CELERY_RESULT_BACKEND = env('CELERY_RESULT_BACKEND', default=_redis_url)
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = 'America/Santo_Domingo'

# Tolerancia a fallos de workers
CELERY_TASK_ACKS_LATE = env.bool('CELERY_TASK_ACKS_LATE', default=True)
CELERY_TASK_REJECT_ON_WORKER_LOST = env.bool('CELERY_TASK_REJECT_ON_WORKER_LOST', default=True)
CELERY_WORKER_PREFETCH_MULTIPLIER = env.int('CELERY_WORKER_PREFETCH_MULTIPLIER', default=4)

APPOINTMENT_NO_SHOW_GRACE_MINUTES = env.int('APPOINTMENT_NO_SHOW_GRACE_MINUTES', default=15)

# Celery Beat Schedule
from celery.schedules import crontab
CELERY_BEAT_SCHEDULE = {
    'cleanup-expired-trials': {
        'task': 'apps.subscriptions_api.tasks.cleanup_expired_trials',
        'schedule': crontab(hour=2, minute=0),  # Diario a las 2:00 AM
    },
    'check-expired-subscriptions': {
        'task': 'apps.subscriptions_api.tasks.check_expired_subscriptions',
        'schedule': crontab(minute=0),  # Cada hora
    },
    # Automatización nómina: cerrar períodos abiertos que ya terminaron
    'auto-close-payroll-periods': {
        'task': 'apps.employees_api.tasks.auto_close_payroll_periods',
        'schedule': crontab(hour=1, minute=0),  # Diario a la 1:00 AM
    },
    # Tareas de automatización de citas
    'mark-expired-appointments': {
        'task': 'apps.notifications_api.tasks.mark_expired_appointments',
        'schedule': crontab(minute='*/15'),  # Cada 15 minutos
    },
    'send-daily-reminders': {
        'task': 'apps.notifications_api.tasks.send_daily_appointment_reminders',
        'schedule': crontab(hour=8, minute=0),  # Diario a las 8:00 AM
    },
    'notify-upcoming-appointments': {
        'task': 'apps.notifications_api.tasks.notify_upcoming_appointments',
        'schedule': crontab(minute=0),  # Cada hora
    },
    'send-appointment-reminders': {
        'task': 'apps.notifications_api.tasks.send_appointment_reminders',
        'schedule': crontab(hour=20, minute=0),  # Diario a las 8:00 PM (avisa para mañana)
    },
    'cleanup-old-notifications': {
        'task': 'apps.notifications_api.tasks.cleanup_old_notifications',
        'schedule': crontab(hour=3, minute=0, day_of_week=0),  # Domingos a las 3:00 AM
    },
    # Reconciliación financiera diaria
    'daily-financial-reconciliation': {
        'task': 'apps.billing_api.tasks.daily_financial_reconciliation',
        'schedule': crontab(hour=4, minute=0),  # Diario a las 4:00 AM
    },
    # Cierre automático de cajas olvidadas
    'auto-close-old-cash-registers': {
        'task': 'apps.pos_api.tasks.auto_close_old_cash_registers',
        'schedule': crontab(hour=23, minute=59),  # Diario a las 23:59
    },
}

# Financial reconciliation alerts
FINANCE_ALERT_EMAILS = env.list('FINANCE_ALERT_EMAILS', default=['finance@auronsuite.com'])
STRIPE_WEBHOOK_SECRET = env('STRIPE_WEBHOOK_SECRET', default='')
CRON_API_KEY = env('CRON_API_KEY', default='')




# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

AUTH_USER_MODEL = 'auth_api.User'

# Authentication backends
AUTHENTICATION_BACKENDS = [
    'apps.roles_api.backends.RoleBasedPermissionBackend',  # Backend personalizado para roles
    'django.contrib.auth.backends.ModelBackend',  # Backend por defecto de Django
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

from django.utils.translation import gettext_lazy as _

LANGUAGE_CODE = 'es'

LANGUAGES = [
    ('es', _('Spanish')),
    ('en', _('English')),
    ('fr',_('France')),
    
]

LOCALE_PATHS = [
    BASE_DIR / 'locale',
]

TIME_ZONE = 'America/Santo_Domingo'

USE_I18N = True
USE_L10N = True
USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = []

# Solo agregar directorio static si existe
if (BASE_DIR / 'static').exists():
    STATICFILES_DIRS.append(BASE_DIR / 'static')

MEDIA_URL = '/media/'
_cloudinary_cloud_name = env('CLOUDINARY_CLOUD_NAME', default='')
_cloudinary_api_key = env('CLOUDINARY_API_KEY', default='')
_cloudinary_api_secret = env('CLOUDINARY_API_SECRET', default='')
USE_CLOUDINARY = env.bool(
    'USE_CLOUDINARY',
    default=all([
        _cloudinary_cloud_name,
        _cloudinary_api_key,
        _cloudinary_api_secret,
    ])
)

STORAGES = {
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}

if USE_CLOUDINARY:
    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': _cloudinary_cloud_name,
        'API_KEY': _cloudinary_api_key,
        'API_SECRET': _cloudinary_api_secret,
    }
    STORAGES['default'] = {
        'BACKEND': 'cloudinary_storage.storage.MediaCloudinaryStorage',
    }
    MEDIA_ROOT = BASE_DIR / 'media'
else:
    MEDIA_ROOT = Path(env('MEDIA_ROOT', default=str(BASE_DIR / 'media')))
    STORAGES['default'] = {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    }
    os.makedirs(MEDIA_ROOT, exist_ok=True)

# Comprobantes de pago manual (transferencia/depósito).
# Se almacenan FUERA de MEDIA_ROOT y no se sirven de forma pública:
# el acceso se expone únicamente vía el endpoint protegido por autorización.
PROOF_STORAGE_ROOT = env('PROOF_STORAGE_ROOT', default=str(BASE_DIR / 'payment_proofs'))
PAYMENT_PROOF_MAX_SIZE_MB = env.int('PAYMENT_PROOF_MAX_SIZE_MB', default=5)
os.makedirs(PROOF_STORAGE_ROOT, exist_ok=True)

STATICFILES_FINDERS = [
    'django.contrib.staticfiles.finders.FileSystemFinder',
    'django.contrib.staticfiles.finders.AppDirectoriesFinder',
]

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# En desarrollo, redirige todos los emails a esta dirección (limitación de Resend en modo test)
DEV_EMAIL_OVERRIDE = env('DEV_EMAIL_OVERRIDE', default='') if DEBUG else ''
# En desarrollo, redirige todos los WhatsApp a este número
DEV_WHATSAPP_OVERRIDE = env('DEV_WHATSAPP_OVERRIDE', default='') if DEBUG else ''

# Configuraciones para LLM (DeepSeek / OpenAI / Gemini)
OPENAI_API_KEY = env('OPENAI_API_KEY', default='')
OPENAI_MODEL = env('OPENAI_MODEL', default='gpt-4o-mini')
GEMINI_API_KEY = env('GEMINI_API_KEY', default='')
GEMINI_MODEL = env('GEMINI_MODEL', default='gemini-3.5-flash')
DEEPSEEK_API_KEY = env('DEEPSEEK_API_KEY', default='')
DEEPSEEK_MODEL = env('DEEPSEEK_MODEL', default='deepseek-chat')
LLM_PROVIDER = env('LLM_PROVIDER', default='')          # auto: deepseek > openai > gemini
LLM_BASE_URL = env('LLM_BASE_URL', default='')         # override para cualquier OpenAI-compatible
LLM_MODEL = env('LLM_MODEL', default='')                # override modelo
LLM_API_KEY = env('LLM_API_KEY', default='')            # override clave

YOUTUBE_API_KEY = env('YOUTUBE_API_KEY', default='')


if "pytest" in sys.modules:
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        }
    }
else:
    # Email configuration (Resend SMTP / SendGrid / fallback console)
    SENDGRID_API_KEY = env('SENDGRID_API_KEY', default='')
    RESEND_API_KEY = env('RESEND_API_KEY', default='')
    DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default=env('SENDGRID_FROM_EMAIL', default='noreply@yourdomain.com'))

    _smtp_host = env('EMAIL_HOST', default='')
    _smtp_password = env('EMAIL_HOST_PASSWORD', default='')

    if _smtp_host and _smtp_password:
        EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
        EMAIL_HOST = _smtp_host
        EMAIL_PORT = env.int('EMAIL_PORT', default=587)
        EMAIL_HOST_USER = env('EMAIL_HOST_USER', default='')
        EMAIL_HOST_PASSWORD = _smtp_password
        EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
        EMAIL_USE_SSL = env.bool('EMAIL_USE_SSL', default=False)
        EMAIL_TIMEOUT = 10
    elif SENDGRID_API_KEY and SENDGRID_API_KEY.startswith('SG.'):
        EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
        EMAIL_HOST = 'smtp.sendgrid.net'
        EMAIL_PORT = 587
        EMAIL_USE_TLS = True
        EMAIL_HOST_USER = 'apikey'
        EMAIL_HOST_PASSWORD = SENDGRID_API_KEY
    else:
        EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# Security settings
SECURE_SSL_REDIRECT = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG

# Sesiones Django y CSRF pueden seguir estrictas; los JWT cross-origin usan
# configuración específica en auth_api.cookie_utils.
SESSION_COOKIE_SAMESITE = 'None' if not DEBUG else 'Lax'
CSRF_COOKIE_SAMESITE = 'None' if not DEBUG else 'Lax'
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # JS necesita leerlo

# Basic security headers (safe for development)
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

# Request payload limits (DoS hardening)
DATA_UPLOAD_MAX_MEMORY_SIZE = env.int('DATA_UPLOAD_MAX_MEMORY_SIZE', default=5 * 1024 * 1024)  # 5MB
FILE_UPLOAD_MAX_MEMORY_SIZE = env.int('FILE_UPLOAD_MAX_MEMORY_SIZE', default=5 * 1024 * 1024)  # 5MB

# Logging mejorado con seguridad
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
        'security': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
        'django.security': {
            'handlers': ['security'],
            'level': 'INFO',
            'propagate': False,
        },
        'apps.auth_api': {
            'handlers': ['security'],
            'level': 'INFO',
            'propagate': False,
        },
        '': {
            'handlers': ['console'],
            'level': env('LOG_LEVEL', default='INFO'),
        },
    },
}




# ---------------------------------------------------------------------------
# Validacion de startup: falla antes de recibir trafico si faltan vars criticas
# ---------------------------------------------------------------------------
if not DEBUG:
    _PLACEHOLDER_PREFIXES = (
        'GENERAR-', 'change-me', 'PENDIENTE', 'REEMPLAZAR',
        'sk_live_PENDIENTE', 'pk_live_PENDIENTE', 'whsec_PENDIENTE',
    )

    def _is_placeholder(value):
        v = (value or '').strip()
        if not v:
            return True
        return any(v.startswith(p) or v == p for p in _PLACEHOLDER_PREFIXES)

    _required_prod_vars = ['SECRET_KEY', 'FERNET_KEY']
    for _var in _required_prod_vars:
        if _is_placeholder(env(_var, default='')):
            raise RuntimeError(
                'Variable requerida en produccion no definida o con placeholder: ' + _var
            )

    # FERNET_KEY debe ser una clave Fernet valida (32 bytes base64url): sin ella,
    # las credenciales de pago se persistirian en texto plano (hallazgo BE-02).
    try:
        from cryptography.fernet import Fernet as _Fernet
        _fernet_key_bytes = FERNET_KEY.encode() if isinstance(FERNET_KEY, str) else FERNET_KEY
        _Fernet(_fernet_key_bytes)
    except Exception:
        raise RuntimeError(
            'FERNET_KEY no es una clave Fernet valida. Genera una con: '
            'python -c "from cryptography.fernet import Fernet; '
            'print(Fernet.generate_key().decode())"'
        )

    _stripe_enabled_in_env = bool(STRIPE_SECRET_KEY and STRIPE_PUBLISHABLE_KEY)
    _paypal_enabled_in_env = bool(PAYPAL_CLIENT_ID and PAYPAL_SECRET)

    if not (_stripe_enabled_in_env or _paypal_enabled_in_env):
        raise RuntimeError(
            'No hay proveedor de pagos configurado para produccion. '
            'Define Stripe o PayPal antes de aceptar cobros reales.'
        )

    if _stripe_enabled_in_env:
        for _var in ['STRIPE_SECRET_KEY', 'STRIPE_PUBLISHABLE_KEY', 'STRIPE_WEBHOOK_SECRET']:
            if _is_placeholder(env(_var, default='')):
                raise RuntimeError(
                    'Variable requerida para Stripe en produccion no definida o con placeholder: ' + _var
                )
        if not STRIPE_WEBHOOK_SECRET:
            raise RuntimeError(
                'STRIPE_WEBHOOK_SECRET no puede estar vacío en producción. '
                'Sin este valor todos los webhooks de Stripe serán rechazados silenciosamente.'
            )

    STRIPE_LIVE_MODE_CONFIRMED = env.bool('STRIPE_LIVE_MODE_CONFIRMED', default=False)
    _using_stripe_test_keys = STRIPE_SECRET_KEY.startswith('sk_test_')

    if _stripe_enabled_in_env and _using_stripe_test_keys and not STRIPE_LIVE_MODE_CONFIRMED:
        import warnings
        warnings.warn(
            'STRIPE_SECRET_KEY comienza con sk_test_ y DEBUG=False. '
            'Stripe en modo staging. Para produccion real, usa claves live (sk_live_).',
            RuntimeWarning,
            stacklevel=2,
        )

    if _stripe_enabled_in_env and _using_stripe_test_keys and STRIPE_LIVE_MODE_CONFIRMED:
        import warnings
        warnings.warn(
            'Stripe esta en modo TEST con STRIPE_LIVE_MODE_CONFIRMED=True. '
            'Solo aceptable en staging; produccion real debe usar sk_live_.',
            RuntimeWarning,
            stacklevel=2,
        )

    # Validar que FINANCE_ALERT_EMAILS no use dominios placeholder
    _placeholder_domains = {'yourdomain.com', 'tudominio.com', 'example.com'}
    for _alert_email in FINANCE_ALERT_EMAILS:
        _domain = _alert_email.split('@')[-1].lower().strip() if '@' in _alert_email else ''
        if _domain in _placeholder_domains:
            raise RuntimeError(
                f'FINANCE_ALERT_EMAILS contiene un dominio placeholder ({_domain}). '
                'Define direcciones reales antes de ir a produccion.'
            )

    # ALLOWED_HOSTS no puede contener solo hosts locales en produccion
    _unsafe_hosts = {'localhost', '127.0.0.1', 'testserver', ''}
    _prod_hosts = [h for h in ALLOWED_HOSTS if h not in _unsafe_hosts]
    if not _prod_hosts:
        raise RuntimeError(
            'ALLOWED_HOSTS no contiene ningun dominio de produccion. '
            'Define tu dominio real en la variable de entorno ALLOWED_HOSTS.'
        )
