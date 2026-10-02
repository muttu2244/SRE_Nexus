# Portfolio — Next.js (Vercel)

Personal portfolio for **Shivayogi Math · AI/ML Ops Specialist**, built to showcase SRE Nexus.

Design language: light editorial layout with a pastel gradient wash, serif display headings and
pill buttons.

## Run locally

```bash
npm install
npm run dev        # http://localhost:3000
```

## Deploy to Vercel (free `*.vercel.app`)

### Option A — Git (recommended, auto-deploys)

1. Push this folder to a GitHub repo.
2. On Vercel: **Add New → Project → Import** that repo. Vercel detects Next.js; leave the
   build settings as-is.
3. **Settings → Domains** → add your domain. If you leave it on the default, the URL is
   `https://<project-name>.vercel.app` — name the project `aiapps` to try for
   `https://aiapps.vercel.app` (names must be globally unique, so add a suffix like
   `aiapps-shivayogi` if taken).

### Option B — Vercel CLI (already installed in this project)

The CLI is a local dev dependency, so nothing global is needed:

```bash
# log in first (opens a browser)
node node_modules/vercel/dist/vc.js login

# production deploy
node node_modules/vercel/dist/vc.js deploy --prod --name aiapps
```

> Do **not** use `npm run deploy -- --prod`: npm consumes `--prod` as its own flag and
> forwards only a partial argument list to the script. Call the CLI directly.

Preview (non-production) deploy: `node node_modules/vercel/dist/vc.js deploy`.

## Structure

```
app/
  layout.tsx              metadata + shared shell
  page.tsx                home: hero, about, skills, work, contact
  projects/sre-nexus/     case study page
  globals.css             design system
lib/projects.ts           ← edit this to update profile, skills and projects
```

**All content lives in [lib/projects.ts](lib/projects.ts)** — name, role, email, LinkedIn URL,
phone, project entries and skill groups. Edit there, not in the JSX.

## Before you publish

- [ ] Replace the placeholder LinkedIn URL in `lib/projects.ts` (`linkedin`)
- [ ] Confirm the SRE Nexus `href`s: live demo + GitHub repo (or delete those pills)
- [ ] Add a résumé PDF link if you have one

## Stack

Next.js 16 (App Router, static prerender), React 19, TypeScript, plain CSS.
No client-side JavaScript beyond what Next hydrates — both pages ship as static HTML.

Node is not required to be installed system-wide for this project: a portable Node 22 lives
in `../.tooling`. On Windows PowerShell, add it for the session with

```powershell
$env:PATH = "C:\muttu\SRE_Nexus\.tooling\node-v22.14.0-win-x64;$env:PATH"
```