# GroCart for Streamlit + Neon

Multi-user grocery cart (Amazon-style look, desktop and mobile). 275 items from your master list, shared carts, admin area, CSV export.
Streamlit app with a Neon (serverless Postgres) database. Needs Streamlit 1.68 or newer and Python 3.10+.

## 1. Create the Neon database
1. Sign in at https://console.neon.tech and create a project.
2. Open **Connect**, tick **Connection pooling**, and copy the connection string. It looks like
   `postgresql://USER:PASSWORD@ep-xxxx-pooler.REGION.aws.neon.tech/neondb?sslmode=require`
3. Tables and the 275 items are created automatically the first time the app starts.

## 2. Run locally (Windows / Mac / Linux)
    python -m venv .venv
    .venv\Scripts\activate          (Mac/Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    copy .streamlit\secrets.toml.example .streamlit\secrets.toml     (Mac/Linux: cp)
Edit `.streamlit/secrets.toml`, paste your Neon string into `DATABASE_URL`, then:

    streamlit run streamlit_app.py

## 3. Deploy on Streamlit Community Cloud
Push this folder to GitHub (secrets.toml is git-ignored), create the app with main file `streamlit_app.py`,
and paste the same two lines of `secrets.toml` into **Settings, Secrets**.

## First sign-in
`admin / admin123` and `standard_user / user123`. Both must choose a new password on first sign-in.
Create real users in Admin, Users, then disable or delete the sample ones.

## Notes
- Item pictures are stored in the database (Community Cloud disk is temporary).
- Sessions last 30 days (cookie `grocart_session`). Shared carts refresh by themselves every 8 seconds;
  that keeps Neon awake while a cart page is open. Raise `run_every` in `views/cart.py` to save compute.
- Time zone defaults to Asia/Qatar; change `APP_TIMEZONE` in secrets.
- Never commit your DATABASE_URL. If it was ever pasted anywhere public, reset the password in Neon.

## Put it on GitHub
    git init -b main
    git add .
    git commit -m "GroCart: Streamlit + Neon"
    git remote add origin https://github.com/YOUR-NAME/grocerycart.git
    git push -u origin main
Check that `.streamlit/secrets.toml` does not appear in `git status` before you commit (it is git-ignored).
The CI workflow (`.github/workflows/ci.yml`) lints and runs `tests/smoke_services.py` on a throwaway Postgres on every push; it never touches your Neon database.

## Layout
    streamlit_app.py      entry point (Streamlit Cloud main file)
    db.py services.py     Postgres schema, pool, all business rules
    auth.py ui.py theme.py icons.py catalog_import.py
    views/                one file per page
    seed/                 master grocery list (xlsx + json)
    tests/                smoke test of the service layer
    .streamlit/           config.toml, secrets.toml.example
