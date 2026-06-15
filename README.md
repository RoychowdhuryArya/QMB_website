# Quizmaniac BEings — Flask Backend

## Project Structure

```
qmb/
├── app.py                    # Flask application & REST API
├── requirements.txt
├── data/
│   ├── upcoming_quizzes.yaml # Persistent quiz data
│   ├── past_events.yaml      # Persistent events data
│   └── team.yaml             # Persistent team data
├── static/
│   ├── qmb_logo.png
│   ├── iiest_logo.png
│   └── uploads/              # Admin-uploaded images go here
└── templates/
    └── index.html            # Single-page app (calls the REST API)
```

## Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Run the server
python app.py
# → http://localhost:5000
```

## Environment Variables (optional)

| Variable         | Default            | Description              |
|------------------|--------------------|--------------------------|
| `QMB_ADMIN_USER` | `qmb_admin`        | Admin username           |
| `QMB_ADMIN_PASS` | `quizmaniac2024`   | Admin password           |
| `QMB_SECRET`     | dev secret         | Flask session secret key |
| `PORT`           | `5000`             | Server port              |

**For production**, always set `QMB_SECRET` to a long random string and change the admin credentials:

```bash
export QMB_SECRET="your-random-secret-here"
export QMB_ADMIN_USER="your_username"
export QMB_ADMIN_PASS="your_secure_password"
python app.py
```

## REST API

| Method | Endpoint              | Auth   | Description               |
|--------|-----------------------|--------|---------------------------|
| POST   | `/api/login`          | —      | Login with JSON `{username, password}` |
| POST   | `/api/logout`         | —      | Clear session             |
| GET    | `/api/me`             | —      | Check auth status         |
| GET    | `/api/upcoming`       | —      | List upcoming quizzes     |
| POST   | `/api/upcoming`       | Admin  | Add quiz (multipart form) |
| DELETE | `/api/upcoming/<idx>` | Admin  | Remove quiz by index      |
| GET    | `/api/past`           | —      | List past events          |
| POST   | `/api/past`           | Admin  | Add event (multipart)     |
| DELETE | `/api/past/<idx>`     | Admin  | Remove event by index     |
| GET    | `/api/team`           | —      | List team members         |
| POST   | `/api/team`           | Admin  | Add member (multipart)    |
| DELETE | `/api/team/<idx>`     | Admin  | Remove member by index    |

## Admin Login (default credentials)

- **Username:** `qmb_admin`
- **Password:** `quizmaniac2024`

