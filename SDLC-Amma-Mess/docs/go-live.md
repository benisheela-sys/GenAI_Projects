# Putting Amma Mess online

You need a server, a web address, and about an hour. Do this after you have tried every page on your own computer.

## The owner's server: shared with ShopAssist AI

**Installed on 27 December 2026** in `/root/amma-mess`, at https://amma-mess.benisheela.tech. The steps below are what was done; use them again only for a new installation. For later versions, use step 6.

The server also runs ShopAssist AI, BlushBot, an email agent, n8n and others, and the owner wants ShopAssist AI kept running. For this server:

- **Never reinstall the system or choose a new template.** That erases every app on it.
- Skip step 1. In step 2, do only the key. Do not change the firewall before checking what ShopAssist needs.
- Look first: free memory and disk, Docker, the nginx sites, the firewall, and whether port 8100 is free.
- Pack and copy the files as in step 3, and create `.env` with `SITE_ADDRESS=amma-mess.benisheela.tech`. Then use the commands below in place of the rest of step 3.

```bash
cd ~/amma-mess && umask 022
echo "COMPOSE_FILE=docker-compose.online.yml:docker-compose.shared.yml" >> .env
docker compose up -d --build --wait
```

With `COMPOSE_FILE` set, leave out `-f docker-compose.online.yml` in every later command in this guide. With it, Caddy would start and clash with nginx.

Then the web address. `nginx -t` must say "successful" before each reload, or ShopAssist could be affected:

```bash
mkdir -p /var/www/amma-mess
cp deploy/nginx-http.conf /etc/nginx/sites-available/zz-amma-mess
ln -s /etc/nginx/sites-available/zz-amma-mess /etc/nginx/sites-enabled/zz-amma-mess
nginx -t && systemctl reload nginx
certbot certonly --webroot -w /var/www/amma-mess -d amma-mess.benisheela.tech --deploy-hook "systemctl reload nginx"
cp deploy/nginx-https.conf /etc/nginx/sites-available/zz-amma-mess
nginx -t && systemctl reload nginx
docker compose exec app python -m app.create_owner
```

To take Amma Mess off the web address again: `rm /etc/nginx/sites-enabled/zz-amma-mess && nginx -t && systemctl reload nginx`.

## 1. Buy the server and web address

The owner chose Hostinger. From https://www.hostinger.com/in/vps-hosting on 27 December 2026 (check again before paying):

| | KVM 1 |
|---|---|
| Size | 1 processor, 4 GB memory, 50 GB disk. Enough for this app |
| Price | ₹599 a month, but paid as ₹14,376 for 24 months at once |
| Renewal | ₹999 a month |
| Tax | Not stated on the page. Other sites say 18% GST is added, which would make it about ₹16,964 |
| Refund | "30-day money-back guarantee". Read the terms before you pay |

When you order:

1. Choose **KVM 1**. Look for a shorter payment period if you want a trial first; it usually costs more each month.
2. Choose **India** as the server location.
3. Choose the plain **Docker** template on Ubuntu 24.04. **Do not choose "Docker and Traefik"**, because Traefik uses the same web ports as this app.
4. Add an SSH key if you are asked (step 2.1), or set a long root password and add the key later.
5. Buy a `.in` web address, there or anywhere else. Compare the renewal price, not the first-year offer.

Menu names on Hostinger's site may differ slightly from this guide.

## 2. Prepare

1. **Key:** in PowerShell on your computer, run `ssh-keygen -t ed25519` and press Enter for the file name. Add the contents of `.ssh\id_ed25519.pub` to the server in Hostinger's panel. Never share the file without `.pub`.
2. **Web address:** in the domain's DNS settings, add an **A record** named `app` with the server's IP address.
3. **Firewall:** in Hostinger's panel, open the server's firewall and allow only TCP ports 22, 80 and 443.
4. **Check Docker:** run `ssh root@SERVER_IP "docker compose version"`. It should print a version number.

## 3. Start

On your computer, in the project folder (PowerShell). This copies only what the server needs, without your passwords or data:

```powershell
tar -czf "$env:TEMP\amma-mess.tgz" --exclude __pycache__ app migrations deploy alembic.ini requirements.txt Dockerfile .dockerignore docker-compose.online.yml docker-compose.shared.yml
scp "$env:TEMP\amma-mess.tgz" root@SERVER_IP:
ssh root@SERVER_IP
```

Now on the server. Put your own web address in the last line of the first block:

```bash
mkdir -p ~/amma-mess && tar -xzf ~/amma-mess.tgz -C ~/amma-mess && cd ~/amma-mess
umask 077
echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" > .env
echo "SECRET_KEY=$(openssl rand -hex 32)" >> .env
echo "SITE_ADDRESS=app.yourname.in" >> .env
```

```bash
umask 022
docker compose -f docker-compose.online.yml up -d --build --wait
docker compose -f docker-compose.online.yml exec app python -m app.create_owner
```

Run the first block only once. A new database password later would lock the app out of its data.

Open `https://app.yourname.in`. The https certificate is set up by itself, but only after the A record works, which can take a few hours. If the page does not open, run `docker compose -f docker-compose.online.yml ps` and `docker compose -f docker-compose.online.yml logs caddy app --tail 50`.

## 4. Check the backups

A backup is made every night at 2:30 AM and the last 30 are kept in the `backups` folder. The owner's first page warns you if one is missing.

```bash
docker compose -f docker-compose.online.yml exec backup sh /backup.sh now      # make one now
docker compose -f docker-compose.online.yml exec backup sh /backup.sh check    # prove it can be restored
```

Run `check` on the first day and once a month.

**These backups are on the same server.** If the server is lost, so are they. Hostinger's page also lists free weekly backups of the whole server, but those are weekly and in the same account. Once a week, copy the newest to your own computer (PowerShell):

```powershell
scp -r root@SERVER_IP:amma-mess/backups "$HOME\AmmaMessBackups"
```

They contain customer names, phone numbers and addresses. Keep them private and out of git.

## 5. Restore

```bash
docker compose -f docker-compose.online.yml exec backup sh /backup.sh restore amma-20270104-023000.dump
```

Orders added after that backup will not be in the app. The data from before the restore is kept in a separate database, and the command prints its name.

## 6. Update to a new version

```bash
docker compose -f docker-compose.online.yml exec backup sh /backup.sh now
# make and copy amma-mess.tgz as in step 3, then unpack it here. It does not contain .env or backups:
tar -xzf ~/amma-mess.tgz -C ~/amma-mess
docker compose -f docker-compose.online.yml up -d --build --wait
```

**Never run `docker compose down -v`.** The `-v` deletes the database.

## 7. First week with staff

1. Enter the menu, delivery fees, cut-off times and staff logins.
2. Enter each advance customer and their current balance as a top-up, with the note "Starting balance".
3. Show each person their Help page.
4. For a few days, keep the old method running too. Each night, compare the number of orders, the cash and the UPI with Reports.
5. Stop the old method when they match for three days in a row.
