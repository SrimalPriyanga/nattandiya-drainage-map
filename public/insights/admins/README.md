# Admins & Moderators Insights Subpage

Standalone, trilingual (`සිංහල` / `தமிழ்` / `English`), mobile-ready moderation analytics dashboard for the Nattandiya Community Facebook Group.

- **Target URL:** `https://smartcity.panasara.com/nattandiya/insights/admins/index.html`
- **Files:**
  - `index.html` — Standalone UI, KPI cards, monthly ranked leaderboard with avatars, operational insights, Chart.js visualizations, and searchable/sortable ledger.
  - `data/admins-data.js` — Decoupled profile metadata (`window.ADMINS_PROFILES`) and snapshot data array (`window.ADMINS_SNAPSHOTS`).
  - `assets/avatars/` — Cropped circular profile photos for admins & moderators.
  - `README.md` — Maintenance, snapshot update, and access-control notes.

---

## Adding a Future Monthly Snapshot

You do **not** need to edit `index.html` when adding a new monthly export. Append a new snapshot object to `window.ADMINS_SNAPSHOTS` in `data/admins-data.js`.

1. Export the **Admins and Moderators** workbook from Facebook Group Insights (`.xlsx`).
2. Do **not** place the raw `.xlsx` file inside `public/insights/admins/` (to avoid exposing raw spreadsheets for direct download).
3. Open `public/insights/admins/data/admins-data.js` and append a new entry to `window.ADMINS_SNAPSHOTS` matching the schema below:

```js
  {
    id: "2027-01-20",
    snapshotDate: "2027-01-20",
    sourceFile: "Facebook_Group_Insights_Admins_01-20-2027.xlsx",
    sheetName: "Admins and Moderators",
    labels: {
      si: "2027 ජන. 20 වාර්තාව (Snapshot)",
      ta: "2027 ஜன. 20 நிலைத் தரவு (Snapshot)",
      en: "Jan 20, 2027 Snapshot"
    },
    admins: [
      {
        name: "Admin Display Name",
        postsApproved: 0,
        postsDeclined: 0,
        postsRemoved: 0,
        participantsApproved: 0,
        participantsDeclined: 0
      }
      // ...remaining rows from the "Admins and Moderators" sheet
    ]
  }
```

4. Preserve full UTF-8 characters (such as `Nattandiya නාත්තන්ඩිය நாத்தாண்டியா`).
5. The dashboard automatically sorts snapshots by `snapshotDate`, selects the latest snapshot by default, and activates the Snapshot Comparison / Delta view whenever 2 or more snapshots exist.
6. You can also preview a newly downloaded `.xlsx` file locally in the browser using the **Load .xlsx (Preview)** button without modifying any repository files.

### Important Data Caveat

Facebook's `Admins and Moderators` export does not embed explicit start/end window timestamps, and consecutive exports may reflect overlapping rolling windows. Treat each entry strictly as a **point-in-time snapshot** — do **not** sum totals across multiple snapshots as cumulative monthly totals.

---

## Privacy & Access Control Notice

- `index.html` includes `<meta name="robots" content="noindex, nofollow">` to discourage search engine indexing.
- This static page intentionally does **not** use a client-side JavaScript password gate, because any client-side lock exposes `data/admins-data.js` in browser source/network tools.
- True access restriction requires **host-level protection** such as **Cloudflare Access** (Zero Trust email/OTP policy on `/nattandiya/insights/admins/*`), Vercel/Nginx HTTP Basic Auth, or a server-authenticated route.
