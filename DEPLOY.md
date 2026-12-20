# Self-hosting (old laptop or VPS)

The app is Python standard library only (3.10+), no API keys. Everything runs from this folder; state lives in `data/`.

## 0. Access token

Any non-loopback listen address **requires** a token (the server refuses to start otherwise).

```
python -c "import secrets;print(secrets.token_urlsafe(32))"
```

Open the dashboard once as `https://your-host/?token=<token>`. It stores an HttpOnly cookie (30 days) and redirects to `/`.
Scripts can use `Authorization: Bearer <token>`. `/healthz` is unauthenticated. Without HTTPS the token travels in clear text, so use HTTPS or a VPN.

## A. Linux (systemd)

```
sudo useradd -r -m btcdash
sudo git clone https://github.com/aikeluargalee-tech/What-Moves-Market /opt/what-moves-market
sudo chown -R btcdash /opt/what-moves-market/data
echo 'BFD_TOKEN=<token>'  | sudo tee /etc/btc-factor.env     # add BFD_HOST=127.0.0.1 if a reverse proxy is in front
sudo chmod 600 /etc/btc-factor.env
sudo cp /opt/what-moves-market/deploy/btc-factor.service /etc/systemd/system/
sudo systemctl enable --now btc-factor
journalctl -u btc-factor -f
```

Default port 8791 (`BFD_PORT` to change). To listen on all interfaces set `BFD_HOST=0.0.0.0` (token required).
Recommended: keep `BFD_HOST=127.0.0.1` and put Caddy in front for HTTPS (`deploy/Caddyfile`).

## B. Docker

```
echo "BFD_TOKEN=<token>" > .env
docker compose up -d --build
```

The compose file publishes the port on the host loopback only; use Caddy/nginx for public HTTPS. `./data` is a mounted volume.
(The Docker files have not been test-built by the author, because Docker was not available on the dev machine.)

## C. Windows laptop

```
set BFD_HOST=0.0.0.0
set BFD_TOKEN=<token>
python run.py
```

To keep it running after logout, use Task Scheduler ("At startup", run `python run.py` in this folder) or NSSM.
Allow the port in Windows Firewall only for your LAN.

## D. No public exposure at all

Install Tailscale on the laptop/VPS and your phone, keep `BFD_HOST` default or the Tailscale IP, and browse to `http://<tailscale-ip>:8791`.
Or use an SSH tunnel: `ssh -L 8791:127.0.0.1:8791 user@host`, then open http://127.0.0.1:8791.

## Notes

- Region: if the host's country blocks Binance or OKX, those cards show errors. Yahoo (macro) may rate-limit datacentre IPs.
- Manual inputs: edit `data/etf_flows.csv` and `data/onchain_manual.json` on the host; changes appear within a minute.
- `data/state.json` (armed EAC level) and `data/journal.jsonl` (completed hours) are runtime files; back them up if you value the journal.
- GitHub Pages deploy is independent; you can delete `.github/workflows/pages.yml` if you only self-host.
