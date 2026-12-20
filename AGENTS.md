# Repository Rule — Timezones

- All dashboard UI timestamps (local server and GitHub Pages snapshot) and all timestamps inside the **Copy Data for AI** pack must use **only `UTC` and `SGT` (`UTC+8`)**.
- **`MYT` (`UTC+8`, Malaysia Time) is also allowed.**
- Do **not** use ambiguous `"local"` time labels or any other timezone in the UI, AI data packs, or docs.
- In JS/Python formatting, explicitly target `UTC` and `Asia/Singapore` (`UTC+8`) — never rely on browser/OS default timezone.
