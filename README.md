# Wishfood

To run this project follow the given commands:
1) Create Virtual Environment => python -m venv venv
2) Activate the environment => <br>
    On Unix or MacOS, using the bash shell: source /path/to/venv/bin/activate<br>
    On Unix or MacOS, using the csh shell: source /path/to/venv/bin/activate.csh<br>
    On Unix or MacOS, using the fish shell: source /path/to/venv/bin/activate.fish<br>
    On Windows using the Command Prompt: path\to\venv\Scripts\activate.bat<br>
    On Windows using PowerShell: path\to\venv\Scripts\Activate.ps1
3) Download Requirements => pip install -r requirements.txt (Python 3.12)
4) Copy `.env.example` to `.env` and fill in your keys
5) Apply migrations => python manage.py migrate
6) Load the menu (fresh database only) => python manage.py loaddata menu
7) Build the AI search index => python manage.py reindex_products
8) Run the server => python manage.py runserver

Restart the server after editing `.env`; the auto-reloader keeps the old values.

## Signing in
There are no passwords. Customers sign in with **Google** or with a **6-digit code emailed to them**; the
first sign-in creates their account. Codes expire after 10 minutes, allow 5 guesses, and can be re-sent once
a minute (at most 5 an hour per address).

- Email codes are sent with the SMTP settings in `.env` (use a Gmail App Password). Leave
  `EMAIL_HOST_PASSWORD` empty during development to print the emails, including codes, to the console.
- Google: create an OAuth client ("Web application") at https://console.cloud.google.com/apis/credentials,
  add the redirect URI `http://127.0.0.1:8000/Account/google/callback` (and your production URL), and put
  the ID and secret in `.env` as `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`. The button appears once set.

## Staff portal
Staff accounts (`is_staff`) get a **Staff portal** link in the account menu, at `/staff/`:
dashboard (revenue, 30-day chart, top dishes, reservations), a live kitchen board, orders with
search and status changes, menu management (add/edit dishes, photos, sold-out switch), reservations,
customers and contact messages. Make a staff user with `python manage.py createsuperuser` (give it an
email address: staff sign in with an email code too).

## Sample data
    python manage.py seed_demo_data            # ~77 veg dishes, 350 customers, ~2,200 orders, reservations, messages
    python manage.py seed_demo_data --fresh    # remove the sample data and create it again
    python manage.py seed_demo_data --clear    # remove the sample data

Dishes are real vegetarian dishes at typical Indian restaurant prices. Customers are fictional: they use the reserved
`seed.example.com` email domain and can't log in, so no email can reach a real person.

## Dish photos (Unsplash or Wikimedia Commons)
Create a free app at https://unsplash.com/oauth/applications, put its Access Key in `.env` as
`UNSPLASH_ACCESS_KEY`, then run `python manage.py fetch_dish_photos`. Photos are hotlinked and credited
to their photographers, as the Unsplash API terms require. Demo keys allow about 25 dishes an hour; just
run the command again to continue. A photo uploaded in the staff portal always replaces the Unsplash one.

## Frontend (Tailwind CSS)
Styles are written with Tailwind utility classes in the templates. The source is
`frontend/tailwind.css`; the built file `static/css/app.css` is committed, so you only need to
rebuild after changing templates or styles:

    pip install -r requirements-dev.txt
    tailwindcss -i frontend/tailwind.css -o static/css/app.css --minify          # one-off build
    tailwindcss -i frontend/tailwind.css -o static/css/app.css --watch           # while editing

## Production
Set `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` and
`DATABASE_URL` (Postgres) in the environment. Configure a Razorpay webhook to
`https://<your-domain>/store/razorpay/webhook` for the `order.paid` event and put its secret in
`RAZORPAY_WEBHOOK_SECRET`; it completes orders even if a customer closes the tab after paying.

## Payments (Razorpay)
Create test keys at https://dashboard.razorpay.com/app/keys and put them in `.env` as
`RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET`. The order total is computed on the server and every
payment signature is verified server-side before an order is marked paid.

## AI features (all local, pure Python)
- **Smart search**: the menu search ranks dishes by meaning and keywords ("something spicy",
  "light breakfast"). Dishes are embedded with all-MiniLM-L6-v2 (ONNX) and stored in ChromaDB
  (`chroma_db/`). The index updates automatically when products are edited in admin.
- **You may also like**: cart recommendations from dish similarity plus what is ordered together.
- **Menu assistant**: chat widget that answers questions about the menu. It uses a local LLM via
  [Ollama](https://ollama.com): install it, then run `ollama pull llama3.2:3b`. Without Ollama the
  assistant still replies with the best matching dishes.
  On servers that can't run Ollama (e.g. Render's free plan), set `LLM_API_KEY` to a Groq key
  (https://console.groq.com/keys): replies then come from Groq's hosted model (`LLM_MODEL`, default
  `openai/gpt-oss-20b`), and the privacy policy names Groq automatically.

Add a good `description` and `tags` to each product in admin; that text is what the AI searches.

Run tests => python manage.py test
