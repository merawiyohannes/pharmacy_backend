# Pharmacy Backend

Django REST API for Pharmacy Management System.

## Local Development

1. Create virtual environment: `python -m venv env`
2. Activate: `env\Scripts\activate` (Windows)
3. Install: `pip install -r requirements.txt`
4. Run migrations: `python manage.py migrate`
5. Create superuser: `python manage.py createsuperuser`
6. Run server: `python manage.py runserver`

## Deployment on Render

- This backend uses PostgreSQL (provided by Render).
- Set environment variables:
  - `DATABASE_URL` (auto‑provided by Render PostgreSQL)
  - `SECRET_KEY` (generate a long random string)
  - `DEBUG=False`
  - `ALLOWED_HOSTS=.onrender.com`
- Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- Start command: `gunicorn pharma_pro_backend.wsgi:application`