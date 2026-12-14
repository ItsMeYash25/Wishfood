# Deploying Wishfood for free

Two free options. **Option A** is the quickest (about 30 minutes, no server to manage) but the site sleeps
when idle and the AI assistant answers with search results instead of the language model.
**Option B** runs everything, including the AI assistant, on an always-on free cloud server, but takes
an afternoon to set up.

| | A: Render + Neon + Brevo | B: Oracle Cloud free server |
|---|---|---|
| Cost | ₹0, no card needed | ₹0, card needed to sign up (not charged) |
| Setup | Click-through | Linux server setup |
| Always on | No: sleeps after 15 min idle, ~1 min to wake | Yes |
| AI assistant | Search-based answers (no Ollama) | Full Llama 3.2 answers |
| Staff photo uploads | Lost on each redeploy | Kept |
| Limits | 512 MB RAM, 750 h/month, 5 GB bandwidth | 2 CPU, 12 GB RAM (ARM) |

Free plans change; check each provider's current terms before relying on them.

## Before either option

1. Commit and push the project to GitHub (Render deploys from there).
2. Keep `.env` out of git (it already is); every secret goes into the host's settings instead.
3. Have these ready: Razorpay keys, Google OAuth client, and the email address staff will sign in with.

## Option A: Render + Neon + Brevo

**Database (Neon).** Create a free project at https://neon.com, then copy its connection string
(`postgresql://...?sslmode=require`). The free plan has 1 GB storage, far more than this site needs.

**Email (Brevo).** Render's free plan blocks outgoing SMTP, so sign-in codes go through Brevo's API:
create a free account at https://www.brevo.com (300 emails/day), verify a sender address, and create an
API key.

**Web service (Render).**
1. At https://dashboard.render.com choose **New > Blueprint** and pick the GitHub repo. Render reads
   `render.yaml`: free plan, `build.sh` as the build step, gunicorn as the server.
2. Fill in the secret values it asks for:
   - `DATABASE_URL`: the Neon connection string
   - `BREVO_API_KEY`, and `DEFAULT_FROM_EMAIL` (the verified Brevo sender)
   - `SUPPORT_EMAIL`: where customers should write
   - `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
   - `DJANGO_SUPERUSER_USERNAME` and `DJANGO_SUPERUSER_EMAIL`: your staff account (sign in with that email)
3. Deploy. The build installs packages, migrates the database, loads the starter menu on the first deploy
   and builds the AI search index. The site appears at `https://<name>.onrender.com`.
4. Optional sample data: from your own computer, point `DATABASE_URL` in `.env` at Neon and run
   `python manage.py seed_demo_data`.

**Good to know.** The first visit after 15 idle minutes takes about a minute. Product photos are in the
repo or hotlinked, so they survive redeploys; photos uploaded later in the staff portal don't, so add those
to `media/images/products/` in the repo (or use Option B).

## Option B: Oracle Cloud Always Free server

1. Sign up at https://www.oracle.com/cloud/free/ and create a **VM.Standard.A1.Flex** instance
   (Ubuntu 24.04, 2 OCPU, 12 GB). If it says "out of capacity", try again later or another availability
   domain.
2. In the instance's subnet **security list**, allow inbound TCP 80 and 443. On the server also run
   `sudo iptables -I INPUT -p tcp -m multiport --dports 80,443 -j ACCEPT && sudo netfilter-persistent save`.
3. Get a free domain name pointing at the server's public IP, e.g. `wishfood.duckdns.org` from
   https://www.duckdns.org.
4. Install and set up:
   ```bash
   sudo apt update && sudo apt install -y python3-venv python3-dev git postgresql caddy
   curl -fsSL https://ollama.com/install.sh | sh && ollama pull llama3.2:3b
   sudo -u postgres createuser wishfood -P && sudo -u postgres createdb wishfood -O wishfood
   git clone https://github.com/<you>/Wishfood.git && cd Wishfood
   python3 -m venv venv && . venv/bin/activate
   cp .env.example .env   # then edit it (below)
   bash build.sh
   ```
   In `.env` set `DJANGO_DEBUG=False`, a new long `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS=wishfood.duckdns.org`,
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://wishfood.duckdns.org`,
   `DATABASE_URL=postgres://wishfood:<password>@localhost:5432/wishfood`, your Razorpay, Google and email
   settings (Gmail with an App Password works here), and `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_EMAIL`
   before running `build.sh`.
5. Run the app as a service, `/etc/systemd/system/wishfood.service`:
   ```ini
   [Unit]
   Description=Wishfood
   After=network.target postgresql.service ollama.service

   [Service]
   User=ubuntu
   WorkingDirectory=/home/ubuntu/Wishfood
   ExecStart=/home/ubuntu/Wishfood/venv/bin/gunicorn wishfood.wsgi --workers 2 --threads 4 --timeout 120 --bind 127.0.0.1:8000
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```
   then `sudo systemctl enable --now wishfood`.
6. HTTPS with Caddy, `/etc/caddy/Caddyfile` (it gets and renews the certificate automatically):
   ```
   wishfood.duckdns.org {
       reverse_proxy 127.0.0.1:8000
   }
   ```
   then `sudo systemctl reload caddy`.
7. To update later: `git pull && . venv/bin/activate && bash build.sh && sudo systemctl restart wishfood`.

## After deploying (both options)

- **Google sign-in:** in Google Cloud Console add `https://<your-domain>/Account/google/callback` as an
  authorised redirect URI, and publish the OAuth consent screen (or add testers).
- **Razorpay webhook:** Dashboard > Webhooks > add `https://<your-domain>/store/razorpay/webhook` for the
  `order.paid` event, with the same secret as `RAZORPAY_WEBHOOK_SECRET`.
- **Razorpay live mode:** activation checks the website's policy pages; give them
  `/privacy`, `/terms`, `/refunds`, `/delivery` and `/contact-us`, then switch to live keys.
- **Check it:** sign in with the staff email, place a test order, and open `/staff/`.
