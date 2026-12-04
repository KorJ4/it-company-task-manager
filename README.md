# IT Company Task Manager

A task manager for an IT team. Developers, designers, project managers and QA
engineers create tasks, assign them to each other, tag them and mark them as
completed — ideally before the deadline.

Built with Django 5.2 as the portfolio project of the Mate academy Django module.

## Features

- Dashboard with task statistics and the current user's active tasks
- Tasks: priority (urgent / high / medium / low), task type, deadline, tags,
  several assignees; "Mark as done" and "Assign me" buttons
- Workers with positions; a worker's page shows active and completed tasks
- Full CRUD for tasks, workers, positions, task types and tags
- Search on every list page; pagination keeps the search query
- Login / logout; every page requires authentication
- Permissions: only a task's assignees can mark it as done, edit or delete
  it; workers edit only their own profile; positions, task types, tags and
  new workers need Django model permissions (the demo user gets them through
  the "Managers" group); only a superuser can edit or delete a superuser
- Deleting a task type that is still in use shows a message instead of an
  error
- Custom user model (`Worker` extends `AbstractUser`)
- Admin panel with filters and search
- 36 tests (models, forms, views, admin, permissions)
- Ready for Render: split settings, PostgreSQL via `DATABASE_URL`,
  WhiteNoise for static files, gunicorn

## Demo access

```
login: user
password: user12345
```

## Run locally

```bash
git clone https://github.com/KorJ4/it-company-task-manager.git
cd it-company-task-manager
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt  # app + flake8 and its plugins
python manage.py migrate
python manage.py load_demo_data     # demo data + "Managers" group
python manage.py runserver
```

Open http://127.0.0.1:8000/ and log in with the demo user above.
Local development uses SQLite and `config.settings.dev` (the default for
`manage.py`).

Run the tests and the linter (flake8 and its plugins come from
`requirements-dev.txt`):

```bash
python manage.py test
flake8
```

## Deploy to Render

1. Create a PostgreSQL database (for example on Neon) and copy its
   connection URL.
2. On Render create a **Web Service** from this repository:
   - Build command: `./build.sh`
   - Start command: `gunicorn config.wsgi:application --workers 1 --threads 10`
3. Add environment variables (see `.env.sample`):
   `DJANGO_SETTINGS_MODULE=config.settings.prod`, `SECRET_KEY`,
   `DATABASE_URL`, `RENDER_EXTERNAL_HOSTNAME`.

`build.sh` installs packages, collects static files, applies migrations and
loads the demo data once.

## Database structure

![DB structure](docs/db_diagram.png)

## Screenshots

| Home | Tasks |
|---|---|
| ![Home](docs/screenshots/02_home.png) | ![Tasks](docs/screenshots/03_task_list.png) |
| **Task** | **Worker** |
| ![Task](docs/screenshots/05_task_detail.png) | ![Worker](docs/screenshots/10_worker_detail.png) |
