# Quizmaniac BEings — Website

Flask site for the IIEST Shibpur quiz club. Admins edit everything from the browser; quizzes run on Google Forms.

## Run it

```bash
pip install -r requirements.txt
flask --app app set-password     # choose the admin username and password (once)
python app.py                    # http://localhost:5000
```

Forgot the password? Run `set-password` again. Run the tests with `python -m unittest`.

## Running a quiz with Google Forms

1. Make the quiz in Google Forms and publish it. Copy the **responder** link (ends in `/viewform`). Do not use the `/edit` link.
2. On the site, log in as admin and open **Upcoming**. Add or edit a quiz and paste the link into **Google Form for the quiz**.
3. Either press **Go Live** / **Close** by hand, or set the live and close times (IST). **Use Schedule** returns to the set times after a manual override.

While a quiz is live, a "Live now" box appears on the home page and visitors play inside the site. The site does not send the form link to visitors before the quiz is live.

- Closing a quiz here hides it on the site only. Anyone who already has the form open can still submit, so also stop accepting responses in Google Forms.
- Forms that require Google sign-in or file uploads may not work inside the site. Players can use the **Open in Google Forms** button.
- `forms.gle` links are expanded automatically. If the server cannot reach `forms.gle`, the quiz opens in a new tab instead.

## What admins can edit

- **Upcoming / Past Events / Team:** after login, every card has its own buttons to edit (text, names, photos), hide, reorder and remove. **+ Add** is at the top of each page.
- **Site Settings:** logos, club name, announcement, home and about text, page and menu names, whole pages on/off, footer, contact details, admin password.

## Where data is stored

Everything lives in `instance/`: `qmb.db` (SQLite) and `uploads/` (images). This folder is not in Git, so **back it up by copying it**. The YAML files in `data/` only fill the database on the very first run; editing them later has no effect.

## Environment variables (all optional)

| Variable         | Default     | Description                                               |
|------------------|-------------|-----------------------------------------------------------|
| `DATABASE_URL`   | none        | Postgres address. When set, it replaces `instance/`       |
| `QMB_DATA_DIR`   | `instance/` | Folder for the database and uploads                       |
| `QMB_HTTPS`      | off         | Set to `1` when hosted on HTTPS (secure login cookie)     |
| `QMB_ADMIN_USER` | `qmb_admin` | First-run username, used only with `QMB_ADMIN_PASS`       |
| `QMB_ADMIN_PASS` | none        | First-run password, for hosts with no terminal            |
| `QMB_SECRET`     | generated   | Session signing key                                       |
| `HOST` / `PORT`  | `127.0.0.1` / `5000` | Address used by `python app.py`                  |
| `QMB_DEBUG`      | off         | `1` turns on Flask debug mode. Never use it on a public server |

## Hosting on Vercel (free Hobby plan)

Vercel has no permanent disk, so the online site keeps content **and images** in a Neon Postgres database (free plan). The app uses it whenever `DATABASE_URL` is set. `vercel.json` runs the site in Singapore (`sin1`); create the database in Singapore too, or every page gets slower.

```bash
npx vercel login
npx vercel link
npx vercel integration add neon --meta region=sin1   # choose the Free plan
npx vercel env pull .env.local                       # gives you DATABASE_URL
npx vercel --prod
```

With `DATABASE_URL` set in your terminal, `flask --app app push-local` copies your local content, images and admin login online (it **replaces** what is there), and `flask --app app set-password` resets the online password.

Large photos are shrunk in the browser, because Vercel rejects uploads over 4.5 MB. The Hobby plan is for non-commercial use only.

## Hosting on PythonAnywhere (free)

1. Create a free account, open a Bash console and run:
   ```bash
   git clone https://github.com/RoychowdhuryArya/QMB_website.git
   cd QMB_website
   pip install --user -r requirements.txt
   flask --app app set-password
   ```
2. **Web** tab: add a new web app, choose *Manual configuration* and the same Python version as the console.
3. Replace the WSGI file with (use your own username):
   ```python
   import os, sys
   os.environ["QMB_HTTPS"] = "1"
   sys.path.insert(0, "/home/YOUR_USERNAME/QMB_website")
   from app import app as application
   ```
4. Press **Reload**. Free web apps expire after a month unless you log in and extend them.

Free accounts can only reach allowlisted sites and `forms.gle` is not one, so paste the long `docs.google.com/.../viewform` link there.
